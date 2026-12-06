# Architecture and guarantees

## Event envelope v1

Each event has a UUID event ID, a deployment UUID (partition key), an enumerated
event type/service/environment, a 7–40 character lowercase hexadecimal revision,
UTC timestamp, schema version 1 and an optional bounded duration. A started event
has a null duration; succeeded, failed and rolled-back events require a duration.
The event ID identifies one immutable payload. Reuse the full envelope, including
its timestamp, when retrying an uncertain acknowledgment. The API validates the
schema; the consumer also requires a complete envelope and matching Kafka key.
The JSON contract is intentionally small; no customer data or arbitrary text.

| Field | Why |
| --- | --- |
| event_id | Deduplication identity |
| deployment_id | Correlation and partition key |
| event_type | Describes an event that occurred, not a command |
| revision | Correlates with a source revision (synthetic in this lab) |
| occurred_at | Event time, independent of consumer receipt time |
| duration_ms | Synthetic terminal deployment duration |

## Delivery and failure model

Kafka KRaft uses one combined broker/controller, three partitions per topic,
replication factor 1. The broker is the retained transport, not a database or an
infinite archive. Topic retention is seven days or roughly 64 MiB per partition,
subject to segment-based deletion and Kafka retention timing. PostgreSQL stores
append-only audit and analytics projections on its own volume. These grow with
lab activity; stop and archive a busy lab deliberately rather than expecting
unlimited storage. PostgreSQL roles are non-superuser; each consumer writes its
own projection and own worker/DLQ records; the API reads projections and updates
only pause and bounded one-shot crash-arm controls. The local DB owner administers
schema and initialization. A separate Kafka producer runs in the event network
without using FastAPI or any database role.

```mermaid
sequenceDiagram
  participant P as Producer
  participant K as Kafka
  participant W as Consumer
  participant DB as PostgreSQL
  P->>K: Publish event (key=deployment ID)
  K-->>P: Broker ack (partition/offset)
  K->>W: Poll event
  W->>DB: Insert unique event ID in transaction
  DB-->>W: Commit
  W->>K: Synchronous offset commit
  Note over W,K: Crash before offset commit can cause redelivery
  K->>W: Same event again
  W->>DB: Existing event ID / compare payload
  DB-->>W: No additional projection row
  W->>K: Commit offset
```

`acks=all` and producer idempotence apply to the broker session, not business-level
exactly-once. Each group uses manual offset commits. The DB primary key prevents a
duplicate effect per group. If the same event ID has a different payload it is a
contract conflict and is quarantined. Transient infrastructure failures retry four
attempts with bounded backoff; exhaustion leaves the offset unconfirmed and exits
so the worker can restart. Bad schema/key records are sent to the DLQ and recorded
before acknowledging the original. DLQ payload contains consumer, partition,
offset, topic and reason, never raw untrusted input. A crash after DLQ send before
DB recording can produce duplicate DLQ records; the DB evidence is deduplicated by
source position and group. There is no cross-system atomic Kafka/SQL transaction.

## Lag and analytics

Group lag uses the latest broker offset minus the effective committed position,
with the earliest retained offset as the lower bound. A retention gap is surfaced;
unknown broker/group offsets are unknown, never fabricated as zero. Worker online
is a persisted heartbeat freshness heuristic (15 seconds), not a formal consensus
or process-health proof. Pause uses real consumer pause/resume, leaving group
membership alive. An in-flight message may finish during pause transition.

Success ratio is succeeded/(succeeded+failed) among unique event IDs. The average
terminal duration includes succeeded, failed and rolled-back events. Distinct IDs
count observed deployments. These are not DORA metrics or a full lifecycle state
machine. Multiple terminal events for one deployment are possible; the contract
models event observations, not lifecycle validation. Replay in this lab republishes
a known audit event ID, not a rewind of all production consumer offsets.

## Deliberate production tradeoffs

No public Kafka/database port, cloud integration, Kubernetes dependency, real
production deployments, TLS/SASL/ACL, replicated broker/database or exactly-once
claim. A real platform would use authenticated transport and topic-level ACLs,
multiple broker/controller nodes, a transactional outbox when coupling source DB
updates to events, schema compatibility governance, HA and tested backups. A schema
registry (Avro/Protobuf), Kafka Connect and Kafka Streams can be follow-up modules;
keep the current lab focused on fundamentals. See [security](../SECURITY.md).

## Commit-gap lab and alerting

An authenticated request creates a single normal synthetic v1 event and sets a
120-second arm for its exact event ID. Only analytics can consume that arm.
The projection insert, arm consumption and crash marker increment occur in the
same PostgreSQL transaction. After successful commit the worker raises a dedicated
exception outside ordinary retry handling, without acknowledging the source Kafka
offset. The bounded Docker restart policy reopens the same consumer group. A
redelivered event ID compares equal to the saved payload, increments the duplicate
counter, and commits the offset without a second row. CI checks the actual Docker
restart count, unique projection counts and zero lag, not merely the marker.
The crash is controlled and synthetic, not a general-purpose chaos execution API.

Prometheus evaluates AnalyticsBacklog, ConsumerOffline, BrokerUnavailable and
AnalyticsLagUnknown. The live acceptance test holds Analytics paused until
AnalyticsBacklog actually fires, then resumes and verifies alert resolution.
Grafana provisions a dashboard and the test executes a real datasource query.
This demonstrates local detection; no external paging or Alertmanager is configured.

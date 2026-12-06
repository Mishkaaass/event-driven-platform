# Guided lab — understand each experiment

Start with **Learning lab** in Studio. Choose a prediction, then run a live
experiment. Each result requires exact fresh event IDs, broker positions and
projection evidence; a timeout is not a pass. Work alone in the lab. During the
Analytics pause experiment, keep the page open; it attempts resume even if
verification fails. If interrupted, reconnect and resume Analytics in Reliability.
The following manual exercises explain the same concepts in more depth.

## 1. Publish and inspect

Think of a notice board. Producer posts a message; both teams read independently.
Publish a successful deployment in Studio. Compare the two receipts: same
partition, increasing offsets. Find both events in Event explorer and verify Analytics has processed them.
Filter by deployment ID, click **Inspect**, and compare the partition/offset,
event ID, partition key and original JSON against the producer receipt. Close
with Escape or Close. Use Copy JSON only to copy the synthetic envelope; no
access token is included. The explorer shows the latest 60 unique audit events
in pages of 12, not all retained broker records. The HTTP 201 is a broker
acknowledgment, not a consumer result.

## 2. Pause analytics

Imagine an accountant leaves the office. Audit can continue reading notices.
Pause Analytics in Reliability, wait for the actual state to show Paused, publish
a lifecycle, and compare offsets. Analytics lag should rise while Audit catches
up. Resume; after processing, the lag falls. Compare Grafana before/after.

## 3. Replay and idempotency

Imagine the same invoice is delivered twice. Kafka appends a fresh record for the
same event ID; each consumer's database already has that ID, so the count stays
unchanged. Replay one audit record, inspect its new offset and watch both duplicate
counters. Do not confuse Kafka producer idempotence with durable business dedup.

## 4. Dead-letter queue

Imagine a damaged notice that cannot be understood. Send the fixed invalid event.
Each group acknowledges a sanitized DLQ record, stores its position and moves on.
Inspect the two DLQ evidence rows. Send a valid lifecycle afterward to prove the
stream is still working. Invalid raw content is not stored in the projection.

## 5. Process outage

This is different from a pause. Explicitly stop only the analytics container:

```bash
python scripts/lab.py pause-container analytics
```

Publish more events. Wait for the stale heartbeat and inspect lag. Start the same
consumer again with its same group ID and DB volume:

```bash
python scripts/lab.py resume-container analytics
```

Check that its persisted offsets allow it to catch up. If using authorized sudo,
append `--linux-sudo` after running `sudo -v` separately.

## 6. Native telemetry

Open Grafana's Event Engineering dashboard and query the raw metrics in Prometheus:

- `eventlab_consumer_lag`
- `eventlab_unique_events`
- `eventlab_duplicate_deliveries_total`
- `eventlab_dead_letters`
- `eventlab_broker_available`
- `eventlab_worker_online`

Compare lag with the audit event timestamps and the actual partition offsets.
Absence of a lag sample is not zero. The metrics are not per-user tracking data.

## 7. A second producer from the terminal

The included `scripts/emit.py` posts a complete immutable event envelope from a
JSON file to this exact loopback API. It reads the local token privately rather
than accepting it on the command line. Create a new event ID for a new event;
reuse the original file for an uncertain acknowledgment. Example schema in
[example-event.json](example-event.json) is illustrative; edit both UUIDs and
UTC timestamp before using it as a new event.

```bash
python scripts/emit.py docs/example-event.json
```

## Knowledge check

- Why do Audit and Analytics have different group IDs? Both need every event.
- Does a Kafka offset identify a business event? No; it identifies a position in
  one partition. A replay of the same event has a new offset.
- Why commit SQL before Kafka? Otherwise a crash may lose a side effect after the
  source offset was already acknowledged.
- Does `acks=all` make a one-broker system HA? No.
- When should you not use Kafka? When a simple request/response or transactional
  database is sufficient and an asynchronous event stream adds no real value.

## 8. Prove the transaction / acknowledgment gap

Predict first: if the consumer saves the event in PostgreSQL and crashes before
acknowledging Kafka, will the event disappear, create a duplicate row, or be safely
redelivered? With Analytics running and unpaused, open Reliability drills and
click **Run one-shot crash drill**. A server-generated event ID is armed for two
minutes. Analytics commits the event and the durable crash marker in one SQL
transaction, then exits before the offset commit. Docker restarts it. Verify the
same ID does not create another row and that its duplicate counter rises. The
full verification script also asserts that the actual Docker restart count rises.

## 9. Two real producers

From the same checkout:

```bash
python scripts/lab.py emit-direct
```

This runs a fresh Kafka client in the dedicated event network. It sends a
started/succeeded lifecycle and prints actual partition/offset acknowledgments.
It does not contact FastAPI or PostgreSQL. The API producer and this CLI producer
can coexist because both use the same strict v1 contract and deployment key.

## 10. Alert before recovery

Pause Analytics, publish a lifecycle and open Prometheus `/alerts`. Wait for
`AnalyticsBacklog` to fire (the rule requires 10 seconds of sustained positive
lag plus scrape/evaluation time). Audit continues. Resume Analytics and verify
its lag reaches zero and the alert clears. Unknown lag has its own warning;
missing data must not be mistaken for a healthy zero. Compare these observations
with Grafana. All alerting is local; there is no external notification service.

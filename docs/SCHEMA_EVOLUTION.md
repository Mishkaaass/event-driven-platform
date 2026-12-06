# Contract versioning and schema evolution

The [v1 wire schema](deployment-event.v1.schema.json) is a machine-readable
contract. Consumers require every envelope field, reject unknown properties,
unknown versions, duplicate JSON keys, invalid timestamps, and a Kafka key
that does not match the deployment UUID. The duration cross-field rule is
explicit in the schema and enforced in Python. The 8 KiB wire-size bound and
partition-key equality are transport invariants outside JSON Schema.

This is deliberately strict v1, not a live schema registry. Adding a field
would not be compatible with deployed v1 consumers. A v2 exercise should
introduce `deployments.v2`, contract compatibility tests, migration/dual-read
strategy and a cutover plan, with no destructive offset resets. A future
production lab can integrate a schema registry with Avro or Protobuf and
backward/forward compatibility policies. Do not claim v1 is automatically
forward-compatible.

The one-shot crash drill intentionally uses an ordinary v1 succeeded event.
The arm and durable marker are stored atomically with the analytics projection;
there is no hidden special schema field or arbitrary executable payload.

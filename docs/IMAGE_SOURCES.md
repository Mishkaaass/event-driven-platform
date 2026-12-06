# Runtime image and dependency sources

The following are reviewed source pins for the initial implementation; the
resulting runtime images still need fresh Trivy scans and integration in CI.

| Component | Source |
| --- | --- |
| Kafka | Official Apache Kafka 4.3.2 JVM multi-platform index `sha256:852a0d49fc4e656b022e7f23785411802c9a088c78a7c5e39f33969de9c227a7` (Dockerfile.kafka); distribution packages upgraded, vendor Kafka jars and JDK retained |
| Python | `python:3.14-slim` fixed digest in Dockerfile, distribution updates including OpenSSL minimum Debian revision 3.5.10-1~deb13u1 |
| PostgreSQL | `postgres:18.7-alpine3.24` pinned index in Dockerfile.postgres; update Alpine packages, replace gosu with su-exec, initialize dedicated roles/schema |
| Prometheus | Exact pinned image in scripts/lab.py, same reviewed upstream source as the observability lab |
| Grafana | Official digest-pinned development snapshot and Prometheus plugin in deploy/grafana/Dockerfile, previously exercised in Repo 3; not a stable Grafana release |

- [Apache Kafka releases](https://kafka.apache.org/downloads/)
- [Kafka Docker image digest](https://hub.docker.com/layers/apache/kafka/4.3.2/images/sha256-8f325fc00143fed78eabe00b033a86747078bb06edc21345d06651f77ae44f30)
- [Kafka 4.3.2 dependency source](https://github.com/apache/kafka/blob/4.3.2/gradle/dependencies.gradle)
- [Confluent Python client 2.16.2](https://pypi.org/project/confluent-kafka/2.16.2/)
- [Psycopg 3.3.9](https://pypi.org/project/psycopg/3.3.9/)
- [Uvicorn 0.55.0](https://pypi.org/project/uvicorn/0.55.0/)

Grafana's stable runtime had newly fixable OpenFGA findings in the earlier
observability review. The fixed development snapshot is a deliberate local-lab
choice, not a recommendation for production. Prefer a stable fixed vendor
release after verifying the exact digest, plugin and full integration. No CVE
exception is configured. Kafka vendor JVM/library fixes must come through
reviewed vendor releases; package upgrades alone cannot fix embedded jars.

CI scans every actual local runtime image ID before starting containers and
reports all failures, not just the first. A candidate GHCR image is scanned and
exercised again before its immutable source-SHA tag is promoted. Runtime builds
are not bit-for-bit reproducible because security package repositories and
transitive Python dependencies can change; direct dependencies are pinned, and
exact built image IDs and SBOM/provenance provide release evidence.

## Kafka security baseline change

The initial hosted scan of 4.4.0 found fixable high findings in vendor lz4-java
1.11.2 and snappy-java 1.1.10.7. Apache published the supported 4.3.2 maintenance
release on 2026-10-23, after 4.4.0, with lz4-java 1.11.4 and snappy-java 1.1.10.11.
The pinned multi-platform index and build-time library checks preserve the
vendor distribution. Fresh Trivy and integration results are required; no CVEs
are ignored. This changes the Kafka release series: do not reuse 4.4.x data with
4.3.x. Keep the old checkout, state and volumes intact; stop its lab normally and
create a fresh checkout for this revision. The launcher blocks build/start/up
for old state without the new Kafka series marker.

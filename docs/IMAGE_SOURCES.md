# Runtime image and dependency sources

The following are reviewed source pins for the initial implementation; the
resulting runtime images still need fresh Trivy scans and integration in CI.

| Component | Source |
| --- | --- |
| Kafka | Official Apache Kafka 4.4.0 JVM multi-platform index `sha256:833b867a9585a141da455dc2b57431c65cbccb27f11c91f694444cca9f777e0f` (Dockerfile.kafka); distribution packages upgraded, vendor Kafka jars and JDK retained |
| Python | `python:3.14-slim` fixed digest in Dockerfile, distribution updates including OpenSSL minimum Debian revision 3.5.10-1~deb13u1 |
| PostgreSQL | `postgres:18.7-alpine3.24` pinned index in Dockerfile.postgres; update Alpine packages, replace gosu with su-exec, initialize dedicated roles/schema |
| Prometheus | Exact pinned image in scripts/lab.py, same reviewed upstream source as the observability lab |
| Grafana | Official digest-pinned development snapshot and Prometheus plugin in deploy/grafana/Dockerfile, previously exercised in Repo 3; not a stable Grafana release |

- [Apache Kafka releases](https://kafka.apache.org/downloads/)
- [Kafka Docker image digest](https://hub.docker.com/layers/apache/kafka/4.4.0/images/sha256-77b56ddfb7104fc5814a3d0127fcff49983220c7c7ad9bfc1f0af4d439228329)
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

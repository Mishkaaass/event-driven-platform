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

## 2026-12-18 security refresh — candidates pending verification

Fresh Trivy scans found fixable HIGH findings in embedded Go standard-library and x/net versions. The replacement pins below come from the official vendor registries; pinning is not signature verification or proof of security. No scan policy is changed. The same-build Grafana full and slim indexes are used only for the curated runtime and its original Prometheus plugin.

- Prometheus main: `ae90a98b078a2662ee0ef670de38d256618d3231fd42a4c9c1a91c30303ef49d` ([registry](https://hub.docker.com/layers/prom/prometheus/main/images/sha256-93857b55f3f526b84ab0164c2ef4b95a36a09a4eef375f4c1f869a0e3a2a9c01)).
- Grafana full and slim: `101f7a7c3ae6f79f802034cdde8bf1e04ada7761a2bbf81e2d688b17030e830d`, `fdf5e82694fe3900542d2846a5038bbc670c6952b83d9ab052b238a8c856af43` ([full](https://hub.docker.com/layers/grafana/grafana/nightly/images/sha256-6ffb89e28c641450ff32dd4dc48dc70513534cb2efb61f8cd65e0dc2ee26e550), [slim](https://hub.docker.com/layers/grafana/grafana/nightly-distroless-slim/images/sha256-4540ae93b165c76645dac223f462dd0b4a332b98e6aa0e01b16a3f0b6d59fefe)).

These development builds are for the isolated learning environment, not production recommendations. Prior verification records describe historical images, not these new candidates. Verify every actual runtime and complete the integration suite before merging. Back up stopped Grafana state or use a fresh checkout and separate lab volumes; never downgrade migrated data in place.

## 2026-12-20 — supported Grafana core datasource candidate

The prior 13.4-family nightly candidate passed its Grafana server scan but failed on the separate Prometheus plugin binary. Grafana's [official datasource documentation](https://grafana.com/docs/grafana/latest/datasources/prometheus/#plugin-updates) explains that the datasource was split into a standalone plugin in 13.2. The 13.1 maintenance series retains the compiled-in datasource. Candidate: [Grafana 13.1.12](https://github.com/grafana/grafana/releases/tag/v13.1.12), [official distroless-slim index](https://hub.docker.com/layers/grafana/grafana/13.1.12-distroless-slim/images/sha256-b3aaae4d2c4e9203410367437b5b0a8cb95cd4dffd3c29774a54228283d7062d) (sha256:72f520ceb10f61bcc1f348a693a7334f1dc71dae74aff103d4318fa830f71e87). The core datasource is explicitly selected, preinstallation stays disabled, and no unsigned-plugin allowance is introduced. Do not modify or reuse signed plugin files. All existing dashboard provisioning, real Prometheus queries, image scanning and integration requirements remain in force.

This is a candidate until all gates pass. A switch from 13.3/13.4 to 13.1 must be tested with a fresh disposable lab and separate Grafana volume; do not downgrade a migrated existing database in place. Back up stopped state first, preserve the previous volume, and use a separate checkout/project where necessary. The older security findings and evidence above refer to historical images.

## 2026-12-20 — verified shared Grafana source build

The official 13.1.12 candidate above failed ten HIGH findings and was rejected.
The subsequent OSS maintenance source build uses upstream commit
`e63407660e05599dab9b5226842a47d8ce9af7f0`, Go 1.26.12, OpenFGA 1.23.0,
and x/net 0.65.0. Both remaining Tempo fixes were verified in the exact
embedded pseudo-version: [query limit](https://github.com/grafana/tempo/commit/650eb1985a0776789c8564122990f588a742356f)
and [S3 key redaction](https://github.com/grafana/tempo/commit/bb8ca663db34a0980c9758b40d918fda3b4dbec3).
The raw scanner still reports these two HIGH findings due to pseudo-version
matching. Their local fixed disposition applies only to the exact locked
Grafana binary and filesystem; there is no global CVE ignore. All unrelated
findings retain the original policy, and scanner errors block. See
[review rationale and corresponding source recipe](https://github.com/Mishkaaass/event-driven-platform/tree/226f8a85014c6826e16f800668bef4f475cc815d).

[Successful source verification, both real integrations and publication](https://github.com/Mishkaaass/event-driven-platform/actions/runs/50633125205).
The exact published public image is:

```text
ghcr.io/mishkaaass/event-driven-platform/grafana-core-lab@sha256:9d16fafa5d82315c9877710aa5c46e882cce46b3e254e00b59d636ddeb9946f6
```

This custom image is a Linux/amd64 lab candidate, not an official Grafana
release or production certification. On ARM hosts use a Linux/amd64 virtual
machine with x86 emulation; native arm64 has not been verified. Do not reuse
Grafana volumes migrated by newer releases or prior Loki/Kafka release series.
Use fresh isolated lab volumes, preserve the old checkout, and stop it normally.
Prefer a compatible verified official image when one is available.

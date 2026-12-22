# Event-Driven Platform — Kafka & Reliability Engineering

**A hands-on event-driven backend platform for asynchronous processing, reliable message delivery and operational observability.**

Built with **Apache Kafka (KRaft), Python, FastAPI, PostgreSQL, Prometheus, Grafana, Docker Compose and GitHub Actions**. The Engineering Studio demonstrates how independent services process deployment events, tolerate failures and recover without duplicating business records.

No cloud account, paid service, real deployments or other repositories required.

*Developed by Moshe Bogo*

[![CI / CD](https://github.com/Mishkaaass/event-driven-platform/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Mishkaaass/event-driven-platform/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/github/license/Mishkaaass/event-driven-platform)](LICENSE)

<sub><strong>Technology stack</strong></sub>

[![Python](https://img.shields.io/badge/Python-3776AB?style=flat&logo=python&logoColor=white)](eventlab/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat&logo=fastapi&logoColor=white)](eventlab/main.py)
[![Apache Kafka](https://img.shields.io/badge/Apache%20Kafka-231F20?style=flat&logo=apachekafka&logoColor=white)](Dockerfile.kafka)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=flat&logo=postgresql&logoColor=white)](Dockerfile.postgres)
[![Prometheus](https://img.shields.io/badge/Prometheus-E6522C?style=flat&logo=prometheus&logoColor=white)](deploy/prometheus/)
[![Grafana](https://img.shields.io/badge/Grafana-F46800?style=flat&logo=grafana&logoColor=white)](deploy/grafana/)
[![Docker](https://img.shields.io/badge/Docker-2496ED?style=flat&logo=docker&logoColor=white)](compose.yaml)
[![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-2088FF?style=flat&logo=githubactions&logoColor=white)](.github/workflows/)
[![Trivy](https://img.shields.io/badge/Trivy-1904DA?style=flat)](scripts/scan-image.sh)
[![Gitleaks](https://img.shields.io/badge/Gitleaks-D64B4B?style=flat)](.github/workflows/ci.yml)


<p align="center">
  <img src="docs/assets/preview-event-explorer.png" width="760" alt="Actual Event Explorer screen showing persisted deployment events, Kafka positions and replay workflow">
</p>

*Actual Event Explorer captured in Chromium against the running Kafka/PostgreSQL lab ([capture evidence](https://github.com/Mishkaaass/event-driven-platform/actions/runs/47706017824)). Deployment events are synthetic; stored events, broker coordinates and replay controls are real.*


> **Runtime compatibility:** this revision pins a verified Linux/amd64 Grafana source build. On ARM hosts, use a separate Linux/amd64 virtual machine with x86 emulation; native arm64 is not validated. Use fresh lab volumes; do not downgrade an existing Grafana database in place.

## What does it do?

| Engineering problem | What the platform demonstrates |
| --- | --- |
| Tightly coupled services | Publish once to Kafka; Audit and Analytics consume independently. |
| Slow or unavailable consumers | Observe real consumer lag, alerts, catch-up and recovery. |
| Duplicate messages | Replay the same event ID and verify durable idempotency. |
| Invalid events | Isolate poison records in a dead-letter queue (DLQ). |
| Crash before acknowledgment | Prove database commit, Kafka redelivery and worker recovery. |

The value is learning how asynchronous systems behave under real failures, using evidence rather than simulated success.

## Run locally — choose your OS

**Requirements:** Git, Python 3.11+ with venv, a trusted local Docker Engine/Desktop with Compose v2, internet for the first build, and recommended 4 CPU cores, 6 GB Docker RAM and 12 GB free disk. No host pip packages are required to launch the stack.

Choose your operating system and expand its instructions.

| Linux | macOS | Windows |
| :---: | :---: | :---: |
| [🐧 **Linux →**](#linux) | [🍎 **macOS →**](#macos) | [🪟 **Windows →**](#windows) |

<a id="linux--ubuntu--debian"></a>

### Linux

<details>
<summary><strong>🐧 Ubuntu / Debian — full local Docker experience (recommended)</strong></summary>

Install [Docker Engine + Compose v2](https://docs.docker.com/engine/install/ubuntu/), Git and Python with venv support.

```bash
git clone https://github.com/Mishkaaass/event-driven-platform.git
cd event-driven-platform
python3 -m venv .venv
source .venv/bin/activate
python scripts/lab.py doctor
python scripts/lab.py start
python scripts/lab.py token
```

If authorized Docker access requires sudo, run `sudo -v` and append `--linux-sudo` to Docker-related commands (not token/password retrieval). Do not run Python as root.

[Linux setup guide](docs/linux.md)

</details>

<a id="macos--intel--apple-silicon"></a>

### macOS

<details>
<summary><strong>🍎 Intel / Apple Silicon — Docker Desktop</strong></summary>

Install [Docker Desktop for Mac](https://docs.docker.com/desktop/setup/install/mac-install/), Git and Python. Start Docker Desktop and run:

```bash
git clone https://github.com/Mishkaaass/event-driven-platform.git
cd event-driven-platform
python3 -m venv .venv
source .venv/bin/activate
python scripts/lab.py doctor
python scripts/lab.py start
python scripts/lab.py token
```

[macOS guide](docs/macos.md) · Linux/amd64 is the CI reference; Windows/macOS and every CPU combination are documented, not independently runtime-certified. Do not bypass image or ownership checks.

</details>

<a id="windows--powershell--docker-desktop"></a>

### Windows

<details>
<summary><strong>🪟 Windows 10 / 11 — PowerShell + Docker Desktop or WSL 2</strong></summary>

Install [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) with Linux containers and WSL 2, Git and Python. Open PowerShell:

```powershell
git clone https://github.com/Mishkaaass/event-driven-platform.git
cd event-driven-platform
py -3 -m venv .venv
.\.venv\Scripts\python.exe scripts/lab.py doctor
.\.venv\Scripts\python.exe scripts/lab.py start
.\.venv\Scripts\python.exe scripts/lab.py token
```

Use the same explicit Python path for all commands below. For the Ubuntu WSL 2 alternative or Docker Desktop path issues, see the [Windows guide](docs/windows.md).

</details>

## Explore the Engineering Studio

Wait for **READY**, then open these interfaces on the same computer:

| Interface | Access |
| --- | --- |
| [Engineering Studio](http://127.0.0.1:18004/) | Paste the generated lab token. |
| [Grafana](http://127.0.0.1:13004/d/event-engineering) | User `admin`; password: `python scripts/lab.py grafana-password`. |
| [Prometheus](http://127.0.0.1:19004/) | Raw metrics and [live alerts](http://127.0.0.1:19004/alerts). |

Start with **Learning lab**: five guided experiments explain the concepts, run real local operations and verify the evidence.

1. Publish a deployment lifecycle and inspect its Kafka acknowledgment.
2. Pause Analytics, observe Audit continuing and verify catch-up.
3. Replay an event and prove both consumers deduplicate it.
4. Send an invalid record and inspect the DLQ.
5. Trigger a controlled commit-gap crash and observe restart and redelivery.

Explore the **Event Explorer**, per-partition offsets and native Grafana dashboard. Run experiments one at a time; if a pause is interrupted, resume Analytics in Reliability. See the [hands-on walkthrough](docs/LAB.md).

## Architecture

```mermaid
flowchart LR
    Studio[Studio / FastAPI producer] --> Kafka[Kafka · 3 partitions]
    CLI[Direct CLI producer] --> Kafka
    Kafka --> Audit[Audit group]
    Kafka --> Analytics[Analytics group]
    Audit --> DB[(PostgreSQL projections)]
    Analytics --> DB
    Audit --> DLQ[Dead-letter topic]
    Analytics --> DLQ
    DB --> Studio
    Kafka --> Studio
    Studio --> Prometheus --> Grafana
```

Each consumer commits its database transaction before acknowledging the Kafka offset. Repeated deliveries retain the same event ID, enabling idempotent projections. Ordering is per partition; delivery is **at least once**, not globally exactly once. [Architecture](docs/ARCHITECTURE.md) · [Event contract](docs/SCHEMA_EVOLUTION.md)

## CI/CD, security and verification

Seven required GitHub Actions gates cover code quality, Python tests, dependency auditing, secrets, runtime images, real Kafka integration and API/browser security. Protected main requires a PR, passing checks and an up-to-date branch; force push and bypass are blocked. Opt-in CD scans the exact candidate, generates SBOM/provenance and promotes only a verified commit-SHA image.

Loopback-only ports, private generated credentials, isolated networks, restricted app containers, pinned images, bounded API requests and strict CSP protect the local lab. All critical and fixable high image findings block CI. Unfixed highs remain visible. This is a single-broker learning environment, not a production HA or security certification.

[Current CI](https://github.com/Mishkaaass/event-driven-platform/actions/workflows/ci.yml) · [Verification evidence](docs/VERIFICATION.md) · [Security policy](SECURITY.md) · [Release guide](docs/RELEASE.md)

## Verify and stop

Run the real integration drill when both consumers are online, resumed and caught up. It proves alerts, restart, deduplication and Grafana queries.

```bash
python scripts/verify.py --outage
python scripts/lab.py status
python scripts/lab.py stop
```

Stopping preserves volumes and private state. Keep tokens private; do not delete `.lab/`, prune Docker or remove volumes to fix a problem. If migrating from Kafka 4.4, stop the old lab, preserve its data and use a separate fresh checkout.

[Operations & troubleshooting](docs/OPERATIONS.md) · [Dependency policy](docs/DEPENDENCY_POLICY.md) · [Image sources](docs/IMAGE_SOURCES.md)

**License:** [MIT](LICENSE) · Copyright © 2026 Moshe Bogo.

# Event-Driven Platform — Kafka & Reliable Event Engineering

**A hands-on event-driven engineering platform for asynchronous deployment events, independent processing, failure recovery and operational observability.**

The platform demonstrates how production-inspired systems decouple services using **Apache Kafka (KRaft), Python, FastAPI, PostgreSQL, Prometheus, Grafana, Docker Compose and GitHub Actions**.

Instead of coupling every deployment to a synchronous audit or analytics request, the producer writes an immutable event to Kafka. Independent consumer groups process it at their own pace, build durable database projections and expose operational evidence. A slow analytics service does not have to block the producer or the audit pipeline.

The interactive **Engineering Studio** lets reviewers publish synthetic events, inspect actual broker acknowledgments, observe consumer lag, replay records, investigate failures and verify recovery through five guided experiments. No AWS account, other repository, real deployment or company credential is required.

*Developed by Moshe Bogo · DevOps & Backend Engineering Portfolio 04*

[![CI / CD](https://github.com/Mishkaaass/event-driven-platform/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Mishkaaass/event-driven-platform/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

## What problem does it solve?

| Real engineering problem | What the platform demonstrates |
| --- | --- |
| Services are tightly coupled | Kafka separates event publication from independent Audit and Analytics processing. |
| A consumer becomes slow or unavailable | One group accumulates real lag while the other continues; retained events are processed after recovery. |
| A message is delivered more than once | Transactional idempotency prevents repeated business rows even when the same event receives a new Kafka offset. |
| Invalid messages interrupt processing | Versioned schemas and sanitized dead-letter records isolate poison events without silently dropping valid work. |
| A process crashes between database commit and acknowledgment | A real, controlled worker crash demonstrates at-least-once redelivery, restart and durable deduplication. |
| Incidents are hard to detect | Actual Prometheus alerts, Grafana queries, broker offsets and consumer heartbeats provide evidence before investigating. |

**Why it matters:** These are the same design decisions behind asynchronous workflows, audit pipelines, deployment telemetry and event-driven backend services. The lab makes failure semantics observable rather than presenting a simulated success animation.

<p align="center">
  <img src="docs/assets/event-platform-overview.svg" width="690" alt="Event-Driven Platform architecture: Studio and direct producer publish to Kafka, independent audit and analytics consumers write durable PostgreSQL projections, and Prometheus and Grafana expose operational signals.">
</p>

*Architecture preview, not a dashboard screenshot. The running Studio displays live evidence from your own local broker and database.*

## Run requirements — choose your operating system

All three paths use Linux containers. The hosted CI reference is Ubuntu 24.04 / amd64 with Python 3.14. Windows and macOS routes are documented; they have not been independently certified on every OS/CPU combination.

| Requirement | Recommended setup |
| --- | --- |
| Git | A current Git installation |
| Python | 3.11+ for the standard-library launcher; 3.14 recommended for development/test dependencies |
| Docker | Trusted local Docker Engine or Docker Desktop, with Compose v2 |
| Resources | 4 CPU cores, 6 GB RAM available to Docker and 12 GB free disk |
| Network | Internet for initial image downloads/builds and optional test dependency installation |

The launcher uses a project-local Python virtual environment. **No host pip packages are needed to run the stack.** Application dependencies are installed inside Docker. Never install into system Python, expose the Docker socket or run the launcher as root. Only run the lab on a trusted local Docker engine.

### Linux — Ubuntu / Debian

Install [Git](https://git-scm.com/downloads), Python with venv support and [Docker Engine + Compose v2](https://docs.docker.com/engine/install/ubuntu/). Confirm Docker is running.

```bash
git clone https://github.com/Mishkaaass/event-driven-platform.git
cd event-driven-platform

python3 -m venv .venv
source .venv/bin/activate

python scripts/lab.py doctor
python scripts/lab.py start
python scripts/lab.py token
```

If Docker permission is denied and you are authorized to use the standard rootful local engine, run `sudo -v` and use `--linux-sudo` on each Docker-related command:

```bash
sudo -v
python scripts/lab.py doctor --linux-sudo
python scripts/lab.py start --linux-sudo
python scripts/lab.py token
```

Use the same flag for `status`, `verify.py --outage` and `stop`. Do not run Python with sudo or change Docker socket permissions.

[Full Linux guide](docs/linux.md).

### Windows — PowerShell + Docker Desktop

Install [Git for Windows](https://git-scm.com/download/win), [Python](https://www.python.org/downloads/windows/) and [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/). Start Docker Desktop with **Linux containers** and the WSL 2 engine. Keep the checkout in a private folder accessible to your Windows account.

Run in PowerShell:

```powershell
git clone https://github.com/Mishkaaass/event-driven-platform.git
cd event-driven-platform

py -3 -m venv .venv
.\.venv\Scripts\python.exe scripts/lab.py doctor
.\.venv\Scripts\python.exe scripts/lab.py start
.\.venv\Scripts\python.exe scripts/lab.py token
```

The explicit Python path avoids changing PowerShell execution policy. If Docker Desktop path translation fails the ownership check, use [Ubuntu WSL 2](https://learn.microsoft.com/en-us/windows/wsl/install), enable Docker Desktop integration for Ubuntu and run the Linux instructions **inside WSL**, using a fresh checkout in the Linux home directory. Do not bypass ownership checks or use Linux sudo mode against a Windows named pipe.

[Full Windows guide](docs/windows.md).

### macOS — Intel & Apple silicon

Install [Docker Desktop for Mac](https://docs.docker.com/desktop/setup/install/mac-install/), [Python](https://www.python.org/downloads/macos/) and Git. Open Docker Desktop and allocate the recommended resources.

Run in Terminal:

```bash
git clone https://github.com/Mishkaaass/event-driven-platform.git
cd event-driven-platform

python3 -m venv .venv
source .venv/bin/activate

python scripts/lab.py doctor
python scripts/lab.py start
python scripts/lab.py token
```

Choose Docker Desktop for your Mac's architecture. Use the native architecture when all pinned image manifests and wheels support it. If an image is unavailable, stop and review the manifest or use a trusted compatible Linux environment; do not silently change image pins or force emulation. Docker sudo is not supported on macOS.

[Full macOS guide](docs/macos.md).

## Open the dashboards

Wait for the launcher to report **READY**. First-time image builds can take several minutes.

| Interface | URL | How to access |
| --- | --- | --- |
| **Engineering Studio** | [127.0.0.1:18004](http://127.0.0.1:18004/) | Paste the private generated token printed by `scripts/lab.py token`. |
| **Grafana — Event Engineering** | [127.0.0.1:13004](http://127.0.0.1:13004/d/event-engineering) | User `admin`; retrieve its distinct password using `python scripts/lab.py grafana-password`. |
| **Prometheus** | [127.0.0.1:19004](http://127.0.0.1:19004/) | Local raw metrics; [alerts](http://127.0.0.1:19004/alerts) show real alert state. |

On Windows use the explicit `.\.venv\Scripts\python.exe` path for these commands. Keep tokens and passwords private; never paste them into GitHub, screenshots or support logs. The browser keeps its token in page memory, not local storage. All published ports bind to IPv4 loopback only. Kafka and PostgreSQL have no host-published ports. Run only one checkout at a time because the three ports are fixed.

## Guided demo — learn by doing

Start in **Learning lab**. Each lesson presents an engineering problem, asks you to predict the behavior and then verifies the result with fresh broker and database evidence. No real deployment is triggered.

| Experiment | What to observe |
| --- | --- |
| **1. From event to evidence** | Publish a deployment lifecycle. Inspect acknowledgments and ordered offsets; both groups build independent projections. |
| **2. Backlog without an outage** | Pause Analytics, observe Audit continuing and actual lag accumulating, then resume and prove catch-up. |
| **3. Same event, new offset** | Replay an immutable event ID. Both duplicate counters increase while unique database counts remain unchanged. |
| **4. Poison record isolation** | Send a fixed incompatible-schema record; both groups acknowledge and persist sanitized DLQ evidence, then process a valid event. |
| **5. Commit gap and redelivery** | Trigger a one-shot analytics worker crash after database commit, before offset commit. Observe the durable crash marker, duplicate delivery and recovery. |

Run one experiment at a time without another publisher. Do not close the page during the pause exercise. If interrupted, reconnect and explicitly resume Analytics from Reliability.

Use the **Event Explorer** to filter the latest 60 unique Audit events, inspect the exact original partition/offset, partition key and JSON envelope, then replay an existing ID at a new offset. The inspector shows persisted audit evidence, not a new Kafka read. Unknown lag is never shown as zero, and stale data disables writes until refreshed.

### Full integration and real outage drill

The terminal verifier adds synthetic events and proves the actual database, Kafka, worker restart counter, Prometheus alert lifecycle, Grafana query and independent direct producer. Run only after the lab is ready and both groups are online, resumed and caught up.

```bash
python scripts/verify.py --outage
```

On authorized Linux sudo mode, append `--linux-sudo`. On Windows, use:

```powershell
.\.venv\Scripts\python.exe scripts/verify.py --outage
```

To publish a lifecycle directly to Kafka without FastAPI or database credentials:

```bash
python scripts/lab.py emit-direct
```

For guided manual exercises, actual restart evidence and alert behavior, see [Learning lab](docs/LAB.md) and [Operations](docs/OPERATIONS.md).

## Architecture

```mermaid
flowchart LR
    UI[Engineering Studio] --> API[FastAPI producer]
    CLI[Direct Kafka producer] --> K[Kafka deployments.v1]
    API --> K
    K --> A[Audit consumer group]
    K --> N[Analytics consumer group]
    A --> DB[(PostgreSQL audit projection)]
    N --> D2[(PostgreSQL analytics projection)]
    A --> DLQ[Kafka deployments.dlq.v1]
    N --> DLQ
    DB --> API
    D2 --> API
    K --> API
    API --> P[Prometheus]
    P --> G[Grafana]
```

The primary topic has three partitions. Events with the same deployment ID use the same key and Java-compatible Murmur2 partitioning; ordering is guaranteed only within a partition. Each independent group validates the envelope, commits its own durable projection and only then commits the Kafka offset. A crash in the gap may cause redelivery. The consumer's unique event ID makes its database effect idempotent; this is **not** a global exactly-once guarantee.

The producer acknowledges Kafka writes, not completion by a consumer. Kafka uses KRaft with one broker/controller and no ZooKeeper. PostgreSQL uses distinct restricted roles. The DLQ stores sanitized metadata, not raw invalid messages; repeated DLQ writes are possible around the acknowledgment/persistence gap.

[Architecture and delivery semantics](docs/ARCHITECTURE.md) · [Schema evolution](docs/SCHEMA_EVOLUTION.md) · [Event schema](docs/deployment-event.v1.schema.json).

## DevSecOps — seven quality gates

Every pull request and main push runs the following GitHub Actions jobs. The active main ruleset requires the seven checks, up-to-date branches and a PR; force push, deletion and bypass are blocked.

| Gate | Verification |
| --- | --- |
| Code quality | Ruff, Bandit, Python/JavaScript/shell syntax |
| Python tests | Domain, schema, producer, worker, API, launcher and policy regression tests |
| Dependency security | pip-audit for pinned runtime and development requirements |
| Secret security | Gitleaks on repository history |
| Container security | Compose safety policy and Trivy on all five exact runtime image IDs |
| Kafka integration | Real Docker stack, independent groups, alert lifecycle, replay, DLQ, crash/recovery, Grafana query and live Chromium guided experiments |
| API and browser security | Authentication, host and origin controls, request limits, strict CSP, browser and inspector regression checks |

An opt-in CD job runs only on protected main. It builds a GHCR candidate with SBOM and provenance, scans the exact candidate digest and resolved stack, runs real integration, and promotes only an immutable commit-SHA tag after success. No deployment to a cloud or production environment is automatic. See [Release policy](docs/RELEASE.md).

**Verified baseline:** the [successful PR #5 CI run](https://github.com/Mishkaaass/event-driven-platform/actions/runs/47702660040) passed all seven gates, 69 Python tests (four browser tests separately opted in), all five live guided experiments, actual restart/alert evidence and five runtime image scans. These are historical results for that exact commit, not a guarantee about later changes. Check current main CI and [verification record](docs/VERIFICATION.md) before use.

## Security and scope

- No real deployment actions, production payloads, cloud credentials or external repository integration.
- Loopback-only UI/monitoring, isolated event and storage networks, non-root/read-only app containers, capability drops and no Docker socket mounts.
- Generated private credentials; strict schema validation, bounded request bodies, authentication, trusted hosts, origin checks and strict CSP.
- Digest-pinned upstream images, commit-pinned Actions and version-pinned Python dependencies. All critical and fixable high image findings fail CI; unfixed highs remain visible for review.
- Single broker and database, no HA, public TLS, Kafka SASL/ACLs or disaster-recovery certification. Kafka plaintext is limited to the dedicated internal network. This is an isolated educational lab, not a production-ready security guarantee.

Review [SECURITY.md](SECURITY.md), [image sources](docs/IMAGE_SOURCES.md) and [dependency update policy](docs/DEPENDENCY_POLICY.md).

## Stop, restart and troubleshoot safely

```bash
python scripts/lab.py status
python scripts/lab.py logs analytics
python scripts/lab.py stop
```

On Windows, replace `python` with `.\.venv\Scripts\python.exe`. On authorized rootful Linux, append `--linux-sudo` as described above. The stop command removes only this checkout's lab containers and networks, preserving named volumes and private state. Restart with `start` (build and start) or `up` (existing built images).

| Symptom | What to do |
| --- | --- |
| Docker not reachable | Start the trusted local engine; run `doctor` and inspect the error. |
| Port already occupied | Stop the other known lab through its own launcher, or use another environment. Never kill an unknown process. |
| Studio unavailable | Wait for READY; inspect `status`, `logs api` and `logs kafka`. |
| Lag remains positive | Check consumer heartbeat and pause state. Resume Analytics and inspect its logs; do not change group IDs. |
| Existing Kafka state rejected | The Kafka 4.4.0 → 4.3.2 security baseline change is a different series. Stop the old lab normally, preserve its checkout and volumes, and use a separate fresh checkout. |
| Browser tests unavailable on your OS | Use a current installed Chrome/Chromium with `BROWSER_BIN`, or the reference Linux environment. Never weaken CSP. |

**Never** use `docker system prune`, `docker compose down -v`, reset Docker, change generated credentials or delete `.lab/` as routine troubleshooting. Legacy Kafka state is deliberately rejected for new-series startup; do not edit the state marker to bypass it.

## Developer checks

Use Python 3.14 in an isolated venv for the pinned test tooling:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
ruff check .
bandit -r eventlab -ll -ii
python -m playwright install chromium
RUN_BROWSER=1 python -m pytest -q tests/test_browser.py
```

On Windows PowerShell, set `$env:RUN_BROWSER = "1"` before running the browser tests and use the venv Python path. After the real terminal integration passes, run `python scripts/verify-browser.py` to verify the live Studio. If managed Chromium is unavailable, set `BROWSER_BIN` to a current trusted Chrome/Chromium executable. See [browser verification](docs/OPERATIONS.md).

## Repository layout

```text
eventlab/     Event contract, Kafka producer/consumers, SQL projections, API, Studio
deploy/       Database initialization, Prometheus rules, Grafana provisioning
scripts/      Safe launcher, integration and browser verification, image security
tests/        Unit, regression, policy and browser tests
docs/         Architecture, guided labs, OS guides, security and release evidence
.github/      CI/CD workflows and dependency update policy
```

**Engineering guides:** [Linux](docs/linux.md) · [Windows](docs/windows.md) · [macOS](docs/macos.md) · [Operations](docs/OPERATIONS.md) · [Learning lab](docs/LAB.md) · [Verification](docs/VERIFICATION.md) · [CI / CD](.github/workflows/ci.yml) · [Releases](https://github.com/Mishkaaass/event-driven-platform/releases).

**License:** [MIT](LICENSE) · Copyright © 2026 Moshe Bogo. Standalone local learning environment; historical synthetic service IDs remain valid, but no other portfolio repository is required.

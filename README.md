# Event-Driven Platform — Deployment Event Engineering

**A hands-on Kafka lab for asynchronous deployment events, independent audit and analytics, failure recovery and operational evidence.**

*Developed by Moshe Bogo · Portfolio 04*

Kafka · KRaft · Python · FastAPI · PostgreSQL · Prometheus · Grafana · Docker Compose · GitHub Actions

[![CI / CD](https://github.com/Mishkaaass/event-driven-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/Mishkaaass/event-driven-platform/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

> A deployment notification is like a notice posted to a shared board. The audit team and analytics team each read the same board independently. If analytics takes a break, the audit team can still work. Kafka keeps retained notices until its retention policy removes them.

No cloud account, real deployment, company credentials or paid service is needed. All deployment lifecycles are synthetic, while Kafka writes, committed offsets, database projections and monitoring are real when the stack is running.

## What can you actually do?

| Exercise | Evidence you inspect |
| --- | --- |
| Publish a deployment lifecycle | Actual Kafka partition and acknowledged offset for each event |
| Consume independently | Distinct Audit and Analytics groups and their PostgreSQL projections |
| Pause one group | Its committed-offset lag rises while the other group advances |
| Resume or stop/restart a worker | Retained events catch up without creating duplicate projections |
| Replay an event ID | New Kafka offset, same immutable event ID, duplicate counter increases |
| Inject an invalid event | Both consumers publish sanitized DLQ metadata; verify retained Kafka DLQ offsets and SQL evidence |
| Crash after DB commit | A real analytics process exits before its Kafka commit; restart count, durable crash marker, duplicate counter and zero lag prove recovery |
| Use a second producer | A one-off Kafka client independently publishes an ordered lifecycle, without FastAPI or DB credentials |
| Detect a backlog | A real Prometheus alert fires while analytics is paused and resolves after recovery |
| Inspect telemetry | Native Grafana dashboard, real Prometheus samples and per-partition offsets |

## Architecture

```mermaid
flowchart LR
  UI[Engineering Studio] --> API[FastAPI Producer]
  CLI[Direct Kafka CLI Producer] --> K
  API --> K[Kafka deployments.v1 - 3 partitions]
  K --> A[Audit Consumer Group]
  K --> N[Analytics Consumer Group]
  A --> AT[(Audit events)]
  N --> AN[(Analytics events)]
  A --> D[Kafka deployments.dlq.v1]
  N --> D
  AT --> API
  AN --> API
  K --> API
  API --> P[Prometheus]
  P --> G[Grafana]
```

Audit and Analytics have distinct group IDs. Records sharing a deployment ID use
the same partition key; the producer uses the Java-compatible Murmur2 partitioner. Ordering is only guaranteed within a partition. Each
worker validates the envelope, commits its PostgreSQL transaction, and only then
commits the Kafka offset. If the process crashes after DB commit and before
Kafka commit, the record can be redelivered, but its unique ID cannot create a
second projection. See [design and semantics](docs/ARCHITECTURE.md).

## Run locally — choose your operating system

Requirements: Python 3.11+, Git, a trusted local Docker Engine/Desktop with
Compose v2, 4 CPU cores, at least 6 GB RAM available to Docker and 12 GB free disk
recommended. Initial image download/build requires internet. No host pip
installation is needed to run the stack; dependencies are inside containers.
Linux/amd64 is the intended CI reference. Windows/macOS instructions are provided,
not independently runtime-certified.

| OS | Guide |
| --- | --- |
| Linux (including authorized Docker sudo) | [Linux](docs/linux.md) |
| Windows PowerShell / WSL 2 | [Windows](docs/windows.md) |
| macOS Intel / Apple Silicon | [macOS](docs/macos.md) |

From this source directory (or clone once the repository is published):

```bash
python3 -m venv .venv
source .venv/bin/activate
python scripts/lab.py doctor
python scripts/lab.py start
python scripts/lab.py token
```

If your local Linux daemon requires authorized sudo, run `sudo -v` separately
and append `--linux-sudo` to each Docker-related launcher command. Do not run
Python as root or change Docker socket permissions.

Open **[Engineering Studio](http://127.0.0.1:18004/)** and paste the generated
lab token. Do not share it or save it in screenshots. For
**[Grafana](http://127.0.0.1:13004/d/event-engineering)**, sign in as `admin` using
`python scripts/lab.py grafana-password`. Open
**[Prometheus](http://127.0.0.1:19004/)** to query raw metrics.

Start only one copy at a time (fixed loopback ports 18004, 13004, 19004). The
launcher creates a unique Compose project and private local state, uses pinned
upstream images, checks ownership, resolved Compose safety and published ports,
and starts only this project. Named volumes preserve data when stopped. Local
source builds are not automatically scanned on the learner's host; review the
current CI before trusting them. CI scans all five exact runtime images before
starting them. See [image sources](docs/IMAGE_SOURCES.md).

## Your first learning session

Open **Learning lab** after connecting. Each of the five guided experiments asks
for a prediction and then runs real, bounded requests against your local broker.
The evidence timeline shows exact IDs, positions, count changes and committed
offsets. A result is marked verified only when the required observations match.
No other repository, service credentials or external deployment is involved.

1. **From event to evidence** — publish an ordered lifecycle; verify both independent projections.
2. **Backlog without an outage** — pause Analytics, observe Audit progressing and actual lag, then resume and verify catch-up. The experiment holds the backlog briefly and attempts cleanup even if a check fails.
3. **Same event, new offset** — replay the original ID, verify duplicate counters and unchanged unique rows.
4. **Poison record isolation** — match both persisted dead letters to the exact source position, then prove valid processing still works.
5. **Commit gap and redelivery** — observe a durable crash marker, duplicate delivery, recovered worker and committed offset without a second unique row.

The other tabs remain available for manual exploration. The independent field
exercises cover a direct Kafka producer, a real container outage, native
Prometheus/Grafana, and the stronger terminal integration test. Browser checks
verify live API evidence, not Docker's restart count or Prometheus alert state;
those stronger checks are in the terminal verifier below.

Run only one experiment at a time; do not publish concurrently. Do not close the
tab during the pause experiment. If interrupted, reconnect and explicitly resume
Analytics in Reliability. Progress and access tokens are in page memory only;
reconnecting clears them, not the stored Kafka or PostgreSQL records.

For a real integration drill (adds synthetic events; do not publish concurrently):

```bash
python scripts/verify.py
# Includes an additional real stop/restart of this lab's analytics worker:
python scripts/verify.py --outage
```

The verification script exercises the same live endpoints, reads the actual
Docker restart counter, verifies real Prometheus alerts and Grafana queries,
and invokes a separate Kafka producer. When using Linux sudo mode, append
`--linux-sudo` to `verify.py` and the Docker-related commands as well.

Stop the dedicated lab, preserving Kafka, PostgreSQL and dashboard volumes:

```bash
python scripts/lab.py stop
```

Do not use `docker system prune`, `down -v`, reset Docker or delete `.lab/` as a
routine troubleshooting step. See [operations guide](docs/OPERATIONS.md).

## Developer and release quality

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
# Chromium browser fixture test:
python -m playwright install chromium
RUN_BROWSER=1 python -m pytest -q tests/test_browser.py
```

If Playwright's managed Chromium installation reports an unsupported Ubuntu
release (observed with Playwright 1.57.0 on Ubuntu 26.04), use a current system
Chrome/Chromium instead. Do not weaken browser security or spoof the operating
system. For the live verifier, after the terminal integration passes:

```bash
BROWSER_BIN="$(command -v google-chrome-stable || command -v google-chrome || command -v chromium)" \
  python scripts/verify-browser.py
```

The browser path is required to finish successfully, including all five guided
experiments. Use the same `BROWSER_BIN` for the opt-in fixture tests if needed.

Seven required CI checks cover quality, tests, dependencies, secrets, containers,
real Kafka integration and API/browser checks. The CI/CD workflow scans the actual
runtime stack, tests pause/replay/DLQ/crash-window/process recovery, drives the
actual Studio using Chromium against real Kafka, and only optionally publishes
an exact verified application digest from protected main. See [release guide](docs/RELEASE.md)
and [security policy](SECURITY.md). A candidate tag is not an approved release.

**Event Explorer:** Search the latest 60 unique audit events by ID, revision,
service, environment or event type; filter by exact outcome and navigate pages
of 12. Inspect opens a keyboard-accessible native dialog with the original
Kafka position, partition key and JSON envelope. The selected record is a
snapshot of the durable audit projection, not a new broker lookup. Closing it
returns focus to the original row (or the search field if the row moved).
Replay deliberately appends the same event ID and reports the new position.
Automatic refresh preserves unchanged row buttons; manual Refresh reloads the
live snapshot. If the state request fails, writes are disabled until refreshed.

**Verification status:** the previous runtime revision passed the supplied real
local integration transcript, including Kafka, PostgreSQL, DLQ, redelivery,
Prometheus and Grafana. The redesigned Studio and strengthened guided checks
are a new revision; see [verification record](docs/VERIFICATION.md) for exact
local test scope and outstanding live browser/CI gates. Existing v2 schema and
named volumes are preserved. Earlier v1 experimental volumes are not migrated.

**Kafka security baseline:** the reviewed 4.3.2 maintenance release replaces 4.4.0.
If you previously ran the 4.4.0 lab, stop it normally, preserve its checkout and
volumes, and use a separate fresh checkout for this revision. The launcher
refuses to build or start the new series against legacy runtime state. Do not
edit the marker or delete volumes to bypass this safeguard.

## Repository layout

```text
eventlab/          Event contract, producer, consumers, projections, API, Studio
deploy/            PostgreSQL roles/schema, Prometheus and Grafana provisioning
scripts/           Safe launcher, integration drill, producer CLI, publish/security
tests/             Unit, API, policy and browser fixtures
docs/              Architecture, lab exercises, OS setup, release and operations
.github/           CI/CD and Dependabot
```

## Standalone project

This lab has no dependency on any other portfolio repository. New UI events use
its own synthetic `event-platform` service ID. Historical service IDs remain
valid in the v1 contract so earlier records can still be read and replayed.

See [guided learning](docs/LAB.md), [schema versioning](docs/SCHEMA_EVOLUTION.md)
and [release checklist](docs/RELEASE.md). See the [verification record](docs/VERIFICATION.md).

# Operations and safety

| Command | Purpose |
| --- | --- |
| `python scripts/lab.py doctor` | Verify a local engine, no startup |
| `python scripts/lab.py prepare` | Generate private state, pull pinned Prometheus, validate Compose and ownership |
| `python scripts/lab.py build` | Build application, Kafka, PostgreSQL and Grafana images, no service startup |
| `python scripts/lab.py rebuild-app` | Rebuild only the application image in the existing local project; no volume changes |
| `python scripts/lab.py up` | Start previously built local images |
| `python scripts/lab.py start` | Prepare, build, start and wait for API and monitoring readiness |
| `python scripts/lab.py status` | List only this Compose project's services |
| `python scripts/lab.py logs analytics` | Tail the dedicated analytics logs |
| `python scripts/lab.py images` | Show five exact local image IDs (no passwords) |
| `python scripts/lab.py emit-direct` | Independent Kafka producer, synthetic started/succeeded lifecycle |
| `python scripts/lab.py stop` | Stop/remove this project's containers/networks, keep volumes |
| `python scripts/verify.py --outage` | Add synthetic events, pause/resume/stop/start only analytics, verify evidence |

The topics initializer is a one-shot service and should exit successfully, not
remain running. The stack has seven long-running containers. A first run can take
several minutes; do not repeatedly restart during Kafka initialization. If a port
is already in use, stop that other lab explicitly or choose another environment;
never kill an unknown process. If Docker permission is denied on authorized Ubuntu,
run `sudo -v` and append `--linux-sudo` to Docker-related launcher commands. This
uses `/var/run/docker.sock` explicitly and does not run Python as root.

If a worker fails, inspect the corresponding logs and broker availability. Do not
change its consumer group ID to hide errors. Use the Studio to resume a previously
paused consumer. A stopped worker can be resumed with `resume-container`. The
integration drill requires both groups online, no other producer running and zero
initial lag. It sends a bootstrap event to establish group offsets, verifies
backlog alerts, crash/restart, direct production and native monitoring. It preserves
prior records and adds synthetic ones. Do not run it alongside other producers.
A commit-gap arm expires after two minutes if its write was not confirmed.

State `.lab/runtime.env` contains generated secrets; never paste or commit it,
`docker inspect` output or resolved Compose JSON. Do not remove `.lab/` or edit
credentials while volumes exist. Stopping retains volumes and project identity.
Backup/restore is outside the proven scope. The launcher intentionally has no
volume deletion command. Any later deletion requires separately confirming the
project and understanding permanent loss of Kafka/DB records.

The API, Grafana and Prometheus bind only 127.0.0.1. Do not publish with `0.0.0.0`,
SSH tunnels accessible to others, reverse proxies or production credentials.

## Interrupted startup or previous experimental package

If `.lab/operation.lock` remains after an interrupted command, inspect the PID
and verify that no launcher operation is still active before removing only that
lock. Never delete `.lab/runtime.env`, a volume or another Docker project to
clear a conflict. The current source requires lab schema version 2. A previous
experimental v1 checkout must be preserved; create a new checkout in a different
directory after stopping the old lab explicitly. No automatic data migration is
implemented. If Docker Desktop translates project paths differently and the
ownership check fails, use the documented reference Linux/WSL route rather
than bypassing the guard.

## Browser workspace recovery

The Event explorer opens an accessible dialog over the current page. Refresh
keeps its selected envelope visible and unchanged. Use Escape or Close to
return to the table. Filters cover only the newest 60 unique audit records.
If a state request fails, the UI retains the last values marked stale and
disables writes until a fresh snapshot arrives. Use Refresh or wait for the
automatic refresh; do not blindly retry an uncertain write with a new event ID.
No data or volumes need to be deleted to fix browser navigation.

To verify the complete browser path against the actual running stack, first run
`python scripts/verify.py --outage` (append `--linux-sudo` when appropriate),
then install the pinned `requirements-dev.txt` in this project's Python 3.14 venv and run
`python -m playwright install chromium` followed by
`python scripts/verify-browser.py`. If the managed browser is unavailable for
this OS (including the historical Ubuntu 26.04 / Playwright 1.57.0 failure), use
an installed current Chrome or Chromium:

```bash
BROWSER_BIN="$(command -v google-chrome-stable || command -v google-chrome || command -v chromium)" \
  python scripts/verify-browser.py
```

This appends synthetic events, so run alone. It reads the local token file
privately and never requires pasting a token. The verifier establishes an
independent, caught-up baseline for both groups before writing. The guided
lesson assertions use Playwright locator text matching; the application keeps
its strict `script-src 'self'` CSP, without `unsafe-eval`.

The Kafka 4.3.2 security baseline uses a new runtime-series marker. To preserve older 4.4.x data, stop the old lab from its own checkout and start the new release from a separate checkout. Do not modify the marker, delete the old state or reuse its volumes. The same principle applies to future database-major upgrades; a tested migration path is required.

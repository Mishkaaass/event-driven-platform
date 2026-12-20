# macOS — Intel and Apple silicon

Install [Docker Desktop for Mac](https://docs.docker.com/desktop/setup/install/mac-install/) for your CPU architecture, [Python 3.11+](https://www.python.org/downloads/macos/) and Git (Apple Command Line Tools or Git from the official site). Start Docker Desktop. Allocate at least 4 CPU cores, 6 GB RAM for Docker and 12 GB free disk.

In Terminal:

```bash
git --version
python3 --version
docker version
docker compose version
git clone https://github.com/Mishkaaass/event-driven-platform.git
cd event-driven-platform
python3 -m venv .venv
source .venv/bin/activate
python scripts/lab.py doctor
python scripts/lab.py start
python scripts/lab.py token
```

After READY, open [Studio](http://127.0.0.1:18004/) and enter the private generated token. Open [Grafana](http://127.0.0.1:13004/d/event-engineering) as admin using the password printed by `python scripts/lab.py grafana-password`; [Prometheus](http://127.0.0.1:19004/) exposes actual signals.

Run the full integration and safely stop:

```bash
python scripts/verify.py --outage
python scripts/lab.py status
python scripts/lab.py stop
```

Use the native CPU architecture only when all pinned manifests and required wheels support it. If an image does not support your machine or ownership validation fails, use the compatible Linux reference environment rather than changing pins, forcing emulation or bypassing safety checks. No Docker sudo on macOS. This route is documented, not independently runtime-certified on every Mac model. See [operations](OPERATIONS.md) and [guided lab](LAB.md).

> **Runtime compatibility:** this revision pins a verified Linux/amd64 Grafana source build. On ARM hosts, use a separate Linux/amd64 virtual machine with x86 emulation; native arm64 is not validated. Use fresh lab volumes; do not downgrade an existing Grafana database in place.

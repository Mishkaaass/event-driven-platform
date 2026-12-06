# Linux — native Ubuntu / Debian

Install Git, Python 3.11+ with venv support, and a trusted local [Docker Engine with Compose v2](https://docs.docker.com/engine/install/ubuntu/). For Ubuntu/Debian with an existing supported Python installation, the OS packages `git`, `python3` and `python3-venv` are the launcher prerequisites. Do not install into system Python. Allocate at least 4 CPU cores, 6 GB RAM for Docker and 12 GB free disk.

Check tools:

```bash
git --version
python3 --version
docker version
docker compose version
```

Clone a fresh checkout and start:

```bash
git clone https://github.com/Mishkaaass/event-driven-platform.git
cd event-driven-platform
python3 -m venv .venv
source .venv/bin/activate
python scripts/lab.py doctor
python scripts/lab.py start
python scripts/lab.py token
```

If your authorized standard rootful Docker engine requires sudo, first run `sudo -v`, then `python scripts/lab.py doctor --linux-sudo` and `python scripts/lab.py start --linux-sudo`. Use the flag for every Docker-related command below; token/password retrieval does not use Docker. Never run Python as root or chmod the Docker socket.

After READY, open [Studio](http://127.0.0.1:18004/) and paste your private generated token. Open [Grafana](http://127.0.0.1:13004/d/event-engineering), sign in as admin using `python scripts/lab.py grafana-password`, and inspect [Prometheus](http://127.0.0.1:19004/).

Run the real integration drill when both workers are online and caught up; stop the lab without deleting volumes:

```bash
python scripts/verify.py --outage
python scripts/lab.py status
python scripts/lab.py stop
```

See [guided learning](LAB.md), [operations and safety](OPERATIONS.md) and [README](../README.md). If upgrading from an older Kafka series, preserve old state/volumes and use a fresh checkout rather than bypassing the launcher guard.

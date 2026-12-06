# Linux

Use an existing trusted local Docker Engine with Compose v2, Python 3.11+ (and
python3-venv), and Git. Check your local installation first:

```bash
docker version
docker compose version
python3 --version
git --version
```

From the source directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
python scripts/lab.py doctor
python scripts/lab.py start
python scripts/lab.py token
```

If Docker access is authorized but requires sudo on the standard rootful engine:

```bash
sudo -v
python scripts/lab.py doctor --linux-sudo
python scripts/lab.py start --linux-sudo
python scripts/lab.py token
```

Never chmod the Docker socket, install packages globally with pip, or run the
launcher as root. If a command fails, inspect status/logs; do not continue blindly.
See [operations](OPERATIONS.md) and [guided lab](LAB.md).

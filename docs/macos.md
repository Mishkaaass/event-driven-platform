# macOS — Intel and Apple Silicon

Install Docker Desktop from the official vendor, Python 3.11+ and Git. Start
Docker Desktop, allocate enough RAM/disk and use its local context. Check
`docker version`, `docker compose version`, `python3 --version`. From the source:

```bash
python3 -m venv .venv
source .venv/bin/activate
python scripts/lab.py doctor
python scripts/lab.py start
python scripts/lab.py token
```

Use the native architecture when the exact upstream image provides it. If a
pinned image or wheel lacks your platform, stop and review the available manifests;
do not silently substitute a floating image or force emulation. No Docker sudo
on macOS. Open the Studio on 127.0.0.1:18004. See [operations](OPERATIONS.md).

# Windows — PowerShell or WSL 2

Install [Git for Windows](https://git-scm.com/download/win), [Python 3.11+](https://www.python.org/downloads/windows/) and [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/). Start Docker Desktop with Linux containers and the WSL 2 engine. Allocate at least 4 CPU cores, 6 GB RAM for Docker and 12 GB free disk. Keep the checkout and generated `.lab` directory private to your account.

From PowerShell:

```powershell
git --version
py -3 --version
docker version
docker compose version
git clone https://github.com/Mishkaaass/event-driven-platform.git
cd event-driven-platform
py -3 -m venv .venv
.\.venv\Scripts\python.exe scripts/lab.py doctor
.\.venv\Scripts\python.exe scripts/lab.py start
.\.venv\Scripts\python.exe scripts/lab.py token
```

The explicit Python path avoids changing PowerShell execution policy. After READY, open [Studio](http://127.0.0.1:18004/) and use the generated token. Open [Grafana](http://127.0.0.1:13004/d/event-engineering) as admin using `.\.venv\Scripts\python.exe scripts/lab.py grafana-password`. [Prometheus](http://127.0.0.1:19004/) shows raw metrics.

Run the real integration drill and safely stop:

```powershell
.\.venv\Scripts\python.exe scripts/verify.py --outage
.\.venv\Scripts\python.exe scripts/lab.py status
.\.venv\Scripts\python.exe scripts/lab.py stop
```

If Docker Desktop translates project paths in a way that fails the ownership check, use Ubuntu WSL 2 rather than weakening the guard:

1. Install [WSL 2 + Ubuntu](https://learn.microsoft.com/en-us/windows/wsl/install) and enable Docker Desktop WSL integration for the Ubuntu distribution.
2. Open Ubuntu and clone a **fresh checkout** under its Linux home directory, not in the already initialized Windows folder.
3. Follow the [Linux guide](linux.md) with its normal local Docker commands. Never use Linux sudo mode against the Windows named pipe.

Do not mix Windows and WSL private state or reuse incompatible Kafka volumes. Windows/macOS paths are documented but not independently certified on all platform combinations. See [operations](OPERATIONS.md) and [guided lab](LAB.md).

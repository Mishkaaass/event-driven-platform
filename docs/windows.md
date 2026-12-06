# Windows — PowerShell or WSL 2

Use Docker Desktop with Linux containers, Python 3.11+ and Git. Ensure your local
folder and `.lab` credentials are accessible only by your account. The launcher
uses the trusted local named-pipe Docker endpoint. From PowerShell in the source:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe scripts/lab.py doctor
.\.venv\Scripts\python.exe scripts/lab.py start
.\.venv\Scripts\python.exe scripts/lab.py token
```

This avoids changing PowerShell execution policy. Open 127.0.0.1:18004 in your
browser. Use the same explicit Python path for `scripts/verify.py` and launcher
`stop`. For WSL 2, enable Docker Desktop integration for your distribution and
follow the Linux guide inside WSL. Do not use Linux sudo mode against a Windows
named pipe. Windows/macOS are documented but not independently runtime-certified.

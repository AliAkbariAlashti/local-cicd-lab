# Executed validation

This file records observed results, not planned passes. Updated as each phase runs.

| Check / command | Observed result | Status |
|---|---|---|
| OS / shell / Docker / Compose | Ubuntu 25.10 x86_64; Bash; Docker 29.5.3; Compose v5.1.4; local default socket | PASS |
| Ports 5000 / 8000 | With approval, stopped bnpl-mlflow and bnpl-api user services; both ports freed | PASS |
| Python / locked dependencies | Installed Python 3.12.13 through uv with approval; isolated .venv; hash-pinned dependencies installed | PASS |
| `.venv/bin/python -m pytest -q` | 43 passed; upstream Starlette/httpx deprecation warning | PASS |
| Docker build / registry | Image built successfully, user 10001:10001, about 52 MB; registry 3.1.5 /v2/ HTTP 200 | PASS |
| Manual releases | Pending execution | NOT RUN |
| Candidate rejection / post-switch rollback | Unit tests passed; Docker demonstrations pending | NOT RUN |
| Real GitHub push and runner | Owner requested public repository instead of specified private visibility; runner setup pending | NOT RUN |
| Automatic update / failed test / registry outage | Pending earlier phases | NOT RUN |

# Executed validation

This file records observed results, not planned passes. Updated as each phase runs.

| Check / command | Observed result | Status |
|---|---|---|
| OS / shell / Docker / Compose | Ubuntu 25.10 x86_64; Bash; Docker 29.5.3; Compose v5.1.4; local default socket | PASS |
| Ports 5000 / 8000 | With approval, stopped bnpl-mlflow and bnpl-api user services; both ports freed | PASS |
| Python / locked dependencies | Installed Python 3.12.13 through uv with approval; isolated .venv; hash-pinned dependencies installed | PASS |
| `.venv/bin/python -m pytest -q` | 45 passed; upstream Starlette/httpx deprecation warning | PASS |
| Docker build / registry | Image built successfully, user 10001:10001, about 52 MB; registry 3.1.5 /v2/ HTTP 200 | PASS |
| Manual releases / no-op | Commit 788897aaa43565f62d6617d90ba6958e01ef94c5 deployed at digest 87fe267…; repeat preserved ID/start time. Commit f4d3ec48866fb8e85d436676c9b7cc20194332b2 deployed greeting 2 at digest e675c99… | PASS |
| Candidate rejection | Real sleeping image digest 0f07f56… rejected on temporary port; existing release preserved | PASS |
| Post-switch rollback / journal recovery | Real Docker, deterministic injected stable-port failure at digest 3a268f1…; restored exact digest e675c99… and verified health. First attempt found TIME_WAIT bug; fixed and regression-tested; retained journal successfully recovered | PASS |
| Real GitHub push and runner | Public repository created with owner approval; runner download/registration pending; nothing pushed yet | BLOCKED |
| Registry outage / restart persistence | Polling logged outage; app stayed healthy with identical container ID/start time; manifest e675c99… survived restart; polling resumed | PASS |
| Automatic update / failed test | Awaiting registered GitHub runner | BLOCKED |

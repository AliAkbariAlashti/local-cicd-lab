# Executed validation — 2026-12-24

All acceptance demonstrations below were executed on ali-ml. No access/setup blockers remain. The owner explicitly requested a **public** repository, overriding the original private-repository requirement. Registration was completed by the owner at a local token prompt; no token was requested in chat or committed.

| Command / check | Observed result | Status |
|---|---|---|
| OS, shell, Python, Docker, Compose, context | Ubuntu 25.10 x86_64; Bash; host Python 3.12.13; image Python 3.12.14; Docker 29.5.3; Compose v5.1.4; default local Unix socket | PASS |
| Port preflight | With approval, stopped only bnpl-api.service and bnpl-mlflow.service; ports 5000 and 8000 freed | PASS |
| `.venv/bin/python -m pytest -q` | 47 passed; includes transient pull retry, real-socket conflict/TIME_WAIT, mocked health failure, rollback, journal recovery, state reconciliation and CI publication gates. One upstream Starlette/httpx deprecation warning | PASS |
| Docker build / non-root / ports | Hash-locked dependencies installed; approximately 52 MB image; UID/GID 10001; stable and temporary app ports and registry published only on 127.0.0.1 | PASS |
| `curl --fail http://127.0.0.1:5000/v2/` | HTTP 200; Distribution 3.1.5 pinned by manifest digest | PASS |
| Two manual releases | Real commits 788897aaa43565f62d6617d90ba6958e01ef94c5 and f4d3ec48866fb8e85d436676c9b7cc20194332b2 built, pushed, pulled by digest and deployed; greeting changed 1 → 2 | PASS |
| Repository runner | ali-ml-local-cicd-lab, Linux/X64, label local-cicd-lab; runner 2.339.1 archive checksum verified; registered interactively by owner; observed online/idle and executing jobs | PASS |
| Actual push / Actions / release 1 | [Run 51568730099](https://github.com/AliAkbariAlashti/local-cicd-lab/actions/runs/51568730099) succeeded; checkout, tests, build, SHA push and candidate promotion all executed | PASS |
| Automatic version 2 update | [Run 51568894447](https://github.com/AliAkbariAlashti/local-cicd-lab/actions/runs/51568894447) succeeded; independently polling Argus deployed greeting 2 and exact SHA; no manual app docker run | PASS |
| No change / no restart | Compared container ID and StartedAt across multiple actual polling intervals; unchanged for identical digest | PASS |
| Deliberately failing test | [Run 51569089179](https://github.com/AliAkbariAlashti/local-cicd-lab/actions/runs/51569089179) failed as intended; publication step skipped, SHA tag absent (404), candidate and healthy container unchanged | PASS (expected CI failure) |
| Remove failing test / recover | [Run 51569269012](https://github.com/AliAkbariAlashti/local-cicd-lab/actions/runs/51569269012) succeeded; new exact SHA deployed and verified | PASS |
| `scripts/verify_outage.py` | Stopped/restarted the real registry during polling, repeatedly checked app health; container unchanged, manifest persisted and polling resumed. Executed locally and again on Actions-built release | PASS |
| `scripts/local_demo.py bad-candidate` | Real sleeping container failed candidate health validation; removed only temporary candidate; healthy app container ID unchanged. Candidate restored to healthy digest afterwards | PASS |
| `scripts/local_demo.py rollback` | Real Docker replacement with **deterministic injected stable-port health failure**; exact previous digest restored and actual health/version verified. This is a controlled failure, not a spontaneous unhealthy image | PASS |
| Interrupted deployment recovery | First controlled rollback uncovered a TIME_WAIT false conflict. Fixed with SO_REUSEADDR and regression tests; actual retained journal recovered the previous healthy release, then fresh controlled rollback succeeded | PASS |
| `python -m argus --status`, lock, shutdown | Read-only status matched Docker/state; concurrent --once refused its live lock; SIGTERM logged graceful shutdown and left app serving | PASS |
| CI rerun/conflict/stale behavior | Unit tests: reuse immutable SHA builds, never overwrite a conflicting SHA, no candidate promotion on stale/unknown/unreachable main head. Real CI and CD remain separate | PASS (unit tests) |
| Documentation / scoped cleanup | README contains actual PC setup, run/test/log/verification commands, local token entry, ownership checks, service restoration and optional explicit lab-data deletion; no global prune | PASS |

## Release identity evidence

| Demonstration | Exact commit SHA | Manifest digest |
|---|---|---|
| Actions release 1 | `0ed3a251ce5272f58fee97f54a7be91a309c7770` | `sha256:4076a55ee3713e7db5b368246eefab45d8a2de0eb244dde102c73e9c39098657` |
| Actions release 2 | `ef99e7d4bb0c9783b8106ba9176f82d93ee57e38` | `sha256:35e26b13369c93f257c4ac761f9ba2a35614c2ac9edcf1faba9172d21cd74bb9` |
| Recovery after failed test | `508023179adc8f6acd0068e2de2568947506d02a` | `sha256:f5966e3d8183fddc8b22053c1fd2a4f10f3c1f319c4d54dae90216ab8fd162d4` |

`scripts/verify_release.py` compared API greeting/version, state, actual container image reference, non-root user, candidate digest and full-SHA tag digest for each of those releases. Machine-readable evidence and demonstration logs are retained under ignored `.argus/`.

The intentionally failing commit was `bf99f2f8c42d6d8b9149186281e6630117c5e90c`; its candidate remained `sha256:35e26b13369c93f257c4ac761f9ba2a35614c2ac9edcf1faba9172d21cd74bb9`. Registry persistence after the final outage check was verified at `sha256:f5966e3d8183fddc8b22053c1fd2a4f10f3c1f319c4d54dae90216ab8fd162d4`.

## Final operation

The failing demonstration test has been removed. Source greeting is **Hello from version 2**. Registry, repository runner and Argus are left running. Argus is returned to its default 10-second polling interval. The code/report follow-up was verified in [run 51569786832](https://github.com/AliAkbariAlashti/local-cicd-lab/actions/runs/51569786832), including 47 passing tests and independent Argus deployment. That observed release was commit `0afed8728c2e2e3fee299c80fe1628c892b3aa1f` at digest `sha256:af43af3ed07a97de12bce484bfa3d20765d8d608cc7ebb0df2e49623398785dd`. Container ID and start time then remained unchanged for 21 seconds across two default polling intervals. This is a historical execution record; later documentation or application pushes may have a newer running SHA. Use the commands below to inspect the latest release.

```bash
cd /home/ali/argus-edge-updating-flow/local-cicd-lab
.venv/bin/python scripts/verify_release.py --sha "$(git rev-parse HEAD)" --message "Hello from version 2"
.venv/bin/python -m argus --status
gh run list --limit 5
curl --fail http://127.0.0.1:8000/
```

This is replace-in-place deployment: a short interruption during switchover is expected, typically a few seconds. The controlled failed switchover plus verified rollback took approximately 8 seconds in the recorded run. Previous images, registry volume and Argus state are preserved. No Docker daemon configuration, repository secrets or existing repository settings were changed. Previously stopped BNPL services remain stopped while this lab owns ports 5000/8000; README includes restoration commands.

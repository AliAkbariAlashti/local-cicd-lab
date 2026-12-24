# Local CI/CD lab

A complete learning lab on one Linux PC: **FastAPI → Git push → GitHub Actions → local self-hosted runner → loopback OCI registry → independent Python Argus agent → deployment / rollback**.

The repository is public at the owner's explicit request. Only trusted pushes to `main` and manual dispatch on `main` trigger CI. The runner account has Docker access; keep write access restricted to trusted contributors.

## Documentation

The guides are written in Persian and follow the implemented code. Start with **[docs/README.md](docs/README.md)** for the reading order, local addresses and scope.

| Guide | Contents |
|---|---|
| [Architecture and flow](docs/architecture.md) | Every step from push to deployment, component responsibilities, release identities and application API |
| [Local setup](docs/local-setup.md) | Tested PC, prerequisites, Python environment, Docker registry and configuration |
| [GitHub Actions](docs/github-actions.md) | Runner registration, pipeline stages, publishing, reruns and main-head verification |
| [Argus agent](docs/argus-agent.md) | Environment/CLI reference, polling, ownership, state, journal, health checks and rollback |
| [Operations](docs/operations.md) | Startup, status, logs, shutdown, data preservation and scoped cleanup |
| [Troubleshooting](docs/troubleshooting.md) | Queued jobs, port conflicts, rejected digests, pull errors and failed recovery |
| [Testing](docs/testing.md) | Unit tests, release verification, outage/rejection/rollback demonstrations |
| [Executed validation](docs/validation.md) | Observed results, real Actions run links and exact release identities |
| [Original specification](docs/specification.md) | Initial lab requirements; the public-repository override is recorded in the docs index |

## Quick checks on this PC

Project directory: `/home/ali/argus-edge-updating-flow/local-cicd-lab`. Tested host: Ubuntu 25.10 x86_64, Bash, Python 3.12.13, Docker Engine 29.5.3 and Compose v5.1.4. Docker commands use the `default` local context. See [setup](docs/local-setup.md) before running on a fresh machine.

```bash
cd /home/ali/argus-edge-updating-flow/local-cicd-lab
.venv/bin/python -m pytest -q
curl --fail http://127.0.0.1:5000/v2/
curl --fail http://127.0.0.1:8000/health
curl --fail http://127.0.0.1:8000/version
.venv/bin/python -m argus --status
```

The app is at [127.0.0.1:8000](http://127.0.0.1:8000), with Swagger UI at [127.0.0.1:8000/docs](http://127.0.0.1:8000/docs). The Markdown `docs/` directory is the project handbook; it is separate from the application's Swagger route.

For the next release, edit the app and matching test, review the diff, commit and push `main`. After CI succeeds, verify the expected greeting and full commit SHA:

```bash
.venv/bin/python scripts/verify_release.py \
  --sha "$(git rev-parse HEAD)" --message 'Hello from version 2'
```

Change `--message` if the greeting changes. CI publishes the SHA tag and `candidate`; Argus polls every 10 seconds, validates a temporary container and replaces the running release by immutable digest. Replacement may briefly interrupt service. Registry volume, local state and previous images are preserved for recovery.

See [operations](docs/operations.md) for running/stopping the three local components and restoring the previously stopped BNPL services. The registry, state, caches, virtual environments, runner installation and credentials are excluded from Git.

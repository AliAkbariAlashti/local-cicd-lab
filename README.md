# Local CI/CD lab

FastAPI → Git push → repository runner → loopback registry → independent Argus polling → container replacement / rollback. This is a learning lab on **ali-ml, Ubuntu 25.10 x86_64, Bash**, using Docker's `default` context at `unix:///var/run/docker.sock`. A short service interruption at replacement is expected.

The original specification requests a private repository. The owner explicitly requested a **public** repository during setup. Only trusted owner pushes to `main` and manual dispatch on `main` trigger this workflow. There are no PR/fork triggers. Anyone allowed to push workflow code can execute commands with this account's Docker access. Keep write access restricted to trusted contributors.

## Prerequisites and versions

- Working Docker Engine (tested 29.5.3), Compose (tested v5.1.4), Git, curl, uv and outbound GitHub/PyPI/Docker Hub connectivity.
- Python 3.12.13 installed with the owner's approval using `uv python install 3.12`.
- Container Python is pinned at 3.12.14; host Python is 3.12.13.
- Runtime: FastAPI 0.168.4, Uvicorn 0.58.0. Tests: pytest 9.2.0, httpx 0.29.0. All transitive packages and hashes are pinned in `requirements*.txt`; direct inputs are `requirements*.in`.
- Python and registry images are pinned by tested manifest digest in Dockerfile/Compose. Checkout v4.3.1 is pinned to its GitHub-verified commit.
- Host ports 127.0.0.1:5000 and :8000 must be free. Existing `bnpl-api.service` and `bnpl-mlflow.service` were stopped with approval; see restoration below. No Docker daemon or TLS configuration changes are required on this machine.

## Install and test

```bash
cd /home/ali/argus-edge-updating-flow/local-cicd-lab
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python --require-hashes -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

Argus itself uses only the Python standard library. The HTTP test client currently emits an upstream Starlette deprecation warning about httpx; tests still exercise the actual ASGI endpoints. No extra HTTP dependency is needed by Argus.

To deliberately refresh dependencies, edit the `.in` files, then resolve and retest:

```bash
uv pip compile --python .venv/bin/python --generate-hashes -o requirements.txt requirements.in
uv pip compile --python .venv/bin/python --generate-hashes -o requirements-dev.txt requirements-dev.in
```

## Registry and manual release

```bash
docker --context default compose -f infra/compose.yaml up -d
curl --fail http://127.0.0.1:5000/v2/
LAB_SHA=$(git rev-parse HEAD)
docker --context default build --provenance=false --sbom=false \
  --build-arg APP_VERSION="$LAB_SHA" -t "127.0.0.1:5000/lab/fastapi-demo:$LAB_SHA" .
docker --context default push "127.0.0.1:5000/lab/fastapi-demo:$LAB_SHA"
docker --context default tag "127.0.0.1:5000/lab/fastapi-demo:$LAB_SHA" 127.0.0.1:5000/lab/fastapi-demo:candidate
docker --context default push 127.0.0.1:5000/lab/fastapi-demo:candidate
.venv/bin/python -m argus --once
curl --fail http://127.0.0.1:8000/health
curl --fail http://127.0.0.1:8000/version
curl --fail http://127.0.0.1:8000/
```

Do not manually overwrite an existing full-SHA tag. CI reuses that immutable build on reruns, checks embedded version, reports reuse, and fails on a conflicting version. The mutable `candidate` channel points to the exact SHA build's manifest digest. Main-head verification fails closed; stale runs publish only their SHA tag. A newer Git push can still arrive just after the head check; the following serialized run will promote the newer release.

`GET /docs` serves Swagger UI. For development without Docker, `APP_VERSION=dev .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`.

## Run Argus

Run from this project directory in a separate terminal:

```bash
.venv/bin/python -m argus
```

For a detached local process:

```bash
mkdir -p .argus
nohup .venv/bin/python -m argus > .argus/agent.log 2>&1 &
echo $! > .argus/agent.pid
tail -f .argus/agent.log
```

Inspection and troubleshooting:

```bash
.venv/bin/python -m argus --status
.venv/bin/python -m argus --once
.venv/bin/python -m argus --once --retry
docker --context default logs --tail 100 lab-fastapi-demo
docker --context default inspect lab-fastapi-demo --format '{{.Id}} {{.Config.Image}} {{.State.StartedAt}}'
curl --fail -I -H 'Accept: application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json' \
  http://127.0.0.1:5000/v2/lab/fastapi-demo/manifests/candidate
```

An unchanged healthy digest preserves container ID and start time. `--once` returns 1 for a deployment failure or a previously rejected candidate, 0 for a no-op/success or a missing/unreachable registry. Polling retries registry errors with exponential backoff up to 300 seconds; outages leave the app serving. A rejected digest is not redeployed without `--retry` or a different candidate. Stop the polling agent before using `--once`; the state lock prevents overlapping instances.

Defaults are listed in `.env.example`. Copy it to `.env`, edit if needed, then `set -a; source .env; set +a`. All settings have corresponding flags, for example `--poll-seconds 2`. The registry must remain on numeric loopback. All Docker commands explicitly use the same `default` context as CI. This implementation uses Linux `flock`; Windows is not a supported host for this checkout.

Argus validates `/health`, exact full-SHA `/version`, and embedded `APP_VERSION` first on a random loopback port and then on the stable port. It only removes containers with the exact configured name and matching lab ownership/instance labels. A name/port conflict fails closed. It persists `.argus/state.json` with atomic writes and a durable journal before replacement. On restart it reconciles actual Docker state, cleans an interrupted temporary container, finalizes a healthy target, or restores the previous known-good digest. Neither images nor registry data are garbage-collected. Keep one state file and one agent per configured container.

## GitHub and repository runner

Repository: https://github.com/AliAkbariAlashti/local-cicd-lab. Runner 2.339.1 is installed at `/home/ali/actions-runner-local-cicd-lab`; its archive checksum was verified against GitHub release metadata. During acceptance it was started as a detached user process; its PID is in `runner.pid` and console log in `runner-console.log` in that directory. Registration was performed interactively by the owner.

The repository owner enters registration credentials locally; never paste tokens into chat, project files or Git. Installation stays **outside the repository**.

1. Open the repository → **Settings → Actions → Runners → New self-hosted runner**.
2. Select **Linux**, **x64**. Use GitHub's displayed download URL, checksum verification and extraction commands in `/home/ali/actions-runner-local-cicd-lab` (create it after approving that host change).
3. Use the displayed `./config.sh` command locally, appending `--name ali-ml-local-cicd-lab --labels local-cicd-lab --work _work`. Enter the registration token locally. Do not copy its output or credentials back into this repository.
4. As user `ali`, run `./run.sh` in that directory and leave the terminal open. This account already has Docker access. Do not register as root or install a system service for this lab.
5. Check that the runner appears **Idle/Online** with label `local-cicd-lab`. Its environment needs `~/.local/bin/uv` and the installed Python 3.12; CI selects Python with `uv python find --no-python-downloads 3.12`.

After reviewing the diff and approving commits/pushes, push `main`. The pinned checkout tests app/agent before any publication, validates Docker/registry, builds with full `GITHUB_SHA`, publishes SHA, confirms remote `main`, and promotes `candidate`. It has `contents: read`, a 20-minute timeout and a serial concurrency group. CI performs no application container run/remove operations. Watch the real run with `gh run list` and `gh run watch RUN_ID --exit-status`; inspect the summary's SHA and digest against registry headers and Argus status.

## Acceptance demonstrations

See `VALIDATION.md` for executed results and remaining blockers; unexecuted checks are not passes.

After CI passes, verify the API, Docker, saved state and both registry tags against the current commit:

```bash
.venv/bin/python scripts/verify_release.py --sha "$(git rev-parse HEAD)" --message "Hello from version 2"
# The completed update demo leaves the source greeting at version 2.
.venv/bin/python scripts/verify_outage.py  # requires polling agent logging to .argus/agent.log
```

- Release 1: push `main`; wait for successful Actions and polling deployment. `/version` must equal full commit SHA.
- Release 2: change the greeting and its test expectation to `Hello from version 2`; review, commit, push, then observe the new SHA and message without manually starting an app container.
- No-op: record container ID/start time, wait at least two polling intervals, compare both.
- Test gate: add a test containing `assert False`, commit/push with approval, observe failed CI and unchanged candidate/container. Remove that demonstration test in a new commit and push to recover.
- Registry resilience: record digest and app ID, `docker --context default compose -f infra/compose.yaml stop registry`, wait for a polling error, verify app requests succeed, then `... start registry`; manifest/digest must survive and polling resume.
- Bad candidate: use the scoped `scripts/local_demo.py` after reading its help. It creates a deliberately unhealthy image; Argus must reject it while the prior release serves. Restore candidate to the healthy digest afterwards.
- Post-switch rollback is also covered by a deterministic mocked health failure in `tests/test_agent.py`; this is explicitly a mocked failure, not evidence that a real container failed by itself.

## Cleanup (run only when requested)

Preserve registry data/state by default:

```bash
# Verify the PID still refers to this project's Argus before sending SIGTERM.
ps -p "$(cat .argus/agent.pid)" -o pid,args
kill -TERM "$(cat .argus/agent.pid)"
# For the detached acceptance runner, verify its PID/command before stopping it:
ps -p "$(cat /home/ali/actions-runner-local-cicd-lab/runner.pid)" -o pid,args
kill -TERM "$(cat /home/ali/actions-runner-local-cicd-lab/runner.pid)"
# For a foreground runner, use Ctrl-C in its terminal instead.
# Verify ownership first: expected argus and lab-fastapi-demo.
docker --context default inspect lab-fastapi-demo --format '{{json .Config.Labels}}'
docker --context default stop lab-fastapi-demo
docker --context default rm lab-fastapi-demo
docker --context default compose -f infra/compose.yaml down
```

Keep `.argus/` when planning to resume. After intentionally removing the container, restart registry and Argus to restore the known-good digest. Remove runner registration through GitHub's runner UI and its locally displayed removal command if desired; tokens stay local.

**Optional explicit data deletion**, only after separately approving loss of this lab's data: run `docker --context default compose -f infra/compose.yaml down --volumes` and remove this project's `.argus` directory. Do not run Docker prune. Lab images can be individually removed by their exact repository reference after checking they are unused.

After lab ports are free, restore the previous services if wanted:

```bash
systemctl --user start bnpl-mlflow.service bnpl-api.service
```

Reference documentation: [GitHub runner setup](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners), [Distribution registry](https://distribution.github.io/distribution/about/deploying/), [Docker CLI](https://docs.docker.com/reference/cli/docker/), [FastAPI](https://fastapi.tiangolo.com/).

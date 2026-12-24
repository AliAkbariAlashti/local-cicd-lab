# Local CI/CD Lab — FastAPI, GitHub Actions, Docker Registry & Argus

## Instructions for Codex

Build a complete, minimal, runnable proof of concept on my own PC. Work in a new project directory. This is a learning lab, not a production platform. Implement the files, run the local tests and smoke tests, then guide me through the GitHub setup and prove that an actual Git push automatically builds, publishes and deploys a new release. Do not mark unexecuted tests as passed.

Treat **Argus** as the name of a small custom Python deployment agent for this lab, not a dependency on an existing Argus product. If an existing agent is present in the workspace, ask before replacing or integrating it.

## 1. Target architecture

```text
Developer PC
  git push
     |
     v
Private GitHub repository (main)
     |
     | GitHub Actions: test -> build -> publish
     v
Self-hosted runner on the PC
     |
     | Docker push
     v
Local OCI registry (127.0.0.1:5000)
     |
     | poll manifest digest / pull immutable image
     v
Argus agent (Python host process)
     |
     | validate -> replace -> health check / rollback
     v
FastAPI container (http://127.0.0.1:8000)
```

The runner only builds and publishes; it must not deploy the running application. Argus performs deployment independently. Do not use Kubernetes, Argo CD, SSH deployment, webhooks, message queues, databases, public tunnels, or cloud infrastructure in the MVP.

Use a self-hosted GitHub Actions runner because the registry is reachable only from the local machine. The PC must be online and able to connect outbound to GitHub. All Docker operations must use the same local Docker engine/context.

## 2. Scope and stack

| Component | Choice |
|---|---|
| Application | Python 3.12, FastAPI, Uvicorn |
| CI | GitHub Actions, repository-scoped self-hosted runner |
| Registry | CNCF Distribution, registry:3, Docker Compose |
| CD | Custom Python Argus agent, local Docker CLI |
| Testing | pytest + HTTP smoke checks |
| Host | Linux/macOS or Windows with Docker Desktop; detect OS and shell first |
| Persistence | Registry named volume; Argus local state file |
| Release identity | Full Git commit SHA and manifest digest |

The initial application is a single service to keep the CI/CD mechanism easy to understand. gRPC, a second microservice, and multi-service deployment are later extensions, not MVP requirements.

## 3. Repository layout

```text
local-cicd-lab/
├── app/
│   ├── __init__.py
│   └── main.py
├── tests/
│   ├── test_app.py
│   └── test_agent.py
├── argus/
│   ├── __init__.py
│   ├── __main__.py
│   ├── agent.py
│   └── config.py
├── infra/
│   └── compose.yaml
├── .github/
│   └── workflows/
│       └── ci.yml
├── .env.example
├── .gitignore
├── .dockerignore
├── Dockerfile
├── requirements.txt
├── requirements-dev.txt
└── README.md
```

Generated state, virtual environments, caches, runner credentials and runner installation files must be excluded from Git. Keep the runner installation outside the repository. Pin compatible dependency versions and document them; do not introduce unnecessary packages.

## 4. Application requirements

Build a tiny FastAPI application exposing:

- GET / — returns a message and build version.
- GET /health — returns HTTP 200 and a small JSON status when healthy.
- GET /version — returns the exact Git SHA embedded in the running image.
- /docs — standard FastAPI Swagger UI.

Example response from /:

```json
{"message":"Hello from version 1","version":"<commit-sha>"}
```

Use a Docker build argument APP_VERSION and environment variable of the same name to embed the commit SHA. Default to "dev" for manual local development. Run the application as a non-root user in its container, listen on 0.0.0.0:8000 inside the container, and publish the host port only on loopback. Keep the image small and use a multi-stage Dockerfile if useful. Include tests for all three API endpoints and build-version behavior.

## 5. Registry

Create infra/compose.yaml containing only the registry service.

- Image: registry:3 (pin a specific tested version or digest where practical).
- Port mapping: 127.0.0.1:5000:5000.
- Named persistent volume for /var/lib/registry.
- Do not expose the registry over a public interface.
- HTTP without authentication is allowed only for this isolated local lab.
- Verify with GET http://127.0.0.1:5000/v2/ (expect HTTP 200).
- Use 127.0.0.1:5000/lab/fastapi-demo consistently in build, push and pull.
- If the local Docker context cannot access the loopback registry, diagnose the actual engine and networking. Do not disable TLS checks globally or expose the registry to the LAN.

## 6. GitHub Actions workflow

Create .github/workflows/ci.yml with a push trigger for main and optional manual dispatch restricted to main. Run on a repository-scoped self-hosted runner with an explicit lab label (e.g. local-cicd-lab). Use a private repository and trusted contributors only. Do not run pull requests from forks, public/untrusted workflow code, or pull_request_target on this PC.

Set minimum permissions (contents: read), a reasonable job timeout, and a concurrency group that prevents overlapping publish jobs. Use verified, pinned action revisions. Keep workflow commands compatible with the detected host shell, or document a specific supported shell.

Pipeline:

1. Checkout the triggering commit.
2. Run application and agent unit tests. Do not publish if any fail.
3. Validate registry reachability and Docker availability.
4. Build the image with APP_VERSION set to the full GITHUB_SHA.
5. Push image 127.0.0.1:5000/lab/fastapi-demo:<full-sha>.
6. Verify that this commit is still the current main branch head before promotion; skip stale releases. If main-head verification fails, fail closed.
7. Tag and push the same tested image under :candidate (the deployment channel).
8. Print the commit SHA, registry image reference and published digest in the job summary.

The candidate tag is mutable; the SHA tag identifies a build, and the digest is the actual immutable deployment identity. Never deploy merely because the tag string changed. Do not overwrite an existing SHA tag with a different build without explicitly reporting the conflict; make reruns safe. Keep CI separate from CD; CI must never invoke docker rm/run on the deployed application.

## 7. Argus deployment agent

Run Argus as a host-side Python process (python -m argus), not a privileged container. Use the existing Docker CLI via subprocess with argument lists, no shell=True, bounded command timeouts, and a narrow fixed configuration. Never execute commands provided by a registry response. Docker access is powerful; run on a trusted development machine or an isolated VM, not a production host.

Configuration via environment variables or CLI flags, with safe local defaults:

| Setting | Default |
|---|---|
| ARGUS_REGISTRY | http://127.0.0.1:5000 |
| ARGUS_IMAGE | 127.0.0.1:5000/lab/fastapi-demo |
| ARGUS_TAG | candidate |
| ARGUS_POLL_SECONDS | 10 |
| ARGUS_CONTAINER | lab-fastapi-demo |
| ARGUS_HOST_PORT | 8000 |
| ARGUS_HEALTH_TIMEOUT | 30 seconds |
| ARGUS_STATE_FILE | .argus/state.json |

Implement an explicit polling loop and a one-shot mode (python -m argus --once) for troubleshooting. A --once run exits nonzero for deployment failure. Normal polling must continue after transient errors. Use a single-instance lock, logs with timestamps, and graceful shutdown. Do not run registry cleanup or global Docker prune.

### Deployment algorithm

1. Query the registry manifest for the configured repository and candidate tag with relevant OCI / Docker manifest Accept headers. Extract and validate Docker-Content-Digest (sha256 followed by 64 hex characters). Treat missing tag / registry outage as a recoverable no-deploy condition.
2. Read the actual managed container and reconcile it with Argus state. If the healthy running release already matches the candidate digest, do nothing. Never touch containers not explicitly owned by this lab (identify with a label and exact configured name). Refuse to proceed on an unmanaged name/port conflict.
3. Pull the immutable image reference IMAGE@sha256:... rather than :candidate, avoiding a race when the mutable tag changes.
4. Start a temporary candidate container with an Argus ownership label, random loopback host port and no restart policy. Poll /health and /version; validate version format and consistency with the image's embedded APP_VERSION. Remove only that exact temporary container if validation fails. Keep the current release serving.
5. If validation succeeds, retain the previous known-good digest; stop and remove only the currently owned app container. Start the new image by immutable digest on 127.0.0.1:8000 with restart unless-stopped and the ownership/release labels.
6. Verify actual /health and /version on the stable port. If unhealthy, remove the failed release and restore the previous image by its exact digest. Verify rollback and report failure plainly if recovery fails. On initial deployment with no previous release, leave no unhealthy container running.
7. Atomically persist active image digest, previous digest, version, status and last failed digest. Keep previous images available for rollback. Persist a deployment journal before replacing the old container so that an interrupted deployment can recover on restart. Reconcile state with Docker before attempting another deployment.
8. Avoid repeated churn: skip an unchanged healthy release; back off on registry failures; record a rejected digest and do not retry it endlessly unless explicitly requested or the candidate changes.

Support read-only status output (python -m argus --status) and an explicit retry of a rejected digest. Write legible logs for discovery, no-op, pull, health check, deployment, rollback and error events. Unit-test digest parsing, no-op detection, health-check failure, rollback decision and state reconciliation with mocked Docker/HTTP adapters.

This is single-host replace-in-place deployment, so a short service interruption at switchover is expected. Zero downtime, distributed locking, signed images, metrics and a UI are outside scope.

## 8. Implementation and execution checklist

### A. Local preflight and implementation
- Detect host OS, shell, Python, Docker version, Compose version, current context and port conflicts.
- Ask before installing software, changing Docker configuration or modifying the host. Do not request or store GitHub credentials.
- Create the repository files in a clean directory, with clear reusable code.
- Run unit tests, Docker build, start the registry, publish a test image manually and run Argus.
- Verify /health and /version on port 8000, then verify the same digest produces a no-op.
- Demonstrate a second manually published release and a deliberately unhealthy candidate. Confirm the previous healthy version remains available. Test post-switch rollback via a deterministic mocked failure or controlled test, clearly label which.

### B. GitHub setup (human approval required)
- Ask me for the private repository URL, or guide me to create a new private repository.
- Show me exactly how to navigate to Settings -> Actions -> Runners -> New self-hosted runner. Use GitHub's OS-specific installation and registration commands and the custom lab label. I must enter any registration token locally; do not put it in files, chat, logs or Git.
- Configure the runner under a trusted account with Docker access. Verify it appears idle/online. Do not change repo visibility, secrets or settings without explicit permission.
- Show the diff, ask before committing/pushing, then push main once authorized. Watch the actual Actions run and inspect the published registry manifest.
- If GitHub login/runner registration needs my interaction, pause at that step and provide exact next instructions. Do not fake a completed remote run.

### C. End-to-end acceptance demo
- Start the registry, runner and Argus on my PC.
- Push version 1 to main; confirm Actions passes, :candidate exists, Argus deploys its digest, and GET /version is the exact SHA.
- Change the greeting to "Hello from version 2", push the change, and confirm the same automation deploys version 2 without a manual docker run.
- Verify an unchanged digest does not restart the container.
- Push a deliberately failing **test** and confirm CI fails without promoting an image. Revert the test after the demonstration and confirm recovery.
- Verify registry downtime does not stop the current app, and Argus resumes polling once registry returns.
- Confirm rollback behavior, report expected switchover downtime and show the final running healthy version.

## 9. Definition of done

| Check | Expected outcome |
|---|---|
| Registry | /v2/ returns 200; images survive registry restart |
| Unit tests | App and Argus tests pass |
| GitHub Actions | Real push to main runs and publishes a SHA tag + candidate |
| Argus | Detects digest and deploys asynchronously without CI deploying |
| Application | /, /health and /version accessible on local loopback |
| Update | New message and exact new SHA returned |
| No change | Same digest does not recreate running container |
| Bad test | CI fails; old candidate/release remains |
| Bad image | Candidate rejected or previous healthy release restored |
| Documentation | README includes setup, test, run, logs, verification and cleanup commands |

A check that cannot be executed due to missing access or setup must be reported as BLOCKED or NOT RUN, never PASS.

## 10. Deliverables and working rules

Deliver all working code, tests, Compose config, GitHub workflow and a concise README with exact commands for my actual PC. Include a final table recording the command/test, observed result and remaining blockers. Keep the app and agent understandable. Avoid unnecessary abstractions and external infrastructure. Ask before any destructive cleanup, changes outside the new directory, GitHub mutations or credential-related actions. Provide a cleanup procedure scoped to this lab, preserving registry/state by default and offering an explicit data-deletion option.

Reference docs:
- GitHub self-hosted runners: https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners
- CNCF Distribution local registry: https://distribution.github.io/distribution/about/deploying/
- Docker CLI reference: https://docs.docker.com/reference/cli/docker/
- FastAPI: https://fastapi.tiangolo.com/

Start with a short implementation plan and preflight, then implement the local MVP. Do not stop at architecture or sample snippets.

"""Digest-based, single-host deployment. Docker and HTTP adapters are mockable."""

import fcntl
import json
import logging
import os
import re
import socket
import subprocess
import tempfile
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

from .config import Config

LOG = logging.getLogger("argus")
OWNER = "io.local-cicd-lab.owner"
INSTANCE = "io.local-cicd-lab.instance"
RELEASE = "io.local-cicd-lab.digest"
VERSION = "io.local-cicd-lab.version"
ACCEPT = ", ".join((
    "application/vnd.oci.image.manifest.v1+json",
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.docker.distribution.manifest.v2+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
))


class DeploymentError(RuntimeError):
    pass


class RegistryUnavailable(DeploymentError):
    pass


def parse_digest(value):
    if not isinstance(value, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", value):
        raise DeploymentError(f"invalid manifest digest: {value!r}")
    return value


def parse_version(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{40}", value):
        raise DeploymentError("release APP_VERSION must be a full 40-character Git SHA")
    return value


class HTTP:
    def __init__(self):
        # Local requests must never go through a host's proxy configuration.
        self.opener = build_opener(ProxyHandler({}))

    def manifest(self, config):
        request = Request(f"{config.registry}/v2/{config.repository}/manifests/{config.tag}",
                          headers={"Accept": ACCEPT}, method="HEAD")
        try:
            with self.opener.open(request, timeout=5) as response:
                return parse_digest(response.headers.get("Docker-Content-Digest"))
        except (URLError, OSError) as exc:
            raise RegistryUnavailable(f"candidate unavailable: {exc}") from exc

    def json(self, url, timeout):
        with self.opener.open(url, timeout=timeout) as response:
            return json.loads(response.read(65536))

    def healthy(self, port, version, timeout, stop):
        deadline = time.monotonic() + timeout
        while not stop.is_set():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            try:
                health = self.json(f"http://127.0.0.1:{port}/health", min(2, remaining))
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                actual = self.json(f"http://127.0.0.1:{port}/version", min(2, remaining))
                if health == {"status": "ok"} and parse_version(actual.get("version")) == version:
                    return True
            except (OSError, URLError, ValueError, AttributeError, DeploymentError):
                pass
            stop.wait(min(0.25, max(0, deadline - time.monotonic())))
        return False


class Docker:
    def __init__(self, config):
        self.config = config

    def command(self, *args, timeout=60, missing_ok=False):
        try:
            result = subprocess.run(["docker", "--context", "default", *args],
                                    capture_output=True, text=True, timeout=timeout, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise DeploymentError(f"Docker command failed: {exc}") from exc
        if result.returncode:
            if missing_ok and ("No such container:" in result.stderr or
                               "No such object:" in result.stderr):
                return None
            raise DeploymentError(f"docker {args[0]} failed: {result.stderr.strip()}")
        return result.stdout.strip()

    def inspect(self, name):
        raw = self.command("container", "inspect", name, missing_ok=True)
        return json.loads(raw)[0] if raw else None

    def owned(self, container, name):
        labels = container["Config"].get("Labels") or {}
        return (container["Name"] == "/" + name and labels.get(OWNER) == "argus"
                and labels.get(INSTANCE) == self.config.container)

    def remove(self, name):
        item = self.inspect(name)
        if item is None:
            return
        if not self.owned(item, name):
            raise DeploymentError(f"refusing to remove unmanaged container {name}")
        self.command("container", "stop", "--time", "5", name, timeout=15)
        self.command("container", "rm", name)

    def pull(self, digest):
        self.command("pull", f"{self.config.image}@{parse_digest(digest)}", timeout=300)

    def version(self, digest):
        raw = self.command("image", "inspect", f"{self.config.image}@{parse_digest(digest)}")
        env = json.loads(raw)[0]["Config"].get("Env") or []
        versions = [item.split("=", 1)[1] for item in env if item.startswith("APP_VERSION=")]
        if len(versions) != 1:
            raise DeploymentError("image must contain exactly one APP_VERSION")
        return parse_version(versions[0])

    def start(self, name, digest, version, temporary=False):
        args = ["run", "--detach", "--name", name,
                "--label", f"{OWNER}=argus", "--label", f"{INSTANCE}={self.config.container}",
                "--label", f"{RELEASE}={parse_digest(digest)}", "--label", f"{VERSION}={version}",
                "--restart", "no" if temporary else "unless-stopped",
                "--publish", f"127.0.0.1:{'' if temporary else self.config.host_port}:8000",
                f"{self.config.image}@{digest}"]
        self.command(*args)
        if temporary:
            bindings = self.inspect(name)["NetworkSettings"]["Ports"]["8000/tcp"]
            if len(bindings) != 1 or bindings[0]["HostIp"] != "127.0.0.1":
                raise DeploymentError("candidate has an unexpected port mapping")
            return int(bindings[0]["HostPort"])
        return self.config.host_port


class Store:
    def __init__(self, path):
        self.path = Path(path)

    def read(self):
        try:
            with self.path.open() as stream:
                state = json.load(stream)
        except FileNotFoundError:
            return {"active_digest": None, "previous_digest": None, "version": None,
                    "status": "empty", "last_failed_digest": None, "journal": None}
        if not isinstance(state, dict):
            raise DeploymentError("invalid state file")
        for field in ("active_digest", "previous_digest", "last_failed_digest"):
            if state.get(field) is not None:
                parse_digest(state[field])
        if state.get("version") is not None:
            parse_version(state["version"])
        return state

    def write(self, state):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".state-", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w") as stream:
                json.dump(state, stream, indent=2)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
            directory = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    @contextmanager
    def lock(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.with_suffix(".lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise DeploymentError("another Argus instance holds this state lock") from exc
            yield


class Agent:
    def __init__(self, config: Config, docker=None, http=None, store=None, stop=None):
        self.config = config
        self.docker = docker or Docker(config)
        self.http = http or HTTP()
        self.store = store or Store(config.state_file)
        self.stop = stop or threading.Event()

    def current(self):
        item = self.docker.inspect(self.config.container)
        if item is None:
            return None
        if not self.docker.owned(item, self.config.container):
            raise DeploymentError(f"unmanaged name conflict: {self.config.container}")
        labels = item["Config"].get("Labels") or {}
        digest, version = parse_digest(labels.get(RELEASE)), parse_version(labels.get(VERSION))
        if item["Config"]["Image"] != f"{self.config.image}@{digest}":
            raise DeploymentError("managed container image and release label disagree")
        bindings = item["HostConfig"].get("PortBindings", {}).get("8000/tcp")
        if bindings != [{"HostIp": "127.0.0.1", "HostPort": str(self.config.host_port)}]:
            raise DeploymentError("managed container has unexpected stable port bindings")
        return {"digest": digest, "version": version, "running": item["State"]["Running"],
                "id": item["Id"]}

    def healthy(self, current, timeout=2):
        return bool(current and current["running"] and self.http.healthy(
            self.config.host_port, current["version"], timeout, self.stop))

    def free_port(self):
        try:
            with socket.socket() as sock:
                # Ignore TIME_WAIT left by our old listener, but still refuse a live listener.
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind(("127.0.0.1", self.config.host_port))
        except OSError as exc:
            raise DeploymentError(f"unmanaged port conflict on {self.config.host_port}") from exc

    def reconcile(self, state):
        current = self.current()
        if self.healthy(current):
            if state.get("active_digest") != current["digest"]:
                LOG.info("reconcile actual running digest %s", current["digest"])
                state.update(active_digest=current["digest"], version=current["version"],
                             status="reconciled")
                self.store.write(state)
        elif current:
            raise DeploymentError("managed release is unhealthy; recovery required")
        elif state.get("active_digest"):
            # A missing container is recoverable using the last verified digest.
            LOG.warning("reconcile missing container; restoring known-good release")
            self.restore(state["active_digest"], state.get("version"))
            state["status"] = "restored"
            self.store.write(state)
            current = self.current()
        else:
            self.free_port()
        return current

    def restore(self, digest, version=None):
        self.free_port()
        try:
            embedded = self.docker.version(digest)
        except DeploymentError:
            self.docker.pull(digest)
            embedded = self.docker.version(digest)
        if version and embedded != version:
            raise DeploymentError("rollback image version disagrees with journal")
        self.docker.start(self.config.container, digest, embedded)
        # Finish bounded rollback even if SIGTERM arrived during switchover.
        recovery_stop = threading.Event() if self.stop.is_set() else self.stop
        if not self.http.healthy(self.config.host_port, embedded,
                                 self.config.health_timeout, recovery_stop):
            self.docker.remove(self.config.container)
            raise DeploymentError("rollback health verification failed")
        return embedded

    def recover(self, state):
        journal = state.get("journal")
        if not journal:
            current = self.current()
            if current and not self.healthy(current):
                previous = state.get("previous_digest")
                if not previous or previous == current["digest"]:
                    raise DeploymentError("unhealthy release has no known-good rollback")
                state["journal"] = {"phase": "switching", "target": current["digest"],
                                    "previous": previous, "previous_version": None}
                self.store.write(state)
                self.rollback(state)
            return
        LOG.warning("recover deployment journal phase=%s", journal.get("phase"))
        temporary = journal.get("temporary")
        if temporary:
            if not re.fullmatch(re.escape(self.config.container) + r"-candidate-[0-9a-f]{12}", temporary):
                raise DeploymentError("invalid temporary container name in journal")
            self.docker.remove(temporary)
        if journal["phase"] == "validating":
            state["journal"] = None
            self.store.write(state)
            return
        # A healthy target may have started before the state write was interrupted.
        current = self.current()
        if current and current["digest"] == journal["target"] and self.healthy(current):
            state.update(active_digest=current["digest"], version=current["version"],
                         previous_digest=journal.get("previous"), status="recovered",
                         journal=None)
            self.store.write(state)
            return
        self.rollback(state)

    def rollback(self, state):
        journal = state["journal"]
        target = parse_digest(journal["target"])
        previous = journal.get("previous")
        LOG.warning("rollback target=%s previous=%s", target, previous)
        try:
            current = self.current()
            if current and current["digest"] == previous and self.healthy(current):
                version = current["version"]
            else:
                if current:
                    if current["digest"] not in (target, previous):
                        raise DeploymentError("journal conflicts with actual release; refusing removal")
                    self.docker.remove(self.config.container)
                version = self.restore(previous, journal.get("previous_version")) if previous else None
            state.update(active_digest=previous, version=version, status="rolled_back" if previous
                         else "failed_initial", last_failed_digest=target, journal=None)
            self.store.write(state)
            LOG.warning("rollback verified; active=%s", previous)
        except Exception:
            state.update(status="recovery_failed", last_failed_digest=target)
            self.store.write(state)  # Keep journal for the next recovery attempt.
            LOG.exception("ROLLBACK FAILED; recovery journal retained")
            raise

    def cycle(self, retry=False):
        state = self.store.read()
        self.recover(state)  # Recovery is independent of registry discovery.
        current = self.reconcile(state)
        digest = self.http.manifest(self.config)
        LOG.info("discovery candidate=%s", digest)
        if current and current["digest"] == digest:
            LOG.info("no-op: unchanged healthy digest %s", digest)
            return True
        if state.get("last_failed_digest") == digest and not retry:
            LOG.warning("no-op: rejected digest %s (use --retry)", digest)
            return False
        if self.stop.is_set():
            return False
        if retry and state.get("last_failed_digest") == digest:
            state["last_failed_digest"] = None
        temporary = f"{self.config.container}-candidate-{uuid.uuid4().hex[:12]}"
        state["journal"] = {"phase": "validating", "target": digest,
                            "previous": current["digest"] if current else None,
                            "previous_version": current["version"] if current else None,
                            "temporary": temporary}
        self.store.write(state)
        LOG.info("pull immutable image %s@%s", self.config.image, digest)
        try:
            self.docker.pull(digest)
        except DeploymentError:
            # A network/engine error before validation is retryable, not an image rejection.
            state.update(status="pull_failed", journal=None)
            self.store.write(state)
            LOG.error("pull failed; current release retained, will retry after backoff")
            raise
        switching = False
        try:
            version = self.docker.version(digest)
            port = self.docker.start(temporary, digest, version, temporary=True)
            LOG.info("health check candidate on loopback port %s, version=%s", port, version)
            if not self.http.healthy(port, version, self.config.health_timeout, self.stop):
                raise DeploymentError("candidate health/version validation failed")
            self.docker.remove(temporary)
            if self.stop.is_set():
                raise DeploymentError("shutdown before switchover")
            # Recheck ownership/identity after candidate validation and before mutation.
            actual = self.current()
            if actual != current:
                raise DeploymentError("running release changed during validation")
            if not actual:
                self.free_port()
            state["journal"].update(phase="switching", target_version=version)
            self.store.write(state)  # Durable BEFORE removing the current release.
            switching = True
            if actual:
                self.docker.remove(self.config.container)
            self.docker.start(self.config.container, digest, version)
            LOG.info("deployment stable health check version=%s", version)
            if not self.http.healthy(self.config.host_port, version,
                                     self.config.health_timeout, self.stop):
                raise DeploymentError("stable-port health/version validation failed")
            state.update(active_digest=digest, previous_digest=state["journal"]["previous"],
                         version=version, status="deployed", last_failed_digest=None, journal=None)
            self.store.write(state)
            LOG.info("deployment verified digest=%s version=%s", digest, version)
            return True
        except Exception:
            LOG.exception("deployment failed digest=%s", digest)
            if switching:
                self.rollback(state)
            else:
                # Keep the journal if cleanup itself fails; recovery will try again.
                self.docker.remove(temporary)
                state.update(status="rejected", last_failed_digest=digest, journal=None)
                self.store.write(state)
            return False

    def status(self):
        current = self.current()
        return {"state": self.store.read(), "container": current, "healthy": self.healthy(current)}

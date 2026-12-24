import json
import socket
import subprocess
import threading
from dataclasses import replace
from unittest.mock import MagicMock, Mock
from urllib.error import URLError

import pytest

from argus.agent import (ACCEPT, INSTANCE, OWNER, RELEASE, VERSION, Agent, DeploymentError,
                         Docker, HTTP, RegistryUnavailable, Store, parse_digest, parse_version)
from argus.config import Config, parse_args

A, B = "sha256:" + "a" * 64, "sha256:" + "b" * 64
VA, VB = "a" * 40, "b" * 40


def container(config, digest=A, version=VA, owned=True):
    return {"Name": "/" + config.container, "Id": digest,
            "Config": {"Labels": {OWNER: "argus" if owned else "someone-else",
                                   INSTANCE: config.container, RELEASE: digest, VERSION: version},
                       "Image": f"{config.image}@{digest}"},
            "State": {"Running": True},
            "HostConfig": {"PortBindings": {"8000/tcp": [
                {"HostIp": "127.0.0.1", "HostPort": str(config.host_port)}]}}}


@pytest.fixture
def rig(tmp_path):
    config = Config(state_file=tmp_path / "state.json", health_timeout=0.05)
    docker = Mock()
    items = {config.container: container(config)}
    docker.inspect.side_effect = lambda name: items.get(name)
    docker.owned.side_effect = Docker(config).owned
    docker.version.side_effect = lambda digest: {A: VA, B: VB}[digest]
    docker.remove.side_effect = lambda name: items.pop(name, None)

    def start(name, digest, version, temporary=False):
        if not temporary:
            items[name] = container(config, digest, version)
        return 23456 if temporary else config.host_port

    docker.start.side_effect = start
    http = Mock()
    http.manifest.return_value = B
    http.healthy.return_value = True
    agent = Agent(config, docker=docker, http=http)
    state = agent.store.read()
    state.update(active_digest=A, version=VA, status="deployed")
    agent.store.write(state)
    agent.free_port = Mock()
    return agent, docker, http, items


@pytest.mark.parametrize("value", [None, "", "sha256:" + "a" * 63, "sha256:" + "A" * 64,
                                  "sha512:" + "a" * 64, "sha256:" + "a" * 64 + "\n"])
def test_reject_invalid_digest(value):
    with pytest.raises(DeploymentError):
        parse_digest(value)


def test_valid_digest_and_version():
    assert parse_digest(A) == A
    assert parse_version(VA) == VA
    with pytest.raises(DeploymentError):
        parse_version("dev")


def test_unchanged_healthy_is_noop(rig):
    agent, docker, http, _ = rig
    http.manifest.return_value = A
    assert agent.cycle()
    docker.start.assert_not_called()
    docker.remove.assert_not_called()
    docker.pull.assert_not_called()


def test_success_pulls_and_runs_only_immutable_digest(rig):
    agent, docker, _, _ = rig
    assert agent.cycle()
    docker.pull.assert_called_once_with(B)
    assert docker.start.call_args_list[-1].args == (agent.config.container, B, VB)
    state = agent.store.read()
    assert state["active_digest"] == B and state["previous_digest"] == A
    assert state["version"] == VB and state["journal"] is None


def test_candidate_health_failure_keeps_current_and_suppresses_retry(rig):
    agent, docker, http, items = rig
    http.healthy.side_effect = lambda port, *_: port == agent.config.host_port
    assert not agent.cycle()
    assert items[agent.config.container]["Id"] == A
    assert all(call.args[0] != agent.config.container for call in docker.remove.call_args_list)
    assert agent.store.read()["last_failed_digest"] == B
    docker.start.reset_mock()
    assert not agent.cycle()
    docker.start.assert_not_called()
    http.healthy.side_effect = None
    assert agent.cycle(retry=True)


@pytest.mark.parametrize("retry", [False, True])
def test_transient_pull_failure_is_retried_without_rejecting_image(rig, retry):
    agent, docker, _, items = rig
    if retry:
        state = agent.store.read()
        state["last_failed_digest"] = B
        agent.store.write(state)
    docker.pull.side_effect = [DeploymentError("registry connection refused"), None]
    with pytest.raises(DeploymentError, match="connection refused"):
        agent.cycle(retry=retry)
    state = agent.store.read()
    assert state["status"] == "pull_failed" and state["journal"] is None
    assert state["last_failed_digest"] is None and items[agent.config.container]["Id"] == A
    docker.remove.assert_not_called()
    assert agent.cycle()


def test_post_switch_failure_rolls_back_exact_previous_digest(rig):
    agent, docker, http, items = rig
    http.healthy.side_effect = lambda port, version, *_: port != agent.config.host_port or version != VB
    assert not agent.cycle()
    assert items[agent.config.container]["Id"] == A
    assert docker.start.call_args_list[-1].args == (agent.config.container, A, VA)
    state = agent.store.read()
    assert state["status"] == "rolled_back" and state["last_failed_digest"] == B
    assert state["active_digest"] == A and state["journal"] is None
    # Known-good local images remain usable even if the registry fails during switchover.
    docker.pull.assert_called_once_with(B)


def test_initial_post_switch_failure_leaves_no_bad_container(rig):
    agent, _, http, items = rig
    items.clear()
    state = agent.store.read()
    state.update(active_digest=None, version=None)
    agent.store.write(state)
    http.healthy.side_effect = lambda port, *_: port != agent.config.host_port
    assert not agent.cycle()
    assert not items
    assert agent.store.read()["status"] == "failed_initial"


def test_failed_rollback_retains_journal(rig):
    agent, _, http, _ = rig
    healthy_before = True

    def health(port, version, *_):
        nonlocal healthy_before
        if port != agent.config.host_port:
            healthy_before = False
            return True
        return healthy_before

    http.healthy.side_effect = health
    with pytest.raises(DeploymentError, match="rollback health"):
        agent.cycle()
    state = agent.store.read()
    assert state["status"] == "recovery_failed" and state["journal"]


def test_unmanaged_name_is_never_touched(rig):
    agent, docker, _, items = rig
    items[agent.config.container] = container(agent.config, owned=False)
    with pytest.raises(DeploymentError, match="unmanaged name"):
        agent.cycle()
    docker.remove.assert_not_called()
    docker.start.assert_not_called()


def test_actual_container_reconciles_stale_state(rig):
    agent, docker, http, _ = rig
    state = agent.store.read()
    state.update(active_digest=B, version=VB)
    agent.store.write(state)
    http.manifest.return_value = A
    assert agent.cycle()
    assert agent.store.read()["active_digest"] == A
    docker.start.assert_not_called()


def test_restore_missing_known_good_container(rig):
    agent, _, http, items = rig
    items.clear()
    http.manifest.return_value = A
    assert agent.cycle()
    assert items[agent.config.container]["Id"] == A
    assert agent.store.read()["status"] == "restored"


def test_recover_interruption_between_removal_and_start(rig):
    agent, _, _, items = rig
    items.clear()
    state = agent.store.read()
    state["journal"] = {"phase": "switching", "target": B, "previous": A, "previous_version": VA}
    agent.store.write(state)
    agent.recover(state)
    assert items[agent.config.container]["Id"] == A
    assert agent.store.read()["status"] == "rolled_back"


def test_recover_healthy_target_before_state_commit(rig):
    agent, docker, _, items = rig
    items[agent.config.container] = container(agent.config, B, VB)
    state = agent.store.read()
    state["journal"] = {"phase": "switching", "target": B, "previous": A, "previous_version": VA}
    agent.store.write(state)
    agent.recover(state)
    assert agent.store.read()["active_digest"] == B
    assert agent.store.read()["previous_digest"] == A
    docker.remove.assert_not_called()


def test_recover_validating_cleans_only_journal_candidate(rig):
    agent, docker, _, _ = rig
    state = agent.store.read()
    temp = agent.config.container + "-candidate-" + "c" * 12
    state["journal"] = {"phase": "validating", "temporary": temp, "target": B, "previous": A}
    agent.recover(state)
    docker.remove.assert_called_once_with(temp)
    assert agent.store.read()["journal"] is None


def test_recovery_precedes_registry_outage(rig):
    agent, _, http, items = rig
    items.clear()
    http.manifest.side_effect = RegistryUnavailable("offline")
    with pytest.raises(RegistryUnavailable):
        agent.cycle()
    assert items[agent.config.container]["Id"] == A


def test_registry_outage_never_stops_current(rig):
    agent, docker, http, _ = rig
    http.manifest.side_effect = RegistryUnavailable("offline")
    with pytest.raises(RegistryUnavailable):
        agent.cycle()
    docker.remove.assert_not_called()


def test_single_instance_lock_and_atomic_state(tmp_path):
    store = Store(tmp_path / "state.json")
    state = store.read()
    store.write(state)
    assert store.read() == state
    with store.lock(), pytest.raises(DeploymentError, match="another Argus"):
        with Store(store.path).lock():
            pass
    assert not list(tmp_path.glob(".state-*"))


def test_status_is_read_only(rig):
    agent, docker, _, _ = rig
    before = agent.config.state_file.read_bytes()
    assert agent.status()["healthy"]
    assert agent.config.state_file.read_bytes() == before
    docker.start.assert_not_called()
    docker.remove.assert_not_called()


def test_http_manifest_headers_and_missing_digest():
    http = HTTP()
    response = Mock()
    response.headers = {"Docker-Content-Digest": B}
    http.opener = MagicMock()
    http.opener.open.return_value.__enter__.return_value = response
    assert http.manifest(Config()) == B
    request = http.opener.open.call_args.args[0]
    assert request.get_method() == "HEAD" and request.get_header("Accept") == ACCEPT
    response.headers = {}
    with pytest.raises(DeploymentError):
        http.manifest(Config())
    http.opener.open.side_effect = URLError("offline")
    with pytest.raises(RegistryUnavailable):
        http.manifest(Config())


def test_real_health_adapter_rejects_bad_health_and_version():
    http = HTTP()
    http.json = Mock(side_effect=lambda url, _: {"status": "ok"} if url.endswith("health")
                     else {"version": VA})
    assert http.healthy(12345, VA, 0.01, threading.Event())
    assert not http.healthy(12345, VB, 0.01, threading.Event())
    http.json.return_value = {"status": "bad"}
    http.json.side_effect = None
    assert not http.healthy(12345, VA, 0.01, threading.Event())


def test_docker_cli_is_bounded_and_no_shell(monkeypatch):
    run = Mock(return_value=subprocess.CompletedProcess([], 0, stdout="ok", stderr=""))
    monkeypatch.setattr(subprocess, "run", run)
    assert Docker(Config()).command("info") == "ok"
    assert run.call_args.args[0] == ["docker", "--context", "default", "info"]
    assert run.call_args.kwargs["timeout"] == 60
    assert "shell" not in run.call_args.kwargs


@pytest.mark.parametrize("kwargs", [{"registry": "http://0.0.0.0:5000"}, {"tag": "--evil"},
                                     {"image": "other/image"}, {"host_port": 80},
                                     {"poll_seconds": float("nan")}])
def test_config_rejects_nonlocal_or_invalid_values(kwargs):
    with pytest.raises(ValueError):
        replace(Config(), **kwargs)


def test_env_configuration(monkeypatch):
    monkeypatch.setenv("ARGUS_POLL_SECONDS", "3")
    config, args = parse_args(["--once", "--retry"])
    assert config.poll_seconds == 3 and args.once and args.retry


def test_once_failure_exit_status(monkeypatch):
    from argus import __main__
    monkeypatch.setattr(Agent, "cycle", lambda *_args, **_kwargs: False)
    monkeypatch.setattr(Store, "lock", Mock(return_value=__import__('contextlib').nullcontext()))
    assert __main__.main(["--once"]) == 1


def test_port_check_rejects_live_listener():
    with socket.socket() as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        agent = Agent(Config(host_port=server.getsockname()[1]))
        with pytest.raises(DeploymentError, match="port conflict"):
            agent.free_port()


def test_port_check_allows_time_wait_after_previous_listener():
    with socket.socket() as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("127.0.0.1", 0))
        port = server.getsockname()[1]
        server.listen(1)
        with socket.create_connection(("127.0.0.1", port), timeout=1) as client:
            connection, _ = server.accept()
            connection.close()  # Server actively closes, leaving its port in TIME_WAIT.
            assert client.recv(1) == b""
    Agent(Config(host_port=port)).free_port()

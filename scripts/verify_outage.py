"""Stop/recreate ONLY the lab registry; verify live app and independent polling resume."""

import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from argus.agent import HTTP, RegistryUnavailable  # noqa: E402
from argus.config import Config  # noqa: E402


def main():
    http, config = HTTP(), Config()
    log = Path(".argus/agent.log")
    offset = len(log.read_text())
    digest = http.manifest(config)

    def inspect():
        return json.loads(subprocess.check_output(
            ["docker", "--context", "default", "inspect", config.container], timeout=15))[0]

    def health():
        assert http.json(f"http://127.0.0.1:{config.host_port}/health", 2) == {"status": "ok"}

    before = inspect()
    compose = ["docker", "--context", "default", "compose", "-f", "infra/compose.yaml"]
    try:
        subprocess.run([*compose, "stop", "registry"], check=True, timeout=30)
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            health()
            if "candidate unavailable" in log.read_text()[offset:]:
                break
            time.sleep(0.5)
        else:
            raise AssertionError("no polling outage observed; is the agent running?")
        assert inspect()["Id"] == before["Id"]
    finally:
        subprocess.run([*compose, "up", "-d"], check=True, timeout=30)
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        health()
        try:
            assert http.manifest(config) == digest
            text = log.read_text()[offset:]
            if "no-op: unchanged healthy digest" in text[text.rfind("candidate unavailable"):]:
                break
        except RegistryUnavailable:
            pass
        time.sleep(0.5)
    else:
        raise AssertionError("polling did not resume")
    after = inspect()
    assert after["Id"] == before["Id"] and after["State"]["StartedAt"] == before["State"]["StartedAt"]
    result = {"registry_outage": "verified", "app_container_unchanged": True,
              "registry_digest_persisted": digest, "polling_resumed": True}
    Path(".argus/outage.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

"""Wait for an independently deployed release and compare API, Docker and registry identities."""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import Request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from argus.agent import ACCEPT, Agent, HTTP, parse_digest, parse_version  # noqa: E402
from argus.config import Config  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sha", required=True, type=parse_version)
    parser.add_argument("--message", required=True)
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    config, http = Config(), HTTP()
    deadline = time.monotonic() + args.timeout
    while True:
        try:
            actual = http.json(f"http://127.0.0.1:{config.host_port}/", 2)
            if actual == {"message": args.message, "version": args.sha}:
                break
        except (OSError, ValueError):
            pass
        if time.monotonic() >= deadline:
            raise RuntimeError(f"release {args.sha} did not become available")
        time.sleep(0.5)
    # Allow the agent to durably persist its successful stable-port verification.
    while True:
        status = Agent(config).status()
        if status["state"]["active_digest"] == status["container"]["digest"] and not status["state"].get("journal"):
            break
        if time.monotonic() >= deadline:
            raise RuntimeError("agent did not persist release state")
        time.sleep(0.1)
    assert status["healthy"] and status["container"]["version"] == args.sha
    digest = http.manifest(config)
    assert status["container"]["digest"] == digest
    request = Request(f"{config.registry}/v2/{config.repository}/manifests/{args.sha}",
                      headers={"Accept": ACCEPT}, method="HEAD")
    with http.opener.open(request, timeout=5) as response:
        assert parse_digest(response.headers.get("Docker-Content-Digest")) == digest
    item = json.loads(subprocess.check_output(
        ["docker", "--context", "default", "inspect", config.container], timeout=15))[0]
    assert item["Config"]["Image"] == f"{config.image}@{digest}"
    assert item["Config"]["User"] == "10001:10001"
    result = {"sha": args.sha, "digest": digest, "message": args.message,
              "container_id": item["Id"], "started_at": item["State"]["StartedAt"],
              "healthy": True, "sha_tag_matches_candidate": True, "state_matches_docker": True}
    if args.output:
        args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

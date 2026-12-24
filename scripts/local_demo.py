"""Publish an unhealthy fixture, or exercise rollback with real Docker and injected health failure.

Run only with the normal polling agent stopped. Fixture images use separate local-demo tags;
existing SHA tags are never overwritten. The healthy candidate is restored on completion.
"""

import argparse
import json
import logging
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from argus.agent import Agent, Docker, HTTP, Store  # noqa: E402
from argus.config import Config  # noqa: E402


def command(*args):
    subprocess.run(args, check=True, timeout=300)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["bad-candidate", "rollback"])
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    config = Config(health_timeout=3)
    docker = Docker(config)
    store = Store(config.state_file)
    with store.lock():
        agent = Agent(config)
        status = agent.status()
        if not status["healthy"]:
            raise RuntimeError("start with a healthy managed release")
        previous = status["container"]["digest"]
        version = status["container"]["version"]
        fixture = Path(".argus") / args.mode
        fixture.mkdir(parents=True, exist_ok=True)
        dockerfile = f"FROM {config.image}@{previous}\n"
        if args.mode == "bad-candidate":
            dockerfile += 'CMD ["python", "-c", "import time; time.sleep(3600)"]\n'
        else:
            dockerfile += 'LABEL io.local-cicd-lab.fixture="controlled-post-switch-failure"\n'
        (fixture / "Dockerfile").write_text(dockerfile)
        image = f"{config.image}:local-demo-{args.mode}"
        command("docker", "--context", "default", "build", "--provenance=false", "--sbom=false",
                "-t", image, str(fixture))
        command("docker", "--context", "default", "push", image)
        command("docker", "--context", "default", "tag", image, f"{config.image}:candidate")
        command("docker", "--context", "default", "push", f"{config.image}:candidate")
        target = HTTP().manifest(config)
        failed_once = False
        real_http = HTTP()

        class ControlledHealth(HTTP):
            def healthy(self, port, expected, timeout, stop):
                nonlocal failed_once
                current = docker.inspect(config.container)
                if (port == config.host_port and current and not failed_once
                        and current["Config"]["Image"] == f"{config.image}@{target}"):
                    failed_once = True
                    logging.warning("CONTROLLED TEST: injecting stable-port health failure once")
                    return False
                return real_http.healthy(port, expected, timeout, stop)

        try:
            if args.mode == "rollback":
                agent.http = ControlledHealth()
            assert not agent.cycle(retry=True), "fixture should be rejected/rolled back"
            final = agent.status()
            assert final["healthy"] and final["container"]["digest"] == previous
            assert final["container"]["version"] == version
            assert final["state"]["last_failed_digest"] == target
            if args.mode == "rollback":
                assert failed_once and final["state"]["status"] == "rolled_back"
            else:
                assert final["container"]["id"] == status["container"]["id"]
            print(json.dumps({"demo": args.mode, "verified": True, "healthy_digest": previous,
                              "rejected_digest": target,
                              "failure_injection": args.mode == "rollback"}, indent=2))
        finally:
            command("docker", "--context", "default", "tag", f"{config.image}@{previous}",
                    f"{config.image}:candidate")
            command("docker", "--context", "default", "push", f"{config.image}:candidate")


if __name__ == "__main__":
    main()

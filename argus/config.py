import argparse
import math
import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse


@dataclass(frozen=True)
class Config:
    registry: str = "http://127.0.0.1:5000"
    image: str = "127.0.0.1:5000/lab/fastapi-demo"
    tag: str = "candidate"
    poll_seconds: float = 10
    container: str = "lab-fastapi-demo"
    host_port: int = 8000
    health_timeout: float = 30
    state_file: Path = Path(".argus/state.json")

    def __post_init__(self):
        url = urlparse(self.registry)
        if (url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port
                or url.path or url.query or url.fragment or url.username or url.password):
            raise ValueError("registry must be http://127.0.0.1:PORT without a path")
        prefix = f"127.0.0.1:{url.port}/"
        if not self.image.startswith(prefix) or not re.fullmatch(
            r"[a-z0-9]+(?:[._-][a-z0-9]+)*(?:/[a-z0-9]+(?:[._-][a-z0-9]+)*)*",
            self.image[len(prefix):],
        ):
            raise ValueError("image must be an untagged repository in the local registry")
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}", self.tag):
            raise ValueError("invalid tag")
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}", self.container):
            raise ValueError("invalid container name")
        if not 1024 <= self.host_port <= 65535:
            raise ValueError("host port must be between 1024 and 65535")
        for value in (self.poll_seconds, self.health_timeout):
            if not math.isfinite(value) or not 0 < value <= 3600:
                raise ValueError("timeouts must be finite and between 0 and 3600")

    @property
    def repository(self):
        return self.image.split("/", 1)[1]


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Local Argus deployment agent (Linux/Bash lab)")
    for field in Config.__dataclass_fields__.values():
        default = os.getenv(f"ARGUS_{field.name.upper()}", field.default)
        kind = {"poll_seconds": float, "health_timeout": float, "host_port": int,
                "state_file": Path}.get(field.name, str)
        parser.add_argument("--" + field.name.replace("_", "-"), type=kind, default=default)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--once", action="store_true", help="one reconciliation/deployment cycle")
    modes.add_argument("--status", action="store_true", help="read-only Docker and state status")
    parser.add_argument("--retry", action="store_true", help="explicitly retry a rejected candidate")
    args = parser.parse_args(argv)
    try:
        config = Config(**{name: getattr(args, name) for name in Config.__dataclass_fields__})
    except ValueError as exc:
        parser.error(str(exc))
    if args.status and args.retry:
        parser.error("--status cannot be combined with --retry")
    return config, args

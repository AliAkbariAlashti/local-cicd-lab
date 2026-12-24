"""CI publication only. This module never starts/stops application containers."""

import json
import os
import re
import subprocess
import sys
from urllib.error import HTTPError

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from argus.agent import ACCEPT, HTTP, parse_digest, parse_version  # noqa: E402

IMAGE = "127.0.0.1:5000/lab/fastapi-demo"
REGISTRY = "http://127.0.0.1:5000/v2/"


def command(*args, timeout=600):
    try:
        result = subprocess.run(args, check=True, text=True, capture_output=True, timeout=timeout)
    except subprocess.CalledProcessError as exc:
        print(exc.stdout or "", file=sys.stderr)
        print(exc.stderr or "", file=sys.stderr)
        raise
    if result.stdout:
        print(result.stdout, flush=True)
    return result.stdout.strip()


def manifest(http, tag, missing_ok=False):
    from urllib.request import Request
    request = Request(f"{REGISTRY}lab/fastapi-demo/manifests/{tag}",
                      headers={"Accept": ACCEPT}, method="HEAD")
    try:
        with http.opener.open(request, timeout=10) as response:
            return parse_digest(response.headers.get("Docker-Content-Digest"))
    except HTTPError as exc:
        if missing_ok and exc.code == 404:
            return None
        raise


def summary(text):
    print(text, flush=True)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as stream:
            stream.write(text + "\n")


def main():
    sha = parse_version(os.environ["GITHUB_SHA"])
    if os.environ.get("GITHUB_REF") != "refs/heads/main":
        raise RuntimeError("publication is restricted to main")
    if command("git", "rev-parse", "HEAD") != sha:
        raise RuntimeError("checkout is not the triggering commit")
    http = HTTP()
    with http.opener.open(REGISTRY, timeout=10) as response:
        if response.status != 200:
            raise RuntimeError("registry health failed")
    command("docker", "--context", "default", "info", "--format", "{{.ServerVersion}}")
    ref = f"{IMAGE}:{sha}"
    digest = manifest(http, sha, missing_ok=True)
    if digest:
        # Reruns reuse the original immutable build rather than rebuilding the SHA tag.
        summary(f"Reusing existing SHA tag {ref} at {digest}; it will not be overwritten.")
        command("docker", "--context", "default", "pull", f"{IMAGE}@{digest}")
    else:
        command("docker", "--context", "default", "build", "--provenance=false", "--sbom=false",
                "--build-arg", f"APP_VERSION={sha}", "--tag", ref, ".")
        # Recheck immediately before the write to report concurrent SHA-tag creation.
        if manifest(http, sha, missing_ok=True):
            raise RuntimeError("SHA tag appeared during build; refusing an overwrite conflict")
        command("docker", "--context", "default", "push", ref)
        digest = manifest(http, sha)
        command("docker", "--context", "default", "pull", f"{IMAGE}@{digest}")
    raw = command("docker", "--context", "default", "image", "inspect", f"{IMAGE}@{digest}")
    image = json.loads(raw)[0]
    versions = [v for v in image["Config"]["Env"] if v.startswith("APP_VERSION=")]
    if versions != [f"APP_VERSION={sha}"]:
        raise RuntimeError("SHA tag conflict: existing image embeds a different APP_VERSION")
    # ls-remote exits nonzero on network/auth failure; empty/malformed output also fails closed.
    head = command("git", "ls-remote", "--exit-code", "origin", "refs/heads/main", timeout=30)
    if not re.fullmatch(r"[0-9a-f]{40}\s+refs/heads/main", head):
        raise RuntimeError("main head verification failed closed")
    if head.split()[0] != sha:
        summary(f"Stale release skipped. Commit: `{sha}`; image: `{ref}`; digest: `{digest}`.")
        return
    command("docker", "--context", "default", "tag", f"{IMAGE}@{digest}", f"{IMAGE}:candidate")
    command("docker", "--context", "default", "push", f"{IMAGE}:candidate")
    published = manifest(http, "candidate")
    if published != digest:
        raise RuntimeError("candidate digest differs from tested SHA image")
    summary(f"Commit: `{sha}`\n\nImage: `{ref}`\n\nCandidate digest: `{published}`")


if __name__ == "__main__":
    main()

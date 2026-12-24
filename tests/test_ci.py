"""Publication must fail closed on unknown main head and immutable-tag conflicts."""

import json
import subprocess
from unittest.mock import Mock

import pytest

from scripts import ci_publish as ci

SHA = "a" * 40
DIGEST = "sha256:" + "b" * 64


@pytest.fixture
def publication(monkeypatch):
    monkeypatch.setenv("GITHUB_SHA", SHA)
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    http = Mock()
    http.opener.open.return_value = __import__("contextlib").nullcontext(Mock(status=200))
    monkeypatch.setattr(ci, "HTTP", lambda: http)
    monkeypatch.setattr(ci, "manifest", Mock(return_value=DIGEST))

    def command(*args, **kwargs):
        if args[:2] == ("git", "rev-parse"):
            return SHA
        if args[:2] == ("git", "ls-remote"):
            return SHA + "\trefs/heads/main"
        if args[3:5] == ("image", "inspect"):
            return json.dumps([{"Config": {"Env": [f"APP_VERSION={SHA}"]}}])
        return ""

    mocked = Mock(side_effect=command)
    monkeypatch.setattr(ci, "command", mocked)
    return mocked, command


def test_rerun_reuses_existing_sha_without_rebuild_or_sha_overwrite(publication):
    commands, _ = publication
    ci.main()
    args = [call.args for call in commands.call_args_list]
    assert not any("build" in call for call in args)
    pushes = [call for call in args if "push" in call]
    assert len(pushes) == 1 and pushes[0][-1] == f"{ci.IMAGE}:candidate"


@pytest.mark.parametrize("head", ["", "garbage", "c" * 40 + "\trefs/heads/main"])
def test_unknown_or_stale_head_never_promotes(publication, head):
    commands, original = publication
    commands.side_effect = lambda *a, **k: head if a[:2] == ("git", "ls-remote") else original(*a, **k)
    if head.startswith("c" * 40):
        ci.main()
    else:
        with pytest.raises(RuntimeError, match="failed closed"):
            ci.main()
    assert not any("push" in call.args for call in commands.call_args_list)


def test_main_head_network_failure_never_promotes(publication):
    commands, original = publication

    def offline(*args, **kwargs):
        if args[:2] == ("git", "ls-remote"):
            raise subprocess.CalledProcessError(128, args)
        return original(*args, **kwargs)

    commands.side_effect = offline
    with pytest.raises(subprocess.CalledProcessError):
        ci.main()
    assert not any("push" in call.args for call in commands.call_args_list)


def test_conflicting_existing_sha_fails_without_overwrite(publication):
    commands, original = publication
    commands.side_effect = lambda *a, **k: json.dumps([{"Config": {"Env": ["APP_VERSION=" + "d" * 40]}}]) \
        if a[3:5] == ("image", "inspect") else original(*a, **k)
    with pytest.raises(RuntimeError, match="SHA tag conflict"):
        ci.main()
    assert not any("push" in call.args for call in commands.call_args_list)

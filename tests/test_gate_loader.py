import hashlib
import json

import pytest

import gate_loader

BYLINE_REF = "b" * 40
BASE = "c" * 40
EVENT_HEAD = "d" * 40


def make_env(tmp_path):
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"pull_request": {"head": {"sha": EVENT_HEAD}}}))
    return {
        "GITHUB_REPOSITORY": "o/r",
        "GH_TOKEN": "token",
        "GITHUB_EVENT_PATH": str(event),
    }


@pytest.fixture
def env(tmp_path):
    return make_env(tmp_path)


@pytest.fixture
def posted(monkeypatch):
    calls = []

    def fake_post(repo, sha, token, state, description, context):
        calls.append((sha, state, description, context))

    monkeypatch.setattr(gate_loader, "post_status", fake_post)
    return calls

RUNNER = b"def main():\n    return 0\n"
HELPER = b"def check(title):\n    return []\n"


def manifest(files, version="gate-v1"):
    return json.dumps({
        "version": version,
        "files": {name: hashlib.sha256(raw).hexdigest() for name, raw in files.items()},
    }).encode()


def title_fetcher(manifest_raw, runner=RUNNER, helper=HELPER):
    byline = {
        "gate-manifest.json": manifest_raw,
        "run_title_check.py": runner,
        "check_pr_title.py": helper,
    }
    repo_files = {
        ".github/credit-owner.json": b'{"owners": ["o"], "repository": "r"}',
    }

    def fetch(repo, path, ref, token=None):
        if repo == gate_loader.BYLINE_REPO:
            assert ref == BYLINE_REF
            return byline[path]
        assert repo == "o/r"
        assert ref == BASE
        return repo_files[path]

    return fetch


def fake_base(repo, token):
    return BASE


def patched_runpy(monkeypatch):
    seen = {}

    def fake_run_path(path):
        seen["path"] = path
        return {"main": lambda: 0}

    monkeypatch.setattr(gate_loader.runpy, "run_path", fake_run_path)
    return seen


def test_run_dispatches_title_check(monkeypatch, env, posted):
    seen = patched_runpy(monkeypatch)
    manifest_raw = manifest({
        "run_title_check.py": RUNNER,
        "check_pr_title.py": HELPER,
    })
    result = gate_loader.run(
        "title", BYLINE_REF, "gate-v1", env,
        title_fetcher(manifest_raw), fake_base,
    )
    assert result == 0
    assert seen["path"].endswith("run_title_check.py")
    assert posted == [
        (EVENT_HEAD, "pending", "Checking the current title.", "PR title")
    ]


def test_title_loader_failure_posts_error_status(env, posted):
    manifest_raw = manifest({
        "run_title_check.py": RUNNER,
        "check_pr_title.py": HELPER,
    })
    with pytest.raises(SystemExit):
        gate_loader.run(
            "title", "notasha", "gate-v1", env,
            title_fetcher(manifest_raw), fake_base,
        )
    assert posted == [
        (EVENT_HEAD, "pending", "Checking the current title.", "PR title"),
        (EVENT_HEAD, "error", "Title could not be verified.", "PR title"),
    ]


def test_title_rejects_malformed_event(tmp_path, posted):
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"pull_request": {"head": {"sha": "notasha"}}}))
    bad_env = {
        "GITHUB_REPOSITORY": "o/r",
        "GH_TOKEN": "token",
        "GITHUB_EVENT_PATH": str(event),
    }
    manifest_raw = manifest({
        "run_title_check.py": RUNNER,
        "check_pr_title.py": HELPER,
    })
    with pytest.raises(SystemExit):
        gate_loader.run(
            "title", BYLINE_REF, "gate-v1", bad_env,
            title_fetcher(manifest_raw), fake_base,
        )
    assert posted == []


def test_run_rejects_bad_ref(posted, env):
    with pytest.raises(SystemExit):
        gate_loader.run(
            "title", "main", "gate-v1", env,
            title_fetcher(manifest({})), fake_base,
        )


def test_run_rejects_unknown_check(env):
    with pytest.raises(SystemExit):
        gate_loader.run(
            "bogus", BYLINE_REF, "gate-v1", env,
            title_fetcher(manifest({})), fake_base,
        )


def test_run_rejects_version_mismatch(posted, env):
    manifest_raw = manifest(
        {"run_title_check.py": RUNNER, "check_pr_title.py": HELPER},
        version="gate-v9",
    )
    with pytest.raises(SystemExit):
        gate_loader.run(
            "title", BYLINE_REF, "gate-v1", env,
            title_fetcher(manifest_raw), fake_base,
        )
    assert posted[-1][1] == "error"


def test_run_rejects_hash_mismatch(posted, env):
    manifest_raw = manifest({
        "run_title_check.py": RUNNER,
        "check_pr_title.py": HELPER,
    })
    tampered = b"def main():\n    return 1\n"
    with pytest.raises(SystemExit):
        gate_loader.run(
            "title", BYLINE_REF, "gate-v1", env,
            title_fetcher(manifest_raw, runner=tampered), fake_base,
        )


def test_run_rejects_file_missing_from_manifest(posted, env):
    manifest_raw = manifest({"run_title_check.py": RUNNER})
    with pytest.raises(SystemExit):
        gate_loader.run(
            "title", BYLINE_REF, "gate-v1", env,
            title_fetcher(manifest_raw), fake_base,
        )


def test_run_rejects_malformed_manifest(posted, env):
    with pytest.raises(SystemExit):
        gate_loader.run(
            "title", BYLINE_REF, "gate-v1", env,
            title_fetcher(b"{not json"), fake_base,
        )


def test_description_check_fetches_template(monkeypatch, env, posted):
    seen = patched_runpy(monkeypatch)
    manifest_raw = manifest({
        "run_check.py": RUNNER,
        "check_pr_description.py": HELPER,
    })
    byline = {
        "gate-manifest.json": manifest_raw,
        "run_check.py": RUNNER,
        "check_pr_description.py": HELPER,
    }
    repo_files = {
        ".github/credit-owner.json": b'{"owners": ["o"], "repository": "r"}',
        ".github/pull_request_template.md": b"# Pull Request\n",
    }
    fetched = []

    def fetch(repo, path, ref, token=None):
        fetched.append((repo, path))
        if repo == gate_loader.BYLINE_REPO:
            return byline[path]
        return repo_files[path]

    result = gate_loader.run("description", BYLINE_REF, "gate-v1", env, fetch, fake_base)
    assert result == 0
    assert seen["path"].endswith("run_check.py")
    assert ("o/r", ".github/pull_request_template.md") in fetched
    assert ("o/r", ".github/credit-owner.json") in fetched
    assert posted == []

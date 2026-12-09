import hashlib
import json

import pytest

import gate_loader

BYLINE_REF = "b" * 40
BASE = "c" * 40
ENV = {"GITHUB_REPOSITORY": "o/r", "GH_TOKEN": "token"}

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


def test_run_dispatches_title_check(monkeypatch):
    seen = patched_runpy(monkeypatch)
    manifest_raw = manifest({
        "run_title_check.py": RUNNER,
        "check_pr_title.py": HELPER,
    })
    result = gate_loader.run(
        "title", BYLINE_REF, "gate-v1", ENV,
        title_fetcher(manifest_raw), fake_base,
    )
    assert result == 0
    assert seen["path"].endswith("run_title_check.py")


def test_run_rejects_bad_ref():
    with pytest.raises(SystemExit):
        gate_loader.run(
            "title", "main", "gate-v1", ENV,
            title_fetcher(manifest({})), fake_base,
        )


def test_run_rejects_unknown_check():
    with pytest.raises(SystemExit):
        gate_loader.run(
            "bogus", BYLINE_REF, "gate-v1", ENV,
            title_fetcher(manifest({})), fake_base,
        )


def test_run_rejects_version_mismatch():
    manifest_raw = manifest(
        {"run_title_check.py": RUNNER, "check_pr_title.py": HELPER},
        version="gate-v2",
    )
    with pytest.raises(SystemExit):
        gate_loader.run(
            "title", BYLINE_REF, "gate-v1", ENV,
            title_fetcher(manifest_raw), fake_base,
        )


def test_run_rejects_hash_mismatch():
    manifest_raw = manifest({
        "run_title_check.py": RUNNER,
        "check_pr_title.py": HELPER,
    })
    tampered = b"def main():\n    return 1\n"
    with pytest.raises(SystemExit):
        gate_loader.run(
            "title", BYLINE_REF, "gate-v1", ENV,
            title_fetcher(manifest_raw, runner=tampered), fake_base,
        )


def test_run_rejects_file_missing_from_manifest():
    manifest_raw = manifest({"run_title_check.py": RUNNER})
    with pytest.raises(SystemExit):
        gate_loader.run(
            "title", BYLINE_REF, "gate-v1", ENV,
            title_fetcher(manifest_raw), fake_base,
        )


def test_run_rejects_malformed_manifest():
    with pytest.raises(SystemExit):
        gate_loader.run(
            "title", BYLINE_REF, "gate-v1", ENV,
            title_fetcher(b"{not json"), fake_base,
        )


def test_description_check_fetches_template(monkeypatch):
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

    result = gate_loader.run("description", BYLINE_REF, "gate-v1", ENV, fetch, fake_base)
    assert result == 0
    assert seen["path"].endswith("run_check.py")
    assert ("o/r", ".github/pull_request_template.md") in fetched
    assert ("o/r", ".github/credit-owner.json") in fetched

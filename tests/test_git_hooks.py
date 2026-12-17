import io
import sys

import git_hooks
from conftest import GOOD_MESSAGE, git


def run_hook(monkeypatch, argv, stdin_data=b""):
    class FakeStdin:
        def __init__(self, data):
            self.buffer = io.BytesIO(data)

    monkeypatch.setattr(sys, "stdin", FakeStdin(stdin_data))
    monkeypatch.setattr(sys, "argv", ["git_hooks.py"] + argv)
    return git_hooks.main()


def test_commit_msg_accepts_good_message(monkeypatch, tmp_path):
    path = tmp_path / "msg"
    path.write_bytes(GOOD_MESSAGE)
    assert run_hook(monkeypatch, ["commit-msg", str(path)]) == 0


def test_commit_msg_rejects_marker(monkeypatch, tmp_path, capsys):
    path = tmp_path / "msg"
    path.write_bytes(b"Add\n\nCo-authored-by: bot\n")
    assert run_hook(monkeypatch, ["commit-msg", str(path)]) == 1
    assert "Byline hook stopped" in capsys.readouterr().out


def test_commit_msg_requires_message_path(monkeypatch, capsys):
    assert run_hook(monkeypatch, ["commit-msg"]) == 1
    assert "message file required" in capsys.readouterr().out


def test_pre_push_accepts_commit_tip(monkeypatch, repo, commit_file):
    tip = commit_file(repo, "a.txt", "one", "Add a file")
    line = ("refs/heads/feature " + tip + " refs/heads/feature " + "0" * 40 + "\n").encode()
    assert run_hook(monkeypatch, ["pre-push", "--repository", str(repo)], line) == 0


def test_pre_push_rejects_bad_identity_tip(monkeypatch, repo, commit_file, capsys):
    commit_file(repo, "a.txt", "one", "Add a file")
    tip = commit_file(repo, "b.txt", "two", "Add bad",
                      identity=("Someone Else", "else@example.com"))
    line = ("refs/heads/feature " + tip + " refs/heads/feature " + "0" * 40 + "\n").encode()
    assert run_hook(monkeypatch, ["pre-push", "--repository", str(repo)], line) == 1
    assert "Byline hook stopped" in capsys.readouterr().out


def test_pre_push_rejects_non_commit_tip(monkeypatch, repo, commit_file):
    commit_file(repo, "a.txt", "one", "Add a file")
    git(repo, "tag", "-a", "v1", "-m", "version 1")
    tag = git(repo, "rev-parse", "v1", identity=None).strip()
    line = ("refs/tags/v1 " + tag + " refs/tags/v1 " + "0" * 40 + "\n").encode()
    assert run_hook(monkeypatch, ["pre-push", "--repository", str(repo)], line) == 1


def test_pre_push_rejects_malformed_record(monkeypatch, repo):
    assert run_hook(monkeypatch, ["pre-push", "--repository", str(repo)], b"two fields\n") == 1


def test_pre_push_no_new_objects_passes(monkeypatch, repo):
    line = ("refs/heads/feature " + "0" * 40 + " refs/heads/feature " + "1" * 40 + "\n").encode()
    assert run_hook(monkeypatch, ["pre-push", "--repository", str(repo)], line) == 0


def test_pre_push_fails_closed_without_identity(monkeypatch, repo, commit_file, capsys):
    tip = commit_file(repo, "a.txt", "one", "Add a file")
    monkeypatch.delenv("BYLINE_IDENTITY")
    line = ("refs/heads/feature " + tip + " refs/heads/feature " + "0" * 40 + "\n").encode()
    assert run_hook(monkeypatch, ["pre-push", "--repository", str(repo)], line) == 1
    assert "BYLINE_IDENTITY must be set" in capsys.readouterr().out

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / ".github" / "scripts"
RULES_DIRECTORY = ROOT / ".byline"
for path in (str(SCRIPTS), str(RULES_DIRECTORY)):
    if path not in sys.path:
        sys.path.insert(0, path)

GIT = "/usr/bin/git"
NAME = "David Solis"
EMAIL = "doze.inept.0n@icloud.com"
EXPECTED_IDENTITY = NAME + " <" + EMAIL + ">"
GOOD_MESSAGE = b"Why: add the thing\n\nHow: by editing\n\nTags: None\n"

TEMPLATE = (
    "# Pull Request\n"
    "\n"
    "A checklist for change class, behavior, and safeguards.\n"
    "\n"
    "## What this changes\n"
    "\n"
    "<!-- replace the four question prompts with answers. -->\n"
    "\n"
    "## Class\n"
    "\n"
    "* [ ] **Refactor:** app code changes, behavior does not.\n"
    "* [ ] **Bug Fix:** app code is brought back in line with a requirement.\n"
    "* [ ] **Intentional Change:** behavior is added, changed or removed.\n"
    "* [ ] **Clarification:** entries now describe existing behavior.\n"
    "* [ ] **No Class Needed:** no app code and no requirement entries change.\n"
    "\n"
    "## Review questions\n"
    "\n"
    "* **Behavior:** does this change what callers see?\n"
    "* **Protection:** does this loosen a runtime check?\n"
    "* **Gates:** does this lower a gate?\n"
    "* **Description:** is any new behavior described?\n"
)


def make_body(what="Adds the thing.", class_lines=None, answers=None):
    if class_lines is None:
        class_lines = "* [x] **Bug Fix:** brings the behavior back."
    if answers is None:
        answers = {
            "Behavior": "no, callers see the same responses.",
            "Protection": "no runtime check moves.",
            "Gates": "no gate is lowered.",
            "Description": "yes, the requirement entry covers it.",
        }
    review = "\n".join("* **" + k + ":** " + v for k, v in answers.items())
    return (
        "## What this changes\n\n" + what + "\n\n"
        "## Class\n\n" + class_lines + "\n\n"
        "## Review questions\n\n" + review + "\n"
    )


def make_pr(
    number=5,
    head="a" * 40,
    state="open",
    title="Fix the thing",
    body="",
    changed_files=1,
    base_ref="main",
    full_name="o/r",
):
    return {
        "number": number,
        "state": state,
        "title": title,
        "body": body,
        "changed_files": changed_files,
        "head": {"sha": head},
        "base": {"ref": base_ref, "repo": {"full_name": full_name}},
    }


class FakeApi:
    """Scriptable stand-in for the api callable both trusted-base adapters take."""

    def __init__(self, handlers):
        self.handlers = list(handlers)
        self.calls = []

    def __call__(self, method, path, payload=None):
        self.calls.append((method, path, payload))
        for match_method, fragment, value in self.handlers:
            if method == match_method and fragment in path:
                return value(self) if callable(value) else value
        raise AssertionError("unexpected api call: " + method + " " + path)

    def statuses(self):
        return [
            (path, payload)
            for method, path, payload in self.calls
            if method == "POST" and "/statuses/" in path
        ]


def git(repo, *args, identity=(NAME, EMAIL)):
    cmd = [GIT, "-C", str(repo)]
    if identity is not None:
        cmd += ["-c", "user.name=" + identity[0], "-c", "user.email=" + identity[1]]
    cmd += list(args)
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert result.returncode == 0, "git " + " ".join(args) + ": " + result.stderr
    return result.stdout


@pytest.fixture(autouse=True)
def byline_identity(monkeypatch):
    monkeypatch.setenv("BYLINE_IDENTITY", EXPECTED_IDENTITY)
    return EXPECTED_IDENTITY


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "repo"
    path.mkdir()
    subprocess.run([GIT, "init", "-q", str(path)], check=True)
    subprocess.run(
        [GIT, "-C", str(path), "symbolic-ref", "HEAD", "refs/heads/main"], check=True
    )
    return path


@pytest.fixture
def commit_file():
    def _commit(repo, filename, content, message, identity=(NAME, EMAIL)):
        target = Path(repo) / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
        git(repo, "add", filename)
        git(repo, "commit", "-q", "-m", message, identity=identity)
        return git(repo, "rev-parse", "HEAD", identity=None).strip()

    return _commit


def raw_commit(
    tree,
    parents=(),
    ident=None,
    message=GOOD_MESSAGE,
    ts=b"1700000000 +0000",
    headers_after_committer=(),
):
    if ident is None:
        ident = EXPECTED_IDENTITY.encode()
    if isinstance(tree, str):
        tree = tree.encode()
    lines = [b"tree " + tree]
    for parent in parents:
        if isinstance(parent, str):
            parent = parent.encode()
        lines.append(b"parent " + parent)
    lines.append(b"author " + ident + b" " + ts)
    lines.append(b"committer " + ident + b" " + ts)
    lines.extend(headers_after_committer)
    return b"\n".join(lines) + b"\n\n" + message

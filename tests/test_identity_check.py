import subprocess
import sys

import identity_check
from conftest import EMAIL, NAME, SCRIPTS, git

SCRIPT = SCRIPTS / "identity_check.py"
NULL = "0" * 40
IDENT = NAME + " <" + EMAIL + "> 1700000000 +0000"
IDENT_RE = identity_check.identity_regex(NAME, EMAIL)


def run_script(*args, cwd):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True, text=True, cwd=cwd, check=False,
    )


def raw_commit_text(headers, message="Add a thing"):
    return "\n".join(headers) + "\n\n" + message


def test_good_commits_pass(repo, commit_file):
    before = commit_file(repo, "a.txt", "one", "Add a file")
    after = commit_file(repo, "b.txt", "two", "Add another file")
    result = run_script(before, after, cwd=repo)
    assert result.returncode == 0
    assert "passed" in result.stdout


def test_wrong_identity_fails(repo, commit_file):
    before = commit_file(repo, "a.txt", "one", "Add a file")
    commit_file(repo, "b.txt", "two", "Add bad file",
                identity=("Someone Else", "else@example.com"))
    after = git(repo, "rev-parse", "HEAD", identity=None).strip()
    result = run_script(before, after, cwd=repo)
    assert result.returncode == 1
    assert "FAILED" in result.stdout
    assert "Someone Else" in result.stdout


def test_agent_marker_in_message_fails(repo, commit_file):
    before = commit_file(repo, "a.txt", "one", "Add a file")
    after = commit_file(repo, "b.txt", "two", "Add helper\n\nGenerated-with: bot")
    result = run_script(before, after, cwd=repo)
    assert result.returncode == 1
    assert "agent-origin marker" in result.stdout


def test_ref_deletion_passes(repo, commit_file):
    before = commit_file(repo, "a.txt", "one", "Add a file")
    result = run_script(before, NULL, cwd=repo)
    assert result.returncode == 0
    assert "ref deletion" in result.stdout


def test_new_ref_without_default_branch_fails(repo, commit_file):
    commit_file(repo, "a.txt", "one", "Add a file")
    after = commit_file(repo, "b.txt", "two", "Add another file")
    result = run_script(NULL, after, cwd=repo)
    assert result.returncode == 1
    assert "default branch" in result.stdout


def test_new_ref_admits_only_new_commits(repo, commit_file):
    commit_file(repo, "a.txt", "one", "Add a file")
    git(repo, "checkout", "-q", "-b", "feature", identity=None)
    tip = commit_file(repo, "b.txt", "two", "Add feature file")
    result = run_script(NULL, tip, "main", cwd=repo)
    assert result.returncode == 0


def test_unrelated_history_fails_closed(repo, commit_file):
    commit_file(repo, "a.txt", "one", "Add a file")
    git(repo, "checkout", "-q", "--orphan", "newroot", identity=None)
    git(repo, "rm", "-q", "-rf", ".", identity=None)
    tip = commit_file(repo, "fresh.txt", "fresh", "Start a fresh root")
    result = run_script(NULL, tip, "main", cwd=repo)
    assert result.returncode == 1
    assert "unrelated history" in result.stdout


def test_merge_admits_side_branch_commits(repo, commit_file):
    base = commit_file(repo, "a.txt", "one", "Add a file")
    git(repo, "checkout", "-q", "-b", "side", identity=None)
    commit_file(repo, "b.txt", "two", "Add side file",
                identity=("Someone Else", "else@example.com"))
    git(repo, "checkout", "-q", "main", identity=None)
    git(repo, "merge", "-q", "--no-ff", "side", "-m", "Merge the side branch")
    tip = git(repo, "rev-parse", "HEAD", identity=None).strip()
    result = run_script(base, tip, cwd=repo)
    assert result.returncode == 1
    assert "Someone Else" in result.stdout


def test_no_new_commits_passes(repo, commit_file):
    tip = commit_file(repo, "a.txt", "one", "Add a file")
    result = run_script(tip, tip, cwd=repo)
    assert result.returncode == 0
    assert "no new commits" in result.stdout


def test_missing_args_prints_usage():
    result = subprocess.run(
        [sys.executable, str(SCRIPT)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 2


def test_check_commit_accepts_valid():
    raw = raw_commit_text(
        ["tree " + "0" * 40, "author " + IDENT, "committer " + IDENT]
    )
    assert identity_check.check_commit("a" * 40, raw, IDENT_RE) == []


def test_check_commit_rejects_duplicate_author():
    raw = raw_commit_text(
        ["tree t", "author " + IDENT, "author " + IDENT, "committer " + IDENT]
    )
    problems = identity_check.check_commit("a" * 40, raw, IDENT_RE)
    assert any("2 header lines" in got for _, _, got in problems)


def test_check_commit_rejects_trailing_garbage():
    raw = raw_commit_text(
        ["tree t", "author " + IDENT + " extra", "committer " + IDENT]
    )
    problems = identity_check.check_commit("a" * 40, raw, IDENT_RE)
    assert any(what == "author" for _, what, _ in problems)


def test_check_commit_rejects_marker_case_insensitively():
    raw = raw_commit_text(
        ["tree t", "author " + IDENT, "committer " + IDENT],
        message="Add\n\nCO-AUTHORED-BY: bot",
    )
    problems = identity_check.check_commit("a" * 40, raw, IDENT_RE)
    assert any(what == "message" for _, what, _ in problems)


def test_missing_identity_file_fails_closed(repo, commit_file):
    before = commit_file(repo, "a.txt", "one", "Add a file")
    after = commit_file(repo, "b.txt", "two", "Add another file")
    (repo / "owner-identity.json").unlink()
    result = run_script(before, after, cwd=repo)
    assert result.returncode == 1
    assert "cannot load owner-identity.json" in result.stdout


def test_malformed_identity_file_fails_closed(repo, commit_file):
    before = commit_file(repo, "a.txt", "one", "Add a file")
    after = commit_file(repo, "b.txt", "two", "Add another file")
    (repo / "owner-identity.json").write_text("{not json")
    result = run_script(before, after, cwd=repo)
    assert result.returncode == 1
    assert "cannot load owner-identity.json" in result.stdout


def test_identity_comes_from_the_file(repo, commit_file):
    (repo / "owner-identity.json").write_text(
        '{"name": "Someone Else", "email": "else@example.com"}\n'
    )
    before = commit_file(repo, "a.txt", "one", "Add a file",
                         identity=("Someone Else", "else@example.com"))
    after = commit_file(repo, "b.txt", "two", "Add another file",
                        identity=("Someone Else", "else@example.com"))
    result = run_script(before, after, cwd=repo)
    assert result.returncode == 0

import re

import commit_history
import pytest
from conftest import EXPECTED_IDENTITY, GOOD_MESSAGE, git, raw_commit

TREE = "0" * 40


def verify(commit_contents):
    return commit_history.verify_commit(commit_contents, EXPECTED_IDENTITY.encode())


def test_verify_root_commit():
    assert verify(raw_commit(TREE)) == ()


def test_verify_commit_with_parent():
    assert verify(raw_commit(TREE, parents=("1" * 40,))) == ("1" * 40,)


def test_wrong_identity_rejected():
    raw = raw_commit(TREE, ident=b"Someone Else <else@example.com>")
    with pytest.raises(
        commit_history.VerificationError,
        match=re.escape("must be David Solis <doze.inept.0n@icloud.com>"),
    ):
        verify(raw)


def test_missing_tree_rejected():
    raw = (
        b"author "
        + EXPECTED_IDENTITY.encode()
        + b" 1700000000 +0000\n\n"
        + GOOD_MESSAGE
    )
    with pytest.raises(
        commit_history.VerificationError, match="tree header required first"
    ):
        verify(raw)


def test_duplicate_author_rejected():
    line = b"author " + EXPECTED_IDENTITY.encode() + b" 1700000000 +0000"
    raw = b"\n".join([b"tree " + TREE.encode(), line, line]) + b"\n\n" + GOOD_MESSAGE
    with pytest.raises(commit_history.VerificationError, match="duplicate or missing"):
        verify(raw)


def test_parent_after_author_rejected():
    raw = (
        b"tree " + TREE.encode() + b"\n"
        b"author " + EXPECTED_IDENTITY.encode() + b" 1700000000 +0000\n"
        b"parent " + b"1" * 40 + b"\n"
        b"committer "
        + EXPECTED_IDENTITY.encode()
        + b" 1700000000 +0000\n\n"
        + GOOD_MESSAGE
    )
    with pytest.raises(commit_history.VerificationError, match="parent order"):
        verify(raw)


def test_unknown_header_rejected():
    raw = raw_commit(TREE, headers_after_committer=(b"custom value",))
    with pytest.raises(
        commit_history.VerificationError, match="unqualified commit header"
    ):
        verify(raw)


def test_nul_byte_rejected():
    raw = raw_commit(TREE).replace(b"tree", b"tr\0ee", 1)
    with pytest.raises(
        commit_history.VerificationError, match="ambiguous commit bytes"
    ):
        verify(raw)


def test_missing_message_boundary_rejected():
    with pytest.raises(
        commit_history.VerificationError, match="missing message boundary"
    ):
        verify(b"tree " + TREE.encode())


def test_bad_timezone_rejected():
    with pytest.raises(commit_history.VerificationError, match="timestamp zone"):
        verify(raw_commit(TREE, ts=b"1700000000 +2460"))


def test_marker_in_message_rejected():
    raw = raw_commit(TREE, message=b"Add\n\nCo-authored-by: bot\n")
    with pytest.raises(commit_history.VerificationError, match="credit marker"):
        verify(raw)


def test_gpgsig_envelope_accepted():
    sig = b"gpgsig -----BEGIN PGP SIGNATURE-----\n abcdef\n -----END PGP SIGNATURE-----"
    raw = (
        b"tree " + TREE.encode() + b"\n"
        b"author " + EXPECTED_IDENTITY.encode() + b" 1700000000 +0000\n"
        b"committer "
        + EXPECTED_IDENTITY.encode()
        + b" 1700000000 +0000\n"
        + sig
        + b"\n\n"
        + GOOD_MESSAGE
    )
    assert verify(raw) == ()


def test_verify_history_clean_repo(repo, commit_file):
    commit_file(repo, "a.txt", "one", "Add a file")
    commit_file(repo, "b.txt", "two", "Add another file")
    tip = git(repo, "rev-parse", "HEAD", identity=None).strip()
    commit_count, failures = commit_history.verify_history(str(repo), [tip])
    assert commit_count == 2
    assert failures == []


def test_verify_history_flags_wrong_identity(repo, commit_file):
    commit_file(repo, "a.txt", "one", "Add a file")
    commit_file(
        repo,
        "b.txt",
        "two",
        "Add bad file",
        identity=("Someone Else", "else@example.com"),
    )
    tip = git(repo, "rev-parse", "HEAD", identity=None).strip()
    commit_count, failures = commit_history.verify_history(str(repo), [tip])
    assert commit_count == 2
    assert len(failures) == 1
    assert "must be David Solis" in failures[0][1]


def test_verify_history_merge_repo(repo, commit_file):
    commit_file(repo, "a.txt", "one", "Add a file")
    git(repo, "checkout", "-q", "-b", "side", identity=None)
    commit_file(repo, "b.txt", "two", "Add side file")
    git(repo, "checkout", "-q", "main", identity=None)
    commit_file(repo, "c.txt", "three", "Add main file")
    git(repo, "merge", "-q", "--no-ff", "side", "-m", "Merge the side branch")
    tip = git(repo, "rev-parse", "HEAD", identity=None).strip()
    commit_count, failures = commit_history.verify_history(str(repo), [tip])
    assert commit_count == 4
    assert failures == []


def test_verify_history_rejects_symbolic_tip(repo, commit_file):
    commit_file(repo, "a.txt", "one", "Add a file")
    with pytest.raises(commit_history.VerificationError, match="exact commit OIDs"):
        commit_history.verify_history(str(repo), ["HEAD"])


def test_verify_history_rejects_non_commit_tip(repo, commit_file):
    commit_file(repo, "a.txt", "one", "Add a file")
    git(repo, "tag", "-a", "v1", "-m", "version 1")
    tag = git(repo, "rev-parse", "v1", identity=None).strip()
    with pytest.raises(commit_history.VerificationError, match="tip is not a commit"):
        commit_history.verify_history(str(repo), [tag])


def test_verify_history_fails_closed_without_identity(monkeypatch, repo, commit_file):
    tip = commit_file(repo, "a.txt", "one", "Add a file")
    monkeypatch.delenv("BYLINE_IDENTITY")
    with pytest.raises(
        commit_history.VerificationError, match="BYLINE_IDENTITY must be set"
    ):
        commit_history.verify_history(str(repo), [tip])


@pytest.mark.parametrize(
    "value", ["", "David Solis", "<doze@example.com>", "A <b@c> extra", "A  <b@c>\n"]
)
def test_malformed_identity_fails_closed(value):
    with pytest.raises(
        commit_history.VerificationError, match="BYLINE_IDENTITY must be set"
    ):
        commit_history.expected_identity(value)


def test_verify_history_uses_the_configured_identity(monkeypatch, repo, commit_file):
    tip = commit_file(
        repo,
        "a.txt",
        "one",
        "Add a file",
        identity=("Another Owner", "owner@example.com"),
    )
    _commit_count, failures = commit_history.verify_history(str(repo), [tip])
    assert len(failures) == 1
    monkeypatch.setenv("BYLINE_IDENTITY", "Another Owner <owner@example.com>")
    _commit_count, failures = commit_history.verify_history(str(repo), [tip])
    assert failures == []

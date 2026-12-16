import pytest

import strict_guard as guard
from conftest import GOOD_MESSAGE, OWNER_ID, git, raw_commit

TREE = "0" * 40


def parse(raw):
    return guard.parse_commit(raw, OWNER_ID.encode())


def test_parse_root_commit():
    assert parse(raw_commit(TREE)) == ()


def test_parse_commit_with_parent():
    assert parse(raw_commit(TREE, parents=("1" * 40,))) == ("1" * 40,)


def test_wrong_identity_rejected():
    raw = raw_commit(TREE, ident=b"Someone Else <else@example.com>")
    with pytest.raises(guard.Failed, match="must be David Solis <doze.inept.0n@icloud.com>"):
        parse(raw)


def test_missing_tree_rejected():
    raw = b"author " + OWNER_ID.encode() + b" 1700000000 +0000\n\n" + GOOD_MESSAGE
    with pytest.raises(guard.Failed, match="tree header required first"):
        parse(raw)


def test_duplicate_author_rejected():
    line = b"author " + OWNER_ID.encode() + b" 1700000000 +0000"
    raw = b"\n".join([b"tree " + TREE.encode(), line, line]) + b"\n\n" + GOOD_MESSAGE
    with pytest.raises(guard.Failed, match="duplicate or missing"):
        parse(raw)


def test_parent_after_author_rejected():
    raw = (
        b"tree " + TREE.encode() + b"\n"
        b"author " + OWNER_ID.encode() + b" 1700000000 +0000\n"
        b"parent " + b"1" * 40 + b"\n"
        b"committer " + OWNER_ID.encode() + b" 1700000000 +0000\n\n" + GOOD_MESSAGE
    )
    with pytest.raises(guard.Failed, match="parent order"):
        parse(raw)


def test_unknown_header_rejected():
    raw = raw_commit(TREE, headers_after_committer=(b"custom value",))
    with pytest.raises(guard.Failed, match="unqualified commit header"):
        parse(raw)


def test_nul_byte_rejected():
    raw = raw_commit(TREE).replace(b"tree", b"tr\0ee", 1)
    with pytest.raises(guard.Failed, match="ambiguous commit bytes"):
        parse(raw)


def test_missing_message_boundary_rejected():
    with pytest.raises(guard.Failed, match="missing message boundary"):
        parse(b"tree " + TREE.encode())


def test_bad_timezone_rejected():
    with pytest.raises(guard.Failed, match="timestamp zone"):
        parse(raw_commit(TREE, ts=b"1700000000 +2460"))


def test_marker_in_message_rejected():
    raw = raw_commit(TREE, message=b"Add\n\nCo-authored-by: bot\n")
    with pytest.raises(guard.Failed, match="credit marker"):
        parse(raw)


def test_gpgsig_envelope_accepted():
    sig = (
        b"gpgsig -----BEGIN PGP SIGNATURE-----\n"
        b" abcdef\n"
        b" -----END PGP SIGNATURE-----"
    )
    raw = (
        b"tree " + TREE.encode() + b"\n"
        b"author " + OWNER_ID.encode() + b" 1700000000 +0000\n"
        b"committer " + OWNER_ID.encode() + b" 1700000000 +0000\n"
        + sig + b"\n\n" + GOOD_MESSAGE
    )
    assert parse(raw) == ()


def test_audit_clean_repo(repo, commit_file):
    commit_file(repo, "a.txt", "one", "Add a file")
    commit_file(repo, "b.txt", "two", "Add another file")
    tip = git(repo, "rev-parse", "HEAD", identity=None).strip()
    total, failures = guard.audit(str(repo), [tip])
    assert total == 2
    assert failures == []


def test_audit_flags_wrong_identity(repo, commit_file):
    commit_file(repo, "a.txt", "one", "Add a file")
    commit_file(repo, "b.txt", "two", "Add bad file",
                identity=("Someone Else", "else@example.com"))
    tip = git(repo, "rev-parse", "HEAD", identity=None).strip()
    total, failures = guard.audit(str(repo), [tip])
    assert total == 2
    assert len(failures) == 1
    assert "must be David Solis" in failures[0][1]


def test_audit_merge_repo(repo, commit_file):
    commit_file(repo, "a.txt", "one", "Add a file")
    git(repo, "checkout", "-q", "-b", "side", identity=None)
    commit_file(repo, "b.txt", "two", "Add side file")
    git(repo, "checkout", "-q", "main", identity=None)
    commit_file(repo, "c.txt", "three", "Add main file")
    git(repo, "merge", "-q", "--no-ff", "side", "-m", "Merge the side branch")
    tip = git(repo, "rev-parse", "HEAD", identity=None).strip()
    total, failures = guard.audit(str(repo), [tip])
    assert total == 4
    assert failures == []


def test_audit_rejects_symbolic_tip(repo, commit_file):
    commit_file(repo, "a.txt", "one", "Add a file")
    with pytest.raises(guard.Failed, match="exact commit OIDs"):
        guard.audit(str(repo), ["HEAD"])


def test_audit_rejects_non_commit_tip(repo, commit_file):
    commit_file(repo, "a.txt", "one", "Add a file")
    git(repo, "tag", "-a", "v1", "-m", "version 1")
    tag = git(repo, "rev-parse", "v1", identity=None).strip()
    with pytest.raises(guard.Failed, match="tip is not a commit"):
        guard.audit(str(repo), [tag])


def test_audit_fails_closed_without_identity(monkeypatch, repo, commit_file):
    tip = commit_file(repo, "a.txt", "one", "Add a file")
    monkeypatch.delenv("CREDIT_IDENTITY")
    with pytest.raises(guard.Failed, match="CREDIT_IDENTITY must be set"):
        guard.audit(str(repo), [tip])


@pytest.mark.parametrize(
    "value", ["", "David Solis", "<doze@example.com>", "A <b@c> extra", "A  <b@c>\n"]
)
def test_malformed_identity_fails_closed(value):
    with pytest.raises(guard.Failed, match="CREDIT_IDENTITY must be set"):
        guard.required_identity(value)


def test_audit_uses_the_configured_identity(monkeypatch, repo, commit_file):
    tip = commit_file(repo, "a.txt", "one", "Add a file",
                      identity=("Another Owner", "owner@example.com"))
    total, failures = guard.audit(str(repo), [tip])
    assert len(failures) == 1
    monkeypatch.setenv("CREDIT_IDENTITY", "Another Owner <owner@example.com>")
    total, failures = guard.audit(str(repo), [tip])
    assert failures == []

import dataclasses
import re

import pytest

import publication_gate as gate
from conftest import GOOD_MESSAGE, raw_commit


def make_commit_obj(tree_hex, parent=None, message=GOOD_MESSAGE):
    parents = (parent,) if parent else ()
    obj = gate.Object("commit", raw_commit(tree_hex, parents=parents, message=message))
    return gate.oid(obj), obj


def make_object_set(message=GOOD_MESSAGE):
    blob = gate.Object("blob", b"hello\n")
    tree = gate.Object("tree", b"100644 hello.txt\0" + bytes.fromhex(gate.oid(blob)))
    commit_key, commit_obj = make_commit_obj(gate.oid(tree), message=message)
    objects = {gate.oid(o): o for o in (blob, tree, commit_obj)}
    return objects, blob, tree, commit_obj


def make_binding(tip, old_tip=None,
                 remote="https://github.com/Soliskit-Studio/pinto.git",
                 ref="refs/heads/feature"):
    return gate.Binding(
        repository_id=123, account="Soliskit-Studio", remote=remote, ref=ref,
        old_tip=old_tip, tip=tip,
    )


def make_expectation(binding, commits, gate_sha="a" * 64, admission=None):
    return gate.Expectation(
        binding=binding, commits=commits, gate_sha256=gate_sha,
        destination_admission=admission,
    )


def single_expectation(tip, tree, **binding_kwargs):
    return make_expectation(
        make_binding(tip, **binding_kwargs), ((tip, gate.oid(tree), GOOD_MESSAGE),)
    )


def test_oid_matches_git_empty_blob():
    assert gate.oid(gate.Object("blob", b"")) == (
        "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"
    )


def test_oid_matches_git_empty_tree():
    assert gate.oid(gate.Object("tree", b"")) == (
        "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
    )


def test_oid_rejects_unknown_kind():
    with pytest.raises(gate.StopForReview, match="unsupported object kind"):
        gate.oid(gate.Object("tag", b""))


def test_full_message_accepts_plain_fields():
    gate.full_message(b"Why: add\n\nHow: edit\n\nTags: None\n")


def test_full_message_accepts_plain_prose():
    gate.full_message(b"Add the thing\n")


def test_full_message_rejects_empty():
    with pytest.raises(gate.StopForReview, match="empty or ambiguous"):
        gate.full_message(b"  \n")


def test_full_message_rejects_nul():
    with pytest.raises(gate.StopForReview, match="empty or ambiguous"):
        gate.full_message(b"add\0\n")


def test_full_message_rejects_credit_marker():
    with pytest.raises(gate.StopForReview, match="credit marker"):
        gate.full_message(b"Add\n\nCo-authored-by: helper\n")


def test_full_message_rejects_marker_after_field_unwrap():
    with pytest.raises(gate.StopForReview, match="credit marker"):
        gate.full_message(b"Why: Reviewed-by: helper\n")


def test_full_message_rejects_unrecognized_field():
    with pytest.raises(gate.StopForReview, match="unrecognized message field"):
        gate.full_message(b"Add\n\nCustom-Field: value\n")


def test_full_message_rejects_excessive_nesting():
    line = ("Why: " * 25 + "done").encode() + b"\n"
    with pytest.raises(gate.StopForReview, match="excessive nested fields"):
        gate.full_message(line)


def test_commit_returns_tree_and_parent():
    key, obj = make_commit_obj("0" * 40)
    tree, parent = gate.commit(key, obj, GOOD_MESSAGE)
    assert tree == "0" * 40
    assert parent is None


def test_commit_with_parent_returns_parent():
    key, obj = make_commit_obj("0" * 40, parent="1" * 40)
    tree, parent = gate.commit(key, obj, GOOD_MESSAGE)
    assert parent == "1" * 40


def test_commit_rejects_wrong_key():
    _, obj = make_commit_obj("0" * 40)
    with pytest.raises(gate.StopForReview, match="commit object identity"):
        gate.commit("1" * 40, obj, GOOD_MESSAGE)


def test_commit_rejects_wrong_identity():
    obj = gate.Object(
        "commit",
        raw_commit("0" * 40, ident=b"Someone Else <else@example.com>"),
    )
    with pytest.raises(gate.StopForReview, match="not qualified"):
        gate.commit(gate.oid(obj), obj, GOOD_MESSAGE)


def test_commit_rejects_message_mismatch():
    key, obj = make_commit_obj("0" * 40)
    with pytest.raises(gate.StopForReview, match="differs from controller"):
        gate.commit(key, obj, b"Why: other\n")


def test_assess_single_commit():
    objects, blob, tree, commit_obj = make_object_set()
    tip = gate.oid(commit_obj)
    receipt = gate.assess(objects, single_expectation(tip, tree))
    assert receipt.commits == (tip,)
    assert receipt.objects == tuple(sorted(objects))
    assert re.fullmatch(r"[0-9a-f]{64}", receipt.fingerprint)
    assert receipt.publication_enabled is False


def test_assess_two_commit_chain_fast_forward():
    blob = gate.Object("blob", b"one\n")
    tree = gate.Object("tree", b"100644 f\0" + bytes.fromhex(gate.oid(blob)))
    c1_key, c1 = make_commit_obj(gate.oid(tree))
    c2_key, c2 = make_commit_obj(gate.oid(tree), parent=c1_key)
    objects = {gate.oid(o): o for o in (blob, tree, c1, c2)}
    expected = make_expectation(
        make_binding(c2_key, old_tip=c1_key),
        ((c2_key, gate.oid(tree), GOOD_MESSAGE),
         (c1_key, gate.oid(tree), GOOD_MESSAGE)),
    )
    receipt = gate.assess(objects, expected)
    assert receipt.commits == (c2_key, c1_key)


def test_assess_rejects_tampered_message():
    objects, blob, tree, commit_obj = make_object_set()
    tip = gate.oid(commit_obj)
    expected = make_expectation(
        make_binding(tip), ((tip, gate.oid(tree), b"Why: tampered\n"),)
    )
    with pytest.raises(gate.StopForReview, match="differs from controller"):
        gate.assess(objects, expected)


def test_assess_rejects_extra_object():
    objects, blob, tree, commit_obj = make_object_set()
    tip = gate.oid(commit_obj)
    extra = gate.Object("blob", b"extra\n")
    objects[gate.oid(extra)] = extra
    with pytest.raises(gate.StopForReview, match="extra or missing upload objects"):
        gate.assess(objects, single_expectation(tip, tree))


def test_assess_rejects_non_fast_forward():
    objects, blob, tree, commit_obj = make_object_set()
    tip = gate.oid(commit_obj)
    expected = single_expectation(tip, tree, old_tip="2" * 40)
    with pytest.raises(gate.StopForReview, match="non-fast-forward"):
        gate.assess(objects, expected)


def test_assess_rejects_bad_ref():
    objects, blob, tree, commit_obj = make_object_set()
    tip = gate.oid(commit_obj)
    expected = single_expectation(tip, tree, ref="refs/tags/v1")
    with pytest.raises(gate.StopForReview, match="branch ref required"):
        gate.assess(objects, expected)


def test_assess_rejects_unknown_remote():
    objects, blob, tree, commit_obj = make_object_set()
    tip = gate.oid(commit_obj)
    expected = single_expectation(
        tip, tree, remote="https://github.com/Soliskit-Studio/unknown.git"
    )
    with pytest.raises(gate.StopForReview, match="unsupported account/destination"):
        gate.assess(objects, expected)


def test_assess_rejects_changed_policy_pin():
    objects, blob, tree, commit_obj = make_object_set()
    tip = gate.oid(commit_obj)
    binding = dataclasses.replace(make_binding(tip), policy_sha256="0" * 64)
    expected = make_expectation(binding, ((tip, gate.oid(tree), GOOD_MESSAGE),))
    with pytest.raises(gate.StopForReview, match="pinned policy/acceptance changed"):
        gate.assess(objects, expected)


def test_assess_with_fresh_root_admission():
    objects, blob, tree, commit_obj = make_object_set()
    tip = gate.oid(commit_obj)
    binding = make_binding(tip)
    admission = gate.DestinationAdmission(
        repository_id=123, account="Soliskit-Studio",
        remote=binding.remote, ref=binding.ref, tree=gate.oid(tree),
        profile="fresh-root-exact-destination-v1",
    )
    expected = make_expectation(
        binding, ((tip, gate.oid(tree), GOOD_MESSAGE),), admission=admission
    )
    receipt = gate.assess(objects, expected)
    plain = gate.assess(objects, single_expectation(tip, tree))
    assert receipt.fingerprint != plain.fingerprint

def test_assess_rejects_admission_tree_mismatch():
    objects, blob, tree, commit_obj = make_object_set()
    tip = gate.oid(commit_obj)
    remote = "https://github.com/Soliskit-Studio/newrepo.git"
    binding = make_binding(tip, remote=remote)
    admission = gate.DestinationAdmission(
        repository_id=123, account="Soliskit-Studio", remote=remote,
        ref="refs/heads/feature", tree="3" * 40,
        profile="fresh-root-exact-destination-v1",
    )
    expected = make_expectation(
        binding, ((tip, gate.oid(tree), GOOD_MESSAGE),), admission=admission
    )
    with pytest.raises(gate.StopForReview, match="fresh-root"):
        gate.assess(objects, expected)


def test_boundary_recheck_accepts_unchanged():
    objects, blob, tree, commit_obj = make_object_set()
    tip = gate.oid(commit_obj)
    expected = single_expectation(tip, tree)
    receipt = gate.assess(objects, expected)
    again = gate.boundary_recheck(objects, expected, receipt, expected.binding, "a" * 64)
    assert again == receipt


def test_boundary_recheck_rejects_moved_binding():
    objects, blob, tree, commit_obj = make_object_set()
    tip = gate.oid(commit_obj)
    expected = single_expectation(tip, tree)
    receipt = gate.assess(objects, expected)
    moved = dataclasses.replace(expected.binding, old_tip="3" * 40)
    with pytest.raises(gate.StopForReview, match="binding changed"):
        gate.boundary_recheck(objects, expected, receipt, moved, "a" * 64)


def test_boundary_recheck_rejects_enabled_receipt():
    objects, blob, tree, commit_obj = make_object_set()
    tip = gate.oid(commit_obj)
    expected = single_expectation(tip, tree)
    receipt = gate.assess(objects, expected)
    enabled = dataclasses.replace(receipt, publication_enabled=True)
    with pytest.raises(gate.StopForReview, match="receipt type/state"):
        gate.boundary_recheck(objects, expected, enabled, expected.binding, "a" * 64)

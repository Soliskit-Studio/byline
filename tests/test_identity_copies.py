"""The account list and guard hashes are repeated in several files. These
tests fail when the copies disagree, so one edited file cannot drift from
the others unnoticed.
"""

import ast
import hashlib
import json
import re

from conftest import ROOT

GUARD_DIR = ROOT / ".credit-guard"


def read_assignment(path, name):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name
            for target in node.targets
        ):
            return ast.literal_eval(node.value)
    raise AssertionError(f"{path} has no {name} assignment")


def workflow_pins():
    text = (ROOT / ".github" / "workflows" / "credit-identity.yml").read_text(
        encoding="utf-8"
    )
    match = re.search(r"PINS = (\{.*?\})", text, re.S)
    assert match, "credit-identity.yml has no PINS assignment"
    return ast.literal_eval(match.group(1))


def test_account_lists_match_credit_owner():
    guard_owners = read_assignment(GUARD_DIR / "publication_gate.py", "OWNERS")
    credit_owner = json.loads(
        (ROOT / ".github/credit-owner.json").read_text(encoding="utf-8")
    )
    assert list(guard_owners) == credit_owner["owners"]


def test_workflow_pins_match_the_files():
    for name, expected in workflow_pins().items():
        actual = hashlib.sha256((GUARD_DIR / name).read_bytes()).hexdigest()
        assert actual == expected, name

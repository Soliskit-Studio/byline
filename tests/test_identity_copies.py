"""The guard hashes are repeated in the Credit workflow. This test fails
when the pins and the files disagree, so an edited guard file cannot drift
from its pin unnoticed.
"""

import ast
import hashlib
import re

from conftest import ROOT

GUARD_DIR = ROOT / ".credit-guard"


def workflow_pins():
    text = (ROOT / ".github" / "workflows" / "credit-identity.yml").read_text(
        encoding="utf-8"
    )
    match = re.search(r"PINS = (\{.*?\})", text, re.S)
    assert match, "credit-identity.yml has no PINS assignment"
    return ast.literal_eval(match.group(1))


def test_workflow_pins_match_the_files():
    for name, expected in workflow_pins().items():
        actual = hashlib.sha256((GUARD_DIR / name).read_bytes()).hexdigest()
        assert actual == expected, name

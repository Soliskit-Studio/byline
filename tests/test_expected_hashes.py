"""The rule file hashes are repeated in the Byline workflow. This test fails
when the expected hashes and the files disagree, so an edited rule file
cannot drift from its hash unnoticed.
"""

import ast
import hashlib
import re

from conftest import ROOT, RULES_DIRECTORY


def expected_file_hashes():
    text = (ROOT / ".github" / "workflows" / "byline.yml").read_text(encoding="utf-8")
    match = re.search(r"EXPECTED_FILE_HASHES = (\{.*?\})", text, re.S)
    assert match, "byline.yml has no EXPECTED_FILE_HASHES assignment"
    return ast.literal_eval(match.group(1))


def test_every_rule_file_has_an_expected_hash():
    assert set(expected_file_hashes()) == {
        path.name for path in RULES_DIRECTORY.glob("*.py")
    }


def test_expected_hashes_match_the_files():
    for file_name, expected_hash in expected_file_hashes().items():
        actual_hash = hashlib.sha256(
            (RULES_DIRECTORY / file_name).read_bytes()
        ).hexdigest()
        assert actual_hash == expected_hash, file_name

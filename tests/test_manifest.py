import hashlib
import json
import re

from conftest import ROOT

GATE_FILES = {
    ".credit-guard/strict_guard.py",
    ".credit-guard/publication_gate.py",
    ".credit-guard/hook_entry.py",
    ".github/scripts/gate_loader.py",
    ".github/scripts/identity_check.py",
    ".github/scripts/check_pr_title.py",
    ".github/scripts/check_pr_description.py",
    ".github/scripts/run_title_check.py",
    ".github/scripts/run_check.py",
    "owner-identity.json",
}


def load_manifest():
    with open(ROOT / "gate-manifest.json", "rb") as source:
        return json.loads(source.read().decode("utf-8"))


def test_manifest_version_format():
    manifest = load_manifest()
    assert re.fullmatch(r"gate-v\d+", manifest["version"])


def test_manifest_covers_exactly_the_gate_files():
    manifest = load_manifest()
    assert set(manifest["files"]) == GATE_FILES


def test_manifest_hashes_match_the_files():
    manifest = load_manifest()
    for name, expected in sorted(manifest["files"].items()):
        with open(ROOT / name, "rb") as source:
            actual = hashlib.sha256(source.read()).hexdigest()
        assert actual == expected, name

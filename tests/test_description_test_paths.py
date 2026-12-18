import json
from pathlib import Path

import pytest
from check_pr_description import check
from conftest import ROOT, make_body

TEMPLATE = (ROOT / ".github/pull_request_template.md").read_text(encoding="utf-8")
POLICY = json.loads(
    Path(__file__)
    .with_name("fixtures")
    .joinpath("tetris-js-description-test-paths.json")
    .read_text(encoding="utf-8")
)
TEST_CHANGE = make_body(
    class_lines="* [x] **Test Change:** Keep test paths accurate."
) + (
    "* **Requirement or contract:** Test Change is exclusive to test paths.\n"
    "* **Related tests:** Source and delivery browser checks and delivery unit checks.\n"
)


@pytest.mark.parametrize(
    "path",
    [
        "test/server.test.js",
        "e2e/game.spec.js",
        "delivery-e2e/generated.spec.js",
        "delivery-checks/release-checks.js",
    ],
)
def test_tetris_browser_and_delivery_paths_accept_test_change(path):
    assert check(TEST_CHANGE, (path,), TEMPLATE, POLICY) == []


@pytest.mark.parametrize(
    "path",
    [
        "public/script.js",
        "scripts/build-release.mjs",
        "delivery-checks-other/x.js",
        ".github/workflows/pages.yml",
    ],
)
def test_tetris_runtime_or_workflow_files_do_not_accept_test_change(path):
    assert check(
        TEST_CHANGE, ("delivery-e2e/generated.spec.js", path), TEMPLATE, POLICY
    )


@pytest.mark.parametrize(
    "path",
    ["public/script.js", "scripts/build-release.mjs", "index.js", "e2e/game.spec.js"],
)
def test_tetris_code_and_test_paths_need_a_class(path):
    body = make_body(class_lines="* [x] **No Class Needed:** docs only.")
    assert check(body, (path,), TEMPLATE, POLICY)

import pytest

import check_pr_description
from conftest import TEMPLATE, make_body


def check(body, template=TEMPLATE):
    return check_pr_description.check(body, ("src/app.js",), template)


def test_valid_body_passes():
    assert check(make_body()) == []


def test_closed_comment_is_ignored():
    assert check(make_body(what="Adds the thing. <!-- a note -->")) == []


def test_unclosed_comment_rejected():
    errors = check(make_body(what="Adds the thing. <!-- open"))
    assert "Close every HTML comment before the required description." in errors


def test_code_fence_rejected():
    errors = check(make_body(what="Adds:\n\n```\ncode\n```"))
    assert "Code fences are not supported in the required description." in errors


def test_indented_code_rejected():
    errors = check(make_body(what="Adds:\n\n    indented line"))
    assert "Indented code is not supported in the required description." in errors


def test_html_element_rejected():
    errors = check(make_body(what="Adds <b>bold</b> text"))
    assert "HTML elements are not supported in the required description." in errors


def test_nested_heading_rejected():
    errors = check(make_body(what="### Deep heading"))
    assert "Nested headings are not supported in the required description." in errors


def test_missing_section_rejected():
    body = make_body().replace("## Class", "## Renamed")
    errors = check(body)
    assert "Keep exactly one Class section." in errors


def test_duplicate_section_rejected():
    body = make_body() + "\n## Class\n\n* [x] **Bug Fix:** again.\n"
    errors = check(body)
    assert "Keep exactly one Class section." in errors


def test_empty_what_rejected():
    errors = check(make_body(what=""))
    assert "Answer What this changes." in errors


def test_no_class_selected_rejected():
    errors = check(make_body(class_lines="* [ ] **Bug Fix:** brings it back."))
    assert "Select one or more recognized classes." in errors


def test_unrecognized_class_rejected():
    errors = check(make_body(class_lines="* [x] **Whimsy:** nope."))
    assert "Select one or more recognized classes." in errors


def test_repeated_class_rejected():
    lines = "* [x] **Bug Fix:** one.\n* [x] **Bug Fix:** two."
    errors = check(make_body(class_lines=lines))
    assert "Do not repeat a selected class." in errors


def test_no_class_needed_combination_rejected():
    lines = "* [x] **No Class Needed:** none.\n* [x] **Bug Fix:** one."
    errors = check(make_body(class_lines=lines))
    assert "No Class Needed cannot be combined with another class." in errors


def test_missing_answer_rejected():
    answers = {
        "Behavior": "no.",
        "Protection": "no.",
        "Gates": "no.",
    }
    errors = check(make_body(answers=answers))
    assert "Keep exactly one Description answer." in errors


def test_unchanged_prompt_rejected():
    answers = {
        "Behavior": "no, callers see the same responses.",
        "Protection": "no runtime check moves.",
        "Gates": "no gate is lowered.",
        "Description": "is any new behavior described?",
    }
    errors = check(make_body(answers=answers))
    assert "Replace the Description prompt with an answer." in errors


def test_multiple_errors_accumulate():
    errors = check(
        make_body(what="```\ncode\n```", class_lines="* [ ] **Bug Fix:** x.")
    )
    assert "Code fences are not supported in the required description." in errors
    assert "Select one or more recognized classes." in errors


CODE_POLICY = {
    "test_prefixes": ["test/"],
    "test_files": ["checks/test_gate.py"],
    "code_prefixes": ["src/", "app/"],
    "code_files": ["index.js"],
}


def test_no_class_needed_requires_class_for_code_and_test_paths():
    body = make_body(class_lines="* [x] **No Class Needed:** docs only.")
    for path in (
        "src/main.js",
        "app/view.swift",
        "index.js",
        "tests/test_gate.py",
        "test/gate.test.js",
        "checks/test_gate.py",
    ):
        errors = check_pr_description.check(body, [path], TEMPLATE, CODE_POLICY)
        assert any(path in error for error in errors)
    for path in ("docs/notes.md", "public/page.html", "src-notes.md", "index.json"):
        assert check_pr_description.check(body, [path], TEMPLATE, CODE_POLICY) == []


def test_no_class_needed_without_a_policy_still_guards_tests():
    body = make_body(class_lines="* [x] **No Class Needed:** docs only.")
    assert check_pr_description.check(body, ["tests/test_gate.py"], TEMPLATE)
    assert check_pr_description.check(body, ["src/main.js"], TEMPLATE) == []


@pytest.mark.parametrize(
    "change",
    [
        {"code_prefixes": None},
        {"code_prefixes": ["src"]},
        {"code_files": ["src/"]},
        {"code_prefixes": ["src/", "src/"]},
        {"code_files": ["../index.js"]},
        {"test_prefixes": ["src/tests/"]},
        {"test_files": ["src/test_main.py"]},
        {"test_prefixes": ["app/"], "code_prefixes": ["app/view/"]},
        {"test_files": [".github/workflows/test.yml"]},
        {"test_prefixes": [".github/workflows/"]},
        {"test_files": [".github/description-policy.json"]},
        {"test_prefixes": [".github/scripts/"]},
        {"test_prefixes": [".github/"]},
        {"test_prefixes": ["src/app/"]},
        {"test_files": ["index.js"], "code_files": ["index.js"]},
        {"code_prefixes": ["tests/helpers/"]},
        {"code_files": ["tests/conftest.py"]},
    ],
)
def test_invalid_policy_paths_rejected(change):
    body = make_body()
    with pytest.raises(ValueError):
        check_pr_description.check(body, ["docs/a.md"], TEMPLATE, CODE_POLICY | change)


def test_policy_needs_every_path_field():
    policy = dict(CODE_POLICY)
    del policy["code_files"]
    with pytest.raises(ValueError, match="fields"):
        check_pr_description.check(make_body(), ["docs/a.md"], TEMPLATE, policy)


def change_body(evidence=True):
    body = make_body(class_lines="* [x] **Test Change:** gate coverage.")
    if evidence:
        body += "* **Requirement or contract:** REQ-01 exact head.\n* **Related tests:** tests/test_gate.py\n"
    return body


def test_test_change_accepts_test_only_and_configured_paths():
    policy = {
        "test_prefixes": ["test/"],
        "test_files": ["checks/test_gates.py"],
        "code_prefixes": ["src/"],
        "code_files": [],
    }
    paths = ("tests/test_gate.py", "test/gate.test.js", "checks/test_gates.py")
    assert check_pr_description.check(change_body(), paths, TEMPLATE, policy) == []


def test_test_change_rejects_empty_or_mixed_paths_and_other_class():
    for paths in ((), ("tests/test_gate.py", "src/main.js"), ("public/test.js",)):
        assert (
            "Test Change must stand alone and change only test paths."
            in check_pr_description.check(change_body(), paths, TEMPLATE)
        )
    assert (
        "Test Change must stand alone and change only test paths."
        in check_pr_description.check(
            change_body().replace(
                "## Review questions",
                "* [x] **Refactor:** mixed.\n\n## Review questions",
            ),
            ("tests/test_gate.py",),
            TEMPLATE,
        )
    )


def test_test_change_requires_both_specific_answers():
    errors = check_pr_description.check(
        change_body(False), ("tests/test_gate.py",), TEMPLATE
    )
    assert errors == [
        "Name the requirement or contract for Test Change.",
        "Name the related tests for Test Change.",
    ]
    assert check_pr_description.check(
        change_body().replace("REQ-01 exact head.", "N/A"),
        ("tests/test_gate.py",),
        TEMPLATE,
    )


def test_previous_prompt_remains_invalid():
    body = make_body().replace(
        "no, callers see the same responses.",
        "Does this change what visitors see or do? If so, which tests changed in the same commit?",
    )
    assert "Replace the Behavior prompt with an answer." in check(body)


@pytest.mark.parametrize(
    "line",
    [
        "\U0001F916 Generated with [A Tool](https://tool.example/code)",
        "---\n\n_Generated by [A Tool](https://tool.example/code)_",
        "Generated\u00a0with A Tool",
        "Made by a tool",
        "Co-Authored-By: Helper, helper@example.com",
        "Thanks to my co-author by the way, co authored by Sam.",
        "Signed-off-by: Someone",
        "**Reviewed by:** a tool",
        "Reach the bot at 12345+bot@users.noreply.github.com",
    ],
)
def test_credit_line_rejected(line):
    errors = check(make_body(what="Adds the thing.\n\n" + line))
    assert len(errors) == 1
    assert errors[0].startswith("Remove the credit line: ")


def test_credit_line_in_review_answer_rejected():
    body = make_body() + "\n\U0001F916 Generated with [A Tool](https://tool.example)\n"
    assert check(body) == [
        "Remove the credit line: "
        "\U0001F916 Generated with [A Tool](https://tool.example)"
    ]


@pytest.mark.parametrize(
    "what",
    [
        "Refuses `Co-authored-by:` lines and `noreply@github.com` committers.",
        "Adds a check for co-author lines and tool footers.",
        "Built the site with the existing pipeline.",
        "Generates the report by date.",
        "Hidden note. <!-- Generated with A Tool -->",
    ],
)
def test_prose_about_credit_passes(what):
    assert check(make_body(what=what)) == []


def test_a_code_file_name_that_starts_another_test_file_is_not_an_overlap():
    policy = {
        "test_prefixes": [],
        "test_files": ["index.js.snap"],
        "code_prefixes": [],
        "code_files": ["index.js"],
    }
    paths = ("index.js.snap",)
    assert check_pr_description.check(change_body(), paths, TEMPLATE, policy) == []


def test_test_change_refuses_workflows_even_without_a_policy():
    paths = ("tests/test_gate.py", ".github/workflows/test.yml")
    assert check_pr_description.check(change_body(), paths, TEMPLATE)


@pytest.mark.parametrize("policy", [None, CODE_POLICY])
@pytest.mark.parametrize(
    "workflow", [".github/workflows/pr-title.yml", ".github/workflows/new.yml"]
)
def test_no_class_needed_refuses_an_unlisted_workflow(policy, workflow):
    body = make_body(class_lines="* [x] **No Class Needed:** workflow only.")
    errors = check_pr_description.check(body, [workflow], TEMPLATE, policy)
    assert any("No Class Needed" in error for error in errors)


@pytest.mark.parametrize("policy", [None, CODE_POLICY])
@pytest.mark.parametrize(
    "path",
    [
        ".github/description-policy.json",
        ".github/repository-owners.json",
        ".github/pull_request_template.md",
        ".github/scripts/run_check.py",
    ],
)
def test_no_class_needed_refuses_the_gate_files(policy, path):
    body = make_body(class_lines="* [x] **No Class Needed:** policy only.")
    errors = check_pr_description.check(body, [path], TEMPLATE, policy)
    assert any("No Class Needed" in error for error in errors)


@pytest.mark.parametrize("policy", [None, CODE_POLICY])
def test_test_change_refuses_the_description_policy(policy):
    tests_only = check_pr_description.check(
        change_body(), ["tests/test_gate.py"], TEMPLATE, policy
    )
    paths = ("tests/test_gate.py", ".github/description-policy.json")
    assert not tests_only
    assert check_pr_description.check(change_body(), paths, TEMPLATE, policy)

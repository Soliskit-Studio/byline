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


def test_no_class_needed_requires_class_for_both_shared_paths():
    body = make_body(class_lines="* [x] **No Class Needed:** docs only.")
    for path in ("public/page.html", "tests/test_gate.py"):
        errors = check_pr_description.check(body, [path], TEMPLATE)
        assert any(path in error for error in errors)
    assert check_pr_description.check(body, ["docs/notes.md"], TEMPLATE) == []


def change_body(evidence=True):
    body = make_body(class_lines="* [x] **Test Change:** gate coverage.")
    if evidence:
        body += "* **Requirement or contract:** REQ-01 exact head.\n* **Related tests:** tests/test_gate.py\n"
    return body


def test_test_change_accepts_test_only_and_configured_paths():
    policy = {
        "test_prefixes": ["test/"],
        "test_files": [".github/scripts/test_gates.py"],
    }
    paths = ("tests/test_gate.py", "test/gate.test.js", ".github/scripts/test_gates.py")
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

import pytest

import run_check
from conftest import TEMPLATE, FakeApi, make_body, make_pr

REPO = "o/r"
HEAD = "a" * 40


def desc_api(pr=None, files=None):
    pr = pr if pr is not None else make_pr(head=HEAD, body=make_body())
    if files is None:
        files = [{"filename": "src/app.js"}]
    return FakeApi(
        [
            ("GET", "/files?", files),
            (
                "GET",
                "/pulls?state=open",
                [{"number": pr["number"], "head": {"sha": pr["head"]["sha"]}}],
            ),
            ("GET", "/pulls/" + str(pr["number"]), pr),
            ("POST", "/statuses/", {"ok": True}),
        ]
    )


def test_valid_description_posts_pending_then_success():
    api = desc_api()
    errors = run_check.run(api, REPO, 5, TEMPLATE, HEAD)
    assert errors == []
    posts = api.statuses()
    assert [payload["state"] for _, payload in posts] == ["pending", "success"]
    assert all(path == "/repos/o/r/statuses/" + HEAD for path, _ in posts)


def test_invalid_description_posts_failure():
    pr = make_pr(head=HEAD, body=make_body(what=""))
    api = desc_api(pr=pr)
    errors = run_check.run(api, REPO, 5, TEMPLATE, HEAD)
    assert errors
    assert api.statuses()[-1][1]["state"] == "failure"


def test_changed_file_count_mismatch_posts_error():
    pr = make_pr(head=HEAD, body=make_body(), changed_files=2)
    api = desc_api(pr=pr)
    with pytest.raises(ValueError, match="Incomplete or drifting"):
        run_check.run(api, REPO, 5, TEMPLATE, HEAD)
    assert api.statuses()[-1][1]["state"] == "error"


def test_pr_changed_during_read_posts_error():
    pr = make_pr(head=HEAD, body=make_body())
    changed = dict(pr, body=make_body(what="Different."))
    versions = iter([pr, pr, pr, pr, pr, changed, changed])

    def changing(api):
        return next(versions)

    api = FakeApi(
        [
            ("GET", "/files?", [{"filename": "src/app.js"}]),
            ("GET", "/pulls?state=open", [{"number": 5, "head": {"sha": HEAD}}]),
            ("GET", "/pulls/5", changing),
            ("POST", "/statuses/", {"ok": True}),
        ]
    )
    with pytest.raises(ValueError, match="changed"):
        run_check.run(api, REPO, 5, TEMPLATE, HEAD)
    assert api.statuses()[-1][1]["state"] == "error"


def test_recovery_posts_to_expected_sha():
    expected = "c" * 40
    pr = make_pr(head=expected, body=make_body())
    api = desc_api(pr=pr)
    errors = run_check.run(api, REPO, 5, TEMPLATE, "b" * 40, expected_sha=expected)
    assert errors == []
    posts = api.statuses()
    assert posts
    assert all(path == "/repos/o/r/statuses/" + expected for path, _ in posts)


def test_recovery_head_mismatch_posts_error_to_expected():
    expected = "c" * 40
    api = desc_api()
    with pytest.raises(ValueError, match="differs from the expected commit"):
        run_check.run(api, REPO, 5, TEMPLATE, "b" * 40, expected_sha=expected)
    posts = api.statuses()
    assert posts[0][0].endswith("/statuses/" + expected)
    assert posts[0][1]["state"] == "pending"
    assert posts[-1][1]["state"] == "error"


def test_rename_out_of_guarded_folder_still_requires_class():
    pr = make_pr(
        head=HEAD, body=make_body(class_lines="* [x] **No Class Needed:** docs only.")
    )
    api = desc_api(
        pr=pr,
        files=[
            {
                "filename": "docs/file.md",
                "previous_filename": "public/file.md",
                "status": "renamed",
            }
        ],
    )
    policy = {
        "test_prefixes": [],
        "test_files": [],
        "code_prefixes": ["public/"],
        "code_files": [],
    }
    errors = run_check.run(api, REPO, 5, TEMPLATE, HEAD, policy=policy)
    assert any("public/file.md" in error for error in errors)
    assert api.statuses()[-1][1]["state"] == "failure"


def test_rename_incomplete_path_fails_closed():
    api = desc_api(files=[{"filename": "tests/test_gate.py", "status": "renamed"}])
    with pytest.raises(ValueError, match="original path"):
        run_check.run(api, REPO, 5, TEMPLATE, HEAD)
    assert api.statuses()[-1][1]["state"] == "error"


def test_old_event_never_publishes_a_decision_to_new_head():
    new = "c" * 40
    api = desc_api(pr=make_pr(head=new, body=make_body()))
    with pytest.raises(ValueError, match="changed during read"):
        run_check.run(api, REPO, 5, TEMPLATE, HEAD)
    assert [p["state"] for _, p in api.statuses()] == ["pending", "error"]
    assert all(path.endswith("/" + HEAD) for path, _ in api.statuses())

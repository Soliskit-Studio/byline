import pytest
import run_title_check
from conftest import FakeApi, make_pr

REPO = "o/r"
HEAD = "a" * 40


def title_api(pr=None, open_prs=None):
    pr = pr if pr is not None else make_pr(head=HEAD)
    if open_prs is None:
        open_prs = [{"number": pr["number"], "head": {"sha": HEAD}}]
    return FakeApi(
        [
            ("GET", "/pulls?state=open", open_prs),
            ("GET", "/pulls/" + str(pr["number"]), pr),
            ("POST", "/statuses/", {"ok": True}),
        ]
    )


def test_good_title_posts_success():
    api = title_api()
    errors = run_title_check.run(api, REPO, 5, HEAD)
    assert errors == []
    posts = api.statuses()
    assert len(posts) == 1
    path, payload = posts[0]
    assert path == "/repos/o/r/statuses/" + HEAD
    assert payload["state"] == "success"
    assert payload["context"] == "PR title"


def test_bad_title_posts_failure_and_returns_errors():
    api = title_api(pr=make_pr(head=HEAD, title="[CI] Fix"))
    errors = run_title_check.run(api, REPO, 5, HEAD)
    assert errors
    assert api.statuses()[0][1]["state"] == "failure"


def test_closed_pr_posts_error_and_raises():
    api = title_api(pr=make_pr(head=HEAD, state="closed"))
    with pytest.raises(ValueError, match="not open"):
        run_title_check.run(api, REPO, 5, HEAD)
    assert api.statuses()[0][1]["state"] == "error"


def test_non_main_base_posts_error_and_raises():
    api = title_api(pr=make_pr(head=HEAD, base_ref="develop"))
    with pytest.raises(ValueError, match="main branch"):
        run_title_check.run(api, REPO, 5, HEAD)
    assert api.statuses()[0][1]["state"] == "error"


def test_shared_head_posts_error_and_raises():
    open_prs = [
        {"number": 5, "head": {"sha": HEAD}},
        {"number": 9, "head": {"sha": HEAD}},
    ]
    api = title_api(open_prs=open_prs)
    with pytest.raises(ValueError, match="shared"):
        run_title_check.run(api, REPO, 5, HEAD)
    assert api.statuses()[0][1]["state"] == "error"


def test_event_sha_mismatch_posts_error_and_raises():
    api = title_api()
    event_sha = "b" * 40
    with pytest.raises(ValueError, match="differs from the event"):
        run_title_check.run(api, REPO, 5, event_sha)
    path, payload = api.statuses()[0]
    assert path.endswith("/statuses/" + event_sha)
    assert payload["state"] == "error"


def test_pr_changed_during_read_posts_error_and_raises():
    pr = make_pr(head=HEAD)
    changed = dict(pr, title="Sneaky")
    versions = iter([pr, pr, changed, changed])

    def changing(api):
        return next(versions)

    api = FakeApi(
        [
            ("GET", "/pulls?state=open", [{"number": 5, "head": {"sha": HEAD}}]),
            ("GET", "/pulls/5", changing),
            ("POST", "/statuses/", {"ok": True}),
        ]
    )
    with pytest.raises(ValueError, match="changed"):
        run_title_check.run(api, REPO, 5, HEAD)
    assert api.statuses()[0][1]["state"] == "error"

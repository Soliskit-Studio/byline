import io
import json
import re
import runpy
import textwrap
import urllib.request
from pathlib import Path

import pytest
from conftest import ROOT

HEAD = "a" * 40
BASE = "b" * 40


@pytest.mark.parametrize("workflow", ["pr-description.yml", "pr-metadata-recovery.yml"])
@pytest.mark.parametrize("load_fails", [False, True])
def test_workflow_posts_early_status_and_loads_only_trusted_main(
    workflow, load_fails, tmp_path, monkeypatch
):
    content = (ROOT / ".github" / "workflows" / workflow).read_text()
    (script,) = [
        script
        for script in re.findall(
            r"python3 - <<'PY'\n(.*?)\n\s*PY\n", content, re.DOTALL
        )
        if "'context': 'PR description'" in script
    ]
    script = textwrap.dedent(script)
    load_script = runpy.run_path
    monkeypatch.chdir(tmp_path)
    script_path = Path("workflow_fixture.py")
    script_path.write_text(script)
    monkeypatch.setenv("GH_TOKEN", "offline-test")
    monkeypatch.setenv("GITHUB_REPOSITORY", "Soliskit-Studio/byline")
    monkeypatch.setenv("GITHUB_EVENT_PATH", "event.json")
    monkeypatch.setenv("INPUT_PR_NUMBER", "5")
    monkeypatch.setenv("INPUT_EXPECTED_HEAD", HEAD)
    Path("event.json").write_text(
        json.dumps({"pull_request": {"head": {"sha": HEAD}, "base": {"ref": "main"}}})
    )
    calls = []

    def urlopen(request, *, timeout):
        url = request.full_url
        if request.data:
            assert url.endswith("/statuses/" + HEAD)
            calls.append(json.loads(request.data)["state"])
            return io.BytesIO(b"{}")
        if url.endswith("/git/ref/heads/main"):
            calls.append("read-main")
            return io.BytesIO(json.dumps({"object": {"sha": BASE}}).encode())
        path, _, ref = url.split("/contents/", 1)[1].partition("?ref=")
        assert ref == BASE
        calls.append(path)
        if load_fails:
            raise OSError("trusted package unavailable")
        return io.BytesIO((ROOT / path).read_bytes())

    def run_checker(filename):
        assert filename == "run_check.py"
        calls.append("run-checker")
        return {"main": lambda: 0}

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(runpy, "run_path", run_checker)
    if load_fails:
        with pytest.raises(OSError, match="trusted package unavailable"):
            load_script(str(script_path), run_name="__main__")
        assert calls[-1] == "error"
        assert "run-checker" not in calls
    else:
        with pytest.raises(SystemExit) as result:
            load_script(str(script_path), run_name="__main__")
        assert result.value.code == 0
        assert calls[-1] == "run-checker"
        assert ".github/description-policy.json" in calls
    assert calls[:2] == ["pending", "read-main"]


def title_scripts():
    scripts = []
    for workflow in ("pr-title.yml", "pr-metadata-recovery.yml"):
        content = (ROOT / ".github" / "workflows" / workflow).read_text()
        for script in re.findall(
            r"python3 - <<'PY'\n(.*?)\n\s*PY\n", content, re.DOTALL
        ):
            if "'context': 'PR title'" in script:
                scripts.append(script)
    return scripts


def test_title_check_runs_on_events_and_in_recovery():
    scripts = title_scripts()
    assert len(scripts) == 2
    for script in scripts:
        assert "runpy.run_path('run_title_check.py')" in script
        assert "'.github/scripts/check_pr_title.py': 'check_pr_title.py'" in script

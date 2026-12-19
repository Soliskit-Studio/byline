"""The shared Byline workflow that the other repositories call. A pull request
may change a caller only to the exact caller this workflow builds, with a new
pin, so the builder, the pin pattern and the documented caller must agree.
"""

import ast
import re
import textwrap

from conftest import ROOT

WORKFLOW = ROOT / ".github" / "workflows" / "verify-bylines.yml"
PIN = "0123456789abcdef0123456789abcdef01234567"


def step_scripts():
    text = WORKFLOW.read_text(encoding="utf-8")
    return [
        textwrap.dedent(block)
        for block in re.findall(r"run: \|\n(.*?)(?=\n      - name:|\Z)", text, re.S)
    ]


def verify_script_namespace(owner="Soliskit-Studio"):
    tree = ast.parse(step_scripts()[0])
    wanted = [
        node
        for node in tree.body
        if (isinstance(node, ast.FunctionDef) and node.name == "caller_workflow")
        or (
            isinstance(node, ast.Assign)
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id in {"CALLER_PATH", "SHARED_WORKFLOW_PATH"}
        )
    ]
    namespace = {"owner": owner}
    exec(
        compile(ast.Module(body=wanted, type_ignores=[]), str(WORKFLOW), "exec"),
        namespace,
    )
    return namespace


def test_workflow_is_called_with_a_required_identity():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert re.search(
        r"on:\n  workflow_call:\n    inputs:\n      identity:\n.*?required: true\n\s+type: string\n",
        text,
        re.S,
    )
    assert "BYLINE_IDENTITY: ${{ inputs.identity }}" in text


def test_scripts_hold_no_expression_for_actions_to_fill_in():
    for script in step_scripts():
        assert "${{" not in script


def test_the_check_keeps_its_required_name():
    script = step_scripts()[0]
    assert 'CHECK_NAME = "Byline"' in script
    assert 'check_run["name"] == "Byline"' in step_scripts()[1]


def test_caller_calls_this_workflow_at_the_pin_with_the_variable():
    namespace = verify_script_namespace()
    assert namespace["SHARED_WORKFLOW_PATH"] == ".github/workflows/verify-bylines.yml"
    assert namespace["CALLER_PATH"] == ".github/workflows/byline.yml"
    caller = namespace["caller_workflow"](PIN).decode()
    assert (
        "    uses: Soliskit-Studio/byline/.github/workflows/verify-bylines.yml@"
        + PIN
        + "\n"
        in caller
    )
    assert caller.endswith("      identity: ${{ vars.BYLINE_IDENTITY }}\n")
    assert "  pull_request_target:\n    branches: [main]\n" in caller
    assert "permissions:\n  contents: read\n  checks: write\n" in caller


def pin_pattern():
    patterns = [
        node.value
        for node in ast.walk(ast.parse(step_scripts()[0]))
        if isinstance(node, ast.Constant)
        and isinstance(node.value, bytes)
        and node.value.startswith(rb"/byline/")
    ]
    assert len(patterns) == 1
    return patterns[0]


def test_pin_pattern_reads_the_pin_back_from_the_caller():
    caller = verify_script_namespace()["caller_workflow"](PIN)
    match = re.search(pin_pattern(), caller)
    assert match and match[1].decode() == PIN
    assert re.search(pin_pattern(), caller.replace(PIN.encode(), b"main")) is None


HEAD = "1" * 40
BASE = "2" * 40
BYLINE_TIP = "3" * 40


def complete_check_namespace(tmp_path, monkeypatch):
    """complete_check and the module-level names it reads, with the GitHub API faked."""
    tree = ast.parse(step_scripts()[0])
    wanted = [
        node
        for node in tree.body
        if (isinstance(node, ast.FunctionDef) and node.name == "complete_check")
        or (
            isinstance(node, ast.Assign)
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == "byline_tip"
        )
    ]
    sent = []

    def request_check_runs(method, path, payload):
        sent.append(payload)
        return {
            "head_sha": HEAD,
            "app": {"id": 15368},
            "conclusion": payload["conclusion"],
        }

    def require(condition, reason):
        assert condition, reason

    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "output"))
    namespace = {
        "head": HEAD,
        "base": BASE,
        "check_run_id": 1,
        "request_check_runs": request_check_runs,
        "require": require,
        "os": __import__("os"),
        "time": __import__("time"),
    }
    exec(
        compile(ast.Module(body=wanted, type_ignores=[]), str(WORKFLOW), "exec"),
        namespace,
    )
    return namespace, sent


def test_check_summary_records_the_byline_commit_that_decided(tmp_path, monkeypatch):
    namespace, sent = complete_check_namespace(tmp_path, monkeypatch)
    namespace["byline_tip"] = BYLINE_TIP
    namespace["complete_check"]("success")
    summary = sent[0]["output"]["summary"]
    assert summary == "head=" + HEAD + " base=" + BASE + " byline=" + BYLINE_TIP


def test_check_summary_says_none_when_stopped_before_the_byline_clone(
    tmp_path, monkeypatch
):
    namespace, sent = complete_check_namespace(tmp_path, monkeypatch)
    namespace["complete_check"]("failure")
    assert sent[0]["output"]["summary"].endswith(" byline=none")


def test_the_byline_tip_is_set_where_the_summary_can_read_it():
    # Inside a function, the clone's tip would never reach complete_check
    tree = ast.parse(step_scripts()[0])
    functions = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)]
    nested = {
        id(inner)
        for function in functions
        for inner in ast.walk(function)
        if isinstance(inner, ast.Assign)
    }
    assignments = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "byline_tip" for t in node.targets)
    ]
    assert len(assignments) == 2
    assert not any(id(node) in nested for node in assignments)


def test_runs_for_one_pull_request_wait_for_each_other():
    text = WORKFLOW.read_text(encoding="utf-8")
    job = text.split("\n  verify-bylines:\n", 1)[1].split("\n    steps:\n", 1)[0]
    assert (
        "\n    concurrency:\n"
        "      group: byline-${{ github.event.pull_request.number }}\n"
        "      cancel-in-progress: false\n"
    ) in job + "\n"
    assert text.count("concurrency:") == 1


def test_caller_pin_and_description_source_commit_must_match():
    namespace_script = step_scripts()[0]
    assert 'POLICY_PATH = ".github/description-policy.json"' in namespace_script
    assert "head_pin = re.search(PIN_PATTERN, head_caller)" in namespace_script
    assert 'run_git("show", head + ":" + POLICY_PATH)' in namespace_script
    assert (
        'head_policy.get("source_commit") == head_pin[1].decode()' in namespace_script
    )


def test_a_changed_pin_must_come_after_the_current_pin():
    script = step_scripts()[0]
    changed = script.split("if head_caller != base_caller:", 1)[1]
    changed = changed.split("head_pin = re.search", 1)[0]
    assert "base_pin = re.search(PIN_PATTERN, base_caller)" in changed
    ancestry = changed.index('"--is-ancestor",\n')
    older = changed.index("base_pin[1].decode(),\n", ancestry)
    assert changed.index("pin,\n", older) > older
    assert "the new pin must come after the current pin" in changed

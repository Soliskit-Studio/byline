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
    exec(compile(ast.Module(body=wanted, type_ignores=[]), str(WORKFLOW), "exec"), namespace)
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
    assert "    uses: Soliskit-Studio/byline/.github/workflows/verify-bylines.yml@" + PIN + "\n" in caller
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

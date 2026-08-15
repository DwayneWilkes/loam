"""Task 6.1 — gate framework: report, exit semantics, not_runnable-is-FAIL.

Acceptance: prerun-gates/Gate command/Missing prerequisite is a failure, not a skip.
"""

import json

from loam import gates


def passing_gate(ctx):
    return gates.GateResult(name="alpha", passed=True, detail="fine")


def failing_gate(ctx):
    return gates.GateResult(name="beta", passed=False, detail="broke",
                            reason="broke_reason")


def not_runnable_gate(ctx):
    raise gates.NotRunnable("pilot results missing")


def test_one_failure_fails_the_run(tmp_path):
    report = gates.run_gates(
        [passing_gate, passing_gate, failing_gate], ctx={},
        report_path=tmp_path / "report.json")
    assert report.passed is False
    assert report.exit_code != 0
    data = json.loads((tmp_path / "report.json").read_text())
    beta = [g for g in data["gates"] if g["name"] == "beta"][0]
    assert beta["passed"] is False and beta["reason"] == "broke_reason"


def test_not_runnable_is_fail_never_skip(tmp_path):
    report = gates.run_gates(
        [passing_gate, not_runnable_gate], ctx={},
        report_path=tmp_path / "report.json")
    assert report.passed is False
    data = json.loads((tmp_path / "report.json").read_text())
    nr = data["gates"][1]
    assert nr["passed"] is False
    assert nr["reason"] == "not_runnable"
    assert "pilot results missing" in nr["detail"]
    assert "skipped" not in json.dumps(data)


def test_all_pass_exit_zero(tmp_path):
    report = gates.run_gates([passing_gate], ctx={},
                             report_path=tmp_path / "report.json")
    assert report.passed is True and report.exit_code == 0

# Scenarios covered: Any failure fails the command

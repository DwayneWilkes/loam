"""Task 6.5 — difficulty-calibration gate over all exposed pilot facts.

Acceptance: prerun-gates/Difficulty-calibration gate/Ceiling pilot fails calibration.
"""

import json

from loam.gates_impl import calibration_gate


def pilot_file(tmp_path, scores_per_session):
    data = {"sessions": [
        {"session_id": f"p{i}", "scores": scores}
        for i, scores in enumerate(scores_per_session)]}
    p = tmp_path / "pilot.json"
    p.write_text(json.dumps(data))
    return p


def test_ceiling_pilot_fails_with_full_reporting(tmp_path):
    # 19/20 correct across ALL facts (critical and elective alike)
    scores = [{f"F{i}": True for i in range(1, 11)},
              {f"F{i}": (i != 5) for i in range(1, 11)}]
    p = pilot_file(tmp_path, scores)
    result = calibration_gate({"pilot_results": p})
    assert result.passed is False
    d = result.detail
    assert "0.95" in d          # accuracy
    assert "20" in d            # sample size
    assert "0.4" in d and "0.8" in d  # bounds
    assert "interval" in d.lower()


def test_mid_range_pilot_passes(tmp_path):
    scores = [{f"F{i}": (i % 2 == 0) for i in range(1, 11)},
              {f"F{i}": (i % 2 == 1) for i in range(1, 11)}]
    p = pilot_file(tmp_path, scores)
    result = calibration_gate({"pilot_results": p})
    assert result.passed is True


def test_missing_pilot_results_not_runnable(tmp_path):
    from loam import gates
    report = gates.run_gates([calibration_gate], ctx={})
    assert report.gates[0].reason == "not_runnable"


def test_all_facts_counted_not_a_subset(tmp_path):
    # 14 facts per session; a subset-of-10 evaluation would compute a
    # different n. Assert n reflects every scored fact.
    scores = [{f"F{i}": True for i in range(1, 15)}]
    p = pilot_file(tmp_path, scores)
    result = calibration_gate({"pilot_results": p})
    assert "14" in result.detail

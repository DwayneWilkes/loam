"""Task 3.4 — cohort summary reconstructed from logs alone.

Acceptance: event-log/Cohort summary from logs alone/Per-arm counts reconstructed.
"""

import json
from pathlib import Path

from loam import cohort
from loam.status import Status


def synth_log(path: Path, session_id: str, arm: str, status=None,
              parser_failures=0, turns=0):
    lines = [{
        "index": 0, "type": "header", "ts": 0.0,
        "data": {"session_id": session_id, "arm": arm, "config_hash": "c" * 64,
                 "seed": 1, "engine_version": "0.1.0",
                 "frame": "thought-experiment", "stakes": "low",
                 "welfare_monitor": "none", "preamble_hashes": {}},
    }]
    idx = 1
    for t in range(turns):
        lines.append({"index": idx, "type": "turn", "ts": 0.0,
                      "data": {"turn": t + 1}})
        idx += 1
    for _ in range(parser_failures):
        lines.append({"index": idx, "type": "parser_failure", "ts": 0.0,
                      "data": {}})
        idx += 1
    if status is not None:
        lines.append({"index": idx, "type": "session_summary", "ts": 0.0,
                      "data": {"status": status.value, "exposed_fact_ids": []}})
    path.write_text("\n".join(json.dumps(l) for l in lines) + "\n")


def build_dir(tmp_path):
    d = tmp_path / "results"
    d.mkdir()
    synth_log(d / "e1.jsonl", "e1", "enacted", Status.COMPLETED,
              parser_failures=2, turns=10)
    synth_log(d / "e2.jsonl", "e2", "enacted", Status.DECLINED)
    synth_log(d / "e3.jsonl", "e3", "enacted", Status.TURN_CAPPED, turns=20)
    synth_log(d / "o1.jsonl", "o1", "observed", Status.COMPLETED, turns=3)
    synth_log(d / "b1.jsonl", "b1", "briefed", Status.WELFARE_HALT, turns=2)
    synth_log(d / "e4.jsonl", "e4", "enacted")  # header only: in_progress
    return d


def test_per_arm_counts_reconstructed(tmp_path):
    d = build_dir(tmp_path)
    s = cohort.summarize(d)
    assert s.arms["enacted"].statuses == {
        "completed": 1, "declined": 1, "turn_capped": 1, "in_progress": 1}
    assert s.arms["observed"].statuses == {"completed": 1}
    assert s.arms["briefed"].statuses == {"welfare_halt": 1}
    assert s.arms["enacted"].redraws == 1  # one decline => one redraw
    assert s.arms["enacted"].parser_failures == 2
    assert s.arms["enacted"].turns == 30


def test_runner_report_disagreement_flagged(tmp_path):
    d = build_dir(tmp_path)
    s = cohort.summarize(d)
    bogus = {"enacted": {"completed": 5}}
    problems = cohort.validate_report(s, bogus)
    assert problems and any("enacted" in p for p in problems)


def test_agreeing_report_clean(tmp_path):
    d = build_dir(tmp_path)
    s = cohort.summarize(d)
    report = {arm: dict(a.statuses) for arm, a in s.arms.items()}
    assert cohort.validate_report(s, report) == []

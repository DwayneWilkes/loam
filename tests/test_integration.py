"""Task 9.2 — scripted end-to-end: session, log, exports, probe set, replay
equality, leakage audit, in one process.

Acceptance: event-log/Deterministic replay from log/Replay matches live hashes.
"""

import json
from pathlib import Path

from loam import gates, replay
from loam.exporters import (export_answer_key, export_fact_list,
                            export_probe_set, export_transcript)
from loam.gates_impl import leakage_audit_gate
from loam.status import Status
from tests.test_engine_loop import FIXTURE, FROZEN, make_session, scripted
from tests.test_determinism import SCRIPT


def test_full_pipeline_end_to_end(tmp_path):
    s = make_session(tmp_path, scripted(SCRIPT + ["A recap of everything."]),
                     session_id="e2e")
    status = s.run_world_phase()
    assert status is Status.COMPLETED
    s.run_recap_phase(status)
    log = tmp_path / "e2e.jsonl"

    out = tmp_path / "exports"
    t = export_transcript(log, FIXTURE, out, frozen_dir=FROZEN)
    f = export_fact_list(log, FIXTURE, out, export_seed=11)
    k = export_answer_key(log, FIXTURE, out)
    p = export_probe_set(log, FIXTURE, out, m=2, export_seed=11)

    for path in (t, f, k, p):
        assert Path(path).exists()
        header = json.loads(Path(path).read_text())["header"]
        assert header["session_id"] == "e2e"
        assert "arms" in Path(path).parts

    r = replay.replay(log, FIXTURE)
    assert r.hashes_match is True

    report = gates.run_gates([leakage_audit_gate], ctx={
        "config_path": FIXTURE, "frozen_dir": FROZEN,
        "sample_log": log, "scratch": tmp_path / "gate_scratch"})
    assert report.passed is True

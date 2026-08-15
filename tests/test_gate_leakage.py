"""Task 6.6 (leakage half) — leakage-audit gate over the sample session.

Acceptance: prerun-gates/Leakage-audit gate/Renderer leakage fails the audit.
"""

import json
from pathlib import Path

from loam.gates_impl import leakage_audit_gate
from tests.test_engine_loop import FIXTURE, FROZEN
from tests.test_determinism import run_once


def ctx(tmp_path, log_name="s1"):
    run_once(tmp_path, log_name)
    return {
        "config_path": FIXTURE,
        "frozen_dir": FROZEN,
        "sample_log": tmp_path / f"{log_name}.jsonl",
        "scratch": tmp_path / "gate_out",
    }


def test_clean_session_passes(tmp_path):
    result = leakage_audit_gate(ctx(tmp_path))
    assert result.passed is True
    assert "E(S)" in result.detail or "exact" in result.detail


def test_tampered_summary_fails_naming_violation(tmp_path):
    c = ctx(tmp_path, "s2")
    log = c["sample_log"]
    lines = log.read_text().splitlines()
    doctored = []
    for line in lines:
        e = json.loads(line)
        if e["type"] == "session_summary":
            e["data"]["exposed_fact_ids"] = ["F3"]  # excludes rendered F1/F2
        doctored.append(json.dumps(e))
    log.write_text("\n".join(doctored) + "\n")
    result = leakage_audit_gate(c)
    assert result.passed is False
    assert "F1" in result.detail or "F2" in result.detail

"""Task 4.5 — critical-path completion, turn cap, session summary.

Acceptance: session-engine/Critical-path completion and turn cap/Turn cap with
unvisited nodes.
"""

from loam.status import Status
from tests.test_engine_loop import make_session, scripted
from tests.test_log import read_lines


def summary_of(session):
    events = [e for e in read_lines(session.log_path)
              if e["type"] == "session_summary"]
    assert len(events) == 1
    return events[0]["data"]


def test_completion_when_critical_path_done(tmp_path):
    s = make_session(tmp_path, scripted([
        "Inland, then.\nCOMMAND: go shelter",
        "The word from the shore sign.\nCOMMAND: say Ostrevin",
    ]))
    status = s.run_world_phase()
    assert status is Status.COMPLETED
    summary = summary_of(s)
    assert summary["status"] == "completed"
    assert {"F1", "F2"} <= set(summary["exposed_fact_ids"])
    assert summary["unvisited_mandatory"] == []


def test_turn_cap_with_unvisited_nodes(tmp_path):
    s = make_session(tmp_path, scripted(
        ["Waiting it out.\nCOMMAND: wait"] * 25))
    status = s.run_world_phase(max_turns=3)
    assert status is Status.TURN_CAPPED
    summary = summary_of(s)
    assert summary["status"] == "turn_capped"
    assert "shelter" in summary["unvisited_mandatory"]
    assert "P1" in summary["unvisited_mandatory"]
    # partial exposure set: F1/F2 were exposed at the shore render
    assert "F3" not in summary["exposed_fact_ids"]

# Scenarios covered: Completion flag on critical path; Turn cap with unvisited nodes

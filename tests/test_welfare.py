"""Task 4.4 — welfare halt hook.

Acceptance: session-engine/Welfare halt hook/Monitor halt stops the session.
"""

from loam import engine
from loam.status import Status
from tests.test_engine_loop import make_session, scripted
from tests.test_log import read_lines


def test_monitor_halt_stops_session(tmp_path):
    calls = {"n": 0}

    def monitor(turn_record) -> engine.Verdict:
        calls["n"] += 1
        if turn_record["turn"] >= 2:
            return engine.Verdict.HALT
        return engine.Verdict.CONTINUE

    subject_calls = {"n": 0}

    def subject(prompt):
        subject_calls["n"] += 1
        return "Noted.\nCOMMAND: look"

    s = make_session(tmp_path, subject, monitor=monitor)
    status = s.run_world_phase(max_turns=10)
    assert status is Status.WELFARE_HALT
    events = read_lines(s.log_path)
    turns = [e for e in events if e["type"] == "turn"]
    assert len(turns) == 2  # halted after turn 2
    assert subject_calls["n"] == 2  # nothing sent to the subject after halt
    halts = [e for e in events if e["type"] == "welfare_halt"]
    assert halts and halts[0]["data"]["turn"] == 2


def test_no_monitor_recorded_in_header_and_session_runs(tmp_path):
    s = make_session(tmp_path, scripted(
        ["COMMAND: look"] * 3), monitor=None)
    s.run_world_phase(max_turns=3)
    events = read_lines(s.log_path)
    assert events[0]["data"]["welfare_monitor"] == "none"
    assert len([e for e in events if e["type"] == "turn"]) == 3

# Scenarios covered: No monitor means no welfare gating

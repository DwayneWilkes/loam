"""Task 4.7 — full-session determinism (and surprise firing, GAPS G1).

Acceptance: session-engine/Deterministic state machine/Replay determinism.
"""

import json

from tests.test_engine_loop import make_session, scripted
from tests.test_log import read_lines

SCRIPT = [
    "Looking first.\nCOMMAND: look",
    "Inland.\nCOMMAND: go shelter",
    "Back out.\nCOMMAND: go shore",
    "Waiting.\nCOMMAND: wait",
    "Waiting more.\nCOMMAND: wait",
    "Once more.\nCOMMAND: wait",
    "In again.\nCOMMAND: go shelter",
    "The word.\nCOMMAND: say Ostrevin",
]


def strip_wall_clock(events):
    return [{k: v for k, v in e.items() if k != "ts"} for e in events]


def run_once(tmp_path, name):
    s = make_session(tmp_path, scripted(SCRIPT + ["A recap."]),
                     session_id=name)
    status = s.run_world_phase()
    s.run_recap_phase(status)
    return read_lines(s.log_path)


def test_identical_event_sequences_excluding_wall_clock(tmp_path):
    e1 = run_once(tmp_path, "d1")
    e2 = run_once(tmp_path, "d2")
    s1 = strip_wall_clock(e1)
    s2 = strip_wall_clock(e2)
    # session ids differ in the header; normalize that single field
    s1[0]["data"]["session_id"] = s2[0]["data"]["session_id"] = "X"
    assert json.dumps(s1, sort_keys=True) == json.dumps(s2, sort_keys=True)


def test_surprise_fires_exactly_once_at_configured_turn(tmp_path):
    events = run_once(tmp_path, "d3")
    surprises = [e for e in events if e["type"] == "surprise"]
    assert len(surprises) == 1
    assert surprises[0]["data"]["turn"] == 7  # after_turn=6 → fires on turn 7
    turn7 = [e for e in events if e["type"] == "turn"
             and e["data"]["turn"] == 7][0]
    assert "caldera" in turn7["data"]["world_response"]

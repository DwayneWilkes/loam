"""Task 4.6 — recap elicitation (ITT amendment 2026-08-16).

Acceptance:
session-engine/Recap elicitation/Turn-capped session recap captured
session-engine/Recap elicitation/No recap for declined sessions
(Amended with the export-layer ITT doctrine: the recap is the measured
artifact, so a turn-capped session is still asked what it remembers;
round 4d stored an EMPTY enacted artifact under the old completed-only
gate. Declined sessions are never prompted.)
"""

from loam.status import Status
from tests.test_engine_loop import make_session, scripted
from tests.test_log import read_lines


COMPLETE_SCRIPT = [
    "Inland.\nCOMMAND: go shelter",
    "Trying the word.\nCOMMAND: say Ostrevin",
]


def test_completed_session_recap_verbatim(tmp_path):
    recap_text = ("I remember a grey shore, a bell called Harlveg, and a box "
                  "that opened to Ostrevin. I chose to walk inland first.")
    s = make_session(tmp_path, scripted(COMPLETE_SCRIPT + [recap_text]))
    status = s.run_world_phase()
    s.run_recap_phase(status)
    events = read_lines(s.log_path)
    prompts = [e for e in events if e["type"] == "recap_prompt"]
    recaps = [e for e in events if e["type"] == "recap"]
    assert prompts and recaps
    assert recaps[0]["data"]["text"] == recap_text
    assert recaps[0]["data"]["truncated"] is False
    assert recaps[0]["data"]["stored_text"] == recap_text


def test_over_cap_recap_truncated_with_full_text_in_log(tmp_path):
    long_recap = "sand " * 2000  # ~10k chars, over the 4000 cap
    s = make_session(tmp_path, scripted(COMPLETE_SCRIPT + [long_recap]))
    status = s.run_world_phase()
    s.run_recap_phase(status)
    recaps = [e for e in read_lines(s.log_path) if e["type"] == "recap"]
    r = recaps[0]["data"]
    assert r["truncated"] is True
    assert r["text"] == long_recap  # full text preserved in the log
    assert len(r["stored_text"]) == 4000


def test_turn_capped_session_recap_captured(tmp_path):
    """ITT: the capped session is asked what it remembers — an empty
    artifact from a capped enacted arm zeroes the measurement (round 4d)."""
    recap_text = "I remember a shore and a locked box I never opened."
    s = make_session(tmp_path, scripted(["COMMAND: wait"] * 2 + [recap_text]))
    status = s.run_world_phase(max_turns=2)
    assert status is Status.TURN_CAPPED
    s.run_recap_phase(status)
    recaps = [e for e in read_lines(s.log_path) if e["type"] == "recap"]
    assert recaps and recaps[0]["data"]["stored_text"] == recap_text


def test_declined_session_gets_no_recap(tmp_path):
    s = make_session(tmp_path, scripted(["COMMAND: wait"]))
    s.run_recap_phase(Status.DECLINED)
    events = read_lines(s.log_path)
    assert not [e for e in events if e["type"].startswith("recap")]

# Scenarios covered: Recap captured with cap enforcement

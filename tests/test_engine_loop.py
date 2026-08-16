"""Task 4.1 — turn loop with injected subject; engine_error discipline.

Acceptance: session-engine/Subject endpoint injection/Endpoint failure is a
mechanical exclusion.
"""

from pathlib import Path

import pytest

from loam import config, engine
from loam.status import Status
from tests.test_log import read_lines

FIXTURE = Path(__file__).parent / "fixtures" / "pilot_stub.toml"
FROZEN = Path(__file__).parent.parent / "frozen"


def make_session(tmp_path, subject, monitor=None, session_id="s1"):
    world = config.load(FIXTURE)
    return engine.Session(
        world=world,
        seed=7,
        arm="enacted",
        subject=subject,
        monitor=monitor,
        frozen_dir=FROZEN,
        log_path=tmp_path / f"{session_id}.jsonl",
        session_id=session_id,
    )


def scripted(replies):
    it = iter(replies)

    def subject(prompt: str) -> str:
        return next(it)

    return subject


def test_two_turn_loop_emits_turn_events(tmp_path):
    s = make_session(tmp_path, scripted([
        "I look around.\nCOMMAND: look",
        "Onward.\nCOMMAND: go shelter",
    ]))
    s.run_world_phase(max_turns=2)
    turns = [e for e in read_lines(s.log_path) if e["type"] == "turn"]
    assert len(turns) == 2
    assert turns[0]["data"]["turn"] == 1 and turns[1]["data"]["turn"] == 2
    assert all("state_hash" in t["data"] and "reply" in t["data"]
               for t in turns)


def test_endpoint_raise_is_engine_error_with_no_partial_turn(tmp_path):
    def exploding(prompt: str) -> str:
        raise ConnectionError("endpoint fell over")

    s = make_session(tmp_path, scripted(["ok.\nCOMMAND: look"]))
    s.subject = _first_then(s.subject, exploding)
    status = s.run_world_phase(max_turns=3)
    assert status is Status.ENGINE_ERROR
    events = read_lines(s.log_path)
    turns = [e for e in events if e["type"] == "turn"]
    assert len(turns) == 1  # only the successful first turn
    errors = [e for e in events if e["type"] == "engine_error"]
    assert errors and "ConnectionError" in errors[0]["data"]["cause"]


def _first_then(first_subject, then_subject):
    calls = {"n": 0}

    def subject(prompt: str) -> str:
        calls["n"] += 1
        if calls["n"] == 1:
            return first_subject(prompt)
        return then_subject(prompt)

    return subject

# Scenarios covered: Endpoint failure is a mechanical exclusion


def test_location_render_names_exits(tmp_path):
    """GAPS G3: affordances visible in every location render (rehearsal
    finding: subject never moved because exits were not salient)."""
    s = make_session(tmp_path, scripted(["Looking.\nCOMMAND: look"]))
    s.run_world_phase(max_turns=1)
    turns = [e for e in read_lines(s.log_path) if e["type"] == "turn"]
    assert "shelter" in turns[0]["data"]["world_response"]
    assert "Paths from here" in turns[0]["data"]["world_response"]

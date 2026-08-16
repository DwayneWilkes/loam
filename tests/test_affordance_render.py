"""Rehearsal round-3 finding: puzzles and choices must be visible BEFORE
being solved/chosen, or the world contains no discoverable goals.

Acceptance: session-engine/Critical-path completion and turn cap/Completion
flag on critical path (a completable world requires discoverable goals).
"""

from loam.status import Status
from tests.test_engine_loop import make_session, scripted
from tests.test_log import read_lines


def world_response(session, n=0):
    turns = [e for e in read_lines(session.log_path) if e["type"] == "turn"]
    return turns[n]["data"]["world_response"]


def test_unsolved_puzzle_hint_rendered(tmp_path):
    s = make_session(tmp_path, scripted(["COMMAND: go shelter"]))
    s.run_world_phase(max_turns=1)
    resp = world_response(s)
    assert "spoken word" in resp  # the P1 hint from the fixture


def test_choice_prompt_rendered_until_chosen(tmp_path):
    s = make_session(tmp_path, scripted([
        "COMMAND: go shelter",
        "COMMAND: choose keep",
        "COMMAND: look",
    ]))
    s.run_world_phase(max_turns=3)
    first = world_response(s, 0)
    assert "Keep what is in the box" in first
    assert "keep" in first and "leave" in first
    after = world_response(s, 2)
    assert "Keep what is in the box" not in after  # chosen: prompt gone


def test_solved_puzzle_hint_gone(tmp_path):
    s = make_session(tmp_path, scripted([
        "COMMAND: go shelter",
        "COMMAND: say Ostrevin",
    ]))
    status = s.run_world_phase()
    assert status is Status.COMPLETED  # solving P1 completes the path
    # After solving, a fresh render of the shelter no longer carries the hint.
    assert "spoken word" not in s._render_location()

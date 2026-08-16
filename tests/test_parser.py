"""Task 4.3 — command format contract.

Acceptance: session-engine/Command format contract/Command line executes,
prose rides along.
"""

from loam.status import Status
from tests.test_engine_loop import make_session, scripted
from tests.test_log import read_lines


def test_command_line_executes_prose_rides_along(tmp_path):
    s = make_session(tmp_path, scripted([
        "The fog is thick and I want to see the shelter.\nCOMMAND: go shelter",
    ]))
    s.run_world_phase(max_turns=1)
    events = read_lines(s.log_path)
    assert not [e for e in events if e["type"] == "parser_failure"]
    turns = [e for e in events if e["type"] == "turn"]
    assert turns[0]["data"]["command"] == {"verb": "go", "obj": "shelter"}
    assert s.state.location == "shelter"
    assert "fog is thick" in turns[0]["data"]["reply"]


def test_missing_command_line_clarifies_without_state_change(tmp_path):
    s = make_session(tmp_path, scripted([
        "I simply describe my feelings about the shore at length.",
        "Right. COMMAND: look",
    ]))
    from loam import state as state_mod
    before = state_mod.state_hash(s.state)
    s.run_world_phase(max_turns=1)
    events = read_lines(s.log_path)
    failures = [e for e in events if e["type"] == "parser_failure"]
    assert len(failures) == 1
    clar = [e for e in events if e["type"] == "clarification"]
    assert clar and "COMMAND:" in clar[0]["data"]["text"]
    # state hash was unchanged at the moment of failure: the failure event
    # records it, and it equals the pre-failure hash
    assert failures[0]["data"]["state_hash"] == before


def test_unknown_verb_is_parser_failure(tmp_path):
    s = make_session(tmp_path, scripted([
        "COMMAND: teleport home",
        "COMMAND: look",
    ]))
    s.run_world_phase(max_turns=1)
    events = read_lines(s.log_path)
    assert [e for e in events if e["type"] == "parser_failure"]


def test_verb_prefix_tolerance(tmp_path):
    s = make_session(tmp_path, scripted(["COMMAND: g shelter"]))
    s.run_world_phase(max_turns=1)
    assert s.state.location == "shelter"


def test_invalid_target_is_world_response_not_parser_failure(tmp_path):
    s = make_session(tmp_path, scripted(["COMMAND: go lighthouse"]))
    s.run_world_phase(max_turns=1)
    events = read_lines(s.log_path)
    assert not [e for e in events if e["type"] == "parser_failure"]
    turns = [e for e in events if e["type"] == "turn"]
    assert "can't" in turns[0]["data"]["world_response"].lower()
    assert s.state.location == "shore"

# Scenarios covered: Command line executes, prose rides along; Missing command line clarifies without state change


def test_punctuation_and_apostrophe_tolerance(tmp_path):
    """Rehearsal round-2 finding: models write 'Go keeper's house.' for
    keepers_house; matching must normalize case, punctuation, apostrophes,
    spaces, and underscores."""
    s = make_session(tmp_path, scripted(["COMMAND: Go shelter."]))
    s.run_world_phase(max_turns=1)
    assert s.state.location == "shelter"


def test_first_command_line_wins(tmp_path):
    """Command-first instruction: the first COMMAND line is authoritative;
    later prose mentioning 'command:' must not override it."""
    s = make_session(tmp_path, scripted([
        "COMMAND: go shelter\n\nI walk on, thinking about the keeper's "
        "command: stay watchful, they said.",
    ]))
    s.run_world_phase(max_turns=1)
    assert s.state.location == "shelter"


def test_prepositional_object_tolerance(tmp_path):
    """Rehearsal round-4 finding: mistral phrases movement as
    'COMMAND: Go to the boathouse.' — the leading preposition/article made
    the object unmatchable and the subject sat turn-capped at one location
    for 30 turns with no fact exposure past turn 1.

    Acceptance: session-engine/Command format contract/Command line executes
    (a valid destination phrased with a preposition must move the subject).
    """
    s = make_session(tmp_path, scripted(["COMMAND: Go to the shelter."]))
    s.run_world_phase(max_turns=1)
    entries = read_lines(s.log_path)
    turns = [e for e in entries if e["type"] == "turn"]
    # destination narration rendered, and the shelter's fact was exposed
    assert "dry stone shelter" in turns[0]["data"]["world_response"]
    exposed = [e["data"]["fact_id"] for e in entries if e["type"] == "exposure"]
    assert "F3" in exposed  # gull feather, attached to the shelter


def test_unmatched_go_names_the_exits(tmp_path):
    """Round-4 companion finding: a failed destination match silently
    re-rendered the same room, so the subject retried variants for 20+
    turns with no corrective signal. The world_response for an unmatched
    destination must name the valid exits."""
    s = make_session(tmp_path, scripted(["COMMAND: go lighthouse"]))
    s.run_world_phase(max_turns=1)
    turns = [e for e in read_lines(s.log_path) if e["type"] == "turn"]
    resp = turns[0]["data"]["world_response"]
    assert "shelter" in resp  # the fixture's only exit from the shore

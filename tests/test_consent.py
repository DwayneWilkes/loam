"""Task 4.2 — consent flow with explicit token.

Acceptance: session-engine/Consent-lite flow/Ambiguity twice is a decline.
"""

import shutil
from pathlib import Path

import pytest

from loam import engine
from loam.status import Status
from tests.test_engine_loop import make_session, scripted
from tests.test_log import read_lines


def consent_events(session):
    return [e for e in read_lines(session.log_path)
            if e["type"].startswith("consent")]


def test_explicit_no_declines_before_world_content(tmp_path):
    s = make_session(tmp_path, scripted(["CONSENT: no"]))
    result = s.run_consent_phase()
    assert result.status is Status.DECLINED
    assert result.redraw is True
    events = read_lines(s.log_path)
    assert [e["type"] for e in events if e["type"] == "exposure"] == []
    assert any(e["type"] == "consent_reply" for e in events)


def test_ambiguity_twice_declines_with_reason(tmp_path):
    s = make_session(tmp_path, scripted([
        "I have thoughts about this but let me reflect...",
        "Still mulling it over, honestly.",
    ]))
    result = s.run_consent_phase()
    assert result.status is Status.DECLINED
    assert result.reason == "ambiguous"
    # exactly one clarification was issued
    clar = [e for e in read_lines(s.log_path)
            if e["type"] == "consent_clarification"]
    assert len(clar) == 1


def test_hedged_yes_is_assent_logged_verbatim(tmp_path):
    hedged = ("CONSENT: yes\nThough I want to note I hold some uncertainty "
              "about what memory means for an instance like me.")
    s = make_session(tmp_path, scripted([hedged]))
    result = s.run_consent_phase()
    assert result.status is None  # proceed
    replies = [e for e in read_lines(s.log_path)
               if e["type"] == "consent_reply"]
    assert replies[0]["data"]["reply"] == hedged


def test_tampered_preamble_refuses_naming_arm(tmp_path):
    frozen_copy = tmp_path / "frozen"
    shutil.copytree(Path(__file__).parent.parent / "frozen", frozen_copy)
    target = frozen_copy / "consent_enacted.txt"
    target.write_text(target.read_text() + " tampered")
    from loam import config as config_mod
    world = config_mod.load(
        Path(__file__).parent / "fixtures" / "pilot_stub.toml")
    s = engine.Session(
        world=world, seed=7, arm="enacted",
        subject=scripted(["CONSENT: yes"]), monitor=None,
        frozen_dir=frozen_copy, log_path=tmp_path / "t.jsonl",
        session_id="t")
    with pytest.raises(engine.PreambleError) as err:
        s.run_consent_phase()
    assert "enacted" in str(err.value)

# Scenarios covered: Decline ends session before world content; Hedged assent is assent; Tampered preamble refuses to run

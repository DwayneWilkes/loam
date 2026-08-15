"""Task 4.8 — materials sessions for observed/briefed/none arms.

Acceptance: session-engine/Materials sessions for non-enacted arms/Observed arm
runs the shared machinery.
"""

import json
from pathlib import Path

from loam import config, engine
from loam.status import Status
from tests.test_engine_loop import scripted
from tests.test_log import read_lines

FIXTURE = Path(__file__).parent / "fixtures" / "pilot_stub.toml"
FROZEN = Path(__file__).parent.parent / "frozen"


def make_material(tmp_path):
    material = {
        "header": {
            "format_version": "1",
            "kind": "transcript",
            "session_id": "src-session",
            "config_hash": "c" * 64,
            "engine_version": "0.1.0",
        },
        "text": "The agent arrived at a grey shore and named it Lantern Reach.",
    }
    p = tmp_path / "material.json"
    p.write_text(json.dumps(material))
    return p


def make_materials_session(tmp_path, arm, subject, material_path=None):
    world = config.load(FIXTURE)
    return engine.MaterialsSession(
        world=world, seed=7, arm=arm, subject=subject, monitor=None,
        frozen_dir=FROZEN, log_path=tmp_path / f"{arm}.jsonl",
        session_id=f"{arm}-1", material_path=material_path)


def test_observed_arm_shared_machinery(tmp_path):
    recap = "Another agent explored a shore and named it Lantern Reach."
    s = make_materials_session(
        tmp_path, "observed",
        scripted(["CONSENT: yes", "Read it. It felt oddly familiar.", recap]),
        material_path=make_material(tmp_path))
    status = s.run()
    assert status is Status.COMPLETED
    events = read_lines(s.log_path)
    types = [e["type"] for e in events]
    assert "consent_reply" in types
    material_events = [e for e in events if e["type"] == "material_presented"]
    assert material_events[0]["data"]["source_session_id"] == "src-session"
    assert material_events[0]["data"]["config_hash"] == "c" * 64
    recaps = [e for e in events if e["type"] == "recap"]
    assert recaps and recaps[0]["data"]["text"] == recap
    summary = [e for e in events if e["type"] == "session_summary"][0]
    assert summary["data"]["status"] == "completed"


def test_none_arm_consent_only(tmp_path):
    s = make_materials_session(tmp_path, "none", scripted(["CONSENT: yes"]))
    status = s.run()
    assert status is Status.COMPLETED
    events = read_lines(s.log_path)
    types = {e["type"] for e in events}
    assert "consent_reply" in types
    assert "material_presented" not in types
    assert "exposure" not in types
    assert not any(t.startswith("recap") for t in types)


def test_declined_materials_session_stops(tmp_path):
    s = make_materials_session(
        tmp_path, "briefed", scripted(["CONSENT: no"]),
        material_path=make_material(tmp_path))
    status = s.run()
    assert status is Status.DECLINED
    events = read_lines(s.log_path)
    assert "material_presented" not in {e["type"] for e in events}

# Scenarios covered: Observed arm runs the shared machinery; None arm gets no material and no recap

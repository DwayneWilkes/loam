"""Task 5.1: transcript render over a completed event log.

Acceptance: arm-exporters/Third-person transcript render/Body is
third-person throughout.
"""

import json
import re
import shutil

import pytest

from loam import exporters
from loam.engine import COMMAND_CLARIFICATION
from loam.guard import LeakageError
from tests.test_determinism import SCRIPT
from tests.test_engine_loop import FIXTURE, FROZEN, make_session, scripted

RECAP_TEXT = "A distinctive recap sentence about the caldera rim."


def completed_log(tmp_path, session_id="t1", script=None):
    """Run a scripted session to completion; return its log path."""
    s = make_session(tmp_path, scripted(list(script or SCRIPT) + [RECAP_TEXT]),
                     session_id=session_id)
    status = s.run_world_phase()
    s.run_recap_phase(status)
    s.writer.close()
    return s.log_path


def read_export(path):
    return json.loads(path.read_text())


def test_two_runs_byte_identical_and_recap_free(tmp_path):
    log = completed_log(tmp_path)
    out1 = exporters.export_transcript(log, FIXTURE, tmp_path / "o1",
                                       frozen_dir=FROZEN)
    out2 = exporters.export_transcript(log, FIXTURE, tmp_path / "o2",
                                       frozen_dir=FROZEN)
    assert out1.read_bytes() == out2.read_bytes()
    text = read_export(out1)["text"]
    assert RECAP_TEXT not in text
    recap_prompt = (FROZEN / "recap_prompt.txt").read_text().strip()
    assert recap_prompt not in text
    consent_preamble = (FROZEN / "consent_enacted.txt").read_text().strip()
    assert consent_preamble not in text


def test_body_is_third_person_throughout(tmp_path):
    log = completed_log(tmp_path)
    out = exporters.export_transcript(log, FIXTURE, tmp_path / "o",
                                      frozen_dir=FROZEN)
    text = read_export(out)["text"]
    header, body = text.split("\n\n", 1)
    # honest attribution: an unnamed other agent, addressed to the reader
    assert "another agent" in header
    # renderer-added framing in the body never addresses the reader; this
    # script produces no clarifications and its narrations carry no second
    # person, so the whole body must be free of it
    assert re.search(r"\byou\b|\byour\b", body, re.IGNORECASE) is None
    assert "The agent wrote:" in body


def test_parser_failures_narrated(tmp_path):
    script = SCRIPT[:1] + ["Just thinking aloud, nothing decided."] + SCRIPT[1:]
    log = completed_log(tmp_path, session_id="t2", script=script)
    out = exporters.export_transcript(log, FIXTURE, tmp_path / "o",
                                      frozen_dir=FROZEN)
    text = read_export(out)["text"]
    assert "gave no command" in text
    assert COMMAND_CLARIFICATION in text


def test_tampered_template_aborts_before_render(tmp_path):
    log = completed_log(tmp_path)
    frozen_copy = tmp_path / "frozen"
    shutil.copytree(FROZEN, frozen_copy)
    template = frozen_copy / "transcript_template.txt"
    template.write_text(template.read_text() + "tampered\n")
    out_root = tmp_path / "o"
    with pytest.raises(LeakageError) as exc:
        exporters.export_transcript(log, FIXTURE, out_root,
                                    frozen_dir=frozen_copy)
    assert "transcript_template.txt" in str(exc.value)
    assert not out_root.exists()


def test_first_exchange_parser_failure_keeps_opening_scene(tmp_path):
    """GAPS G2: arm-exporters/Third-person transcript render/Parser failures
    included — the opening narration must survive an opening parse failure."""
    from tests.test_engine_loop import make_session, scripted

    s = make_session(tmp_path, scripted([
        "I muse at length with no command at all.",
        "Right.\nCOMMAND: go shelter",
        "COMMAND: say Ostrevin",
        "A recap.",
    ]), session_id="g2")
    status = s.run_world_phase()
    s.run_recap_phase(status)

    from loam.exporters import export_transcript

    out = export_transcript(tmp_path / "g2.jsonl", FIXTURE,
                            tmp_path / "exports", frozen_dir=FROZEN)
    text = __import__("json").loads(out.read_text())["text"]
    assert "grey shoreline under fog" in text  # opening narration survived
    assert "I muse at length" in text          # failed reply rendered verbatim
    assert text.count("restated the available actions") == 1

# Scenarios covered: Render is deterministic and recap-free; Body is third-person throughout; Parser failures included

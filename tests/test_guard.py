"""Task 5.4: leakage guard shared by every exporter.

Acceptance:
arm-exporters/Leakage guard/Turn-capped session exports its partial exposure set
arm-exporters/Leakage guard/Declined or summary-less session refused
(Amended 2026-08-16, task 7.4: ITT partial-exposure export; the
exposure-set check is the load-bearing leakage control.)
"""

import json

import pytest

from loam import config, exporters, guard
from tests.test_determinism import SCRIPT
from tests.test_engine_loop import FIXTURE, FROZEN, make_session, scripted
from tests.test_export_transcript import completed_log


def turn_capped_log(tmp_path, session_id="cap1"):
    s = make_session(tmp_path, scripted(list(SCRIPT)), session_id=session_id)
    s.run_world_phase(max_turns=2)
    s.writer.close()
    return s.log_path


def drop_fact_from_summary(log, fact_id):
    """Tamper the summary so an actually-rendered fact is outside E(S)."""
    lines = []
    for raw in log.read_text().splitlines():
        e = json.loads(raw)
        if e["type"] == "session_summary":
            e["data"]["exposed_fact_ids"] = [
                i for i in e["data"]["exposed_fact_ids"] if i != fact_id]
            e["data"]["exposure_counts"].pop(fact_id, None)
        lines.append(json.dumps(e, ensure_ascii=False))
    log.write_text("\n".join(lines) + "\n")


def _set_status(log, status):
    lines = []
    for raw in log.read_text().splitlines():
        e = json.loads(raw)
        if e["type"] == "session_summary" and status is None:
            continue  # drop the summary entirely
        if e["type"] == "session_summary":
            e["data"]["status"] = status
        lines.append(json.dumps(e, ensure_ascii=False))
    log.write_text("\n".join(lines) + "\n")


def test_turn_capped_session_exports_partial_exposure(tmp_path):
    """ITT contract: a turn-capped session exports, restricted to its
    recorded E(S) — refusing it would bias the sample toward completers."""
    # One turn, never leaving the shore: shelter's F3 stays outside E(S).
    s = make_session(tmp_path, scripted(["COMMAND: look"]), session_id="cap-p")
    s.run_world_phase(max_turns=1)
    s.writer.close()
    log = s.log_path
    root = tmp_path / "o"
    summary = next(json.loads(l)["data"]
                   for l in log.read_text().splitlines()
                   if json.loads(l)["type"] == "session_summary")
    exposed = set(summary["exposed_fact_ids"])
    world = config.load(FIXTURE)
    unexposed = [f for f in world.facts if f.id not in exposed]
    assert unexposed, "fixture must leave at least one fact unexposed"

    t = exporters.export_transcript(log, FIXTURE, root, frozen_dir=FROZEN)
    f = exporters.export_fact_list(log, FIXTURE, root, export_seed=1)
    for out_path in (t, f):
        text = out_path.read_text()
        for fact in unexposed:
            for marker in fact.markers:
                assert marker not in text, (
                    f"unexposed marker {marker!r} leaked into {out_path.name}")


def test_declined_or_summaryless_session_refused(tmp_path):
    for status, expect in (("declined", "declined"), (None, "in_progress")):
        log = turn_capped_log(tmp_path, session_id=f"ref-{status}")
        _set_status(log, status)
        root = tmp_path / f"o-{status}"
        with pytest.raises(guard.LeakageError) as exc:
            exporters.export_transcript(log, FIXTURE, root, frozen_dir=FROZEN)
        assert expect in str(exc.value)
        assert not root.exists()  # nothing written by a refused export


def test_out_of_exposure_fact_aborts_naming_the_fact(tmp_path):
    log = completed_log(tmp_path, session_id="g2")
    drop_fact_from_summary(log, "F3")
    root = tmp_path / "o"
    with pytest.raises(guard.LeakageError) as exc:
        exporters.export_transcript(log, FIXTURE, root, frozen_dir=FROZEN)
    assert exc.value.violation == "fact_outside_exposure"
    assert "F3" in str(exc.value)
    assert not root.exists()


def test_recap_substring_in_render_aborts(tmp_path):
    shore_line = "A grey shoreline under fog. A path leads inland toward a shelter."
    # a recap that duplicates narration the transcript legitimately contains
    log = completed_log(tmp_path, session_id="g3")
    lines = []
    for raw in log.read_text().splitlines():
        e = json.loads(raw)
        if e["type"] == "recap":
            e["data"]["text"] = shore_line
            e["data"]["stored_text"] = shore_line
        lines.append(json.dumps(e, ensure_ascii=False))
    log.write_text("\n".join(lines) + "\n")
    root = tmp_path / "o"
    with pytest.raises(guard.LeakageError) as exc:
        exporters.export_transcript(log, FIXTURE, root, frozen_dir=FROZEN)
    assert exc.value.violation == "recap_leak"
    assert not root.exists()


def test_marker_absent_from_ledger_aborts():
    world = config.load(FIXTURE)
    payload = {"header": {"kind": "answer_key"},
               "items": [{"fact_id": "F1", "markers": ["Zzyzx"]}]}
    log = None
    events = [{"index": 0, "type": "header", "data": {}},
              {"index": 1, "type": "session_summary",
               "data": {"status": "completed", "exposed_fact_ids": ["F1"],
                        "exposure_counts": {"F1": 1}, "turns": 1}}]
    with pytest.raises(guard.LeakageError) as exc:
        guard.verify_export(payload, events, world, log)
    assert exc.value.violation == "unknown_marker"
    assert "Zzyzx" in str(exc.value)

# Scenarios covered: Out-of-exposure fact aborts export

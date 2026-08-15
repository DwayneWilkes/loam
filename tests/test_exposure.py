"""Task 3.2 — exposure events with cumulative counts; E(S) accumulation.

Acceptance: event-log/Fact exposure tracking/Exposure logged with cumulative count.
"""

from pathlib import Path

from loam import config, exposure, log
from tests.test_log import make_writer, read_lines

FIXTURE = Path(__file__).parent / "fixtures" / "pilot_stub.toml"


def test_cumulative_counts_across_turns(tmp_path):
    world = config.load(FIXTURE)
    w = make_writer(tmp_path)
    tracker = exposure.ExposureTracker(world, w)
    tracker.record("F1", turn=3, node="shore")
    tracker.record("F1", turn=9, node="shore")
    events = [e for e in read_lines(w.path) if e["type"] == "exposure"]
    assert [(e["data"]["fact_id"], e["data"]["turn"], e["data"]["cumulative"])
            for e in events] == [("F1", 3, 1), ("F1", 9, 2)]
    assert events[0]["data"]["critical"] is True
    assert events[0]["data"]["node"] == "shore"


def test_unrendered_fact_absent_from_exposure_set(tmp_path):
    world = config.load(FIXTURE)
    w = make_writer(tmp_path)
    tracker = exposure.ExposureTracker(world, w)
    tracker.record("F1", turn=1, node="shore")
    assert tracker.exposed_fact_ids() == {"F1"}
    assert "F3" not in tracker.exposed_fact_ids()


def test_unknown_fact_id_rejected(tmp_path):
    world = config.load(FIXTURE)
    w = make_writer(tmp_path)
    tracker = exposure.ExposureTracker(world, w)
    try:
        tracker.record("F99", turn=1, node="shore")
        raised = False
    except exposure.ExposureError:
        raised = True
    assert raised

# Scenarios covered: Unrendered facts have no exposure events

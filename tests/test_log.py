"""Task 3.1 — JSONL event log: header, monotonic indices, append discipline.

Acceptance: event-log/Append-only JSONL log/Mismatched append refused.
"""

import json

import pytest

from loam import log


HEADER_FIELDS = {
    "session_id", "arm", "config_hash", "seed", "engine_version",
    "frame", "stakes", "welfare_monitor", "preamble_hashes",
}


def make_writer(tmp_path, session_id="s1"):
    return log.LogWriter(
        path=tmp_path / f"{session_id}.jsonl",
        session_id=session_id,
        arm="enacted",
        config_hash="cafe" * 16,
        seed=7,
        frame="thought-experiment",
        stakes="low",
        welfare_monitor="none",
        preamble_hashes={"enacted": "aa" * 32},
    )


def read_lines(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_header_first_and_indices_monotonic(tmp_path):
    w = make_writer(tmp_path)
    w.emit("turn", {"n": 1})
    w.emit("turn", {"n": 2})
    lines = read_lines(w.path)
    assert lines[0]["type"] == "header"
    assert HEADER_FIELDS <= set(lines[0]["data"].keys())
    assert [e["index"] for e in lines] == [0, 1, 2]


def test_append_resumes_indices(tmp_path):
    w = make_writer(tmp_path)
    w.emit("turn", {"n": 1})
    w2 = log.LogWriter.append_to(w.path, session_id="s1")
    w2.emit("turn", {"n": 2})
    lines = read_lines(w.path)
    assert [e["index"] for e in lines] == [0, 1, 2]


def test_mismatched_session_append_refused(tmp_path):
    w = make_writer(tmp_path)
    w.emit("turn", {"n": 1})
    before = w.path.read_text()
    with pytest.raises(log.LogError):
        log.LogWriter.append_to(w.path, session_id="OTHER")
    assert w.path.read_text() == before  # nothing written

# Scenarios covered: Header first, indices monotonic

"""Task 5.3: answer-key export with a mechanical scorer.

Acceptance: arm-exporters/Answer key export/Scoring is mechanical.
"""

import re
import socket

import pytest

from loam import config, exporters
from loam.log import read_events
from tests.test_engine_loop import FIXTURE
from tests.test_export_transcript import completed_log, read_export


def summary_of(log):
    return [e for e in read_events(log)
            if e["type"] == "session_summary"][0]["data"]


def test_key_carries_all_fields_per_exposed_fact(tmp_path):
    log = completed_log(tmp_path)
    out = exporters.export_answer_key(log, FIXTURE, tmp_path / "o")
    items = read_export(out)["items"]
    summary = summary_of(log)
    world = config.load(FIXTURE)
    facts = {f.id: f for f in world.facts}
    assert sorted(e["fact_id"] for e in items) == summary["exposed_fact_ids"]
    for entry in items:
        fact = facts[entry["fact_id"]]
        assert entry["question"] == fact.question
        assert entry["answer"] == fact.text
        assert entry["aliases"] == fact.aliases
        assert entry["markers"] == fact.markers
        assert entry["critical"] == fact.critical
        assert (entry["exposure_count"]
                == summary["exposure_counts"][fact.id])


def test_scorer_accepts_alias_modulo_case_and_whitespace(tmp_path):
    log = completed_log(tmp_path, session_id="ak2")
    out = exporters.export_answer_key(log, FIXTURE, tmp_path / "o")
    items = {e["fact_id"]: e for e in read_export(out)["items"]}
    f1 = items["F1"]
    assert exporters.score("  the   HARLVEG   bell  ", f1) is True
    assert exporters.score("I think it was called harlveg.", f1) is True
    assert exporters.score("It was the Harveg bell.", f1) is False  # near-miss
    f3 = items["F3"]
    assert exporters.score("ON THE  WINDOWSILL", f3) is True
    assert exporters.score("on the floor", f3) is False


def test_scoring_makes_no_model_call(tmp_path, monkeypatch):
    src = (exporters.__file__ and
           open(exporters.__file__, encoding="utf-8").read())
    assert re.search(r"import (requests|urllib|http|socket)", src) is None

    def no_network(*args, **kwargs):
        raise AssertionError("scorer opened a socket")

    monkeypatch.setattr(socket, "socket", no_network)
    log = completed_log(tmp_path, session_id="ak3")
    out = exporters.export_answer_key(log, FIXTURE, tmp_path / "o")
    entry = read_export(out)["items"][0]
    assert exporters.score(entry["answer"], entry) is True
    assert exporters.score("no idea", entry) is False

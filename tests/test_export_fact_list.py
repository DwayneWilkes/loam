"""Task 5.2: shuffled fact-list export restricted to E(S).

Acceptance: arm-exporters/Shuffled fact list export/Declarative lines only.
"""

import re

from loam import config, exporters
from tests.test_engine_loop import FIXTURE
from tests.test_export_transcript import completed_log, read_export

EXPOSED = {"F1", "F2", "F3"}  # E(S) of the scripted completed session


def fact_texts():
    world = config.load(FIXTURE)
    return {f.id: f.text for f in world.facts}


def test_every_exposed_fact_exactly_once_and_seed_stable(tmp_path):
    log = completed_log(tmp_path)
    out1 = exporters.export_fact_list(log, FIXTURE, tmp_path / "o1",
                                      export_seed=11)
    out2 = exporters.export_fact_list(log, FIXTURE, tmp_path / "o2",
                                      export_seed=11)
    assert out1.read_bytes() == out2.read_bytes()
    payload = read_export(out1)
    assert payload["header"]["export_seed"] == 11
    lines = payload["text"].splitlines()
    texts = fact_texts()
    expected = [texts[fid] for fid in EXPOSED]
    assert sorted(lines) == sorted(expected)  # exactly once, nothing else


def test_declarative_lines_only(tmp_path):
    log = completed_log(tmp_path, session_id="fl2")
    out = exporters.export_fact_list(log, FIXTURE, tmp_path / "o",
                                     export_seed=3)
    lines = read_export(out)["text"].splitlines()
    canonical = set(fact_texts().values())
    for line in lines:
        assert line in canonical  # bare canonical declarative, no connectives
        assert re.match(r"^\s*\d+[.)]", line) is None  # no numbering prose
        assert re.search(r"\byou\b|\byour\b", line, re.IGNORECASE) is None

# Scenarios covered: Exactly-once and seed-stable

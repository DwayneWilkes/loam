"""Task 7.3 — mnemosyne pipeline adapter against the --memories array contract.

Acceptance: prerun-gates/End-to-end loop gate/Retrieval miss fails the loop gate.
The audit (08-15) established the real pipeline input is a JSON ARRAY file in
the expedition entry shape; SIRA itself is only certifiable in the rehearsal
quad against the live pipeline.
"""

import json
from pathlib import Path

from loam import gates
from loam.gates_impl import e2e_loop_gate
from loam.mnemosyne_adapter import MnemosyneFileAdapter
from tests.test_engine_loop import FIXTURE

EXPEDITION_SHAPE = {"id", "content", "entity", "task_prompt",
                    "marker_tokens", "session_id"}


def test_store_writes_expedition_shaped_array(tmp_path):
    f = tmp_path / "memories.json"
    a = MnemosyneFileAdapter(f, entity="loam_subject")
    a.store("s1", "A recap about a bell named Harlveg.")
    a.store("s2", "Another recap.")
    data = json.loads(f.read_text())
    assert isinstance(data, list) and len(data) == 2
    assert EXPEDITION_SHAPE <= set(data[0].keys())
    assert data[0]["content"] == "A recap about a bell named Harlveg."
    assert data[0]["entity"] == "loam_subject"


def test_retrieve_returns_stored_content(tmp_path):
    a = MnemosyneFileAdapter(tmp_path / "m.json", entity="e")
    a.store("s1", "recap one")
    assert "recap one" in a.retrieve("s1", "any question")
    assert a.retrieve("missing", "q") is None


def test_e2e_gate_passes_with_file_adapter(tmp_path):
    a = MnemosyneFileAdapter(tmp_path / "m.json", entity="e")
    report = gates.run_gates([e2e_loop_gate], ctx={
        "config_path": FIXTURE, "adapter": a,
        "sample_recap": "The box opens to Ostrevin."})
    assert report.passed is True

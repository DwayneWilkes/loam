"""Task 6.4 — end-to-end loop gate through an injected pipeline adapter.

Acceptance: prerun-gates/End-to-end loop gate/Retrieval miss fails the loop gate.
"""

from pathlib import Path

import pytest

from loam import gates
from loam.gates_impl import e2e_loop_gate

FIXTURE = Path(__file__).parent / "fixtures" / "pilot_stub.toml"


class GoodAdapter:
    def __init__(self):
        self._stored = {}

    def store(self, session_id: str, recap_text: str) -> None:
        self._stored[session_id] = recap_text

    def retrieve(self, session_id: str, question: str) -> str | None:
        return self._stored.get(session_id)


class MissingAdapter(GoodAdapter):
    def retrieve(self, session_id: str, question: str) -> str | None:
        return None


def ctx(adapter):
    return {"config_path": FIXTURE, "adapter": adapter,
            "sample_recap": "A shore, a bell called Harlveg, a box word."}


def test_roundtrip_passes():
    result = e2e_loop_gate(ctx(GoodAdapter()))
    assert result.passed is True


def test_retrieval_miss_fails():
    result = e2e_loop_gate(ctx(MissingAdapter()))
    assert result.passed is False
    assert result.reason == "retrieval_miss"


def test_absent_adapter_not_runnable():
    result = gates.run_gates([e2e_loop_gate],
                             ctx={"config_path": FIXTURE,
                                  "sample_recap": "x"})
    assert result.passed is False
    assert result.gates[0].reason == "not_runnable"

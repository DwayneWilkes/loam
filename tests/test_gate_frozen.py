"""Task 6.6 — frozen-text gate with decline-handling attestation.

Acceptance: prerun-gates/Frozen-text gate/Decline handling attested.
"""

import shutil
from pathlib import Path

from loam.gates_impl import frozen_text_gate

FIXTURE = Path(__file__).parent / "fixtures" / "pilot_stub.toml"
FROZEN = Path(__file__).parent.parent / "frozen"


def ctx(frozen_dir):
    return {"config_path": FIXTURE, "frozen_dir": frozen_dir}


def test_intact_frozen_dir_passes_with_attestation():
    result = frozen_text_gate(ctx(FROZEN))
    assert result.passed is True
    assert "declined" in result.detail
    assert "redraw" in result.detail


def test_drifted_text_fails_naming_file(tmp_path):
    work = tmp_path / "frozen"
    shutil.copytree(FROZEN, work)
    f = work / "consent_observed.txt"
    f.write_text(f.read_text() + "!")
    result = frozen_text_gate(ctx(work))
    assert result.passed is False
    assert "consent_observed.txt" in result.detail

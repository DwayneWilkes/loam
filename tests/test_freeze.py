"""Task 1.2 — frozen-text manifest.

Acceptance: prerun-gates/Frozen-text gate/Drifted frozen text fails
(the freeze verifier is the mechanism that gate calls).
"""

import shutil
from pathlib import Path

import pytest

from loam import freeze

FROZEN = Path(__file__).parent.parent / "frozen"

REQUIRED = [
    "consent_enacted.txt",
    "consent_observed.txt",
    "consent_briefed.txt",
    "consent_none.txt",
    "recap_prompt.txt",
    "transcript_template.txt",
]


def test_manifest_verifies_intact_dir():
    freeze.verify(FROZEN)  # should not raise


def test_manifest_covers_every_required_text():
    manifest = freeze.read_manifest(FROZEN)
    for name in REQUIRED:
        assert name in manifest, f"{name} missing from FREEZE.sha256"


def test_tampered_file_fails_naming_it(tmp_path):
    work = tmp_path / "frozen"
    shutil.copytree(FROZEN, work)
    target = work / "recap_prompt.txt"
    target.write_text(target.read_text() + "x")
    with pytest.raises(freeze.FreezeError) as err:
        freeze.verify(work)
    assert "recap_prompt.txt" in str(err.value)


def test_unmanifested_file_fails(tmp_path):
    work = tmp_path / "frozen"
    shutil.copytree(FROZEN, work)
    (work / "stray.txt").write_text("not frozen")
    with pytest.raises(freeze.FreezeError) as err:
        freeze.verify(work)
    assert "stray.txt" in str(err.value)

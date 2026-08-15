"""Task 3.3 — deterministic replay from (log, config) with hash binding.

Acceptance: event-log/Deterministic replay from log/Replay matches live hashes.
"""

from pathlib import Path

import pytest

from loam import replay
from tests.test_determinism import run_once

FIXTURE = Path(__file__).parent / "fixtures" / "pilot_stub.toml"


def test_replay_matches_live_hashes_and_exposures(tmp_path):
    run_once(tmp_path, "r1")
    log_path = tmp_path / "r1.jsonl"
    result = replay.replay(log_path, FIXTURE)
    assert result.hashes_match is True
    assert result.turns_compared > 0
    assert "F1" in result.exposed_fact_ids and "F2" in result.exposed_fact_ids


def test_wrong_config_refused_before_processing(tmp_path):
    run_once(tmp_path, "r2")
    log_path = tmp_path / "r2.jsonl"
    altered = tmp_path / "altered.toml"
    altered.write_text(FIXTURE.read_text() + "\n# a trailing comment\n")
    with pytest.raises(replay.ReplayError) as err:
        replay.replay(log_path, altered)
    assert "config" in str(err.value).lower()

# Scenarios covered: Wrong config refused

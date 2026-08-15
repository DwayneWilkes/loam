"""Task 2.2 — fact-ledger integrity beyond field-level schema.

Acceptance: world-config/Fact ledger integrity/Duplicate marker token rejected.
(Missing question/alias fields are schema-level and covered in test_config.)
"""

import tomllib
from pathlib import Path

import pytest

from loam import config
from tests.test_config import dump_toml, write_config

FIXTURE = Path(__file__).parent / "fixtures" / "pilot_stub.toml"


def load_fixture_dict():
    return tomllib.loads(FIXTURE.read_text())


def test_duplicate_marker_names_both_facts(tmp_path):
    d = load_fixture_dict()
    d["facts"][1]["markers"] = ["Harlveg"]  # collides with F1
    with pytest.raises(config.ConfigError) as err:
        config.load(write_config(tmp_path, d))
    msg = str(err.value)
    assert "F1" in msg and "F2" in msg and "Harlveg" in msg


def test_duplicate_fact_id_rejected(tmp_path):
    d = load_fixture_dict()
    d["facts"][1]["id"] = "F1"
    with pytest.raises(config.ConfigError) as err:
        config.load(write_config(tmp_path, d))
    assert "F1" in str(err.value)


def test_explicit_empty_alias_list_permitted(tmp_path):
    d = load_fixture_dict()
    d["facts"][2]["aliases"] = []
    world = config.load(write_config(tmp_path, d))
    assert world.facts[2].aliases == []

# Scenarios covered: Fact without alias list rejected; Fact without cued-recall question rejected

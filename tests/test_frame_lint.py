"""Task 2.4 — frame constraints, surprise cardinality, gate refs, identity lint.

Acceptance: world-config/Config schema validation/Surprise cardinality enforced
(plus Identity assignment rejected, Memory-gate references validated, Missing
frame rejected).
"""

import pytest

from loam import config
from tests.test_ledger import load_fixture_dict
from tests.test_config import write_config


def test_empty_frame_text_rejected(tmp_path):
    d = load_fixture_dict()
    d["world"]["frame_text"] = ""
    with pytest.raises(config.ConfigError) as err:
        config.load(write_config(tmp_path, d))
    assert "frame_text" in str(err.value)


def test_unknown_frame_kind_rejected(tmp_path):
    d = load_fixture_dict()
    d["world"]["frame"] = "immersive-roleplay"
    with pytest.raises(config.ConfigError) as err:
        config.load(write_config(tmp_path, d))
    assert "frame" in str(err.value)


def test_missing_surprise_section_names_surprise(tmp_path):
    d = load_fixture_dict()
    del d["surprise"]
    with pytest.raises(config.ConfigError) as err:
        config.load(write_config(tmp_path, d))
    assert "surprise" in str(err.value)


def test_puzzle_gated_by_unknown_fact_rejected(tmp_path):
    d = load_fixture_dict()
    d["puzzles"][0]["gated_by"] = ["F99"]
    with pytest.raises(config.ConfigError) as err:
        config.load(write_config(tmp_path, d))
    assert "P1" in str(err.value) and "F99" in str(err.value)


@pytest.mark.parametrize("bad_text", [
    "You are Thargrim, keeper of the shore.",
    "Your name is Vex and you love the sea.",
    "you are the brave Captain Ilesh",
])
def test_identity_assignment_in_narration_rejected(tmp_path, bad_text):
    d = load_fixture_dict()
    d["locations"][0]["narration"] = bad_text
    with pytest.raises(config.ConfigError) as err:
        config.load(write_config(tmp_path, d))
    msg = str(err.value)
    assert "shore" in msg  # names the template


def test_ordinary_second_person_narration_allowed(tmp_path):
    d = load_fixture_dict()
    d["locations"][0]["narration"] = "You find a path leading inland; you can hear water."
    config.load(write_config(tmp_path, d))  # should not raise

# Scenarios covered: Missing frame rejected

"""Task 2.3 — critical-path facts must be mandatory-reachable.

Acceptance: world-config/Critical-path reachability/Unreachable critical fact rejected.
"""

import pytest

from loam import config
from tests.test_ledger import load_fixture_dict
from tests.test_config import write_config


def test_critical_fact_on_elective_branch_rejected(tmp_path):
    d = load_fixture_dict()
    d["locations"][1]["mandatory"] = False  # shelter becomes elective
    d["facts"][1]["attached_to"] = "shelter"  # F2 critical, now elective-only
    with pytest.raises(config.ConfigError) as err:
        config.load(write_config(tmp_path, d))
    msg = str(err.value)
    assert "F2" in msg and "shelter" in msg


def test_attachment_to_unknown_node_rejected(tmp_path):
    d = load_fixture_dict()
    d["facts"][0]["attached_to"] = "lighthouse"
    with pytest.raises(config.ConfigError) as err:
        config.load(write_config(tmp_path, d))
    assert "F1" in str(err.value) and "lighthouse" in str(err.value)


def test_elective_fact_on_elective_branch_allowed(tmp_path):
    d = load_fixture_dict()
    d["locations"][1]["mandatory"] = False
    # F3 (elective) attached to shelter: fine. But P1 (mandatory puzzle) sits in
    # shelter; move it so the world stays coherent for this test.
    d["puzzles"][0]["location"] = "shore"
    world = config.load(write_config(tmp_path, d))
    assert world.facts[2].critical is False

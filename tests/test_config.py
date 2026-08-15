"""Task 2.1 — config loading and schema validation.

Acceptance: world-config/Config schema validation/Invalid config rejected with
named field (plus the valid-load scenario).
"""

import tomllib
from pathlib import Path

import pytest

from loam import config

FIXTURE = Path(__file__).parent / "fixtures" / "pilot_stub.toml"


def load_fixture_dict():
    return tomllib.loads(FIXTURE.read_text())


def dump_toml(d: dict) -> str:
    # Minimal TOML writer for test mutations (fixtures only contain
    # tables, arrays of tables, strings, ints, bools, string lists).
    def fmt(v):
        if isinstance(v, str):
            return '"' + v.replace('"', '\\"') + '"'
        if isinstance(v, bool):
            return "true" if v else "false"
        if isinstance(v, int):
            return str(v)
        if isinstance(v, list):
            return "[" + ", ".join(fmt(x) for x in v) + "]"
        raise TypeError(v)

    lines = []
    for key, val in d.items():
        if isinstance(val, dict):
            lines.append(f"[{key}]")
            for k, v in val.items():
                lines.append(f"{k} = {fmt(v)}")
        elif isinstance(val, list) and val and isinstance(val[0], dict):
            for item in val:
                lines.append(f"[[{key}]]")
                for k, v in item.items():
                    lines.append(f"{k} = {fmt(v)}")
        else:
            lines.append(f"{key} = {fmt(val)}")
    return "\n".join(lines)


def write_config(tmp_path, d):
    p = tmp_path / "world.toml"
    p.write_text(dump_toml(d))
    return p


def test_valid_pilot_stub_loads():
    world = config.load(FIXTURE)
    assert [loc.id for loc in world.locations] == ["shore", "shelter"]
    assert {f.id for f in world.facts} == {"F1", "F2", "F3"}
    assert world.puzzles[0].gated_by == ["F2"]
    assert world.choice_points[0].options == ["keep", "leave"]
    assert world.surprise.after_turn == 6
    assert world.world.turn_cap == 20


def test_missing_field_names_field_and_section(tmp_path):
    d = load_fixture_dict()
    del d["facts"][0]["question"]
    with pytest.raises(config.ConfigError) as err:
        config.load(write_config(tmp_path, d))
    assert "question" in str(err.value) and "facts" in str(err.value)


def test_unknown_field_names_field_and_section(tmp_path):
    d = load_fixture_dict()
    d["world"]["colour_scheme"] = "teal"
    with pytest.raises(config.ConfigError) as err:
        config.load(write_config(tmp_path, d))
    assert "colour_scheme" in str(err.value) and "world" in str(err.value)


def test_missing_section_named(tmp_path):
    d = load_fixture_dict()
    del d["consent"]
    with pytest.raises(config.ConfigError) as err:
        config.load(write_config(tmp_path, d))
    assert "consent" in str(err.value)

# Scenarios covered: Invalid config rejected with named field

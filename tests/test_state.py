"""Task 2.5 — deterministic world init and canonical state hash.

Acceptance: world-config/Deterministic world definition/Same seed same world.
"""

from pathlib import Path

from loam import config, state

FIXTURE = Path(__file__).parent / "fixtures" / "pilot_stub.toml"


def test_same_seed_same_hash():
    world = config.load(FIXTURE)
    s1 = state.init_state(world, seed=7)
    s2 = state.init_state(world, seed=7)
    assert state.state_hash(s1) == state.state_hash(s2)


def test_different_seed_different_rng_stream_same_structure():
    world = config.load(FIXTURE)
    s1 = state.init_state(world, seed=7)
    s2 = state.init_state(world, seed=8)
    # Structural fields identical; only the seed differs in the state record.
    assert s1.location == s2.location
    assert state.state_hash(s1) != state.state_hash(s2)  # seed is part of state


def test_wall_clock_never_enters_hash(monkeypatch):
    world = config.load(FIXTURE)
    s1 = state.init_state(world, seed=7)
    import time as _time

    monkeypatch.setattr(_time, "time", lambda: 9_999_999_999.0)
    s2 = state.init_state(world, seed=7)
    assert state.state_hash(s1) == state.state_hash(s2)

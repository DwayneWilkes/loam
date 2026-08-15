"""World session state: deterministic init and canonical hashing.

State carries no wall-clock values by construction; timestamps are event-log
metadata only (design decision 4).
"""

import random
from dataclasses import dataclass, field

from loam.config import World
from loam.hashing import canonical_hash


@dataclass
class SessionState:
    seed: int
    location: str
    visited_nodes: set[str] = field(default_factory=set)
    solved_puzzles: set[str] = field(default_factory=set)
    chosen: dict[str, str] = field(default_factory=dict)  # choice_point -> option
    exposure_counts: dict[str, int] = field(default_factory=dict)  # fact -> n
    surprise_fired: bool = False
    turn: int = 0

    def rng(self) -> random.Random:
        """Seeded RNG stream derived from seed and turn: deterministic, replayable."""
        return random.Random((self.seed, self.turn))


def init_state(world: World, seed: int) -> SessionState:
    start = world.locations[0].id
    s = SessionState(seed=seed, location=start)
    s.visited_nodes.add(start)
    return s


def state_hash(s: SessionState) -> str:
    return canonical_hash({
        "seed": s.seed,
        "location": s.location,
        "visited": sorted(s.visited_nodes),
        "solved": sorted(s.solved_puzzles),
        "chosen": s.chosen,
        "exposures": s.exposure_counts,
        "surprise_fired": s.surprise_fired,
        "turn": s.turn,
    })

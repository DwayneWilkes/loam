"""Fact-exposure tracking: one notify path for all narration rendering.

Every time a fact's text reaches the subject, record() emits an exposure event
in the same turn with the running cumulative count. The exposure set E(S) is
what all yoked-arm materials and probes are restricted to.
"""

from loam.config import World
from loam.log import LogWriter


class ExposureError(Exception):
    """Exposure recorded for a fact not in the ledger."""


class ExposureTracker:
    def __init__(self, world: World, writer: LogWriter):
        self._facts = {f.id: f for f in world.facts}
        self._writer = writer
        self._counts: dict[str, int] = {}

    def record(self, fact_id: str, turn: int, node: str) -> None:
        fact = self._facts.get(fact_id)
        if fact is None:
            raise ExposureError(f"unknown fact id '{fact_id}'")
        self._counts[fact_id] = self._counts.get(fact_id, 0) + 1
        self._writer.emit("exposure", {
            "fact_id": fact_id,
            "turn": turn,
            "node": node,
            "critical": fact.critical,
            "cumulative": self._counts[fact_id],
        })

    def exposed_fact_ids(self) -> set[str]:
        return set(self._counts)

    def counts(self) -> dict[str, int]:
        return dict(self._counts)

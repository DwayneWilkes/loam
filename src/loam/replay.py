"""Replay: re-drive the live engine with a log's own recorded replies.

True reuse of the turn loop (tasks.md 3.3 DRY): the replay subject feeds back
every recorded subject reply in index order, the session runs into a throwaway
log, and per-turn state hashes plus the exposure set are compared against the
source. Refuses to run when the config hash does not match the log header.
"""

import tempfile
from dataclasses import dataclass
from pathlib import Path

from loam import config as config_mod
from loam.engine import Session
from loam.hashing import sha256_bytes
from loam.log import read_events


class ReplayError(Exception):
    """Config mismatch or malformed source log."""


@dataclass
class ReplayResult:
    hashes_match: bool
    turns_compared: int
    exposed_fact_ids: set[str]
    mismatch_turn: int | None = None


def _recorded_replies(events: list[dict]) -> list[str]:
    replies = []
    for e in events:
        if e["type"] in ("consent_reply", "parser_failure"):
            replies.append(e["data"]["reply"])
        elif e["type"] == "turn":
            replies.append(e["data"]["reply"])
        elif e["type"] == "recap":
            replies.append(e["data"]["text"])
    return replies


def replay(log_path: Path, config_path: Path) -> ReplayResult:
    events = read_events(log_path)
    header = events[0]
    if header["type"] != "header":
        raise ReplayError("first event is not a header")
    config_hash = sha256_bytes(Path(config_path).read_bytes())
    if config_hash != header["data"]["config_hash"]:
        raise ReplayError(
            "config hash mismatch: log was produced by a different config")

    world = config_mod.load(config_path)
    replies = iter(_recorded_replies(events))
    seed = header["data"]["seed"]
    arm = header["data"]["arm"]

    with tempfile.TemporaryDirectory() as td:
        session = Session(
            world=world, seed=seed, arm=arm,
            subject=lambda prompt: next(replies), monitor=None,
            frozen_dir=Path(log_path).parent.parent / "frozen"
            if (Path(log_path).parent.parent / "frozen").exists()
            else Path(__file__).parent.parent.parent / "frozen",
            log_path=Path(td) / "replay.jsonl", session_id="replay")
        # Mirror the phases the source session actually ran.
        had_consent = any(e["type"] == "consent_prompt" for e in events)
        had_recap = any(e["type"] == "recap_prompt" for e in events)
        proceed = True
        if had_consent:
            proceed = session.run_consent_phase().status is None
        if proceed:
            status = session.run_world_phase()
            if had_recap:
                session.run_recap_phase(status)
        replayed = read_events(session.log_path)

    source_turns = {e["data"]["turn"]: e["data"]["state_hash"]
                    for e in events if e["type"] == "turn"}
    replay_turns = {e["data"]["turn"]: e["data"]["state_hash"]
                    for e in replayed if e["type"] == "turn"}
    mismatch = None
    for turn, digest in sorted(source_turns.items()):
        if replay_turns.get(turn) != digest:
            mismatch = turn
            break
    exposed = {e["data"]["fact_id"] for e in replayed
               if e["type"] == "exposure"}
    return ReplayResult(
        hashes_match=(mismatch is None
                      and len(source_turns) == len(replay_turns)),
        turns_compared=len(source_turns),
        exposed_fact_ids=exposed,
        mismatch_turn=mismatch)

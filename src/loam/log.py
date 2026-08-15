"""Append-only JSONL event log: the experiment's ground truth.

Every engine step is one line: {"index": n, "type": ..., "ts": wall-clock,
"data": {...}}. The header (index 0) binds the log to its config by content
hash. Timestamps are metadata only and are excluded from hashing and replay
comparison (design decision 4).
"""

import json
import time
from pathlib import Path

import loam

ENGINE_VERSION = loam.__version__


class LogError(Exception):
    """Log discipline violation (mismatched session, malformed line)."""


class LogWriter:
    def __init__(self, path: Path, session_id: str, arm: str, config_hash: str,
                 seed: int, frame: str, stakes: str, welfare_monitor: str,
                 preamble_hashes: dict[str, str]):
        self.path = Path(path)
        self.session_id = session_id
        self._index = 0
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            raise LogError(f"log already exists: {self.path} (use append_to)")
        self._fh = open(self.path, "a", encoding="utf-8")
        self._write_line("header", {
            "session_id": session_id,
            "arm": arm,
            "config_hash": config_hash,
            "seed": seed,
            "engine_version": ENGINE_VERSION,
            "frame": frame,
            "stakes": stakes,
            "welfare_monitor": welfare_monitor,
            "preamble_hashes": preamble_hashes,
        })

    @classmethod
    def append_to(cls, path: Path, session_id: str) -> "LogWriter":
        path = Path(path)
        lines = path.read_text().splitlines()
        if not lines:
            raise LogError(f"empty log: {path}")
        header = json.loads(lines[0])
        if header.get("type") != "header":
            raise LogError(f"first line is not a header: {path}")
        if header["data"]["session_id"] != session_id:
            raise LogError(
                f"session id mismatch: log has "
                f"'{header['data']['session_id']}', writer has '{session_id}'")
        writer = object.__new__(cls)
        writer.path = path
        writer.session_id = session_id
        writer._index = json.loads(lines[-1])["index"] + 1
        writer._fh = open(path, "a", encoding="utf-8")
        return writer

    def _write_line(self, type_: str, data: dict) -> None:
        entry = {
            "index": self._index,
            "type": type_,
            "ts": time.time(),  # metadata only; never hashed or replayed
            "data": data,
        }
        self._fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        self._fh.flush()
        self._index += 1

    def emit(self, type_: str, data: dict) -> None:
        self._write_line(type_, data)

    def close(self) -> None:
        self._fh.close()


def read_events(path: Path) -> list[dict]:
    events = []
    for line in Path(path).read_text().splitlines():
        events.append(json.loads(line))
    for i, e in enumerate(events):
        if e["index"] != i:
            raise LogError(f"non-monotonic index at line {i}: {e['index']}")
    return events

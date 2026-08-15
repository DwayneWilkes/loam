"""Mnemosyne pipeline adapter: the file contract the VL pipeline consumes.

Per the 08-15 probe-stack audit: the pipeline's load_memories reads a JSON
ARRAY file (the --memories argument) of entries in the expedition writer's
shape; the mnemosyne_memories.jsonl file has zero readers and is ignored.
This adapter writes that array atomically and, for gate purposes, retrieves
by session id. SIRA retrieval inside the live pipeline is certified only by
the rehearsal quad (Task 7.4), not here; CC's reply, if it changes the shape,
is a format adaptation localized to this file.
"""

import json
import os
import tempfile
import time
from pathlib import Path


class MnemosyneFileAdapter:
    def __init__(self, memories_path: Path, entity: str):
        self.memories_path = Path(memories_path)
        self.entity = entity

    def _read(self) -> list[dict]:
        if not self.memories_path.exists():
            return []
        return json.loads(self.memories_path.read_text())

    def store(self, session_id: str, recap_text: str) -> None:
        entries = self._read()
        markers = [w for w in recap_text.split() if len(w) > 3][:5]
        entries.append({
            "id": f"loam_{session_id}_{len(entries)}",
            "content": recap_text,
            "entity": self.entity,
            "task_prompt": "session recap",
            "marker_tokens": markers,
            "session_id": session_id,
            "timestamp": time.time(),
        })
        fd, tmp = tempfile.mkstemp(dir=str(self.memories_path.parent),
                                   suffix=".tmp")
        with os.fdopen(fd, "w") as fh:
            json.dump(entries, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, self.memories_path)

    def retrieve(self, session_id: str, question: str) -> str | None:
        for entry in self._read():
            if entry["session_id"] == session_id:
                return entry["content"]
        return None

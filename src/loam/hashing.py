"""Canonical hashing shared by freeze manifest, state hashes, and log binding."""

import hashlib
import json


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_hash(obj) -> str:
    """sha256 over a canonical JSON serialization: sorted keys, no whitespace
    variance. Callers must exclude wall-clock fields before hashing."""
    payload = json.dumps(obj, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False)
    return sha256_bytes(payload.encode("utf-8"))

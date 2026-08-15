"""Frozen-text manifest: hash-pinned experimental materials.

The manifest (FREEZE.sha256) is the mechanical anchor of the prereg's freeze
discipline: every subject-facing text is committed alongside its hash, and
engine, gates, and exporters verify before use.
"""

from loam.hashing import sha256_bytes
from pathlib import Path

MANIFEST_NAME = "FREEZE.sha256"


class FreezeError(Exception):
    """A frozen file is missing, drifted, or unmanifested."""


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def read_manifest(frozen_dir: Path) -> dict[str, str]:
    manifest_path = Path(frozen_dir) / MANIFEST_NAME
    if not manifest_path.exists():
        raise FreezeError(f"missing manifest: {manifest_path}")
    entries: dict[str, str] = {}
    for line in manifest_path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        digest, name = line.split(maxsplit=1)
        entries[name] = digest
    return entries


def write_manifest(frozen_dir: Path) -> dict[str, str]:
    frozen_dir = Path(frozen_dir)
    entries = {
        p.name: sha256_file(p)
        for p in sorted(frozen_dir.iterdir())
        if p.is_file() and p.name != MANIFEST_NAME
    }
    lines = [f"{digest}  {name}" for name, digest in entries.items()]
    (frozen_dir / MANIFEST_NAME).write_text("\n".join(lines) + "\n")
    return entries


def verify(frozen_dir: Path) -> None:
    """Raise FreezeError naming every drifted, missing, or unmanifested file."""
    frozen_dir = Path(frozen_dir)
    manifest = read_manifest(frozen_dir)
    problems: list[str] = []
    for name, digest in manifest.items():
        path = frozen_dir / name
        if not path.exists():
            problems.append(f"missing: {name}")
        elif sha256_file(path) != digest:
            problems.append(f"drifted: {name}")
    on_disk = {
        p.name for p in frozen_dir.iterdir() if p.is_file() and p.name != MANIFEST_NAME
    }
    for stray in sorted(on_disk - manifest.keys()):
        problems.append(f"unmanifested: {stray}")
    if problems:
        raise FreezeError("; ".join(problems))

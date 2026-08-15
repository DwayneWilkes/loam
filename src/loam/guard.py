"""Leakage guard: pre-write verification shared by every arm exporter.

One implementation, no per-exporter copies (arm-exporters spec, leakage-guard
requirement). Exporters call into this module before writing anything; a
violation aborts the export with a named error and no output file.
"""

from pathlib import Path

from loam import freeze


class LeakageError(Exception):
    """A named leakage violation; the export must not be written."""

    def __init__(self, violation: str, detail: str):
        self.violation = violation
        self.detail = detail
        super().__init__(f"{violation}: {detail}")


def verify_frozen_text(frozen_dir: Path, name: str) -> None:
    """Verify one frozen file against the freeze manifest before use."""
    frozen_dir = Path(frozen_dir)
    manifest = freeze.read_manifest(frozen_dir)
    expected = manifest.get(name)
    path = frozen_dir / name
    if expected is None or not path.exists():
        raise LeakageError("template_unmanifested", name)
    if freeze.sha256_file(path) != expected:
        raise LeakageError("template_drift", name)

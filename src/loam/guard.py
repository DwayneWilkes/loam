"""Leakage guard: pre-write verification shared by every arm exporter.

One implementation, no per-exporter copies (arm-exporters spec, leakage-guard
requirement). Exporters call into this module before writing anything; a
violation aborts the export with a named error and no output file.
"""

import json
from pathlib import Path

from loam import freeze
from loam.config import World
from loam.status import Status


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


def verify_source_exportable(events: list[dict], log_path) -> dict:
    """Refuse a `declined` or summary-less source; permit `completed` AND
    `turn_capped` (ITT: partial sessions export against their recorded
    E(S) — spec amendment 2026-08-16, arm-exporters/Leakage guard).
    Returns the session summary for callers that need E(S)."""
    summary = next((e["data"] for e in events
                    if e["type"] == "session_summary"), None)
    if summary is None:
        raise LeakageError(
            "source_not_exportable",
            f"{log_path}: status 'in_progress' (no session_summary)")
    status = summary["status"]
    if status not in (Status.COMPLETED.value, Status.TURN_CAPPED.value):
        raise LeakageError("source_not_exportable",
                           f"{log_path}: status '{status}'")
    return summary


def _payload_content(payload: dict) -> str:
    if "text" in payload:
        return payload["text"]
    return json.dumps(payload.get("items", []), ensure_ascii=False)


def verify_export(payload: dict, events: list[dict], world: World,
                  log_path) -> None:
    """Pre-write verification of an assembled export payload against its
    source log and config. Raises LeakageError; writes nothing."""
    summary = verify_source_exportable(events, log_path)
    content = _payload_content(payload)
    for e in events:
        if e["type"] == "recap":
            for text in (e["data"].get("text"), e["data"].get("stored_text")):
                if text and text in content:
                    raise LeakageError(
                        "recap_leak", "recap text present in export output")
    exposed = set(summary["exposed_fact_ids"])
    for fact in world.facts:
        if fact.id in exposed:
            continue
        if fact.text and fact.text in content:
            raise LeakageError(
                "fact_outside_exposure",
                f"fact '{fact.id}' text present but fact not in E(S)")
        for marker in fact.markers:
            if marker and marker in content:
                raise LeakageError(
                    "fact_outside_exposure",
                    f"fact '{fact.id}' marker '{marker}' present but fact "
                    f"not in E(S)")
    ledger_markers = {m for f in world.facts for m in f.markers}
    items = payload.get("items")
    if isinstance(items, list):
        for item in items:
            if not isinstance(item, dict):
                continue
            for marker in item.get("markers", []):
                if marker not in ledger_markers:
                    raise LeakageError(
                        "unknown_marker",
                        f"marker '{marker}' absent from the fact ledger")

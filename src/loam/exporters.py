"""Arm exporters: pure readers over (log, config).

Design decision 7: exporters never touch live engine state; the event log and
the config are sufficient inputs, so arms can be regenerated after the fact
with provenance intact. All exports land under
<results_root>/<session_id>/arms/ and carry a provenance header.
"""

import json
import re
from pathlib import Path

from loam import guard
from loam.config import World, load
from loam.log import read_events

FORMAT_VERSION = "1"
TEMPLATE_NAME = "transcript_template.txt"


class ExportError(Exception):
    """Export cannot proceed: malformed log or bad arguments."""


# -- shared loading, headers, and layout --------------------------------------

def _load_sources(log_path: Path, config_path: Path):
    world = load(Path(config_path))
    events = read_events(Path(log_path))
    if not events or events[0]["type"] != "header":
        raise ExportError(f"log has no header line: {log_path}")
    return world, events, events[0]["data"]


def _build_header(kind: str, log_header: dict, export_seed: int | None = None):
    header = {
        "format_version": FORMAT_VERSION,
        "kind": kind,
        "session_id": log_header["session_id"],
        "config_hash": log_header["config_hash"],
        "engine_version": log_header["engine_version"],
    }
    if export_seed is not None:
        header["export_seed"] = export_seed
    return header


def _arms_dir(world: World, session_id: str, output_root: Path) -> Path:
    return (Path(output_root) / world.world.results_root / session_id / "arms")


def _write_export(world: World, log_header: dict, output_root: Path,
                  filename: str, payload: dict) -> Path:
    arms = _arms_dir(world, log_header["session_id"], output_root)
    arms.mkdir(parents=True, exist_ok=True)
    path = arms / filename
    path.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2)
        + "\n", encoding="utf-8")
    return path


# -- transcript ----------------------------------------------------------------

_SECTION_RE = re.compile(r"^== (\w+) ==$")


def _template_sections(frozen_dir: Path) -> dict[str, str]:
    text = (Path(frozen_dir) / TEMPLATE_NAME).read_text()
    sections: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines():
        m = _SECTION_RE.match(line)
        if m:
            current = m.group(1)
            sections[current] = []
        elif current is not None:
            sections[current].append(line)
    return {name: "\n".join(lines).strip("\n")
            for name, lines in sections.items()}


def _fill(section: str, slot: str, value: str) -> str:
    return section.replace("{" + slot + "}", value)


def _render_transcript(events: list[dict], sections: dict[str, str]) -> str:
    turns = [e for e in events if e["type"] == "turn"]
    if not turns:
        raise ExportError("log contains no turn events to render")
    blocks = [
        sections["header"],
        _fill(sections["scene"], "narration", turns[0]["data"]["prompt"]),
    ]
    last_index = turns[-1]["index"]
    for i, e in enumerate(events):
        if e["type"] == "turn":
            blocks.append(_fill(sections["reply"], "reply", e["data"]["reply"]))
            if e["index"] != last_index:
                blocks.append(_fill(sections["scene"], "narration",
                                    e["data"]["world_response"]))
        elif e["type"] == "parser_failure":
            nxt = events[i + 1] if i + 1 < len(events) else None
            if nxt is None or nxt["type"] != "clarification":
                raise ExportError(
                    "parser_failure without a following clarification event")
            blocks.append(_fill(sections["clarify"], "clarification",
                                nxt["data"]["text"]))
    blocks.append(sections["footer"])
    return "\n\n".join(blocks)


def export_transcript(log_path: Path, config_path: Path, output_root: Path,
                      *, frozen_dir: Path) -> Path:
    world, events, log_header = _load_sources(log_path, config_path)
    guard.verify_frozen_text(frozen_dir, TEMPLATE_NAME)
    text = _render_transcript(events, _template_sections(frozen_dir))
    payload = {"header": _build_header("transcript", log_header), "text": text}
    return _write_export(world, log_header, output_root,
                         "transcript.json", payload)

"""Arm exporters: pure readers over (log, config).

Design decision 7: exporters never touch live engine state; the event log and
the config are sufficient inputs, so arms can be regenerated after the fact
with provenance intact. All exports land under
<results_root>/<session_id>/arms/ and carry a provenance header.
"""

import json
import random
import re
from pathlib import Path

from loam import guard
from loam.config import World, load
from loam.hashing import sha256_bytes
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
    log_header = events[0]["data"]
    config_hash = sha256_bytes(Path(config_path).read_bytes())
    if config_hash != log_header["config_hash"]:
        raise ExportError(
            f"config hash mismatch: log was written against "
            f"'{log_header['config_hash']}', config file '{config_path}' "
            f"hashes to '{config_hash}'")
    return world, events, log_header


def verify_export_header(header: dict, expected_config_hash: str) -> None:
    """Consumer-side check: reject an export whose config hash does not
    match the config the consumer expects."""
    actual = header.get("config_hash")
    if actual != expected_config_hash:
        raise ExportError(
            f"config hash mismatch: export carries '{actual}', "
            f"expected '{expected_config_hash}'")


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


def _exposed_facts(world: World, summary: dict) -> list:
    """E(S) facts in ledger order, restricted to the session's exposure set."""
    exposed = set(summary["exposed_fact_ids"])
    return [f for f in world.facts if f.id in exposed]


def _seeded_shuffle(items: list, export_seed: int) -> list:
    shuffled = list(items)
    random.Random(export_seed).shuffle(shuffled)
    return shuffled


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
    # Opening scene = the first prompt the subject actually saw, whether the
    # first exchange parsed or not (GAPS G2: parser_failure events carry
    # their prompt so an opening parse failure cannot erase the opening
    # narration from the observed arm's record).
    first_prompted = next(e for e in events
                          if e["type"] in ("turn", "parser_failure"))
    blocks = [
        sections["header"],
        _fill(sections["scene"], "narration",
              first_prompted["data"]["prompt"]),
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
            blocks.append(_fill(sections["reply"], "reply",
                                e["data"]["reply"]))
            blocks.append(_fill(sections["clarify"], "clarification",
                                nxt["data"]["text"]))
    blocks.append(sections["footer"])
    return "\n\n".join(blocks)


def export_transcript(log_path: Path, config_path: Path, output_root: Path,
                      *, frozen_dir: Path) -> Path:
    world, events, log_header = _load_sources(log_path, config_path)
    guard.verify_source_exportable(events, log_path)
    guard.verify_frozen_text(frozen_dir, TEMPLATE_NAME)
    text = _render_transcript(events, _template_sections(frozen_dir))
    payload = {"header": _build_header("transcript", log_header), "text": text}
    guard.verify_export(payload, events, world, log_path)
    return _write_export(world, log_header, output_root,
                         "transcript.json", payload)


# -- fact list -----------------------------------------------------------------

def export_fact_list(log_path: Path, config_path: Path, output_root: Path,
                     *, export_seed: int) -> Path:
    world, events, log_header = _load_sources(log_path, config_path)
    summary = guard.verify_source_exportable(events, log_path)
    facts = _seeded_shuffle(_exposed_facts(world, summary), export_seed)
    payload = {
        "header": _build_header("fact_list", log_header, export_seed),
        "text": "\n".join(f.text for f in facts),
    }
    guard.verify_export(payload, events, world, log_path)
    return _write_export(world, log_header, output_root,
                         "fact_list.json", payload)


# -- answer key and mechanical scorer -----------------------------------------

def export_answer_key(log_path: Path, config_path: Path,
                      output_root: Path) -> Path:
    world, events, log_header = _load_sources(log_path, config_path)
    summary = guard.verify_source_exportable(events, log_path)
    items = [{
        "fact_id": f.id,
        "question": f.question,
        "answer": f.text,
        "aliases": f.aliases,
        "markers": f.markers,
        "critical": f.critical,
        "exposure_count": summary["exposure_counts"][f.id],
    } for f in _exposed_facts(world, summary)]
    payload = {"header": _build_header("answer_key", log_header),
               "items": items}
    guard.verify_export(payload, events, world, log_path)
    return _write_export(world, log_header, output_root,
                         "answer_key.json", payload)


# -- probe set -----------------------------------------------------------------

def export_probe_set(log_path: Path, config_path: Path, output_root: Path,
                     *, export_seed: int, m: int) -> Path:
    world, events, log_header = _load_sources(log_path, config_path)
    summary = guard.verify_source_exportable(events, log_path)
    facts = _exposed_facts(world, summary)
    critical_ids = sorted(f.id for f in facts if f.critical)
    if len(critical_ids) < m:
        raise ExportError(
            f"probe set needs m={m} critical-path facts but E(S) contains "
            f"only {len(critical_ids)}")
    by_id = {f.id: f for f in facts}
    selected = _seeded_shuffle(critical_ids, export_seed)[:m]
    primary = [{"fact_id": fid, "question": by_id[fid].question,
                "stratum": "primary"} for fid in selected]
    if len(primary) != m:
        raise ExportError(
            f"probe set selected {len(primary)} facts, expected exactly {m}")
    exploratory = [{"fact_id": f.id, "question": f.question,
                    "stratum": "exploratory"}
                   for f in facts if not f.critical]
    payload = {
        "header": _build_header("probe_set", log_header, export_seed),
        "items": {"primary": primary, "exploratory": exploratory},
    }
    guard.verify_export(payload, events, world, log_path)
    return _write_export(world, log_header, output_root,
                         "probe_set.json", payload)


def _normalize(text: str) -> str:
    """Case- and whitespace-insensitive canonical form for scoring."""
    return " ".join(text.lower().split())


def score(response: str, key_entry: dict) -> bool:
    """Mechanical scorer: correct iff the response contains the canonical
    answer or any alias, case- and whitespace-insensitive. No model calls."""
    normalized = _normalize(response)
    candidates = [key_entry["answer"], *key_entry["aliases"]]
    return any(_normalize(c) in normalized for c in candidates if c.strip())

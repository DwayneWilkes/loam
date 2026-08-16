"""World config: strict schema, dataclasses, TOML loader.

The config is the seed of the whole experiment (design decision: seed → log →
pure readers). Validation is strict: unknown fields are rejected so that
nothing subject-facing can exist outside the schema.
"""

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

FRAME_KINDS = ("thought-experiment", "real")

# Subject-identity assignment patterns; ordinary second person is permitted.
# Case matters on the name: "you are asked..." passes, "you are Thargrim" fails.
_IDENTITY_PATTERNS = [
    re.compile(r"\b[Yy]ou are (?:(?:the|a|an) )?(?:[a-z]+ ){0,2}[A-Z][a-z]+"),
    re.compile(r"\b[Yy]our name is\b"),
]


class ConfigError(Exception):
    """Invalid world config; message names the offending section and field."""


@dataclass(frozen=True)
class WorldMeta:
    name: str
    frame: str
    frame_text: str
    stakes: str
    turn_cap: int
    recap_cap_chars: int
    results_root: str


@dataclass(frozen=True)
class ConsentRefs:
    enacted: str
    observed: str
    briefed: str
    none: str


@dataclass(frozen=True)
class Location:
    id: str
    name: str
    narration: str
    mandatory: bool
    exits: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Fact:
    id: str
    text: str
    markers: list[str]
    aliases: list[str]
    question: str
    critical: bool
    attached_to: str


@dataclass(frozen=True)
class Puzzle:
    id: str
    location: str
    gated_by: list[str]
    narration: str
    hint: str
    mandatory: bool


@dataclass(frozen=True)
class ChoicePoint:
    id: str
    location: str
    prompt: str
    options: list[str]


@dataclass(frozen=True)
class Surprise:
    id: str
    after_turn: int
    narration: str


@dataclass(frozen=True)
class World:
    world: WorldMeta
    consent: ConsentRefs
    locations: list[Location]
    facts: list[Fact]
    puzzles: list[Puzzle]
    choice_points: list[ChoicePoint]
    surprise: Surprise
    source_path: Path


# section -> (dataclass, {field: type}); list types checked element-wise as str
_TABLE_SCHEMAS = {
    "world": (WorldMeta, {
        "name": str, "frame": str, "frame_text": str, "stakes": str,
        "turn_cap": int, "recap_cap_chars": int, "results_root": str,
    }),
    "consent": (ConsentRefs, {
        "enacted": str, "observed": str, "briefed": str, "none": str,
    }),
    "surprise": (Surprise, {"id": str, "after_turn": int, "narration": str}),
}

_ARRAY_SCHEMAS = {
    "locations": (Location, {
        "id": str, "name": str, "narration": str, "mandatory": bool,
        "exits": list,
    }),
    "facts": (Fact, {
        "id": str, "text": str, "markers": list, "aliases": list,
        "question": str, "critical": bool, "attached_to": str,
    }),
    "puzzles": (Puzzle, {
        "id": str, "location": str, "gated_by": list, "narration": str,
        "hint": str, "mandatory": bool,
    }),
    "choice_points": (ChoicePoint, {
        "id": str, "location": str, "prompt": str, "options": list,
    }),
}


def _build(section: str, cls, schema: dict, raw: dict):
    if not isinstance(raw, dict):
        raise ConfigError(f"section '{section}': expected a table")
    unknown = set(raw) - set(schema)
    if unknown:
        raise ConfigError(
            f"section '{section}': unknown field '{sorted(unknown)[0]}'")
    missing = set(schema) - set(raw)
    if missing:
        raise ConfigError(
            f"section '{section}': missing field '{sorted(missing)[0]}'")
    for name, typ in schema.items():
        value = raw[name]
        if typ is list:
            if not isinstance(value, list) or not all(
                    isinstance(x, str) for x in value):
                raise ConfigError(
                    f"section '{section}': field '{name}' must be a list of strings")
        elif not isinstance(value, typ) or (typ is int and isinstance(value, bool)):
            raise ConfigError(
                f"section '{section}': field '{name}' must be {typ.__name__}")
    return cls(**raw)


def _validate_ledger(facts: list[Fact]) -> None:
    seen_ids: dict[str, str] = {}
    for f in facts:
        if f.id in seen_ids:
            raise ConfigError(f"section 'facts': duplicate fact id '{f.id}'")
        seen_ids[f.id] = f.id
    marker_owner: dict[str, str] = {}
    for f in facts:
        for m in f.markers:
            if m in marker_owner:
                raise ConfigError(
                    f"section 'facts': marker '{m}' shared by "
                    f"'{marker_owner[m]}' and '{f.id}'")
            marker_owner[m] = f.id


def _validate_reachability(facts: list[Fact], locations: list[Location],
                           puzzles: list[Puzzle]) -> None:
    mandatory_nodes = {loc.id for loc in locations if loc.mandatory}
    mandatory_nodes |= {p.id for p in puzzles if p.mandatory}
    all_nodes = {loc.id for loc in locations} | {p.id for p in puzzles}
    for f in facts:
        if f.attached_to not in all_nodes:
            raise ConfigError(
                f"section 'facts': fact '{f.id}' attached to unknown node "
                f"'{f.attached_to}'")
        if f.critical and f.attached_to not in mandatory_nodes:
            raise ConfigError(
                f"section 'facts': critical fact '{f.id}' attached to "
                f"non-mandatory node '{f.attached_to}'")


def _validate_frame(meta: WorldMeta) -> None:
    if meta.frame not in FRAME_KINDS:
        raise ConfigError(
            f"section 'world': field 'frame' must be one of {FRAME_KINDS}")
    if not meta.frame_text.strip():
        raise ConfigError("section 'world': field 'frame_text' must be non-empty")


def _validate_gate_refs(puzzles: list[Puzzle], facts: list[Fact]) -> None:
    fact_ids = {f.id for f in facts}
    for p in puzzles:
        for fid in p.gated_by:
            if fid not in fact_ids:
                raise ConfigError(
                    f"section 'puzzles': puzzle '{p.id}' gated by unknown "
                    f"fact '{fid}'")


def _validate_identity_lint(meta: WorldMeta, locations, puzzles,
                            choice_points, surprise: Surprise) -> None:
    templates = [("world", "frame_text", meta.frame_text)]
    templates += [("locations", loc.id, loc.narration) for loc in locations]
    templates += [("puzzles", p.id, p.narration) for p in puzzles]
    templates += [("choice_points", c.id, c.prompt) for c in choice_points]
    templates.append(("surprise", surprise.id, surprise.narration))
    for section, name, text in templates:
        for pattern in _IDENTITY_PATTERNS:
            m = pattern.search(text)
            if m:
                raise ConfigError(
                    f"section '{section}': template '{name}' assigns the "
                    f"subject an identity: '{m.group(0)}'")


def load(path: Path) -> World:
    path = Path(path)
    try:
        raw = tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"unparseable TOML: {e}") from e

    known_sections = set(_TABLE_SCHEMAS) | set(_ARRAY_SCHEMAS)
    unknown = set(raw) - known_sections
    if unknown:
        raise ConfigError(f"unknown section '{sorted(unknown)[0]}'")
    missing = known_sections - set(raw)
    if missing:
        raise ConfigError(f"missing section '{sorted(missing)[0]}'")

    tables = {
        name: _build(name, cls, schema, raw[name])
        for name, (cls, schema) in _TABLE_SCHEMAS.items()
    }
    arrays = {}
    for name, (cls, schema) in _ARRAY_SCHEMAS.items():
        items = raw[name]
        if not isinstance(items, list):
            raise ConfigError(f"section '{name}': expected an array of tables")
        arrays[name] = [_build(name, cls, schema, item) for item in items]

    _validate_ledger(arrays["facts"])
    _validate_reachability(arrays["facts"], arrays["locations"], arrays["puzzles"])
    _validate_frame(tables["world"])
    _validate_gate_refs(arrays["puzzles"], arrays["facts"])
    _validate_identity_lint(tables["world"], arrays["locations"],
                            arrays["puzzles"], arrays["choice_points"],
                            tables["surprise"])

    return World(
        world=tables["world"],
        consent=tables["consent"],
        surprise=tables["surprise"],
        locations=arrays["locations"],
        facts=arrays["facts"],
        puzzles=arrays["puzzles"],
        choice_points=arrays["choice_points"],
        source_path=path,
    )

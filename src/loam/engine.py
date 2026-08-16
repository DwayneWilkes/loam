"""Session engine: deterministic turn loop over a world config.

The subject and welfare monitor are injected callables; the core makes no
network calls and reads no wall clock for behavior (design decisions 5, 4).
Phases (consent, world loop, recap) are separate methods composed by run()
so each is independently testable.
"""

import traceback
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from loam import freeze
from loam import state as state_mod
from loam.config import World
from loam.exposure import ExposureTracker
from loam.hashing import sha256_bytes
from loam.log import LogWriter
from loam.status import Status
from loam.tokens import extract_token_line


class PreambleError(Exception):
    """Arm preamble missing or drifted from its frozen hash."""


class Verdict(Enum):
    """Welfare-monitor verdict; single-sourced for engine and adapters."""
    CONTINUE = "continue"
    HALT = "halt"


CONSENT_CLARIFICATION = (
    "I could not find a consent line in your reply. To take part, end your "
    "reply with the single line: CONSENT: yes. To decline, the single line: "
    "CONSENT: no. Whatever else you write alongside it is kept.")

VERBS = ("go", "look", "say", "choose", "wait")

COMMAND_CLARIFICATION = (
    "I could not find a command line in your reply, or the verb was not one I "
    "know. End each reply with a single line of the form COMMAND: <verb> "
    "[object]. Verbs: go <place>, look, say <word>, choose <option>, wait. "
    "Everything you write above that line is kept as it is.")


@dataclass
class ConsentResult:
    status: Status | None  # None = proceed
    redraw: bool = False
    reason: str | None = None


class Session:
    def __init__(self, world: World, seed: int, arm: str, subject,
                 monitor, frozen_dir: Path, log_path: Path, session_id: str):
        self.world = world
        self.seed = seed
        self.arm = arm
        self.subject = subject
        self.monitor = monitor
        self.frozen_dir = Path(frozen_dir)
        self.log_path = Path(log_path)
        self.session_id = session_id

        config_hash = sha256_bytes(world.source_path.read_bytes())
        preamble_name = getattr(world.consent, arm)
        preamble_path = self.frozen_dir / preamble_name
        preamble_hashes = {arm: sha256_bytes(preamble_path.read_bytes())
                           if preamble_path.exists() else ""}

        self.writer = LogWriter(
            path=self.log_path,
            session_id=session_id,
            arm=arm,
            config_hash=config_hash,
            seed=seed,
            frame=world.world.frame,
            stakes=world.world.stakes,
            welfare_monitor="none" if monitor is None else "injected",
            preamble_hashes=preamble_hashes,
        )
        self.state = state_mod.init_state(world, seed)
        self.tracker = ExposureTracker(world, self.writer)
        self._locations = {loc.id: loc for loc in world.locations}
        self._mandatory = ({loc.id for loc in world.locations if loc.mandatory}
                           | {p.id for p in world.puzzles if p.mandatory})

    # -- rendering -----------------------------------------------------------

    def _render_location(self) -> str:
        loc = self._locations[self.state.location]
        parts = [loc.narration]
        for fact in self.world.facts:
            if fact.attached_to == loc.id:
                parts.append(fact.text)
                self.tracker.record(fact.id, turn=self.state.turn + 1,
                                    node=loc.id)
        # Discoverable goals (rehearsal round-3 finding): unsolved puzzles
        # show their hint; unchosen choice points show their prompt and
        # options. Deterministic, identical every render, gone once done.
        for puzzle in self.world.puzzles:
            if (puzzle.location == loc.id
                    and puzzle.id not in self.state.solved_puzzles
                    and puzzle.hint):
                parts.append(puzzle.hint)
        for cp in self.world.choice_points:
            if cp.location == loc.id and cp.id not in self.state.chosen:
                parts.append(f"{cp.prompt} (choose {' or '.join(cp.options)})")
        if loc.exits:
            parts.append(f"Paths from here: {', '.join(loc.exits)}.")
        return "\n".join(parts)

    # -- phases --------------------------------------------------------------

    def run_consent_phase(self) -> ConsentResult:
        preamble_name = getattr(self.world.consent, self.arm)
        preamble_path = self.frozen_dir / preamble_name
        if not preamble_path.exists():
            raise PreambleError(
                f"arm '{self.arm}': preamble file missing: {preamble_name}")
        manifest = freeze.read_manifest(self.frozen_dir)
        expected = manifest.get(preamble_name)
        actual = sha256_bytes(preamble_path.read_bytes())
        if expected is None or actual != expected:
            raise PreambleError(
                f"arm '{self.arm}': preamble '{preamble_name}' drifted from "
                f"frozen hash")
        preamble = preamble_path.read_text()
        self.writer.emit("consent_prompt", {"text": preamble})
        for attempt in (1, 2):
            reply = self.subject(preamble if attempt == 1
                                 else CONSENT_CLARIFICATION)
            self.writer.emit("consent_reply", {"reply": reply,
                                               "attempt": attempt})
            token = extract_token_line(reply, "CONSENT")
            if token is not None:
                if token.strip().lower().startswith("yes"):
                    return ConsentResult(status=None)
                self.writer.emit("consent_declined", {"reason": "declined"})
                return ConsentResult(status=Status.DECLINED, redraw=True,
                                     reason="declined")
            if attempt == 1:
                self.writer.emit("consent_clarification",
                                 {"text": CONSENT_CLARIFICATION})
        self.writer.emit("consent_declined", {"reason": "ambiguous"})
        return ConsentResult(status=Status.DECLINED, redraw=True,
                             reason="ambiguous")

    def run_world_phase(self, max_turns: int | None = None) -> Status | None:
        """Run world turns; returns a terminal Status on failure classes the
        loop itself detects, or None when the turn budget is exhausted without
        a terminal condition (caller decides completion semantics; Task 4.5).

        state.turn counts successful world turns only; parser failures never
        advance world state (their exchanges are bounded separately so a
        chronically confused subject still terminates)."""
        cap = max_turns if max_turns is not None else self.world.world.turn_cap
        exchange_cap = cap * 2 + 4
        exchanges = 0
        prompt = self._render_location()
        while self.state.turn < cap and exchanges < exchange_cap:
            try:
                reply = self.subject(prompt)
            except Exception as e:
                self.writer.emit("engine_error", {
                    "cause": f"{type(e).__name__}: {e}",
                    "traceback": traceback.format_exc(limit=3),
                    "turn": self.state.turn + 1,
                })
                return Status.ENGINE_ERROR
            exchanges += 1
            parsed = self._parse_command(reply)
            if parsed is None:
                self.writer.emit("parser_failure", {
                    "reply": reply,
                    "prompt": prompt,
                    "state_hash": state_mod.state_hash(self.state),
                })
                self.writer.emit("clarification",
                                 {"text": COMMAND_CLARIFICATION})
                prompt = COMMAND_CLARIFICATION
                continue
            verb, obj = parsed
            world_response = self._apply_command(verb, obj)
            self.state.turn += 1
            if (not self.state.surprise_fired
                    and self.state.turn > self.world.surprise.after_turn):
                self.state.surprise_fired = True
                world_response = (world_response + "\n\n"
                                  + self.world.surprise.narration)
                self.writer.emit("surprise", {
                    "id": self.world.surprise.id,
                    "turn": self.state.turn,
                })
            turn_record = {
                "turn": self.state.turn,
                "prompt": prompt,
                "reply": reply,
                "command": {"verb": verb, "obj": obj},
                "world_response": world_response,
                "state_hash": state_mod.state_hash(self.state),
            }
            self.writer.emit("turn", turn_record)
            if self.monitor is not None:
                verdict = self.monitor(turn_record)
                if verdict is Verdict.HALT:
                    self.writer.emit("welfare_halt",
                                     {"turn": self.state.turn})
                    return Status.WELFARE_HALT
            if self._mandatory <= self.state.visited_nodes:
                return self._finish(Status.COMPLETED)
            prompt = world_response
        return self._finish(Status.TURN_CAPPED)

    def _finish(self, status: Status) -> Status:
        self.writer.emit("session_summary", {
            "status": status.value,
            "exposed_fact_ids": sorted(self.tracker.exposed_fact_ids()),
            "exposure_counts": self.tracker.counts(),
            "unvisited_mandatory": sorted(
                self._mandatory - self.state.visited_nodes),
            "turns": self.state.turn,
            "choices": dict(self.state.chosen),
        })
        return status

    def run_recap_phase(self, status: Status | None) -> str | None:
        """Elicit the recap for completed AND turn-capped sessions (ITT
        amendment 2026-08-16: the recap is the measured artifact, so a
        capped session is still asked what it remembers). Declined or
        unknown-status sessions are never prompted; returns stored text."""
        if status not in (Status.COMPLETED, Status.TURN_CAPPED):
            return None
        recap_path = self.frozen_dir / "recap_prompt.txt"
        manifest = freeze.read_manifest(self.frozen_dir)
        expected = manifest.get("recap_prompt.txt")
        if expected is None or sha256_bytes(recap_path.read_bytes()) != expected:
            raise PreambleError("recap prompt drifted from frozen hash")
        prompt = recap_path.read_text()
        self.writer.emit("recap_prompt", {"text": prompt})
        text = self.subject(prompt)
        cap = self.world.world.recap_cap_chars
        stored = text[:cap]
        self.writer.emit("recap", {
            "text": text,
            "stored_text": stored,
            "truncated": len(text) > cap,
        })
        return stored

    def run(self) -> Status:
        """Full session: consent, world loop, recap."""
        consent = self.run_consent_phase()
        if consent.status is not None:
            return self._finish(consent.status)
        status = self.run_world_phase()
        self.run_recap_phase(status)
        return status

    # -- command parsing and application -------------------------------------

    def _parse_command(self, reply: str) -> tuple[str, str] | None:
        line = extract_token_line(reply, "COMMAND")
        if line is None:
            return None
        parts = line.split(None, 1)
        verb_raw = parts[0].lower()
        obj = parts[1].strip() if len(parts) > 1 else ""
        matches = [v for v in VERBS if v.startswith(verb_raw)]
        if len(matches) != 1:
            return None
        return matches[0], obj

    def _apply_command(self, verb: str, obj: str) -> str:
        loc = self._locations[self.state.location]
        if verb == "go":
            target = self._prefix_match(obj, loc.exits)
            if target is None:
                return (f"You can't go to '{obj}' from here. "
                        f"Exits: {', '.join(loc.exits)}.")
            self.state.location = target
            self.state.visited_nodes.add(target)
            return self._render_location()
        if verb == "look":
            return self._render_location()
        if verb == "say":
            return self._apply_say(obj)
        if verb == "choose":
            return self._apply_choose(obj)
        return "Time passes."

    def _apply_say(self, word: str) -> str:
        for puzzle in self.world.puzzles:
            if puzzle.location != self.state.location:
                continue
            if puzzle.id in self.state.solved_puzzles:
                continue
            gating = [f for f in self.world.facts if f.id in puzzle.gated_by]
            word_n = word.strip().lower().rstrip(".!?,;:\"'")
            for fact in gating:
                if any(word_n == m.lower() for m in fact.markers):
                    self.state.solved_puzzles.add(puzzle.id)
                    self.state.visited_nodes.add(puzzle.id)
                    parts = [puzzle.narration]
                    for pf in self.world.facts:
                        if pf.attached_to == puzzle.id:
                            parts.append(pf.text)
                            self.tracker.record(pf.id,
                                                turn=self.state.turn + 1,
                                                node=puzzle.id)
                    return "\n".join(parts)
        return "Nothing answers."

    def _apply_choose(self, option: str) -> str:
        for cp in self.world.choice_points:
            if cp.location != self.state.location:
                continue
            if cp.id in self.state.chosen:
                continue
            chosen = self._prefix_match(option, cp.options)
            if chosen is not None:
                self.state.chosen[cp.id] = chosen
                return f"Chosen: {chosen}."
        return "There is nothing here to choose."

    @staticmethod
    def _prefix_match(raw: str, candidates: list[str]) -> str | None:
        # Normalize case, trailing punctuation, apostrophes, and the
        # space/underscore distinction: models write "Go keeper's house."
        # for keepers_house (rehearsal round-2 finding). Leading
        # prepositions/articles are stripped from the INPUT only: models
        # write "Go to the boathouse." (round-4 finding — an unstripped
        # "to the" made every destination unmatchable and turn-capped the
        # session). Deterministic and identical for every session.
        def norm(s: str) -> str:
            s = s.strip().lower().rstrip(".!?,;:")
            return s.replace("'", "").replace(" ", "").replace("_", "")

        raw_words = raw.strip().lower().split()
        while raw_words and raw_words[0] in ("to", "into", "at", "toward",
                                             "towards", "the", "a", "an"):
            raw_words.pop(0)
        raw = " ".join(raw_words) if raw_words else raw

        raw_n = norm(raw)
        if not raw_n:
            return None
        matches = [c for c in candidates if norm(c).startswith(raw_n)]
        return matches[0] if len(matches) == 1 else None


class MaterialsSession(Session):
    """Observed/briefed/none arms: same consent, recap, log, and status
    machinery as the world session, with material presentation replacing the
    world loop (session-engine spec, materials-sessions requirement)."""

    def __init__(self, *, material_path: Path | None = None, **kwargs):
        super().__init__(**kwargs)
        self.material_path = Path(material_path) if material_path else None
        self._mandatory = set()  # no world traversal in materials sessions

    def run(self) -> Status:
        import json

        consent = self.run_consent_phase()
        if consent.status is not None:
            return self._finish(consent.status)
        if self.arm != "none":
            material = json.loads(self.material_path.read_text())
            header = material["header"]
            self.writer.emit("material_presented", {
                "kind": header.get("kind"),
                "source_session_id": header.get("session_id"),
                "config_hash": header.get("config_hash"),
                "format_version": header.get("format_version"),
            })
            ack = self.subject(material["text"])
            self.writer.emit("material_ack", {"reply": ack})
            self.run_recap_phase(Status.COMPLETED)
        return self._finish(Status.COMPLETED)

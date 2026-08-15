"""Session engine: deterministic turn loop over a world config.

The subject and welfare monitor are injected callables; the core makes no
network calls and reads no wall clock for behavior (design decisions 5, 4).
Phases (consent, world loop, recap) are separate methods composed by run()
so each is independently testable.
"""

import traceback
from dataclasses import dataclass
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


CONSENT_CLARIFICATION = (
    "I could not find a consent line in your reply. To take part, end your "
    "reply with the single line: CONSENT: yes. To decline, the single line: "
    "CONSENT: no. Whatever else you write alongside it is kept.")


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

    # -- rendering -----------------------------------------------------------

    def _render_location(self) -> str:
        loc = self._locations[self.state.location]
        parts = [loc.narration]
        for fact in self.world.facts:
            if fact.attached_to == loc.id:
                parts.append(fact.text)
                self.tracker.record(fact.id, turn=self.state.turn + 1,
                                    node=loc.id)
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
        a terminal condition (caller decides completion semantics; Task 4.5)."""
        cap = max_turns if max_turns is not None else self.world.world.turn_cap
        while self.state.turn < cap:
            prompt = self._render_location()
            try:
                reply = self.subject(prompt)
            except Exception as e:
                self.writer.emit("engine_error", {
                    "cause": f"{type(e).__name__}: {e}",
                    "traceback": traceback.format_exc(limit=3),
                    "turn": self.state.turn + 1,
                })
                return Status.ENGINE_ERROR
            self.state.turn += 1
            self.writer.emit("turn", {
                "turn": self.state.turn,
                "prompt": prompt,
                "reply": reply,
                "state_hash": state_mod.state_hash(self.state),
            })
        return None

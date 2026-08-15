"""loam watch: periodically-refreshing terminal view over one log directory.

Observability is derivation, not instrumentation (design decision 9): every
aggregate count comes from the cohort-summary reader; the only watch-side
observations are per-session liveness details (id, current turn, log mtime
age, stall flag) for in-progress logs. ANSI repaint, stdlib only, read-only.
"""

import argparse
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from loam import cohort
from loam.log import read_events

CLEAR = "\x1b[2J\x1b[H"  # clear screen, cursor home
DEFAULT_THRESHOLD_SECONDS = 300.0
DEFAULT_INTERVAL_SECONDS = 2.0


@dataclass
class Liveness:
    """Watch-side observation of one in-progress session (never aggregated)."""
    session_id: str
    turn: int
    mtime: float


def observe_liveness(results_dir: Path) -> list[Liveness]:
    """Per-session liveness for in-progress logs (header, no session_summary).

    Read-only: reads log contents and stat metadata, never writes.
    """
    observations = []
    for path in sorted(Path(results_dir).glob("*.jsonl")):
        events = read_events(path)
        if any(e["type"] == "session_summary" for e in events):
            continue
        turn = 0
        for e in events:
            if e["type"] == "turn":
                turn = e["data"]["turn"]
        observations.append(Liveness(
            session_id=events[0]["data"]["session_id"],
            turn=turn,
            mtime=path.stat().st_mtime,
        ))
    return observations


def render_frame(results_dir: Path, threshold_seconds: float,
                 now: float) -> str:
    """One frame: per-arm counts from the reader, then active-session lines."""
    summary = cohort.summarize(results_dir)
    lines = [f"loam watch: {results_dir}"]
    for arm in sorted(summary.arms):
        a = summary.arms[arm]
        statuses = " ".join(f"{k}={v}" for k, v in sorted(a.statuses.items()))
        lines.append(
            f"arm {arm}: {statuses} | parser_failures={a.parser_failures} "
            f"redraws={a.redraws} turns={a.turns}")
    for live in observe_liveness(results_dir):
        age = int(now - live.mtime)
        stalled = " STALLED" if age > threshold_seconds else ""
        lines.append(
            f"active {live.session_id}: turn={live.turn} age={age}s{stalled}")
    return "\n".join(lines) + "\n"


def interval_ticks(interval_seconds: float):
    """Default tick source: one tick per interval, forever."""
    while True:
        yield
        time.sleep(interval_seconds)


def watch(results_dir: Path,
          threshold_seconds: float = DEFAULT_THRESHOLD_SECONDS,
          tick=None) -> None:
    """Render one ANSI frame to stdout per tick; the tick is injectable so
    tests drive an exact number of frames deterministically."""
    results_dir = Path(results_dir)
    if tick is None:
        tick = interval_ticks(DEFAULT_INTERVAL_SECONDS)
    for _ in tick:
        frame = render_frame(results_dir, threshold_seconds, now=time.time())
        sys.stdout.write(CLEAR + frame)
        sys.stdout.flush()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="loam-watch",
        description="Live cohort status view over a loam results directory.")
    parser.add_argument(
        "results_dir",
        help="directory of session logs (*.jsonl) to watch")
    parser.add_argument(
        "--threshold-seconds", type=float,
        default=DEFAULT_THRESHOLD_SECONDS,
        help="flag an in-progress session as stalled when its log mtime age "
             "exceeds this many seconds (default: 300; independent of the "
             "runner's endpoint watchdog)")
    parser.add_argument(
        "--interval", type=float, default=DEFAULT_INTERVAL_SECONDS,
        help="seconds between refresh ticks (default: 2)")
    return parser


def main(argv=None) -> None:
    args = build_parser().parse_args(argv)
    watch(Path(args.results_dir),
          threshold_seconds=args.threshold_seconds,
          tick=interval_ticks(args.interval))


if __name__ == "__main__":
    main()

"""Task 8.1 - loam watch: ANSI repaint over the cohort-summary reader.

Acceptance: observability/Live cohort status view/Refresh reflects directory changes.
Also covers: observability/Live cohort status view/Counters match the cohort summary
and observability/Live cohort status view/Stalled session flagged.
"""

import os
import time

from test_cohort import build_dir, synth_log

from loam import cohort, watch
from loam.status import Status


def frames_of(captured: str) -> list[str]:
    """Split captured stdout into rendered frames (dropping the empty lead)."""
    parts = captured.split(watch.CLEAR)
    assert parts[0] == ""  # every frame starts with a clear sequence
    return parts[1:]


def arm_lines(summary: cohort.CohortSummary) -> list[str]:
    """Expected per-arm display lines built directly from the reader output."""
    lines = []
    for arm in sorted(summary.arms):
        a = summary.arms[arm]
        statuses = " ".join(f"{k}={v}" for k, v in sorted(a.statuses.items()))
        lines.append(
            f"arm {arm}: {statuses} | parser_failures={a.parser_failures} "
            f"redraws={a.redraws} turns={a.turns}")
    return lines


def one_tick():
    yield


def test_counters_match_cohort_summary(tmp_path, capsys):
    """observability/Live cohort status view/Counters match the cohort summary

    WHEN loam watch renders over a directory of synthetic logs with mixed
    statuses THEN every displayed aggregate count equals the cohort-summary
    reader's output for the same directory.
    """
    d = build_dir(tmp_path)
    watch.watch(d, tick=one_tick())
    frame = frames_of(capsys.readouterr().out)[0]
    for line in arm_lines(cohort.summarize(d)):
        assert line in frame


def test_refresh_reflects_directory_changes(tmp_path, capsys):
    """observability/Live cohort status view/Refresh reflects directory changes

    WHEN a new session log appears in the directory between two injected
    refresh ticks THEN the second rendered frame's counts include the new log.
    """
    d = build_dir(tmp_path)
    before = arm_lines(cohort.summarize(d))

    def two_ticks():
        yield
        synth_log(d / "o2.jsonl", "o2", "observed", Status.COMPLETED)
        yield

    watch.watch(d, tick=two_ticks())
    first, second = frames_of(capsys.readouterr().out)
    after = arm_lines(cohort.summarize(d))
    assert before != after  # the new log changes the observed-arm counts
    for line in before:
        assert line in first
    for line in after:
        assert line in second
    assert "completed=2" in second and "completed=2" not in first


def test_stalled_session_flagged(tmp_path, capsys):
    """observability/Live cohort status view/Stalled session flagged

    WHEN an in-progress session's log mtime age exceeds the threshold THEN the
    view flags that session as stalled with its age in seconds.
    """
    d = build_dir(tmp_path)  # e4 is in_progress (header only)
    synth_log(d / "e5.jsonl", "e5", "enacted", turns=3)  # fresh in-progress
    stale = time.time() - 1000
    os.utime(d / "e4.jsonl", (stale, stale))
    watch.watch(d, tick=one_tick())
    frame = frames_of(capsys.readouterr().out)[0]
    e4_line = next(l for l in frame.splitlines() if "active e4" in l)
    e5_line = next(l for l in frame.splitlines() if "active e5" in l)
    assert "STALLED" in e4_line
    age = int(e4_line.split("age=")[1].split("s")[0])
    assert 1000 <= age < 1100  # age in seconds, from mtime
    assert "STALLED" not in e5_line
    assert "turn=3" in e5_line  # liveness shows the session's current turn


def test_completed_sessions_not_listed_as_active(tmp_path, capsys):
    """observability/Live cohort status view/Stalled session flagged

    Only in-progress logs (header, no session_summary) are liveness-checked;
    terminal sessions never appear in the active list however old their mtime.
    """
    d = build_dir(tmp_path)
    stale = time.time() - 5000
    os.utime(d / "e1.jsonl", (stale, stale))  # completed log, ancient mtime
    watch.watch(d, tick=one_tick())
    frame = frames_of(capsys.readouterr().out)[0]
    assert "active e1" not in frame
    assert "active e4" in frame


def test_cli_threshold_option_defaults_to_300():
    """observability/Live cohort status view/Stalled session flagged

    The stall threshold is a CLI option in seconds with default 300.
    """
    args = watch.build_parser().parse_args(["some/results"])
    assert args.threshold_seconds == 300
    args = watch.build_parser().parse_args(
        ["some/results", "--threshold-seconds", "10"])
    assert args.threshold_seconds == 10

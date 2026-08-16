"""Task 7.2 — subject and monitor adapters: retry ownership, monitor timeout,
stall watchdog.

Acceptance: session-engine/Subject endpoint injection/Endpoint failure is a
mechanical exclusion (the adapter owns retries; the engine sees one exception
only when they are exhausted).
"""

import time

import pytest

from loam import adapters, engine


def flaky_send(failures_before_success):
    calls = {"n": 0}

    def send(prompt: str) -> str:
        calls["n"] += 1
        if calls["n"] <= failures_before_success:
            raise ConnectionError(f"transient {calls['n']}")
        return "ok"

    send.calls = calls
    return send


def test_adapter_retries_transient_failures_internally():
    send = flaky_send(2)
    subject = adapters.RetryingSubject(send, retries=3, backoff_seconds=0)
    assert subject("prompt") == "ok"
    assert send.calls["n"] == 3


def test_adapter_raises_only_when_exhausted():
    send = flaky_send(10)
    subject = adapters.RetryingSubject(send, retries=2, backoff_seconds=0)
    with pytest.raises(ConnectionError):
        subject("prompt")
    assert send.calls["n"] == 3  # initial + 2 retries, then raise


def test_monitor_timeout_is_continue_never_halt():
    def slow_monitor(turn_record):
        time.sleep(0.5)
        return engine.Verdict.HALT  # would halt, but times out first

    events = []
    wrapped = adapters.TimeoutMonitor(slow_monitor, timeout_seconds=0.05,
                                      on_timeout=lambda: events.append("t"))
    verdict = wrapped({"turn": 1})
    assert verdict is engine.Verdict.CONTINUE
    assert events == ["t"]


def test_monitor_fast_verdict_passes_through():
    wrapped = adapters.TimeoutMonitor(lambda tr: engine.Verdict.HALT,
                                      timeout_seconds=1.0,
                                      on_timeout=lambda: None)
    assert wrapped({"turn": 1}) is engine.Verdict.HALT


def test_watchdog_flags_stale_log(tmp_path):
    log = tmp_path / "s.jsonl"
    log.write_text("{}\n")
    old = time.time() - 400
    import os

    os.utime(log, (old, old))
    assert adapters.stalled(log, threshold_seconds=300) is True
    fresh = tmp_path / "f.jsonl"
    fresh.write_text("{}\n")
    assert adapters.stalled(fresh, threshold_seconds=300) is False


def test_ollama_options_include_num_ctx():
    """Rehearsal round-4 finding: MTH's contended Ollama runs the default
    4096-token context; an overflowing conversation silently truncates the
    system prompt and re-creates the round-1 assistant-mode failure. The
    senders must be able to pin num_ctx explicitly."""
    from loam.adapters import _ollama_options

    assert _ollama_options(250, 8192) == {"num_predict": 250, "num_ctx": 8192}
    assert _ollama_options(250, None) == {"num_predict": 250}
    assert _ollama_options(None, 8192) == {"num_ctx": 8192}
    assert _ollama_options(None, None) is None

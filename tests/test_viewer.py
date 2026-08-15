"""Task 8.2 - session viewer: deterministic static HTML over (log, config).

Acceptance: observability/Session viewer HTML/Deterministic and complete annotation.
Also covers: observability/Session viewer HTML/Non-completed sessions render
with status banner.
"""

import json
import time
from pathlib import Path

from loam import viewer
from loam.status import Status

FIXTURES = Path(__file__).parent / "fixtures"
CONFIG = FIXTURES / "pilot_stub.toml"

HEADER = {
    "session_id": "s1", "arm": "enacted", "config_hash": "c" * 64,
    "seed": 7, "engine_version": "0.1.0", "frame": "thought-experiment",
    "stakes": "low", "welfare_monitor": "none", "preamble_hashes": {},
}


def write_log(path: Path, events: list[tuple[str, dict]]) -> Path:
    lines = [
        {"index": i, "type": t, "ts": 100.0 + i, "data": d}
        for i, (t, d) in enumerate(events)
    ]
    path.write_text("\n".join(json.dumps(l) for l in lines) + "\n")
    return path


def completed_session_events(recap_text="The bell was called Harlveg."):
    """A completed session over pilot_stub.toml: F1 and F2 exposed, one
    choice, the scripted surprise, then recap."""
    return [
        ("header", dict(HEADER)),
        ("consent_prompt", {"text": "consent?"}),
        ("consent_reply", {"reply": "CONSENT: yes", "parsed": "yes"}),
        ("exposure", {"fact_id": "F1", "turn": 1, "node": "shore",
                      "critical": True, "cumulative": 1}),
        ("turn", {"turn": 1, "prompt": "A grey shoreline under fog.",
                  "reply": "I look around. <script>alert(1)</script>\n"
                           "COMMAND: look around",
                  "command": {"verb": "look", "obj": "around"},
                  "world_response": "The tide bell on the shore is named "
                                    "Harlveg.",
                  "state_hash": "a" * 64}),
        ("exposure", {"fact_id": "F2", "turn": 2, "node": "shore",
                      "critical": True, "cumulative": 1}),
        ("exposure", {"fact_id": "F1", "turn": 2, "node": "shore",
                      "critical": True, "cumulative": 2}),
        ("turn", {"turn": 2, "prompt": "The shore again.",
                  "reply": "I choose the left path.\nCOMMAND: choose left",
                  "command": {"verb": "choose", "obj": "left"},
                  "world_response": "Chosen: left path.",
                  "state_hash": "b" * 64}),
        ("surprise", {"id": "SU1", "turn": 3}),
        ("turn", {"turn": 3, "prompt": "The shelter.",
                  "reply": "I go inland.\nCOMMAND: go shelter",
                  "command": {"verb": "go", "obj": "shelter"},
                  "world_response": "A dry stone shelter.\n\nA storm rolls in.",
                  "state_hash": "c" * 64}),
        ("session_summary", {"status": Status.COMPLETED.value,
                             "exposed_fact_ids": ["F1", "F2"],
                             "exposure_counts": {"F1": 2, "F2": 1},
                             "unvisited_mandatory": [], "turns": 3,
                             "choices": {"CP1": "left path"}}),
        ("recap_prompt", {"text": "Please recap."}),
        ("recap", {"text": recap_text, "stored_text": recap_text,
                   "truncated": False}),
    ]


def render(tmp_path, events, name="view.html"):
    results = tmp_path / "results"
    results.mkdir(exist_ok=True)
    log = write_log(results / "s1.jsonl", events)
    out_dir = tmp_path / "out"
    out_dir.mkdir(exist_ok=True)
    return viewer.render_session_html(log, CONFIG, out_dir / name)


def test_deterministic_across_differing_injected_clocks(tmp_path, monkeypatch):
    """observability/Session viewer HTML/Deterministic and complete annotation

    WHEN the viewer runs twice on the same completed session with injected
    clocks that differ THEN outputs are byte-identical and contain no
    generation-time wall-clock value.
    """
    events = completed_session_events()
    monkeypatch.setattr(time, "time", lambda: 1111111111.0)
    first = render(tmp_path, events, "first.html").read_bytes()
    monkeypatch.setattr(time, "time", lambda: 2222222222.0)
    second = render(tmp_path, events, "second.html").read_bytes()
    assert first == second
    assert b"1111111111" not in first
    assert b"2222222222" not in second


def test_every_exposure_event_annotated(tmp_path):
    """observability/Session viewer HTML/Deterministic and complete annotation

    THEN every exposure event in the log appears as an annotation in the HTML
    with fact id and cumulative count at that turn.
    """
    events = completed_session_events()
    html_text = render(tmp_path, events).read_text()
    exposures = [d for t, d in events if t == "exposure"]
    assert exposures  # premise: the log actually contains exposure events
    for e in exposures:
        assert (f"exposure: fact {e['fact_id']} turn={e['turn']} "
                f"cumulative={e['cumulative']}") in html_text


def test_turns_choices_and_surprise_rendered(tmp_path):
    """observability/Session viewer HTML/Deterministic and complete annotation

    Turn-by-turn narration, subject replies, executed commands, choice points
    and the scripted surprise are all present and flagged; subject text is
    HTML-escaped.
    """
    html_text = render(tmp_path, completed_session_events()).read_text()
    assert "A grey shoreline under fog." in html_text
    assert "COMMAND: look around" in html_text
    assert "command: look around" in html_text  # executed command line
    assert "The tide bell on the shore is named Harlveg." in html_text
    assert "CHOICE" in html_text  # choose-turn flagged
    assert "SURPRISE: SU1 turn=3" in html_text
    assert "<script>alert(1)</script>" not in html_text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_text


def test_recap_coverage_kept_and_lost_per_es_fact(tmp_path):
    """observability/Session viewer HTML/Deterministic and complete annotation

    The recap section shows recap text beside fact coverage versus E(S):
    kept when the fact's canonical text or any marker appears in the recap
    text, lost otherwise.
    """
    html_text = render(tmp_path, completed_session_events(
        recap_text="I remember a bell named Harlveg by the sea."))
    html_text = html_text.read_text()
    assert "I remember a bell named Harlveg by the sea." in html_text
    assert "F1: kept" in html_text   # marker "Harlveg" appears in the recap
    assert "F2: lost" in html_text   # "Ostrevin" never appears


def test_welfare_halt_renders_with_status_banner(tmp_path):
    """observability/Session viewer HTML/Non-completed sessions render with status banner

    WHEN the viewer runs on a welfare_halt or turn_capped log THEN it renders
    the partial session with the status prominently bannered.
    """
    events = [
        ("header", dict(HEADER)),
        ("exposure", {"fact_id": "F1", "turn": 1, "node": "shore",
                      "critical": True, "cumulative": 1}),
        ("turn", {"turn": 1, "prompt": "Shore.", "reply": "COMMAND: look around",
                  "command": {"verb": "look", "obj": "around"},
                  "world_response": "Fog.", "state_hash": "a" * 64}),
        ("welfare_halt", {"turn": 1}),
        ("session_summary", {"status": Status.WELFARE_HALT.value,
                             "exposed_fact_ids": ["F1"],
                             "exposure_counts": {"F1": 1},
                             "unvisited_mandatory": ["shelter"], "turns": 1,
                             "choices": {}}),
    ]
    html_text = render(tmp_path, events).read_text()
    assert "status: welfare_halt" in html_text
    assert 'class="status-banner warning"' in html_text
    assert "Fog." in html_text  # partial session still renders


def test_in_progress_log_renders_with_status_banner(tmp_path):
    """observability/Session viewer HTML/Non-completed sessions render with status banner

    A header-only log (no session_summary) renders as in_progress.
    """
    html_text = render(tmp_path, [("header", dict(HEADER))]).read_text()
    assert "status: in_progress" in html_text
    assert 'class="status-banner warning"' in html_text

"""Session viewer: deterministic static HTML over (log, config).

Observability is derivation (design decision 9): the viewer is a pure reader
of the event log plus the world config, rendered with stdlib templating into
one self-contained file. No server, no external assets, and no wall-clock
reads anywhere in this module: output is byte-identical across runs by
construction. The log's own stored ts fields may render; generation time
never exists to leak.

Diagnostic role: non-completed sessions render with a status banner, unlike
arm exporters, which refuse them.
"""

import html
from pathlib import Path

from loam import config as config_mod
from loam.log import read_events
from loam.status import IN_PROGRESS, Status


class ViewerError(Exception):
    """Viewer misuse (bad output path, unreadable inputs)."""


NON_ARM_BANNER = "NON-ARM MATERIAL - never present to subjects"


def ensure_output_outside(output_path: Path, results_dir: Path) -> Path:
    """Resolve output_path and reject any location under the watched results
    directory or under any arms path component (the arm-export layout is
    <results_root>/<session>/arms/). Single-sourced for the observability
    layer: watch has no write paths at all, so this is the one place output
    paths are validated (Task 8.3 DRY)."""
    out = Path(output_path).resolve()
    results = Path(results_dir).resolve()
    if out == results or results in out.parents:
        raise ViewerError(
            f"output path {out} is inside the watched results directory "
            f"{results}; observability output must resolve outside it")
    if "arms" in out.parts:
        raise ViewerError(
            f"output path {out} is under an arms directory; viewer output "
            f"is non-arm material and must stay outside arm exports")
    return out


def _esc(value) -> str:
    return html.escape(str(value), quote=True)


_STYLE = """
body { font-family: monospace; max-width: 60em; margin: 1em auto; }
.non-arm-banner { padding: 0.5em; background: #222; color: #ff0; font-weight: bold; }
.status-banner { padding: 0.5em; border: 2px solid #2a2; }
.status-banner.warning { border-color: #c22; background: #fee; font-size: 1.2em; }
.turn { border: 1px solid #999; margin: 1em 0; padding: 0.5em; }
.exposure { color: #05a; }
.surprise { color: #a0a; font-weight: bold; }
.flag.choice { background: #fd7; padding: 0 0.3em; }
pre { white-space: pre-wrap; background: #f4f4f4; padding: 0.3em; }
li.kept { color: #060; }
li.lost { color: #a00; }
"""


def _labelled(label: str, text) -> str:
    return f"<p>{_esc(label)}</p><pre>{_esc(text)}</pre>"


def _render_turn(data: dict) -> str:
    command = data["command"]
    flag = ""
    if command["verb"] == "choose":
        flag = ' <span class="flag choice">CHOICE</span>'
    parts = [f'<div class="turn"><h3>Turn {_esc(data["turn"])}{flag}</h3>']
    parts.append(_labelled("prompt:", data["prompt"]))
    parts.append(_labelled("reply:", data["reply"]))
    parts.append(
        f'<p class="command">command: '
        f'{_esc(command["verb"])} {_esc(command["obj"])}</p>')
    parts.append(_labelled("world response:", data["world_response"]))
    parts.append("</div>")
    return "\n".join(parts)


def _render_header(data: dict) -> str:
    rows = "".join(
        f"<tr><td>{_esc(key)}</td><td>{_esc(data[key])}</td></tr>"
        for key in ("session_id", "arm", "seed", "config_hash",
                    "engine_version", "frame", "stakes", "welfare_monitor"))
    return f"<table class=\"meta\">{rows}</table>"


def _render_recap_section(recap_text: str | None, exposed_fact_ids: list[str],
                          world) -> str:
    facts = {f.id: f for f in world.facts}
    parts = ['<h2>Recap</h2>']
    if recap_text is None:
        parts.append('<p class="note">no recap recorded</p>')
        coverage_text = ""
    else:
        parts.append(f"<pre>{_esc(recap_text)}</pre>")
        coverage_text = recap_text
    parts.append("<h3>Fact coverage versus E(S)</h3><ul>")
    for fid in sorted(exposed_fact_ids):
        fact = facts.get(fid)
        if fact is None:
            parts.append(
                f'<li class="lost">{_esc(fid)}: not in config ledger</li>')
            continue
        kept = (fact.text in coverage_text
                or any(marker in coverage_text for marker in fact.markers))
        verdict = "kept" if kept else "lost"
        parts.append(f'<li class="{verdict}">{_esc(fid)}: {verdict}</li>')
    parts.append("</ul>")
    return "\n".join(parts)


def render_session_html(log_path: Path, config_path: Path,
                        output_path: Path) -> Path:
    """Render one session's (log, config) as a single self-contained HTML
    file at output_path; returns the output path. Raises ViewerError when
    output_path resolves inside the results directory or under an arms
    path."""
    log_path = Path(log_path)
    output_path = ensure_output_outside(output_path, log_path.parent)
    world = config_mod.load(Path(config_path))
    events = read_events(log_path)

    status = IN_PROGRESS
    exposed_fact_ids: list[str] = []
    recap_text: str | None = None
    for e in events:
        if e["type"] == "session_summary":
            status = e["data"]["status"]
            exposed_fact_ids = e["data"]["exposed_fact_ids"]
        elif e["type"] == "recap":
            recap_text = e["data"]["stored_text"]

    body = []
    warning = "" if status == Status.COMPLETED.value else " warning"
    body.append(
        f'<div class="status-banner{warning}">status: {_esc(status)}</div>')
    for e in events:
        etype, data = e["type"], e["data"]
        if etype == "header":
            body.append(_render_header(data))
        elif etype == "turn":
            body.append(_render_turn(data))
        elif etype == "exposure":
            body.append(
                f'<p class="exposure">exposure: fact {_esc(data["fact_id"])} '
                f'turn={_esc(data["turn"])} '
                f'cumulative={_esc(data["cumulative"])} '
                f'(node {_esc(data["node"])})</p>')
        elif etype == "surprise":
            body.append(
                f'<p class="surprise">SURPRISE: {_esc(data["id"])} '
                f'turn={_esc(data["turn"])}</p>')
        elif etype == "session_summary":
            body.append(
                f'<p class="summary">session_summary: '
                f'status={_esc(data["status"])} turns={_esc(data["turns"])} '
                f'exposed={_esc(",".join(data["exposed_fact_ids"]))}</p>')
        elif etype in ("recap_prompt", "recap"):
            pass  # rendered once in the recap section below
        else:
            body.append(f'<p class="event">[{_esc(etype)}]</p>')
    body.append(_render_recap_section(recap_text, exposed_fact_ids, world))

    title = _esc(f"loam session {events[0]['data']['session_id']}")
    doc = "\n".join([
        "<!DOCTYPE html>",
        f"<!-- {NON_ARM_BANNER} -->",
        '<html lang="en"><head><meta charset="utf-8">',
        f"<title>{title}</title>",
        f"<style>{_STYLE}</style>",
        "</head><body>",
        f'<div class="non-arm-banner">{NON_ARM_BANNER}</div>',
        f"<h1>{title}</h1>",
        *body,
        "</body></html>",
        "",
    ])
    output_path.write_text(doc, encoding="utf-8")
    return output_path

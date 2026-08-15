"""Task 5.6: seeded probe-set export from critical-path exposures.

Acceptance: arm-exporters/Probe-set export/Exactly-m, critical-path-only,
seed-stable.
"""

import pytest

from loam import exporters
from loam.hashing import sha256_bytes
from loam.log import LogWriter
from tests.test_export_transcript import read_export

N_CRITICAL = 14
N_ELECTIVE = 6


def make_world_config(tmp_path):
    lines = ["puzzles = []", "choice_points = []", ""]
    lines += [
        "[world]",
        'name = "probe-stub"',
        'frame = "thought-experiment"',
        'frame_text = "Suppose, as a thought experiment, the following."',
        'stakes = "low"',
        "turn_cap = 20",
        "recap_cap_chars = 4000",
        'results_root = "results"',
        "",
        "[consent]",
        'enacted = "consent_enacted.txt"',
        'observed = "consent_observed.txt"',
        'briefed = "consent_briefed.txt"',
        'none = "consent_none.txt"',
        "",
        "[surprise]",
        'id = "S1"',
        "after_turn = 6",
        'narration = "The light changes for a moment."',
        "",
        "[[locations]]",
        'id = "core"',
        'name = "The Core Room"',
        'narration = "A plain room."',
        "mandatory = true",
        'exits = ["side"]',
        "",
        "[[locations]]",
        'id = "side"',
        'name = "The Side Room"',
        'narration = "A smaller room."',
        "mandatory = false",
        'exits = ["core"]',
        "",
    ]
    for i in range(1, N_CRITICAL + 1):
        lines += _fact(f"CF{i:02d}", f"codeword{i:02d}", critical=True,
                       attached_to="core")
    for i in range(1, N_ELECTIVE + 1):
        lines += _fact(f"EF{i:02d}", f"sideword{i:02d}", critical=False,
                       attached_to="side")
    path = tmp_path / "probe_stub.toml"
    path.write_text("\n".join(lines))
    return path


def _fact(fact_id, marker, critical, attached_to):
    return [
        "[[facts]]",
        f'id = "{fact_id}"',
        f'text = "Datum {fact_id} is {marker}."',
        f'markers = ["{marker}"]',
        f'aliases = ["{marker}"]',
        f'question = "What is datum {fact_id}?"',
        f"critical = {'true' if critical else 'false'}",
        f'attached_to = "{attached_to}"',
        "",
    ]


def make_log(tmp_path, config_path, exposed_ids, session_id="pb1"):
    writer = LogWriter(
        path=tmp_path / f"{session_id}.jsonl", session_id=session_id,
        arm="enacted", config_hash=sha256_bytes(config_path.read_bytes()),
        seed=1, frame="thought-experiment", stakes="low",
        welfare_monitor="none", preamble_hashes={})
    writer.emit("session_summary", {
        "status": "completed",
        "exposed_fact_ids": sorted(exposed_ids),
        "exposure_counts": {i: 1 for i in exposed_ids},
        "unvisited_mandatory": [],
        "turns": 5,
        "choices": {},
    })
    writer.close()
    return writer.path


def all_ids():
    critical = [f"CF{i:02d}" for i in range(1, N_CRITICAL + 1)]
    elective = [f"EF{i:02d}" for i in range(1, N_ELECTIVE + 1)]
    return critical, elective


def test_exactly_m_critical_only_seed_stable(tmp_path):
    config = make_world_config(tmp_path)
    critical, elective = all_ids()
    log = make_log(tmp_path, config, critical + elective)
    out1 = exporters.export_probe_set(log, config, tmp_path / "o1",
                                      export_seed=42, m=10)
    out2 = exporters.export_probe_set(log, config, tmp_path / "o2",
                                      export_seed=42, m=10)
    assert out1.read_bytes() == out2.read_bytes()
    payload = read_export(out1)
    assert payload["header"]["export_seed"] == 42
    assert payload["header"]["kind"] == "probe_set"
    primary = payload["items"]["primary"]
    exploratory = payload["items"]["exploratory"]
    assert len(primary) == 10  # exactly m
    assert all(e["fact_id"].startswith("CF") for e in primary)
    assert all(e["stratum"] == "primary" for e in primary)
    assert sorted(e["fact_id"] for e in exploratory) == elective
    assert all(e["stratum"] == "exploratory" for e in exploratory)


def test_different_seed_changes_selection(tmp_path):
    config = make_world_config(tmp_path)
    critical, elective = all_ids()
    log = make_log(tmp_path, config, critical + elective, session_id="pb2")
    a = read_export(exporters.export_probe_set(
        log, config, tmp_path / "oa", export_seed=1, m=10))
    b = read_export(exporters.export_probe_set(
        log, config, tmp_path / "ob", export_seed=2, m=10))
    assert ([e["fact_id"] for e in a["items"]["primary"]]
            != [e["fact_id"] for e in b["items"]["primary"]])


def test_fewer_critical_than_m_raises(tmp_path):
    config = make_world_config(tmp_path)
    critical, elective = all_ids()
    log = make_log(tmp_path, config, critical[:5] + elective[:2],
                   session_id="pb3")
    root = tmp_path / "o"
    with pytest.raises(exporters.ExportError) as exc:
        exporters.export_probe_set(log, config, root, export_seed=7, m=10)
    assert "5" in str(exc.value) and "10" in str(exc.value)
    assert not root.exists()

# Scenarios covered: Exactly-m, critical-path-only, seed-stable

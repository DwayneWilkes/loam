"""Task 5.5: provenance headers and arms-root layout.

Acceptance: arm-exporters/Export provenance/Provenance present.
Also covers: arm-exporters/Export layout/Exports land under the arms root.
"""

import shutil

import pytest

import loam
from loam import exporters
from loam.hashing import sha256_bytes
from tests.test_engine_loop import FIXTURE, FROZEN
from tests.test_export_transcript import completed_log, read_export


def all_exports(log, root):
    return {
        "transcript": exporters.export_transcript(log, FIXTURE, root,
                                                  frozen_dir=FROZEN),
        "fact_list": exporters.export_fact_list(log, FIXTURE, root,
                                                export_seed=5),
        "answer_key": exporters.export_answer_key(log, FIXTURE, root),
    }


def test_provenance_present_on_every_export(tmp_path):
    log = completed_log(tmp_path, session_id="pv1")
    config_hash = sha256_bytes(FIXTURE.read_bytes())
    for kind, path in all_exports(log, tmp_path / "o").items():
        header = read_export(path)["header"]
        assert header["format_version"] == "1"
        assert header["kind"] == kind
        assert header["session_id"] == "pv1"
        assert header["config_hash"] == config_hash
        assert header["engine_version"] == loam.__version__
        if kind == "fact_list":
            assert header["export_seed"] == 5
        else:
            assert "export_seed" not in header


def test_consumer_helper_rejects_mismatched_config_hash(tmp_path):
    log = completed_log(tmp_path, session_id="pv2")
    path = exporters.export_answer_key(log, FIXTURE, tmp_path / "o")
    header = read_export(path)["header"]
    expected = sha256_bytes(FIXTURE.read_bytes())
    exporters.verify_export_header(header, expected)  # matching: no raise
    with pytest.raises(exporters.ExportError) as exc:
        exporters.verify_export_header(header, "0" * 64)
    assert "config hash" in str(exc.value)


def test_mismatched_config_file_refused(tmp_path):
    log = completed_log(tmp_path, session_id="pv3")
    other_config = tmp_path / "other.toml"
    shutil.copy(FIXTURE, other_config)
    other_config.write_text(other_config.read_text() + "\n# drifted\n")
    root = tmp_path / "o"
    with pytest.raises(exporters.ExportError) as exc:
        exporters.export_answer_key(log, other_config, root)
    assert "config hash" in str(exc.value)
    assert not root.exists()


def test_exports_land_under_arms_root(tmp_path):
    log = completed_log(tmp_path, session_id="pv4")
    root = tmp_path / "o"
    paths = all_exports(log, root)
    arms = root / "results" / "pv4" / "arms"  # results_root from config
    for path in paths.values():
        assert path.parent == arms
        assert path.exists()
    session_dir = root / "results" / "pv4"
    assert [p.name for p in session_dir.iterdir()] == ["arms"]

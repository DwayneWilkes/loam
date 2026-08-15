"""Task 8.3 - observability is read-only and outside all arm material.

Acceptance: observability/Read-only, non-arm isolation/Source directories untouched.
Also covers: observability/Read-only, non-arm isolation/Non-arm banner present.
"""

import json
from pathlib import Path

import pytest
from test_cohort import build_dir
from test_viewer import CONFIG, completed_session_events, write_log

from loam import viewer, watch


def snapshot(root: Path) -> dict:
    """Full recursive listing with mtimes and bytes: any create, write, or
    delete under root changes this snapshot."""
    entries = {}
    for path in sorted(root.rglob("*")):
        rel = str(path.relative_to(root))
        if path.is_dir():
            entries[rel] = ("dir",)
        else:
            stat = path.stat()
            entries[rel] = ("file", stat.st_mtime_ns, path.read_bytes())
    return entries


def results_with_full_session(tmp_path) -> Path:
    d = build_dir(tmp_path)
    write_log(d / "s1.jsonl", completed_session_events())
    return d


def test_source_directories_untouched(tmp_path, capsys):
    """observability/Read-only, non-arm isolation/Source directories untouched

    WHEN watch and viewer run over a results directory THEN no create/write/
    delete operation targets any path under the results directory, and its
    contents are byte-identical before and after.
    """
    d = results_with_full_session(tmp_path)
    before = snapshot(d)

    def two_ticks():
        yield
        yield

    watch.watch(d, tick=two_ticks())
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    out = viewer.render_session_html(d / "s1.jsonl", CONFIG,
                                     out_dir / "view.html")
    assert out.exists()
    assert d not in out.resolve().parents  # output resolved outside results
    assert snapshot(d) == before


def test_viewer_output_inside_results_dir_raises(tmp_path):
    """observability/Read-only, non-arm isolation/Source directories untouched

    All temp and output paths resolve outside watched directories: an output
    path under the results directory is rejected before anything is written.
    """
    d = results_with_full_session(tmp_path)
    before = snapshot(d)
    with pytest.raises(viewer.ViewerError, match="results"):
        viewer.render_session_html(d / "s1.jsonl", CONFIG, d / "view.html")
    with pytest.raises(viewer.ViewerError, match="results"):
        viewer.render_session_html(d / "s1.jsonl", CONFIG,
                                   d / "sub" / "view.html")
    assert snapshot(d) == before


def test_viewer_output_under_arms_path_raises(tmp_path):
    """observability/Read-only, non-arm isolation/Non-arm banner present

    The output path is outside any arm-export directory: any path with an
    arms component (the <results_root>/<session>/arms/ layout) is rejected.
    """
    d = results_with_full_session(tmp_path)
    arm_out = tmp_path / "exports" / "s1" / "arms" / "view.html"
    with pytest.raises(viewer.ViewerError, match="arm"):
        viewer.render_session_html(d / "s1.jsonl", CONFIG, arm_out)
    assert not arm_out.exists()


def test_non_arm_banner_present(tmp_path):
    """observability/Read-only, non-arm isolation/Non-arm banner present

    WHEN the viewer emits HTML THEN the banner appears in the rendered page
    and in a source comment.
    """
    d = results_with_full_session(tmp_path)
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    html_text = viewer.render_session_html(
        d / "s1.jsonl", CONFIG, out_dir / "view.html").read_text()
    banner = "NON-ARM MATERIAL - never present to subjects"
    assert viewer.NON_ARM_BANNER == banner
    assert f"<!-- {banner} -->" in html_text  # source comment
    # visible in the page body, not only inside the comment
    assert html_text.count(banner) >= 2
    assert f'<div class="non-arm-banner">{banner}</div>' in html_text

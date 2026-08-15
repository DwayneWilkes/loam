"""Task 7.1 — cohort runner: seed schedule, redraw-on-decline, atomic results,
report validated against the cohort summary.

Acceptance: event-log/Cohort summary from logs alone/Per-arm counts reconstructed.
"""

from pathlib import Path

from loam import cohort, runner

FIXTURE = Path(__file__).parent / "fixtures" / "pilot_stub.toml"
FROZEN = Path(__file__).parent.parent / "frozen"

COMPLETE = ["CONSENT: yes",
            "Inland.\nCOMMAND: go shelter",
            "The word.\nCOMMAND: say Ostrevin",
            "A recap of the shore and the box."]


def make_subject_factory(decline_first_n=0):
    """Subjects decline on the first N draws, then complete sessions."""
    counter = {"draws": 0}

    def factory(arm: str, seed: int):
        counter["draws"] += 1
        replies = (["CONSENT: no"] if counter["draws"] <= decline_first_n
                   else list(COMPLETE))
        it = iter(replies)
        return lambda prompt: next(it)

    factory.counter = counter
    return factory


def test_runner_produces_sessions_with_redraw_on_decline(tmp_path):
    factory = make_subject_factory(decline_first_n=1)
    report = runner.run_cohort(
        config_path=FIXTURE, frozen_dir=FROZEN,
        output_root=tmp_path / "out", tmp_root=tmp_path / "tmp",
        subject_factory=factory, monitor=None,
        sessions_per_arm={"enacted": 2}, seed_base=100)
    results_dir = tmp_path / "out" / "logs"
    summary = cohort.summarize(results_dir)
    enacted = summary.arms["enacted"]
    assert enacted.statuses.get("completed") == 2
    assert enacted.statuses.get("declined") == 1  # the redraw-provoking one
    assert enacted.redraws == 1
    # runner's own report validates against the reconstruction
    assert cohort.validate_report(summary, report["arms"]) == []
    # redraw used a fresh seed
    assert len(set(report["seeds_used"])) == len(report["seeds_used"])


def test_no_partial_files_in_results(tmp_path):
    factory = make_subject_factory()
    runner.run_cohort(
        config_path=FIXTURE, frozen_dir=FROZEN,
        output_root=tmp_path / "out", tmp_root=tmp_path / "tmp",
        subject_factory=factory, monitor=None,
        sessions_per_arm={"enacted": 1}, seed_base=7)
    logs = list((tmp_path / "out" / "logs").glob("*.jsonl"))
    assert logs, "no logs moved into results"
    for log in logs:
        assert not log.name.endswith(".tmp")
    # tmp staging area left empty
    leftovers = list((tmp_path / "tmp").rglob("*.jsonl"))
    assert leftovers == []

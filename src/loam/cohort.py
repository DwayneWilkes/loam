"""Cohort summary: per-arm counts reconstructed from a directory of logs alone.

The runner's own report is validated against this reconstruction; the logs are
ground truth, the report is a convenience (event-log spec, cohort-summary
requirement). Redraws are derived: policy redraws exactly the declined
sessions, so per-arm redraws == declined count.
"""

from dataclasses import dataclass, field
from pathlib import Path

from loam.log import read_events
from loam.status import IN_PROGRESS


@dataclass
class ArmSummary:
    statuses: dict[str, int] = field(default_factory=dict)
    parser_failures: int = 0
    turns: int = 0

    @property
    def redraws(self) -> int:
        return self.statuses.get("declined", 0)


@dataclass
class CohortSummary:
    arms: dict[str, ArmSummary] = field(default_factory=dict)


def summarize(results_dir: Path) -> CohortSummary:
    summary = CohortSummary()
    for path in sorted(Path(results_dir).glob("*.jsonl")):
        events = read_events(path)
        header = events[0]
        assert header["type"] == "header", path
        arm = header["data"]["arm"]
        arm_summary = summary.arms.setdefault(arm, ArmSummary())
        status = IN_PROGRESS
        for e in events[1:]:
            if e["type"] == "session_summary":
                status = e["data"]["status"]
            elif e["type"] == "parser_failure":
                arm_summary.parser_failures += 1
            elif e["type"] == "turn":
                arm_summary.turns += 1
        arm_summary.statuses[status] = arm_summary.statuses.get(status, 0) + 1
    return summary


def validate_report(summary: CohortSummary, report: dict) -> list[str]:
    """Return a list of disagreements between a runner report and the logs."""
    problems: list[str] = []
    for arm, arm_summary in summary.arms.items():
        reported = report.get(arm)
        if reported is None:
            problems.append(f"arm '{arm}': missing from report")
            continue
        if dict(reported) != arm_summary.statuses:
            problems.append(
                f"arm '{arm}': report {dict(reported)} != logs "
                f"{arm_summary.statuses}")
    for arm in report:
        if arm not in summary.arms:
            problems.append(f"arm '{arm}': in report but no logs")
    return problems

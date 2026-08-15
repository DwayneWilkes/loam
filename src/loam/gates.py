"""Pre-run gate framework: machine-readable report, nonzero exit on any FAIL.

There is no skip state: a gate that cannot run reports FAIL with reason
`not_runnable` (prerun-gates spec). Individual gates are callables taking a
context dict and returning GateResult, or raising NotRunnable.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path


class NotRunnable(Exception):
    """Gate prerequisite missing; reported as FAIL, never skipped."""


@dataclass
class GateResult:
    name: str
    passed: bool
    detail: str = ""
    reason: str | None = None


@dataclass
class GateReport:
    gates: list[GateResult] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(g.passed for g in self.gates)

    @property
    def exit_code(self) -> int:
        return 0 if self.passed else 1


def run_gates(gate_fns, ctx: dict, report_path: Path | None = None) -> GateReport:
    report = GateReport()
    for fn in gate_fns:
        try:
            result = fn(ctx)
        except NotRunnable as e:
            result = GateResult(name=getattr(fn, "__name__", "gate"),
                                passed=False, detail=str(e),
                                reason="not_runnable")
        report.gates.append(result)
    if report_path is not None:
        payload = {
            "passed": report.passed,
            "gates": [{
                "name": g.name, "passed": g.passed,
                "detail": g.detail, "reason": g.reason,
            } for g in report.gates],
        }
        Path(report_path).write_text(json.dumps(payload, indent=2))
    return report

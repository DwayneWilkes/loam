#!/usr/bin/env python3
"""Assert every spec scenario is named in at least one test docstring (7.5).

Usage: check_scenario_coverage.py [specs_dir] [tests_dir]
Exit nonzero listing uncovered scenarios. Scenario names are matched as
'#### Scenario: <name>' headings against verbatim appearance across test-file
docstrings and comments.
"""

import re
import sys
from pathlib import Path

specs_dir = Path(sys.argv[1] if len(sys.argv) > 1
                 else "../../specs/changes/archive/2026-08-16-loam-engine-v1/specs")
tests_dir = Path(sys.argv[2] if len(sys.argv) > 2 else "tests")

scenarios = []
for spec in sorted(specs_dir.glob("*/spec.md")):
    cap = spec.parent.name
    for m in re.finditer(r"^#### Scenario: (.+)$", spec.read_text(), re.M):
        scenarios.append((cap, m.group(1).strip()))

corpus = "\n".join(p.read_text() for p in tests_dir.glob("test_*.py"))

uncovered = [(c, s) for c, s in scenarios if s not in corpus]
print(f"{len(scenarios)} scenarios, {len(scenarios) - len(uncovered)} covered")
for cap, s in uncovered:
    print(f"UNCOVERED: {cap}/{s}")
sys.exit(1 if uncovered else 0)

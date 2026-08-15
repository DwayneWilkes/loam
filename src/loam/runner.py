"""Cohort runner: orchestration only, zero engine logic (tasks.md 7.1 DRY).

Writes session logs to a native-FS staging root and atomically moves them into
<output_root>/logs/ when the session terminates (atomic-mv convention; a kill
mid-session leaves nothing partial in results). Declines redraw with a fresh
seed; per-arm counts in the returned report are validated by callers against
cohort.summarize (the logs are ground truth, the report is convenience).
"""

import shutil
from pathlib import Path

from loam import config as config_mod
from loam.engine import MaterialsSession, Session
from loam.status import Status

MAX_REDRAWS_PER_SLOT = 5


def run_cohort(config_path: Path, frozen_dir: Path, output_root: Path,
               tmp_root: Path, subject_factory, monitor,
               sessions_per_arm: dict[str, int], seed_base: int,
               materials: dict[str, Path] | None = None) -> dict:
    """subject_factory(arm, seed) -> subject callable for one instance."""
    world = config_mod.load(config_path)
    results_dir = Path(output_root) / "logs"
    results_dir.mkdir(parents=True, exist_ok=True)
    staging = Path(tmp_root)
    staging.mkdir(parents=True, exist_ok=True)

    seeds_used: list[int] = []
    arm_counts: dict[str, dict[str, int]] = {}
    next_seed = seed_base

    for arm, n_target in sessions_per_arm.items():
        counts = arm_counts.setdefault(arm, {})
        completed_slots = 0
        while completed_slots < n_target:
            redraws = 0
            while True:
                seed = next_seed
                next_seed += 1
                seeds_used.append(seed)
                session_id = f"{arm}-{seed}"
                staged = staging / f"{session_id}.jsonl"
                status = _run_one(world, arm, seed, subject_factory, monitor,
                                  frozen_dir, staged, session_id,
                                  materials)
                shutil.move(str(staged), str(results_dir / staged.name))
                counts[status.value] = counts.get(status.value, 0) + 1
                if status is Status.DECLINED and redraws < MAX_REDRAWS_PER_SLOT:
                    redraws += 1
                    continue
                break
            completed_slots += 1

    return {"arms": arm_counts, "seeds_used": seeds_used}


def _run_one(world, arm, seed, subject_factory, monitor, frozen_dir,
             log_path, session_id, materials) -> Status:
    subject = subject_factory(arm, seed)
    if arm == "enacted":
        session = Session(world=world, seed=seed, arm=arm, subject=subject,
                          monitor=monitor, frozen_dir=frozen_dir,
                          log_path=log_path, session_id=session_id)
        return session.run()
    material_path = (materials or {}).get(arm)
    session = MaterialsSession(world=world, seed=seed, arm=arm,
                               subject=subject, monitor=monitor,
                               frozen_dir=frozen_dir, log_path=log_path,
                               session_id=session_id,
                               material_path=material_path)
    return session.run()

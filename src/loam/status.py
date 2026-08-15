"""Closed session-status enum, single-sourced for engine, cohort, exporters.

Maps one-to-one onto the prereg's mechanical exclusion classes (design
decision 6). `in_progress` is a derived category (header, no terminal
summary), not an emittable status.
"""

from enum import Enum


class Status(Enum):
    COMPLETED = "completed"
    DECLINED = "declined"
    WELFARE_HALT = "welfare_halt"
    TURN_CAPPED = "turn_capped"
    ENGINE_ERROR = "engine_error"


IN_PROGRESS = "in_progress"  # derived, never emitted by the engine

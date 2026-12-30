"""Band arithmetic. Raw-score tables follow the averages published for IELTS and are practice estimates."""
from __future__ import annotations

import math

LISTENING = [(39, 9), (37, 8.5), (35, 8), (32, 7.5), (30, 7), (26, 6.5), (23, 6), (18, 5.5), (16, 5), (13, 4.5), (10, 4),
             (8, 3.5), (6, 3), (4, 2.5), (3, 2), (1, 1), (0, 0)]
READING_ACADEMIC = [(39, 9), (37, 8.5), (35, 8), (33, 7.5), (30, 7), (27, 6.5), (23, 6), (19, 5.5), (15, 5), (13, 4.5), (10, 4),
                    (8, 3.5), (6, 3), (4, 2.5), (3, 2), (1, 1), (0, 0)]
READING_GENERAL = [(40, 9), (39, 8.5), (37, 8), (36, 7.5), (34, 7), (32, 6.5), (30, 6), (27, 5.5), (23, 5), (19, 4.5), (15, 4),
                   (12, 3.5), (9, 3), (6, 2.5), (3, 2), (1, 1), (0, 0)]


def raw_to_band(skill: str, raw: int, ielts_type: str = "academic") -> float:
    if not 0 <= raw <= 40:
        raise ValueError("raw score must be between 0 and 40")
    table = LISTENING if skill == "listening" else READING_GENERAL if ielts_type == "general" else READING_ACADEMIC
    return float(next(band for minimum, band in table if raw >= minimum))


def round_overall(value: float) -> float:
    """Official overall rounding: .25 goes up to the half band, .75 up to the whole band."""
    return math.floor(value * 2 + 0.5) / 2


def round_down(value: float) -> float:
    """Criterion averages are rounded down to a half band so that practice estimates stay conservative."""
    return math.floor(value * 2 + 1e-9) / 2


def mean_criteria(values: list[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    return round_down(sum(present) / len(present)) if present else None


def writing_band(task1: float | None, task2: float | None) -> float | None:
    """Task 2 carries twice the weight of Task 1."""
    if task1 is None or task2 is None:
        return None
    return round_down((task1 + 2 * task2) / 3)


def overall_band(listening: float, reading: float, writing: float, speaking: float) -> float:
    return round_overall((listening + reading + writing + speaking) / 4)

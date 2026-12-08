from __future__ import annotations


def scenario_rainfall(mode: str, remaining_steps: int, scheduled_mm: float) -> float:
    if remaining_steps <= 0:
        return scheduled_mm
    return {"rain": 0.8, "storm": 2.2, "dry": 0.0}.get(mode, scheduled_mm)


def scenario_demand(mode: str, remaining_steps: int, scheduled_l: float) -> float:
    if mode == "demand" and remaining_steps > 0:
        return 420.0
    return scheduled_l

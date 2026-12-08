from __future__ import annotations

import csv
import json
import math
import random
from pathlib import Path

CAPACITY_L = 5_000.0
ROOF_AREA_M2 = 120.0
TRUE_EFFICIENCY = 0.68
DAILY_DEMAND_L = 450.0


def calibration_and_validation(seed: int = 7) -> tuple[dict[str, float | int], list[dict[str, float | int]]]:
    rng = random.Random(seed)
    rows: list[dict[str, float | int]] = []
    level = 2_100.0
    for step in range(720):
        rainfall_mm = max(0.0, rng.gauss(0.18, 0.42)) if step % 97 < 14 else 0.0
        irrigation_l = 180.0 if step % 144 == 72 else 0.0
        collected_l = rainfall_mm * ROOF_AREA_M2 * TRUE_EFFICIENCY
        next_level = min(CAPACITY_L, max(0.0, level + collected_l - irrigation_l))
        measured_level = min(CAPACITY_L, max(0.0, next_level + rng.gauss(0.0, 3.0)))
        rows.append(
            {
                "step": step,
                "rainfall_mm": round(rainfall_mm, 4),
                "irrigation_l": irrigation_l,
                "level_before_l": round(level, 3),
                "measured_after_l": round(measured_level, 3),
            }
        )
        level = next_level

    split = int(len(rows) * 0.6)
    numerator = 0.0
    denominator = 0.0
    calibration_points = 0
    for row in rows[:split]:
        x = float(row["rainfall_mm"]) * ROOF_AREA_M2
        before = float(row["level_before_l"])
        after = float(row["measured_after_l"])
        irrigation = float(row["irrigation_l"])
        if x > 0 and before < CAPACITY_L * 0.95:
            numerator += x * (after - before + irrigation)
            denominator += x * x
            calibration_points += 1
    estimated_efficiency = numerator / denominator

    errors: list[float] = []
    within_tolerance = 0
    validation_points = 0
    for row in rows[split:]:
        before = float(row["level_before_l"])
        rainfall = float(row["rainfall_mm"])
        irrigation = float(row["irrigation_l"])
        predicted = min(CAPACITY_L, max(0.0, before + rainfall * ROOF_AREA_M2 * estimated_efficiency - irrigation))
        observed = float(row["measured_after_l"])
        error = abs(predicted - observed)
        errors.append(error)
        within_tolerance += int(error <= CAPACITY_L * 0.10)
        validation_points += 1

    mae = sum(errors) / len(errors)
    rmse = math.sqrt(sum(error * error for error in errors) / len(errors))
    return (
        {
            "true_collection_efficiency": TRUE_EFFICIENCY,
            "estimated_collection_efficiency": round(estimated_efficiency, 4),
            "calibration_points": calibration_points,
            "validation_points": validation_points,
            "validation_mae_l": round(mae, 3),
            "validation_rmse_l": round(rmse, 3),
            "predictions_within_10_percent": round(within_tolerance / validation_points * 100, 2),
        },
        rows,
    )


def rain_series(days: int = 90, seed: int = 11) -> list[float]:
    rng = random.Random(seed)
    series: list[float] = []
    for day in range(days):
        if day % 15 in (2, 3):
            rainfall = rng.uniform(25.0, 45.0)
        elif day % 15 == 9:
            rainfall = rng.uniform(4.0, 10.0)
        else:
            rainfall = 0.0
        series.append(round(rainfall, 3))
    return series


def run_strategy(rainfall_days: list[float], smart: bool) -> dict[str, float]:
    level = 2_500.0
    mains_l = 0.0
    overflow_l = 0.0
    collected_before_overflow_l = 0.0
    collected_water_used_l = 0.0

    for rainfall_mm in rainfall_days:
        possible_collection = rainfall_mm * ROOF_AREA_M2 * TRUE_EFFICIENCY
        collected_before_overflow_l += possible_collection

        if smart and level + possible_collection > CAPACITY_L:
            from_tank = min(level, DAILY_DEMAND_L)
            level -= from_tank
            after_rain = level + possible_collection
            overflow_l += max(0.0, after_rain - CAPACITY_L)
            level = min(CAPACITY_L, after_rain)
        else:
            after_rain = level + possible_collection
            overflow_l += max(0.0, after_rain - CAPACITY_L)
            level = min(CAPACITY_L, after_rain)
            from_tank = min(level, DAILY_DEMAND_L)
            level -= from_tank

        mains_l += DAILY_DEMAND_L - from_tank
        collected_water_used_l += from_tank

    return {
        "mains_water_l": round(mains_l, 2),
        "overflow_l": round(overflow_l, 2),
        "collected_water_used_l": round(collected_water_used_l, 2),
        "possible_collection_l": round(collected_before_overflow_l, 2),
        "overflow_percent": round(overflow_l / collected_before_overflow_l * 100, 2),
    }


def main() -> None:
    output_dir = Path("data/results")
    output_dir.mkdir(parents=True, exist_ok=True)
    validation, rows = calibration_and_validation()
    rainfall = rain_series()
    baseline = run_strategy(rainfall, smart=False)
    twin = run_strategy(rainfall, smart=True)
    comparison = {
        "days": len(rainfall),
        "baseline": baseline,
        "twin": twin,
        "mains_reduction_percent": round(
            (baseline["mains_water_l"] - twin["mains_water_l"]) / baseline["mains_water_l"] * 100,
            2,
        ),
        "overflow_reduction_percent": round(
            (baseline["overflow_l"] - twin["overflow_l"]) / baseline["overflow_l"] * 100,
            2,
        ),
    }
    results = {"validation": validation, "strategy_comparison": comparison}
    (output_dir / "summary.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    with (output_dir / "validation_dataset.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class TankConfig:
    capacity_l: float = 5_000.0
    roof_area_m2: float = 120.0
    collection_efficiency: float = 0.6836
    irrigation_flow_l_min: float = 18.0
    step_minutes: int = 5


def collected_water_l(rainfall_mm: float, config: TankConfig) -> float:
    return max(0.0, rainfall_mm) * config.roof_area_m2 * config.collection_efficiency


def predict_levels(
    current_level_l: float,
    rainfall_forecast_mm: Iterable[float],
    config: TankConfig,
    irrigation_l: float = 0.0,
) -> list[float]:
    level = current_level_l
    levels: list[float] = []
    for index, rainfall_mm in enumerate(rainfall_forecast_mm):
        use = irrigation_l if index == 0 else 0.0
        level = min(config.capacity_l, max(0.0, level + collected_water_l(rainfall_mm, config) - use))
        levels.append(round(level, 2))
    return levels


def choose_action(
    current_level_l: float,
    rainfall_forecast_mm: list[float],
    irrigation_demand_l: float,
    config: TankConfig,
) -> dict[str, object]:
    expected_collection = sum(collected_water_l(value, config) for value in rainfall_forecast_mm)
    expected_without_irrigation = current_level_l + expected_collection
    overflow_risk_l = max(0.0, expected_without_irrigation - config.capacity_l)
    available_for_irrigation = max(0.0, current_level_l - config.capacity_l * 0.15)

    if irrigation_demand_l <= 0:
        return {
            "action": "conservar",
            "reason": "No existe demanda de riego en este momento",
            "irrigation_l": 0.0,
            "rainwater_l": 0.0,
            "mains_water_l": 0.0,
            "overflow_risk_l": round(overflow_risk_l, 2),
        }

    if overflow_risk_l > 0 and available_for_irrigation > 0:
        rainwater_l = min(irrigation_demand_l, available_for_irrigation)
        mains_water_l = irrigation_demand_l - rainwater_l
        action = "regar"
        reason = "Se prevé riesgo de desbordamiento y se prioriza el agua almacenada"
    elif available_for_irrigation < irrigation_demand_l and expected_collection > irrigation_demand_l * 0.5:
        rainwater_l = 0.0
        mains_water_l = 0.0
        action = "esperar"
        reason = "El nivel es bajo y se espera lluvia en las próximas horas"
    else:
        rainwater_l = min(irrigation_demand_l, available_for_irrigation)
        mains_water_l = irrigation_demand_l - rainwater_l
        action = "regar"
        if mains_water_l == 0:
            reason = "El depósito puede cubrir la demanda sin bajar de la reserva"
        elif rainwater_l > 0:
            reason = "El depósito aporta el agua disponible y la red cubre el déficit"
        else:
            reason = "La reserva impide usar el depósito y la red cubre la demanda"

    return {
        "action": action,
        "reason": reason,
        "irrigation_l": round(rainwater_l + mains_water_l, 2),
        "rainwater_l": round(rainwater_l, 2),
        "mains_water_l": round(mains_water_l, 2),
        "overflow_risk_l": round(overflow_risk_l, 2),
    }

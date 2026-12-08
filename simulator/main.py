from __future__ import annotations

import asyncio
import os
import random
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from time import monotonic
from typing import Literal

import httpx
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from scenarios import scenario_demand, scenario_rainfall

app = FastAPI(title="Simulador del depósito", version="1.0.0")
APP_URL = os.getenv("APP_URL", "http://app:8000")
INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY", "development-only-key")
STEP_MINUTES = 5
CAPACITY_L = 5_000.0
ROOF_AREA_M2 = 120.0
REAL_COLLECTION_EFFICIENCY = 0.68
IRRIGATION_FLOW_L_MIN = 18.0

state: dict[str, object] = {
    'run_id': uuid4().hex,
    'execution': None,
    'demand_served': False,
    "simulated_time": datetime(2026, 4, 1, 0, 0, tzinfo=timezone.utc),
    "level_l": 2_500.0,
    "pump_minutes_remaining": 0.0,
    "rainwater_remaining_l": 0.0,
    "mains_water_remaining_l": 0.0,
    "step": 0,
    "overflow_l": 0.0,
    "sent_samples": 0,
    "connection_errors": 0,
    "scenario": "normal",
    "scenario_steps_remaining": 0,
}
rng = random.Random(42)


class Command(BaseModel):
    decision_id: int = Field(gt=0)
    run_id: str
    action: str
    duration_minutes: float = Field(gt=0, le=CAPACITY_L / IRRIGATION_FLOW_L_MIN)
    rainwater_l: float = Field(ge=0)
    mains_water_l: float = Field(ge=0)


class ScenarioCommand(BaseModel):
    mode: str


class ManualIrrigationCommand(BaseModel):
    irrigation_l: float = Field(ge=50, le=1_000)


def rainfall_for_step(step: int) -> float:
    day_step = step % 288
    day = step // 288
    fronts = {
        1: (150, 18, 0.8),
        3: (72, 30, 1.4),
        5: (210, 24, 1.0),
    }
    front = fronts.get(day % 7)
    if front is None:
        return 0.0
    center, width, intensity = front
    distance = abs(day_step - center)
    return round(intensity * max(0.0, 1.0 - distance / width), 3)


def active_rainfall(step: int) -> float:
    return scenario_rainfall(
        str(state["scenario"]),
        int(state["scenario_steps_remaining"]),
        rainfall_for_step(step),
    )


def rainfall_forecast(step: int, horizon: int = 24) -> list[float]:
    forecast: list[float] = []
    for offset in range(1, horizon + 1):
        remaining = int(state["scenario_steps_remaining"])
        actual = scenario_rainfall(
            str(state["scenario"]),
            remaining - offset + 1,
            rainfall_for_step(step + offset),
        )
        error = rng.uniform(-0.08, 0.08) if actual else 0.0
        forecast.append(round(max(0.0, actual + error), 3))
    return forecast


def irrigation_demand(simulated_time: datetime) -> float:
    if simulated_time.hour == 6 and simulated_time.minute == 0:
        return 420.0
    return 0.0


def advance() -> dict[str, object]:
    step = int(state["step"])
    simulated_time = state["simulated_time"]
    assert isinstance(simulated_time, datetime)
    rainfall_mm = active_rainfall(step)
    collected_l = rainfall_mm * ROOF_AREA_M2 * REAL_COLLECTION_EFFICIENCY
    scenario_mode = str(state['scenario'])
    state['clock_scenario'] = scenario_mode
    scenario_steps = int(state['scenario_steps_remaining'])
    demand_l = scenario_demand(
        scenario_mode,
        0 if state['demand_served'] else scenario_steps,
        irrigation_demand(simulated_time),
    )

    remaining = float(state["pump_minutes_remaining"])
    active_minutes = min(float(STEP_MINUTES), remaining)
    step_capacity_l = active_minutes * IRRIGATION_FLOW_L_MIN
    rainwater_l = min(float(state["level_l"]), float(state["rainwater_remaining_l"]), step_capacity_l)
    mains_water_l = min(float(state["mains_water_remaining_l"]), step_capacity_l - rainwater_l)
    irrigation_l = rainwater_l + mains_water_l
    level = float(state["level_l"]) + collected_l - rainwater_l
    overflow_l = max(0.0, level - CAPACITY_L)
    level = min(CAPACITY_L, max(0.0, level))

    state["level_l"] = level
    state["rainwater_remaining_l"] = max(0.0, float(state["rainwater_remaining_l"]) - rainwater_l)
    state["mains_water_remaining_l"] = max(0.0, float(state["mains_water_remaining_l"]) - mains_water_l)
    pending_l = float(state["rainwater_remaining_l"]) + float(state["mains_water_remaining_l"])
    state["pump_minutes_remaining"] = pending_l / IRRIGATION_FLOW_L_MIN
    execution = state['execution']
    if isinstance(execution, dict) and not execution['finished']:
        execution['executed_l'] = round(execution['executed_l'] + irrigation_l, 3)
        execution['rainwater_executed_l'] = round(execution['rainwater_executed_l'] + rainwater_l, 3)
        execution['mains_water_executed_l'] = round(execution['mains_water_executed_l'] + mains_water_l, 3)
        execution['finished'] = pending_l == 0
    state["overflow_l"] = float(state["overflow_l"]) + overflow_l
    state["step"] = step + 1
    state["simulated_time"] = simulated_time + timedelta(minutes=STEP_MINUTES)
    remaining_steps = max(0, int(state["scenario_steps_remaining"]) - 1)
    state["scenario_steps_remaining"] = remaining_steps
    if remaining_steps == 0:
        state["scenario"] = "normal"

    sensor_noise = rng.gauss(0.0, 2.5)
    measured_level = min(CAPACITY_L, max(0.0, level + sensor_noise))
    coherence = 0 if 0.0 <= measured_level <= CAPACITY_L else 30
    return {
        'run_id': state['run_id'],
        'scenario': scenario_mode,
        'scenario_steps_remaining': remaining_steps,
        'execution': dict(execution) if execution else None,
        "timestamp": simulated_time.isoformat(),
        "level_l": round(measured_level, 2),
        "inflow_l_min": round(collected_l / STEP_MINUTES, 3),
        "outflow_l_min": round(irrigation_l / STEP_MINUTES, 3),
        "rainwater_outflow_l_min": round(rainwater_l / STEP_MINUTES, 3),
        "mains_water_l_min": round(mains_water_l / STEP_MINUTES, 3),
        "rainfall_mm": rainfall_mm,
        "irrigation_demand_l": demand_l,
        "pump_active": active_minutes > 0,
        "quality": 0,
        "coherence": coherence,
        "rainfall_forecast_mm": rainfall_forecast(step),
    }


class SpeedSetting(BaseModel):
    speed: Literal[100, 300, 600, 1200]


speed = 300
step_started = monotonic()


def upcoming_event(next_step: int, next_time: datetime, scenario: str, remaining: int) -> tuple[str, int]:
    # Offset zero is the next sample. An injected scenario takes precedence until it expires.
    if scenario != 'normal' and remaining == 0:
        return 'Fin del escenario', 0
    for offset in range(289):  # There is at least one scheduled demand every 24 h.
        if scenario != 'normal' and offset == remaining:
            return 'Fin del escenario', offset
        events = []
        if irrigation_demand(next_time + timedelta(minutes=offset * STEP_MINUTES)):
            events.append('Demanda de riego')
        if scenario not in ('dry', 'rain', 'storm'):
            wet = rainfall_for_step(next_step + offset) > 0
            was_wet = rainfall_for_step(next_step + offset - 1) > 0
            if wet != was_wet:
                events.append('Inicio de lluvia' if wet else 'Fin de lluvia')
        if events:
            return ' y '.join(events), offset
    raise RuntimeError('Calendario sin demanda diaria')


@app.get('/clock')
async def clock():
    label, offset = upcoming_event(int(state['step']), state['simulated_time'], str(state.get('clock_scenario', state['scenario'])), int(state['scenario_steps_remaining']))
    step_left = max(0.0, STEP_MINUTES * 60 - (monotonic() - step_started) * speed)
    # After advance(), simulated_time points to the next sample boundary.
    now = state['simulated_time'] - timedelta(seconds=step_left if state['step'] else 0)
    return {'speed': speed, 'event': label, 'remaining_seconds': offset * STEP_MINUTES * 60 + step_left,
            'simulated_time': now.isoformat()}


@app.post('/clock')
async def set_speed(setting: SpeedSetting, x_api_key: str | None = Header(default=None)):
    global speed, step_started
    if x_api_key != INTERNAL_API_KEY:
        raise HTTPException(status_code=401, detail='Credencial interna no válida')
    now = monotonic()
    progress = min(STEP_MINUTES * 60, (now - step_started) * speed)
    speed = setting.speed
    step_started = now - progress / speed
    return await clock()


async def simulation_loop() -> None:
    global step_started
    await asyncio.sleep(2)
    while True:
        step_started = monotonic()
        sample = advance()
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                response = await client.post(
                    f"{APP_URL}/api/telemetry",
                    json=sample,
                    headers={"X-API-Key": INTERNAL_API_KEY},
                )
                response.raise_for_status()
            state["sent_samples"] = int(state["sent_samples"]) + 1
        except httpx.HTTPError:
            state["connection_errors"] = int(state["connection_errors"]) + 1
        while (delay := step_started + STEP_MINUTES * 60 / speed - monotonic()) > 0:
            await asyncio.sleep(min(delay, 0.1))


@app.on_event("startup")
async def startup() -> None:
    asyncio.create_task(simulation_loop())


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/state")
def get_state() -> dict[str, object]:
    result = dict(state)
    simulated_time = result["simulated_time"]
    if isinstance(simulated_time, datetime):
        result["simulated_time"] = simulated_time.isoformat()
    return result


@app.post("/scenario")
async def scenario(
    scenario_command: ScenarioCommand,
    x_api_key: str | None = Header(default=None),
) -> dict[str, object]:
    if x_api_key != INTERNAL_API_KEY:
        raise HTTPException(status_code=401, detail="Credencial interna no válida")
    durations = {"normal": 0, "rain": 24, "storm": 24, "dry": 48, "demand": 3}
    if scenario_command.mode not in durations:
        raise HTTPException(status_code=422, detail="Escenario desconocido")
    state['demand_served'] = False
    state['clock_scenario'] = scenario_command.mode
    state["scenario"] = scenario_command.mode
    state["scenario_steps_remaining"] = durations[scenario_command.mode]
    return {
        "accepted": True,
        "scenario": scenario_command.mode,
        "simulated_minutes": durations[scenario_command.mode] * STEP_MINUTES,
    }


@app.post("/manual-irrigation")
async def manual_irrigation(
    manual_command: ManualIrrigationCommand,
    x_api_key: str | None = Header(default=None),
) -> dict[str, object]:
    if x_api_key != INTERNAL_API_KEY:
        raise HTTPException(status_code=401, detail="Credencial interna no válida")
    if float(state["pump_minutes_remaining"]) > 0:
        raise HTTPException(status_code=409, detail="La bomba ya está ejecutando una orden")
    available_l = float(state["level_l"])
    irrigation_l = min(manual_command.irrigation_l, available_l)
    if irrigation_l < 50:
        raise HTTPException(status_code=409, detail="No hay agua suficiente para el riego manual")
    state["execution"] = None
    state["rainwater_remaining_l"] = irrigation_l
    state["mains_water_remaining_l"] = 0.0
    state["pump_minutes_remaining"] = irrigation_l / IRRIGATION_FLOW_L_MIN
    return {"accepted": True, "irrigation_l": irrigation_l}


@app.post("/command")
async def command(
    command: Command,
    x_api_key: str | None = Header(default=None),
) -> dict[str, object]:
    if x_api_key != INTERNAL_API_KEY:
        raise HTTPException(status_code=401, detail="Credencial interna no válida")
    if command.action != 'irrigate' or command.run_id != state['run_id']:
        raise HTTPException(status_code=409, detail='Orden no válida para esta simulación')
    previous = state['execution']
    if not previous or previous['decision_id'] != command.decision_id:
        if previous and (not previous['finished'] or previous['decision_id'] > command.decision_id):
            raise HTTPException(status_code=409, detail='Bomba ocupada u orden antigua')
        requested_l = command.rainwater_l + command.mains_water_l
        if requested_l <= 0 or abs(command.duration_minutes * IRRIGATION_FLOW_L_MIN - requested_l) > 0.1:
            raise HTTPException(status_code=409, detail='Volúmenes de la orden incoherentes')
        state['execution'] = {
            'decision_id': command.decision_id,
            'executed_l': 0.0,
            'rainwater_executed_l': 0.0,
            'mains_water_executed_l': 0.0,
            'finished': False,
        }
        state['rainwater_remaining_l'] = min(command.rainwater_l, float(state['level_l']))
        state['mains_water_remaining_l'] = command.mains_water_l + max(0.0, command.rainwater_l - float(state['level_l']))
        state['pump_minutes_remaining'] = requested_l / IRRIGATION_FLOW_L_MIN
        state['demand_served'] = state['scenario'] == 'demand'
    return {'accepted': True, 'decision_id': command.decision_id, 'action': command.action}

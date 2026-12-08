from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from database import (
    aggregate_metrics,
    get_automatic,
    history,
    initialize,
    latest_status,
    command_result,
    observe_execution,
    record_sample,
    set_automatic,
)
from model import TankConfig, choose_action, predict_levels

app = FastAPI(title="Gemelo digital de recogida de agua", version="1.0.0")
config = TankConfig()
STATIC_DIR = Path(__file__).parent / "static"
SIMULATOR_URL = os.getenv("SIMULATOR_URL", "http://simulator:8001")
INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY", "development-only-key")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class Execution(BaseModel):
    decision_id: int = Field(gt=0)
    executed_l: float = Field(ge=0)
    rainwater_executed_l: float = Field(default=0, ge=0)
    mains_water_executed_l: float = Field(default=0, ge=0)
    finished: bool


class Telemetry(BaseModel):
    run_id: str = ''
    scenario: str = 'normal'
    scenario_steps_remaining: int = Field(default=0, ge=0)
    execution: Execution | None = None
    timestamp: datetime
    level_l: float = Field(ge=0, le=config.capacity_l)
    inflow_l_min: float = Field(ge=0)
    outflow_l_min: float = Field(ge=0)
    rainwater_outflow_l_min: float = Field(default=0, ge=0)
    mains_water_l_min: float = Field(default=0, ge=0)
    rainfall_mm: float = Field(ge=0)
    irrigation_demand_l: float = Field(ge=0)
    pump_active: bool
    quality: int = Field(ge=0, le=1)
    coherence: int = Field(ge=0, le=99)
    rainfall_forecast_mm: list[float] = Field(min_length=1, max_length=288)


class AutomaticSetting(BaseModel):
    enabled: bool


class ScenarioCommand(BaseModel):
    mode: str


class ManualIrrigationCommand(BaseModel):
    irrigation_l: float = Field(ge=50, le=1_000)


@app.on_event("startup")
def startup() -> None:
    initialize()


@app.get("/")
def dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/app.js")
def javascript() -> FileResponse:
    return FileResponse(STATIC_DIR / "app.js", media_type="application/javascript")


@app.get("/style.css")
def stylesheet() -> FileResponse:
    return FileResponse(STATIC_DIR / "style.css", media_type="text/css")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/telemetry", status_code=202)
async def ingest_telemetry(
    telemetry: Telemetry,
    x_api_key: str | None = Header(default=None),
) -> dict[str, object]:
    if x_api_key != INTERNAL_API_KEY:
        raise HTTPException(status_code=401, detail="Credencial interna no válida")
    sample = telemetry.model_dump(mode="json")
    received_at = datetime.now(timezone.utc).isoformat()
    if telemetry.execution is not None:
        event = telemetry.execution
        observe_execution(
            telemetry.run_id,
            event.decision_id,
            event.executed_l,
            event.rainwater_executed_l,
            event.mains_water_executed_l,
            event.finished,
        )

    if telemetry.quality != 0 or telemetry.coherence != 0:
        decision: dict[str, object] = {
            "action": "conservar",
            "reason": "La muestra no es válida y el sistema permanece en modo seguro",
            "irrigation_l": 0.0,
            "rainwater_l": 0.0,
            "mains_water_l": 0.0,
            "overflow_risk_l": 0.0,
        }
    else:
        decision = choose_action(
            telemetry.level_l,
            telemetry.rainfall_forecast_mm,
            telemetry.irrigation_demand_l,
            config,
        )
    automatic = get_automatic()
    if not automatic:
        execution_status = 'recommended'
    elif decision['action'] != 'regar':
        execution_status = 'not_required'
    elif telemetry.pump_active and not (telemetry.execution and telemetry.execution.finished):
        execution_status = 'busy'
    else:
        execution_status = 'pending'
    decision, created = record_sample(sample, received_at, decision, automatic, execution_status)
    command_sent = False
    if created and execution_status == 'pending':
        decision_id = int(decision['id'])
        result = await send_command(
            float(decision['rainwater_l']),
            float(decision['mains_water_l']),
            decision_id,
            telemetry.run_id,
        )
        decision = command_result(decision_id, result)
        command_sent = result == 'accepted'
    return {"accepted": True, "decision": decision, "command_sent": command_sent}


async def send_command(rainwater_l: float, mains_water_l: float, decision_id: int, run_id: str) -> str:
    irrigation_l = rainwater_l + mains_water_l
    duration_minutes = irrigation_l / config.irrigation_flow_l_min
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            response = await client.post(
                f"{SIMULATOR_URL}/command",
                json={
                    "action": "irrigate",
                    "duration_minutes": duration_minutes,
                    "rainwater_l": rainwater_l,
                    "mains_water_l": mains_water_l,
                    'decision_id': decision_id,
                    'run_id': run_id,
                },
                headers={"X-API-Key": INTERNAL_API_KEY},
            )
        if not response.is_success:
            return 'failed' if response.is_client_error else 'unknown'
        body = response.json()
        if not isinstance(body, dict) or body.get('decision_id') != decision_id:
            return 'unknown'
        return 'accepted' if body.get('accepted') is True else 'failed'
    except (httpx.HTTPError, ValueError):
        return 'unknown'


@app.get("/api/status")
def status() -> dict[str, object]:
    current = latest_status()
    if current is None:
        raise HTTPException(status_code=404, detail="Todavía no se ha recibido telemetría")
    current["automatic"] = get_automatic()
    current["capacity_l"] = config.capacity_l
    received_at = datetime.fromisoformat(str(current["received_at"]))
    current["stale"] = (datetime.now(timezone.utc) - received_at).total_seconds() > 5
    return current


@app.get("/api/history")
def get_history(limit: int = Query(default=120, ge=1, le=2_000)) -> list[dict[str, object]]:
    return history(limit)


@app.get("/api/prediction")
def prediction() -> dict[str, object]:
    current = latest_status()
    if current is None:
        raise HTTPException(status_code=404, detail="Todavía no se ha recibido telemetría")
    forecast = list(current["rainfall_forecast_mm"])
    levels = predict_levels(float(current["level_l"]), forecast, config)
    return {
        "step_minutes": config.step_minutes,
        "rainfall_forecast_mm": forecast,
        "predicted_levels_l": levels,
    }


@app.get("/api/metrics")
def metrics() -> dict[str, object]:
    return aggregate_metrics()


@app.post("/api/settings/automatic")
def update_automatic(setting: AutomaticSetting) -> dict[str, bool]:
    set_automatic(setting.enabled)
    return {"enabled": setting.enabled}


class SpeedSetting(BaseModel):
    speed: Literal[100, 300, 600, 1200]


async def simulator_clock(setting: SpeedSetting | None = None):
    try:
        async with httpx.AsyncClient(timeout=2) as client:
            url = f'{SIMULATOR_URL}/clock'
            response = await client.get(url) if setting is None else await client.post(
                url, json=setting.model_dump(), headers={'X-API-Key': INTERNAL_API_KEY})
            response.raise_for_status()
            return response.json()
    except httpx.HTTPError as error:
        raise HTTPException(status_code=503, detail='Reloj del simulador no disponible') from error


@app.get('/api/clock')
async def get_clock():
    return await simulator_clock()


@app.post('/api/clock')
async def update_clock(setting: SpeedSetting):
    return await simulator_clock(setting)


@app.post("/api/scenario")
async def set_scenario(command: ScenarioCommand) -> dict[str, object]:
    if command.mode not in {"normal", "rain", "storm", "dry", "demand"}:
        raise HTTPException(status_code=422, detail="Escenario desconocido")
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            response = await client.post(
                f"{SIMULATOR_URL}/scenario",
                json={"mode": command.mode},
                headers={"X-API-Key": INTERNAL_API_KEY},
            )
        if not response.is_success:
            raise HTTPException(status_code=503, detail="El simulador rechazó el escenario")
        return response.json()
    except httpx.HTTPError as error:
        raise HTTPException(status_code=503, detail="No se pudo contactar con el simulador") from error


@app.post("/api/manual-irrigation")
async def manual_irrigation(command: ManualIrrigationCommand) -> dict[str, object]:
    if get_automatic():
        raise HTTPException(status_code=409, detail="El riego manual solo está disponible en modo supervisado")
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            response = await client.post(
                f"{SIMULATOR_URL}/manual-irrigation",
                json={"irrigation_l": command.irrigation_l},
                headers={"X-API-Key": INTERNAL_API_KEY},
            )
        if not response.is_success:
            detail = response.json().get("detail", "El simulador rechazó la orden")
            raise HTTPException(status_code=response.status_code, detail=detail)
        return response.json()
    except httpx.HTTPError as error:
        raise HTTPException(status_code=503, detail="No se pudo contactar con el simulador") from error

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")
API_KEY = os.getenv("INTERNAL_API_KEY", "gemelo-recogida-agua-local-key")


def request(path: str, method: str = "GET", body: dict[str, object] | None = None, authenticated: bool = False) -> tuple[int, dict[str, object]]:
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    if authenticated:
        headers["X-API-Key"] = API_KEY
    call = urllib.request.Request(f"{BASE_URL}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(call, timeout=5) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def main() -> None:
    status, health = request("/api/health")
    assert status == 200 and health["status"] == "ok"

    for _ in range(10):
        status, current = request("/api/status")
        if status == 200:
            break
        time.sleep(1)
    else:
        raise AssertionError("No se recibió telemetría")
    assert current["quality"] == 0 and current["coherence"] == 0

    invalid_sample = {
        "timestamp": "2026-12-02T12:00:00Z",
        "level_l": 4900,
        "inflow_l_min": 0,
        "outflow_l_min": 0,
        "rainfall_mm": 0,
        "irrigation_demand_l": 500,
        "pump_active": False,
        "quality": 1,
        "coherence": 0,
        "rainfall_forecast_mm": [5, 5, 5],
    }
    status, _ = request("/api/telemetry", "POST", invalid_sample)
    assert status == 401
    status, result = request("/api/telemetry", "POST", invalid_sample, authenticated=True)
    assert status == 202
    assert result["decision"]["action"] == "conservar"
    assert result["command_sent"] is False

    def await_status(predicate, seconds=40):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            code, sample = request('/api/status')
            if code == 200 and predicate(sample):
                return sample
            time.sleep(0.25)
        raise AssertionError('No se observó el estado esperado en el plazo previsto')

    def post_ok(path, data, seconds=15):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            code, response = request(path, 'POST', data)
            if code == 200:
                return response
            if code != 503:
                raise AssertionError(response)
            time.sleep(0.5)
        raise AssertionError(response)

    try:
        post_ok('/api/settings/automatic', {'enabled': False})
        post_ok('/api/scenario', {'mode': 'storm'})
        await_status(lambda s: s['scenario'] == 'storm' and s['level_l'] > 1500 and not s['pump_active'])
        post_ok('/api/scenario', {'mode': 'demand'})
        supervised = await_status(lambda s: s['scenario'] == 'demand' and s['decision']['action'] == 'regar'
                                  and s['decision']['execution_status'] == 'recommended')
        post_ok('/api/scenario', {'mode': 'normal'})
        await_status(lambda s: s['scenario'] == 'normal')
        post_ok('/api/settings/automatic', {'enabled': True})
        post_ok('/api/scenario', {'mode': 'demand'})
        completed = await_status(lambda s: s.get('last_execution') and s['last_execution']['id'] > supervised['decision']['id']
                                 and s['last_execution']['execution_status'] == 'completed')['last_execution']
        assert abs(completed['executed_l'] - completed['irrigation_l']) < 0.01
    finally:
        post_ok('/api/scenario', {'mode': 'normal'})
        post_ok('/api/settings/automatic', {'enabled': bool(current['automatic'])})
    print("Despliegue, autenticación, modo seguro y lazo de retorno verificados")


if __name__ == "__main__":
    main()

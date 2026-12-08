from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

DATABASE_PATH = Path(os.getenv("DATABASE_PATH", "/data/twin.db"))


@contextmanager
def connection() -> Iterator[sqlite3.Connection]:
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    database = sqlite3.connect(DATABASE_PATH)
    database.row_factory = sqlite3.Row
    try:
        yield database
        database.commit()
    finally:
        database.close()


def initialize() -> None:
    with connection() as database:
        old_schema = {r[1] for r in database.execute('PRAGMA table_info(telemetry)')}
        if old_schema and 'run_id' not in old_schema:
            database.execute('ALTER TABLE telemetry RENAME TO telemetry_v1')
        database.executescript(
            """
            CREATE TABLE IF NOT EXISTS telemetry (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                run_id TEXT NOT NULL DEFAULT '',
                scenario TEXT NOT NULL DEFAULT 'normal',
                scenario_steps_remaining INTEGER NOT NULL DEFAULT 0,
                received_at TEXT NOT NULL,
                level_l REAL NOT NULL,
                inflow_l_min REAL NOT NULL,
                outflow_l_min REAL NOT NULL,
                rainwater_outflow_l_min REAL NOT NULL DEFAULT 0,
                mains_water_l_min REAL NOT NULL DEFAULT 0,
                rainfall_mm REAL NOT NULL,
                irrigation_demand_l REAL NOT NULL,
                pump_active INTEGER NOT NULL,
                quality INTEGER NOT NULL,
                coherence INTEGER NOT NULL,
                forecast_json TEXT NOT NULL,
                UNIQUE(run_id, timestamp)
            );
            CREATE TABLE IF NOT EXISTS decisions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                action TEXT NOT NULL,
                reason TEXT NOT NULL,
                irrigation_l REAL NOT NULL,
                rainwater_l REAL NOT NULL DEFAULT 0,
                mains_water_l REAL NOT NULL DEFAULT 0,
                overflow_risk_l REAL NOT NULL,
                automatic INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            INSERT OR IGNORE INTO settings(key, value) VALUES ('automatic', 'false');
            """
        )

        if database.execute("SELECT 1 FROM sqlite_master WHERE name='telemetry_v1'").fetchone():
            columns = 'id,timestamp,received_at,level_l,inflow_l_min,outflow_l_min,rainfall_mm,irrigation_demand_l,pump_active,quality,coherence,forecast_json'
            database.execute(f'INSERT INTO telemetry ({columns}) SELECT {columns} FROM telemetry_v1')
            database.execute('DROP TABLE telemetry_v1')
        telemetry_columns = {r[1] for r in database.execute('PRAGMA table_info(telemetry)')}
        for name in ('rainwater_outflow_l_min', 'mains_water_l_min'):
            if name not in telemetry_columns:
                database.execute(f'ALTER TABLE telemetry ADD COLUMN {name} REAL NOT NULL DEFAULT 0')
        columns = {r[1] for r in database.execute('PRAGMA table_info(decisions)')}
        if 'telemetry_id' not in columns:
            database.execute('ALTER TABLE decisions ADD COLUMN telemetry_id INTEGER')
            database.execute("ALTER TABLE decisions ADD COLUMN execution_status TEXT NOT NULL DEFAULT 'unknown'")
            database.execute('ALTER TABLE decisions ADD COLUMN executed_l REAL NOT NULL DEFAULT 0')
            database.execute("""
                UPDATE decisions SET telemetry_id=(SELECT id FROM telemetry
                    WHERE run_id='' AND timestamp=decisions.timestamp)
                WHERE id IN (SELECT MAX(id) FROM decisions GROUP BY timestamp)
            """)
        columns = {r[1] for r in database.execute('PRAGMA table_info(decisions)')}
        for name in ('rainwater_l', 'mains_water_l', 'rainwater_executed_l', 'mains_water_executed_l'):
            if name not in columns:
                database.execute(f'ALTER TABLE decisions ADD COLUMN {name} REAL NOT NULL DEFAULT 0')
        database.execute('CREATE UNIQUE INDEX IF NOT EXISTS decision_sample ON decisions(telemetry_id)')


def record_sample(sample: dict[str, object], received_at: str, decision: dict[str, object], automatic: bool, execution_status: str) -> tuple[dict[str, object], bool]:
    with connection() as database:
        inserted = database.execute(
            """
            INSERT INTO telemetry (
                timestamp, received_at, level_l, inflow_l_min, outflow_l_min,
                rainwater_outflow_l_min, mains_water_l_min, rainfall_mm,
                irrigation_demand_l, pump_active, quality, coherence, forecast_json,
                run_id, scenario, scenario_steps_remaining
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(run_id, timestamp) DO NOTHING
            """,
            (
                sample["timestamp"],
                received_at,
                sample["level_l"],
                sample["inflow_l_min"],
                sample["outflow_l_min"],
                sample["rainwater_outflow_l_min"],
                sample["mains_water_l_min"],
                sample["rainfall_mm"],
                sample["irrigation_demand_l"],
                int(bool(sample["pump_active"])),
                sample["quality"],
                sample["coherence"],
                json.dumps(sample["rainfall_forecast_mm"]), sample['run_id'], sample['scenario'], sample['scenario_steps_remaining'],
            ),
        )
        if not inserted.rowcount:
            previous = database.execute('SELECT d.* FROM decisions d JOIN telemetry t ON t.id=d.telemetry_id WHERE t.run_id=? AND t.timestamp=?', (sample['run_id'], sample['timestamp'])).fetchone()
            if previous is not None:
                return dict(previous), False
            raise ValueError('Muestra histórica sin decisión asociada')
        entry = database.execute(
            """
            INSERT INTO decisions (
                timestamp, action, reason, irrigation_l, rainwater_l, mains_water_l,
                overflow_risk_l, automatic, telemetry_id, execution_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sample['timestamp'],
                decision["action"],
                decision["reason"],
                decision["irrigation_l"],
                decision["rainwater_l"],
                decision["mains_water_l"],
                decision["overflow_risk_l"],
                int(automatic), inserted.lastrowid, execution_status,
            ),
        )
        row = database.execute('SELECT * FROM decisions WHERE id=?', (entry.lastrowid,)).fetchone()
        return dict(row), True


def command_result(decision_id: int, status: str) -> dict[str, object]:
    with connection() as database:
        database.execute("UPDATE decisions SET execution_status=? WHERE id=? AND execution_status='pending'", (status, decision_id))
        return dict(database.execute('SELECT * FROM decisions WHERE id=?', (decision_id,)).fetchone())


def observe_execution(
    run_id: str,
    decision_id: int,
    volume_l: float,
    rainwater_l: float,
    mains_water_l: float,
    finished: bool,
) -> None:
    with connection() as database:
        database.execute('''UPDATE decisions SET executed_l=?, rainwater_executed_l=?,
            mains_water_executed_l=?, execution_status=?
            WHERE id=? AND executed_l<=? AND execution_status IN ('pending','accepted','executing','unknown')
            AND telemetry_id IN (SELECT id FROM telemetry WHERE run_id=?)''',
            (volume_l, rainwater_l, mains_water_l, 'completed' if finished else 'executing',
             decision_id, volume_l, run_id))


def latest_status() -> dict[str, object] | None:
    with connection() as database:
        telemetry = database.execute("SELECT * FROM telemetry ORDER BY id DESC LIMIT 1").fetchone()
        if telemetry is None:
            return None
        decision = database.execute('SELECT * FROM decisions WHERE telemetry_id=?', (telemetry['id'],)).fetchone()
        base = 'SELECT d.* FROM decisions d JOIN telemetry t ON t.id=d.telemetry_id WHERE t.run_id=? AND '
        relevant = database.execute(base + 't.irrigation_demand_l>0 ORDER BY d.id DESC LIMIT 1', (telemetry['run_id'],)).fetchone()
        execution = database.execute(base + "d.automatic=1 AND d.action='regar' AND d.execution_status!='busy' ORDER BY d.id DESC LIMIT 1", (telemetry['run_id'],)).fetchone()
    result = dict(telemetry)
    result["pump_active"] = bool(result["pump_active"])
    result["rainfall_forecast_mm"] = json.loads(str(result.pop("forecast_json")))
    result['last_relevant_decision'] = dict(relevant) if relevant else None
    result['last_execution'] = dict(execution) if execution else None
    result["decision"] = dict(decision) if decision else None
    return result


def history(limit: int) -> list[dict[str, object]]:
    with connection() as database:
        rows = database.execute(
            "SELECT timestamp, level_l, inflow_l_min, outflow_l_min, rainfall_mm, quality, coherence "
            "FROM telemetry ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(row) for row in reversed(rows)]


def get_automatic() -> bool:
    with connection() as database:
        row = database.execute("SELECT value FROM settings WHERE key = 'automatic'").fetchone()
    return bool(row and row["value"] == "true")


def set_automatic(enabled: bool) -> None:
    with connection() as database:
        database.execute(
            "INSERT OR REPLACE INTO settings(key, value) VALUES ('automatic', ?)",
            ("true" if enabled else "false",),
        )


def aggregate_metrics() -> dict[str, float | int]:
    with connection() as database:
        row = database.execute(
            """
            SELECT COUNT(*) AS samples,
                   COALESCE(SUM(inflow_l_min * 5), 0) AS collected_l,
                   COALESCE(SUM(outflow_l_min * 5), 0) AS irrigation_l,
                   COALESCE(SUM(CASE WHEN quality != 0 OR coherence != 0 THEN 1 ELSE 0 END), 0) AS invalid_samples
            FROM telemetry
            """
        ).fetchone()
    return dict(row) if row else {"samples": 0, "collected_l": 0.0, "irrigation_l": 0.0, "invalid_samples": 0}

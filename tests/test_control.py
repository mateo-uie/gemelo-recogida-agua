import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.extend([str(ROOT / 'app'), str(ROOT / 'simulator')])


@unittest.skipUnless(importlib.util.find_spec('fastapi'), 'Requiere las dependencias de app/requirements.txt')
class ControlTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        import app.main as twin
        import simulator.main as simulator
        import database

        self.twin, self.sim = twin, simulator
        folder = self.enterContext(tempfile.TemporaryDirectory(dir=Path.cwd()))
        self.enterContext(patch.object(database, 'DATABASE_PATH', Path(folder) / 'test.db'))
        self.enterContext(patch.dict(simulator.state))
        database.initialize()

    async def test_clock_preserves_partial_step_on_speed_change(self):
        sim = self.sim
        self.enterContext(patch.object(sim, 'speed', 300))
        self.enterContext(patch.object(sim, 'step_started', 10))
        with patch.object(sim, 'monotonic', return_value=10.5):
            before = await sim.clock()
            after = await sim.set_speed(sim.SpeedSetting(speed=600), sim.INTERNAL_API_KEY)
        self.assertEqual(after['remaining_seconds'], before['remaining_seconds'])
        self.assertEqual(after['simulated_time'], before['simulated_time'])
        with patch.object(sim, 'monotonic', return_value=10.6):
            self.assertAlmostEqual((await sim.clock())['remaining_seconds'], before['remaining_seconds'] - 60)

    def test_calendar_accounts_for_dry_override(self):
        sim = self.sim
        from datetime import datetime, timezone
        start = datetime(2026, 4, 2, 11, 0, tzinfo=timezone.utc)
        self.assertEqual(sim.upcoming_event(420, start, 'normal', 0), ('Inicio de lluvia', 1))
        self.assertEqual(sim.upcoming_event(420, start, 'dry', 4), ('Fin del escenario', 4))

    async def ingest(self, sample):
        return await self.twin.ingest_telemetry(self.twin.Telemetry(**sample), self.twin.INTERNAL_API_KEY)

    async def demand(self):
        await self.sim.scenario(self.sim.ScenarioCommand(mode='demand'), self.sim.INTERNAL_API_KEY)
        return self.sim.advance()

    async def test_supervised_and_automatic_actuation_with_replays(self):
        twin, sim = self.twin, self.sim
        sample = await self.demand()
        sender = self.enterContext(patch.object(twin, 'send_command', new_callable=AsyncMock))
        result = await self.ingest(sample)
        self.assertEqual((result['decision']['action'], result['decision']['execution_status']), ('regar', 'recommended'))
        twin.set_automatic(True)
        self.assertEqual((await self.ingest(sample))['decision']['id'], result['decision']['id'])
        sender.assert_not_awaited()

        async def send(rainwater_l, mains_water_l, decision_id, run_id):
            volume = rainwater_l + mains_water_l
            command = sim.Command(
                action='irrigate', decision_id=decision_id, run_id=run_id,
                duration_minutes=volume / sim.IRRIGATION_FLOW_L_MIN,
                rainwater_l=rainwater_l, mains_water_l=mains_water_l,
            )
            await sim.command(command, sim.INTERNAL_API_KEY)
            self.command = command
            return 'accepted'

        sender.side_effect = send
        sample = await self.demand()
        result = await self.ingest(sample)
        self.assertEqual(result['decision']['execution_status'], 'accepted')
        self.assertEqual(result['decision']['executed_l'], 0)
        self.assertFalse((await self.ingest(sample))['command_sent'])
        measured = sim.advance()
        await self.ingest(measured)
        progress = twin.status()['last_execution']
        self.assertEqual((progress['execution_status'], progress['executed_l']), ('executing', 90))
        await sim.command(self.command, sim.INTERNAL_API_KEY)
        for _ in range(4):
            await self.ingest(sim.advance())
        status = twin.status()
        self.assertEqual(status['last_execution']['execution_status'], 'completed')
        self.assertEqual(status['last_execution']['executed_l'], result['decision']['irrigation_l'])
        self.assertEqual(status['last_relevant_decision']['id'], result['decision']['id'])
        self.assertEqual(status['decision']['execution_status'], 'not_required')
        self.assertEqual(status['scenario'], 'normal')
        sender.assert_awaited_once()

    async def test_manual_irrigation_uses_selected_volume(self):
        self.sim.state['pump_minutes_remaining'] = 0.0
        self.sim.state['level_l'] = 2500.0
        result = await self.sim.manual_irrigation(
            self.sim.ManualIrrigationCommand(irrigation_l=180),
            self.sim.INTERNAL_API_KEY,
        )
        self.assertEqual(result['irrigation_l'], 180)
        first = self.sim.advance()
        second = self.sim.advance()
        self.assertEqual(first['outflow_l_min'], 18)
        self.assertEqual(second['outflow_l_min'], 18)
        self.assertEqual(self.sim.state['level_l'], 2320)

    async def test_mains_fallback_executes_without_drawing_from_empty_tank(self):
        sim = self.sim
        sim.state['level_l'] = 0.0
        sim.state['pump_minutes_remaining'] = 0.0
        command = sim.Command(
            action='irrigate', decision_id=1, run_id=sim.state['run_id'],
            duration_minutes=100 / sim.IRRIGATION_FLOW_L_MIN,
            rainwater_l=0, mains_water_l=100,
        )
        await sim.command(command, sim.INTERNAL_API_KEY)
        sample = sim.advance()
        self.assertEqual(sim.state['level_l'], 0)
        self.assertEqual(sample['rainwater_outflow_l_min'], 0)
        self.assertEqual(sample['mains_water_l_min'], 18)
        self.assertEqual(sample['execution']['mains_water_executed_l'], 90)

    async def test_invalid_sample_busy_pump_and_failed_dispatch(self):
        self.twin.set_automatic(True)
        sender = self.enterContext(patch.object(self.twin, 'send_command', new_callable=AsyncMock, return_value='failed'))
        sample = await self.demand()
        result = await self.ingest(dict(sample, coherence=1))
        self.assertEqual((result['decision']['action'], result['command_sent']), ('conservar', False))
        result = await self.ingest(dict(self.sim.advance(), pump_active=True))
        self.assertEqual(result['decision']['execution_status'], 'busy')
        sender.assert_not_awaited()
        result = await self.ingest(self.sim.advance())
        self.assertEqual((result['decision']['execution_status'], result['command_sent']), ('failed', False))
        self.assertEqual(self.twin.status()['last_execution']['executed_l'], 0)

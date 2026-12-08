import unittest

from simulator.scenarios import scenario_demand, scenario_rainfall


class SimulatorScenarioTests(unittest.TestCase):
    def test_rain_and_storm_scenarios_override_weather(self) -> None:
        self.assertEqual(scenario_rainfall("rain", 2, 0.0), 0.8)
        self.assertEqual(scenario_rainfall("storm", 2, 0.0), 2.2)
        self.assertEqual(scenario_rainfall("dry", 2, 1.4), 0.0)
        self.assertEqual(scenario_rainfall("normal", 0, 1.4), 1.4)

    def test_demand_scenario_reaches_the_twin_as_telemetry(self) -> None:
        self.assertEqual(scenario_demand("demand", 3, 0.0), 420.0)
        self.assertEqual(scenario_demand("normal", 0, 125.0), 125.0)


if __name__ == "__main__":
    unittest.main()

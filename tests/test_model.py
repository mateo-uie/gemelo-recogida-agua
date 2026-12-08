import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))

from model import TankConfig, choose_action, collected_water_l, predict_levels


class ModelTests(unittest.TestCase):
    def test_one_millimetre_over_one_square_metre_is_one_litre(self) -> None:
        config = TankConfig(roof_area_m2=100.0, collection_efficiency=0.7)
        self.assertEqual(collected_water_l(1.0, config), 70.0)

    def test_prediction_respects_tank_limits(self) -> None:
        config = TankConfig(capacity_l=1_000.0, roof_area_m2=100.0, collection_efficiency=1.0)
        self.assertEqual(predict_levels(950.0, [2.0], config), [1_000.0])
        self.assertEqual(predict_levels(50.0, [0.0], config, irrigation_l=100.0), [0.0])

    def test_decision_waters_to_create_capacity_before_rain(self) -> None:
        config = TankConfig(capacity_l=1_000.0, roof_area_m2=100.0, collection_efficiency=1.0)
        decision = choose_action(900.0, [3.0], 200.0, config)
        self.assertEqual(decision["action"], "regar")
        self.assertEqual(decision["overflow_risk_l"], 200.0)

    def test_decision_waits_when_level_is_low_and_rain_is_expected(self) -> None:
        config = TankConfig(capacity_l=1_000.0, roof_area_m2=100.0, collection_efficiency=1.0)
        decision = choose_action(100.0, [2.0], 200.0, config)
        self.assertEqual(decision["action"], "esperar")

    def test_wait_compares_demand_to_water_above_reserve(self) -> None:
        config = TankConfig(capacity_l=1000, roof_area_m2=100, collection_efficiency=1)
        self.assertEqual(choose_action(250, [2], 200, config)['action'], 'esperar')
        decision = choose_action(250, [0], 200, config)
        self.assertEqual(decision['action'], 'regar')
        self.assertEqual((decision['rainwater_l'], decision['mains_water_l']), (100, 100))

    def test_mains_water_covers_demand_when_tank_is_below_reserve(self) -> None:
        config = TankConfig(capacity_l=1000, roof_area_m2=100, collection_efficiency=1)
        decision = choose_action(0, [0], 200, config)
        self.assertEqual(decision['action'], 'regar')
        self.assertEqual((decision['rainwater_l'], decision['mains_water_l']), (0, 200))

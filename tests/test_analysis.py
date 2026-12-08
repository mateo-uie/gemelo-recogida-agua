import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from analysis import calibration_and_validation, rain_series, run_strategy


class AnalysisTests(unittest.TestCase):
    def test_calibration_recovers_collection_efficiency(self) -> None:
        validation, _ = calibration_and_validation()
        self.assertLess(abs(validation["estimated_collection_efficiency"] - 0.68), 0.03)
        self.assertGreaterEqual(validation["predictions_within_10_percent"], 90.0)

    def test_smart_strategy_improves_reference_strategy(self) -> None:
        rainfall = rain_series()
        baseline = run_strategy(rainfall, smart=False)
        twin = run_strategy(rainfall, smart=True)
        self.assertLess(twin["mains_water_l"], baseline["mains_water_l"])
        self.assertLess(twin["overflow_l"], baseline["overflow_l"])

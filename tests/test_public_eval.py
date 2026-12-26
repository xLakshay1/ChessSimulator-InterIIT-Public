import unittest
from public_eval import summary


class CalibrationTests(unittest.TestCase):
    def test_boundaries_and_counts(self):
        rows = [(0.05, 0, 1, 3), (0.08, 1, 1, 2), (1., 1, 1, 0)]
        report = summary(rows)
        low, high = report["calibration"]
        self.assertEqual(low["n"], 2)
        self.assertEqual(low["observed"], .5)
        self.assertEqual(high["bin"], 9)
        self.assertEqual(low["n"] + high["n"], report["n"])

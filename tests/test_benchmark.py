import unittest

import chess

from benchmark_profiles import benchmark, book_blend
from prediction import uniform_prior
from synthetic_data import synthetic_games


class BenchmarkTests(unittest.TestCase):
    def test_book_blend_is_normalized_and_increases_observed_move(self):
        prior = uniform_prior(chess.Board())
        posterior = book_blend(prior, {"e2e4": 4})
        self.assertAlmostEqual(sum(posterior.values()), 1)
        self.assertGreater(posterior["e2e4"], prior["e2e4"])

    def test_seeded_games_are_reproducible(self):
        self.assertEqual(synthetic_games(3, 17), synthetic_games(3, 17))

    def test_chronological_benchmark_counts_and_metrics(self):
        games = synthetic_games(20, 17)
        result = benchmark(games, chess.WHITE, uniform_prior)
        self.assertEqual(result["train_games"], 14)
        self.assertEqual(result["holdout_games"], 6)
        for subsets in result["metrics"].values():
            self.assertEqual(subsets["all"]["positions"], result["positions"])
            self.assertGreaterEqual(subsets["all"]["log_loss"], 0)
            self.assertGreaterEqual(subsets["all"]["top3"], subsets["all"]["top1"])


if __name__ == "__main__":
    unittest.main()

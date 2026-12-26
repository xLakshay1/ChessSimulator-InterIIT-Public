"""Optional Stockfish integration test; skipped when the executable is absent."""

import unittest
import chess

from analysis_moves import analyze_moves
from coach import stockfish_path
from prediction import uniform_prior


class EngineTests(unittest.TestCase):
    def test_engine_multipv(self):
        try:
            stockfish_path()
        except FileNotFoundError:
            self.skipTest("Stockfish executable not installed")
        result = analyze_moves(
            [],
            chess.WHITE,
            {},
            uniform_prior,
            4,
            depth=10,
            stage="engine",
            threads=1,
            hash_mb=64,
            pv_count=3,
        )
        self.assertEqual(len(result["engine"]), 3)
        self.assertTrue(
            all(
                row["uci"] in {m.uci() for m in chess.Board().legal_moves}
                for row in result["engine"]
            )
        )

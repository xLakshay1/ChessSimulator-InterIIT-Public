import tempfile
import unittest
from pathlib import Path
import chess
from profile_model import ArchiveModel, load_pgn


class ProfileTests(unittest.TestCase):
    def test_empty_profile_respects_prior(self):
        board = chess.Board()
        base = {m.uci(): 1 / board.legal_moves.count() for m in board.legal_moves}
        result = ArchiveModel([], chess.WHITE).predict(board, base)
        self.assertEqual(set(base), set(result))
        self.assertAlmostEqual(sum(result.values()), 1)
        for m in base:
            self.assertAlmostEqual(base[m], result[m])

    def test_pgn_import_and_weighted_book(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "sample.pgn"
            p.write_text(
                '[Event "Demo"]\n[Date "2026.01.01"]\n\n1. e4 e5 2. Nf3 Nc6 *\n'
            )
            games = load_pgn(p, chess.WHITE)
            self.assertEqual(len(games), 1)
            board = chess.Board()
            base = {m.uci(): 1 / board.legal_moves.count() for m in board.legal_moves}
            result = ArchiveModel(games, chess.WHITE).predict(board, base)
            self.assertAlmostEqual(sum(result.values()), 1)
            self.assertGreater(result["e2e4"], base["e2e4"])


if __name__ == "__main__":
    unittest.main()

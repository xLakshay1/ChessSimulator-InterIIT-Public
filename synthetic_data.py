"""Seeded, explicitly artificial games for a reproducible pipeline demonstration."""

import math
import random

import chess

from conditional_model import features


def synthetic_games(count: int = 200, seed: int = 17, color: bool = chess.WHITE):
    """Generate independent short games with one intentionally biased player.

    This is neither a human dataset nor a realistic chess-strength simulation.
    Biases are deliberately simple, to test whether archive adaptation learns
    a stable preference and improves a held-out probability forecast.
    """
    rng = random.Random(seed)
    preferences = {
        "opening:piece:1": 1.0,
        "center:1:1": 1.1,
        "center:2:1": 1.0,
        "opening:piece:5": -1.2,
        "opening:piece:6": -1.4,
        "opening:capture:1": 0.4,
    }
    games = []
    for index in range(count):
        board = chess.Board()
        sequence = []
        for _ in range(16):
            moves = list(board.legal_moves)
            if not moves or board.is_game_over():
                break
            weights = []
            for move in moves:
                score = sum(preferences.get(f, 0.0) for f in features(board, move))
                if board.turn != color:
                    score *= 0.15
                weights.append(math.exp(score))
            move = rng.choices(moves, weights=weights)[0]
            sequence.append(move.uci())
            board.push(move)
        games.append(
            {
                "moves": sequence,
                "color": color,
                "date": 1700000000 + index * 86400,
                "source": "synthetic",
                "tc": "classical",
            }
        )
    return games

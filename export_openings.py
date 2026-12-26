"""Build anonymous opening scenarios with the local empirical profile model."""

import json
import sys
from pathlib import Path

import chess

from profile_model import ArchiveModel
from prediction import maia_prior, uniform_prior

# Two hypothetical players with different habits in the very same positions.
# Counts are illustrative. No private PGN, identifiers or weights are inputs.
LINES = [
    (24, 2, "e4 c5 Nf3 g6 d4 cxd4 Qxd4 Nc6 Qa4 Bg7 Qb3"),
    (3, 18, "e4 c5 Nf3 g6 d4 cxd4 Nxd4 Bg7 Nc3 Nc6 Be3"),
    (1, 6, "e4 c5 Nf3 g6 c3 Bg7 d4 cxd4 cxd4 d5 e5"),
    (8, 1, "e4 c5 Nf3 d6 d4 cxd4 Qxd4 Nc6 Bb5 Bd7 Bxc6"),
    (4, 22, "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 Be3"),
    (2, 12, "e4 c5 Nf3 Nc6 d4 cxd4 Nxd4 Nf6 Nc3 e5 Ndb5"),
    (12, 1, "e4 c5 Nf3 Nc6 Bb5 g6 Bxc6 dxc6 d3 Bg7 O-O"),
    (4, 58, "e4 c5 Nc3 Nc6 g3 g6 Bg2 Bg7 d3 d6 f4"),
    (1, 12, "e4 c5 Nc3 d6 f4 Nc6 Nf3 g6 Bb5"),
    (20, 2, "e4 e5 Nf3 Nc6 Bc4 Nd4 Nxe5 Qg5 Bxf7 Ke7 O-O"),
    (1, 16, "e4 e5 Nf3 Nc6 Bc4 Nd4 Nxd4 exd4 O-O Bc5 d3"),
    (3, 16, "e4 e5 Nf3 Nc6 Bc4 Nf6 d3 Bc5 O-O d6 c3"),
    (17, 1, "e4 e5 Nf3 Nc6 Bc4 Nf6 Ng5 d5 exd5 Na5 Bb5"),
    (12, 2, "e4 e5 Nf3 Nc6 Bc4 Bc5 b4 Bxb4 c3 Ba5 d4"),
    (2, 15, "e4 e5 Nf3 Nc6 Bc4 Bc5 c3 Nf6 d4 exd4 cxd4"),
]


def build(prior):
    samples = [[], []]
    positions = {}
    for a, b, line in LINES:
        board = chess.Board()
        for move in line.split():
            positions[" ".join(m.uci() for m in board.move_stack)] = board.copy()
            board.push_san(move)
        for i, count in enumerate((a, b)):
            samples[i].extend(
                [
                    dict(
                        moves=[m.uci() for m in board.move_stack],
                        date=1,
                        source="demo",
                        tc="classical",
                        color=True,
                    )
                ]
                * count
            )
    models = [ArchiveModel(games, True) for games in samples]
    forecasts = {}
    for key, board in positions.items():
        if board.turn:
            q = prior(board)
            profiles = []
            for model in models:
                counts = model.raw.get(board.epd(), {})
                p = model.predict(board, q)
                profiles.append(
                    [
                        [u, round(p[u], 7), counts.get(u, 0)]
                        for u in sorted(p, key=p.get, reverse=True)
                    ]
                )
            forecasts[key] = profiles
    return dict(
        prior=prior.__name__, sizes=list(map(len, samples)), forecasts=forecasts
    )


if __name__ == "__main__":
    data = build(uniform_prior if "--test" in sys.argv else maia_prior)
    Path("web/profiles.json").write_text(json.dumps(data, separators=(",", ":")))
    print(data["prior"], data["sizes"], len(data["forecasts"]))

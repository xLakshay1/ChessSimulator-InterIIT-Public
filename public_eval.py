"""Evaluate each returning player on their final game in the public fixture."""

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path
import chess.pgn
from benchmark_profiles import book_blend, score
from prediction import maia_prior, uniform_prior
from profile_model import ArchiveModel

DIGEST = "2ce3fbe0769ca6d824a40766cdc246f1c4c6af6973984af88c8e7950a9c89f32"


def groups(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Expected the chess.js 1.4.0 benchmark PGN")
    players = defaultdict(list)
    with path.open(encoding="utf8") as stream:
        while (game := chess.pgn.read_game(stream)) is not None:
            if game.errors or game.board().fen() != chess.STARTING_FEN:
                continue
            moves = [m.uci() for m in game.mainline_moves()][:24]
            for side in ("White", "Black"):
                h = game.headers
                if h[side] == "?" or len(moves) < 2:
                    continue
                players[h[side], side].append((h["UTCTime"], moves))
    for (_, side), games in players.items():
        games.sort()
        if len(games) >= 2 and games[-2][0] < games[-1][0]:
            yield side == "White", [m for _, m in games]


def summary(rows):
    bins = defaultdict(list)
    for conf, hit, _, _ in rows:
        bins[min(9, int(conf * 10))].append((conf, hit))

    def mean(values):
        return round(sum(values) / len(values), 5)

    return dict(
        n=len(rows),
        top1=mean([r[1] for r in rows]),
        top3=mean([r[2] for r in rows]),
        loss=mean([r[3] for r in rows]),
        calibration=[
            dict(
                bin=i,
                n=len(xs),
                predicted=mean([x for x, y in xs]),
                observed=mean([y for x, y in xs]),
            )
            for i, xs in sorted(bins.items())
        ],
    )


def evaluate(path, prior):
    results = defaultdict(list)
    targets = 0
    for color, games in groups(path):
        targets += 1
        model = ArchiveModel(
            [
                dict(moves=m, date=0, color=color, source="local", tc="classical")
                for m in games[:-1]
            ],
            color,
        )
        board = chess.Board()
        for move in games[-1]:
            if board.turn == color:
                q = prior(board)
                book = model.weighted.get(board.epd(), {})
                for name, probs in [
                    ("baseline", q),
                    ("book", book_blend(q, book)),
                    ("full", model.predict(board, q)),
                ]:
                    row = (max(probs.values()), *score(probs, move))
                    results[name].append(row)
                    results[name + ("_seen" if book else "_new")].append(row)
            board.push_uci(move)
    return dict(targets=targets, methods={k: summary(v) for k, v in results.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pgn", type=Path)
    parser.add_argument("--maia", action="store_true")
    args = parser.parse_args()
    result = evaluate(args.pgn, maia_prior if args.maia else uniform_prior)
    result["prior"] = "Maia-3 5m, 1800" if args.maia else "uniform"
    print(json.dumps(result, indent=2))

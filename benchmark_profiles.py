"""Chronological ablation of the empirical opponent policy.

Run without arguments for a reproducible synthetic experiment. For a real
archive use --pgn; --prior maia runs the actual neural prior. No target names,
moves, or game records are written to the report.
"""

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path

import chess

from prediction import maia_prior, uniform_prior
from profile_model import ArchiveModel, load_pgn
from synthetic_data import synthetic_games


def book_blend(prior, weighted_counts, strength=4.0):
    total = sum(weighted_counts.get(move, 0) for move in prior)
    return {
        move: (strength * probability + weighted_counts.get(move, 0))
        / (strength + total)
        for move, probability in prior.items()
    }


def score(probabilities, observed):
    ranked = sorted(probabilities, key=lambda move: (-probabilities[move], move))
    return (
        float(ranked[0] == observed),
        float(observed in ranked[:3]),
        -math.log(max(1e-15, probabilities[observed])),
    )


def benchmark(games, color, prior_fn, train_fraction=0.7, max_positions=None):
    """Split by entire game before constructing any statistics."""
    games = sorted(games, key=lambda game: game["date"])
    cut = int(train_fraction * len(games))
    if cut < 1 or cut == len(games):
        raise ValueError("Need at least two games and nonempty chronological splits.")
    archive = ArchiveModel(games[:cut], color)
    metrics = defaultdict(list)
    positions = 0
    for game in games[cut:]:
        board = chess.Board()
        for uci in game["moves"]:
            if board.turn == color and not board.is_game_over():
                if max_positions is not None and positions >= max_positions:
                    break
                prior = prior_fn(board)
                weighted = archive.weighted.get(board.epd(), {})
                forecast = {
                    "prior": prior,
                    "prior_plus_book": book_blend(prior, weighted),
                    "prior_plus_book_and_features": archive.predict(board, prior),
                }
                subset = "seen" if weighted else "unseen"
                for method, probabilities in forecast.items():
                    value = score(probabilities, uci)
                    metrics[(method, "all")].append(value)
                    metrics[(method, subset)].append(value)
                positions += 1
            board.push_uci(uci)
        if max_positions is not None and positions >= max_positions:
            break
    if not positions:
        raise ValueError("No holdout positions.")
    report = {}
    for (method, subset), rows in sorted(metrics.items()):
        values = [sum(col) / len(rows) for col in zip(*rows)]
        report.setdefault(method, {})[subset] = {
            "positions": len(rows),
            **dict(zip(("top1", "top3", "log_loss"), (round(v, 6) for v in values))),
        }
    return {
        "train_games": cut,
        "holdout_games": len(games) - cut,
        "positions": positions,
        "metrics": report,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pgn", type=Path)
    parser.add_argument("--color", choices=("white", "black"), default="white")
    parser.add_argument("--prior", choices=("uniform", "maia"), default="uniform")
    parser.add_argument("--rating", type=int, default=1800)
    parser.add_argument(
        "--limit", type=int, help="Evaluate at most this many holdout positions."
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    color = args.color == "white"
    games = load_pgn(args.pgn, color) if args.pgn else synthetic_games(200, 17, color)
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")
    prior = (
        uniform_prior
        if args.prior == "uniform"
        else lambda b: maia_prior(b, "5m", args.rating)
    )
    report = benchmark(games, color, prior, max_positions=args.limit)
    report = {
        "dataset": "user-supplied PGN" if args.pgn else "synthetic_seed_17",
        "prior": args.prior,
        "target_color": args.color,
        **report,
    }
    payload = json.dumps(report, indent=2) + "\n"
    if args.output:
        args.output.write_text(payload)
    print(payload, end="")


if __name__ == "__main__":
    main()

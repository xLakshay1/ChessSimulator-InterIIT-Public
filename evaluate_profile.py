"""Chronological benchmark of the deployed hybrid against unmodified Maia and the old policy.

Run locally with existing Maia weights: python evaluate_profile.py --limit 250
This is independent of the precomputed archive-only proxy benchmark.
"""

import argparse
import json
import math
import random
import chess
from simulator import ROOT, make_book, policy, rank
from conditional_model import ConditionalModel


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--limit",
        type=int,
        default=250,
        help="number of deterministic holdout positions to evaluate",
    )
    args = parser.parse_args()
    games = sorted(
        json.loads((ROOT / "local_data" / "profile_black.json").read_text()),
        key=lambda g: g["date"],
    )
    settings = json.loads((ROOT / "local_data" / "profile_model.json").read_text())
    cut = settings["train_games"]
    train = games[:cut]
    holdout = games[
        cut
        + settings["validation_games"] : cut
        + settings["validation_games"]
        + settings["holdout_games"]
    ]
    model = ConditionalModel(train, holdout=True)
    old = make_book(train[-80:], chess.BLACK)
    positions = []
    for game in holdout:
        b = chess.Board()
        for san in game["san"]:
            m = b.parse_san(san)
            if b.turn == chess.BLACK:
                positions.append((b.copy(), m.uci()))
            b.push(m)
    if not positions:
        raise SystemExit("No holdout positions available.")
    chosen = random.Random(17).sample(
        positions, min(max(1, args.limit), len(positions))
    )
    report = {
        k: [0, 0, 0.0, 0, 0, 0.0, 0] for k in ("maia", "old_policy", "personalized")
    }
    for i, (b, played) in enumerate(chosen, 1):
        base = policy(b, "79m", 1800)
        forecasts = {
            "maia": base,
            "old_policy": dict(rank(base, old.get(b.epd(), {}), 4)),
            "personalized": model.predict(b, base),
        }
        for label, p in forecasts.items():
            ordered = sorted(p, key=p.get, reverse=True)
            h = int(ordered[0] == played)
            t = int(played in ordered[:3])
            loss = -math.log(max(1e-15, p.get(played, 0)))
            a = report[label]
            a[0] += h
            a[1] += t
            a[2] += loss
            if b.epd() not in model.raw:
                a[3] += h
                a[4] += t
                a[5] += loss
                a[6] += 1
        if i % 25 == 0:
            print(f"{i}/{len(chosen)} positions", flush=True)
    for label, (h, t, l, uh, ut, ul, n) in report.items():
        N = len(chosen)
        print(
            f"{label}: top1={h/N:.1%} top3={t/N:.1%} log_loss={l/N:.4f}; unseen n={n}",
            flush=True,
        )
        if n:
            print(
                f"  unseen top1={uh/n:.1%} top3={ut/n:.1%} log_loss={ul/n:.4f}",
                flush=True,
            )


if __name__ == "__main__":
    main()

"""Empirical, time-weighted local game profile. No bundled player data."""

import chess, chess.pgn
import math, calendar, time
from collections import defaultdict, Counter
from pathlib import Path
from conditional_model import features, softmax


class ArchiveModel:
    def __init__(self, games, color=False):
        self.games = len(games)
        self.raw = defaultdict(Counter)
        self.weighted = defaultdict(Counter)
        chosen = Counter()
        exposure = Counter()
        reference = max((g["date"] for g in games), default=0)
        for g in games:
            if g["color"] != color:
                continue
            w = {"classical": 1.5, "rapid": 1, "blitz": 0.25, "daily": 0.15}.get(
                g["tc"], 0.1
            )
            if g["source"] == "otb":
                w *= 3
            w *= 2 ** (-max(0, reference - g["date"]) / (365 * 86400))
            b = chess.Board()
            seen = set()
            for u in g["moves"]:
                m = b.parse_uci(u)
                if b.turn == color and b.epd() not in seen:
                    key = b.epd()
                    seen.add(key)
                    self.raw[key][u] += 1
                    self.weighted[key][u] += w
                    for f in features(b, m):
                        chosen[f] += w
                    legal = list(b.legal_moves)
                    for candidate in legal:
                        for f in features(b, candidate):
                            exposure[f] += w / len(legal)
                b.push(m)
        self.delta = {
            f: math.log((chosen[f] + 10) / (n + 10)) for f, n in exposure.items()
        }

    def predict(self, board, maia):
        moves = list(board.legal_moves)
        if not moves:
            return {}
        scores = [
            math.log(max(1e-12, maia.get(m.uci(), 0)))
            + max(
                -1, min(1, 0.12 * sum(self.delta.get(f, 0) for f in features(board, m)))
            )
            for m in moves
        ]
        p = softmax(scores)
        counts = self.weighted.get(board.epd(), {})
        n = sum(counts.get(m.uci(), 0) for m in moves)
        return {
            m.uci(): (4 * q + counts.get(m.uci(), 0)) / (4 + n)
            for m, q in zip(moves, p)
        }


def load_pgn(path, target_color):
    """Read local PGN, stripping every header except coarse date and time class."""
    games = []
    path = Path(path)
    if not path.exists():
        return games
    with path.open(encoding="utf-8-sig", errors="replace") as stream:
        while (game := chess.pgn.read_game(stream)) is not None:
            if game.errors or game.board().fen() != chess.Board().fen():
                continue
            try:
                stamp = calendar.timegm(
                    time.strptime(
                        game.headers.get("UTCDate", game.headers.get("Date", "")),
                        "%Y.%m.%d",
                    )
                )
            except ValueError:
                stamp = 0
            tc = game.headers.get("TimeClass", "classical").lower()
            moves = [m.uci() for m in game.mainline_moves()]
            if moves:
                games.append(
                    dict(
                        moves=moves,
                        color=target_color,
                        date=stamp,
                        source="local",
                        tc=tc,
                    )
                )
    return games

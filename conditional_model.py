"""Archive-conditioned move policy. Runtime requires only python-chess and stdlib."""

import json
import math
from collections import defaultdict, Counter
from pathlib import Path
import chess

MODEL_PATH = Path(__file__).parent / "local_data/profile_model.json"
DAY = 86400


def game_weight(game, reference):
    return (0.5 if game.get("time_class") == "blitz" else 1.0) * 2 ** (
        -(reference - game["date"]) / (365 * DAY)
    )


def features(board, move):
    """Color-relative choice features; never use future game moves."""
    side = board.turn
    piece = board.piece_type_at(move.from_square)
    a = move.from_square if side else chess.square_mirror(move.from_square)
    b = move.to_square if side else chess.square_mirror(move.to_square)
    af, ar = chess.square_file(a), chess.square_rank(a)
    bf, br = chess.square_file(b), chess.square_rank(b)
    phase = (
        "opening"
        if board.fullmove_number <= 12
        else (
            "end"
            if (board.queens | board.rooks | board.bishops | board.knights).bit_count()
            <= 6
            else "middle"
        )
    )
    capture = board.is_capture(move)
    target = board.piece_type_at(move.to_square) or (chess.PAWN if capture else 0)
    center = bf in (2, 3, 4, 5) and br in (2, 3, 4, 5)
    attacked = board.is_attacked_by(not side, move.to_square)
    defended = board.is_attacked_by(side, move.to_square)
    check = board.gives_check(move)
    f = [
        f"piece:{piece}",
        f"{phase}:piece:{piece}",
        f"{phase}:capture:{int(capture)}",
        f"{phase}:check:{int(check)}",
        f"target:{piece}:{target}",
        f"dest:{piece}:{bf}:{br}",
        f"file:{piece}:{bf}",
        f"rank:{piece}:{br}",
        f"center:{piece}:{int(center)}",
        f"forward:{piece}:{(br>ar)-(br<ar)}",
        f"threat:{piece}:{int(attacked)}:{int(defended)}",
        f"capture_threat:{int(capture)}:{int(attacked)}",
        f"{phase}:home:{piece}:{int(ar==0)}",
        f"castle:{int(board.is_castling(move))}",
    ]
    if board.move_stack:
        last = board.peek()
        f.append(f"recapture:{piece}:{int(capture and move.to_square==last.to_square)}")
    if piece == chess.PAWN:
        f.extend([f"pawn_push:{br-ar}:{bf}", f"{phase}:pawn_file:{bf}"])
    if phase == "opening":
        f.extend(
            [
                f"opening:move:{a}:{b}",
                f"opening:ply:{min(board.fullmove_number,6)}:{a}:{b}",
            ]
        )
    return f


def softmax(values):
    if not values:
        return []
    peak = max(values)
    e = [math.exp(v - peak) for v in values]
    total = sum(e)
    return [v / total for v in e]


def archive_books(games, color=chess.BLACK):
    raw = defaultdict(Counter)
    weighted = defaultdict(Counter)
    reference = max((g["date"] for g in games), default=0)
    for g in games:
        b = chess.Board()
        seen = set()
        weight = game_weight(g, reference)
        for san in g["san"]:
            move = b.parse_san(san)
            if b.turn == color:
                key = b.epd()
                if key not in seen:
                    raw[key][move.uci()] += 1
                    weighted[key][move.uci()] += weight
                    seen.add(key)
            b.push(move)
    return raw, weighted


class ConditionalModel:
    def __init__(self, games, path=MODEL_PATH, holdout=False):
        self.games = len(games)
        params = json.loads(Path(path).read_text())
        self.delta = params["holdout_delta" if holdout else "delta"]
        self.strength = params["strength"]
        self.prior = params["book_prior"]
        self.metrics = params["metrics"]
        self.raw, self.weighted = archive_books(games)

    def predict(self, board, maia):
        moves = list(board.legal_moves)
        if not moves:
            return {}
        # A likelihood-ratio correction, bounded to keep Maia's tactical context.
        scores = []
        for move in moves:
            delta = sum(self.delta.get(f, 0) for f in features(board, move))
            scores.append(
                math.log(max(1e-12, maia.get(move.uci(), 0)))
                + max(-2.0, min(2.0, self.strength * delta))
            )
        p = softmax(scores)
        counts = self.weighted.get(board.epd(), {})
        n = sum(counts.get(m.uci(), 0) for m in moves)
        return {
            m.uci(): (self.prior * q + counts.get(m.uci(), 0)) / (self.prior + n)
            for m, q in zip(moves, p)
        }

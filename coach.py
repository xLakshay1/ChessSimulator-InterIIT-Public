"""Review Black's last decision, including what White's preceding move conceded."""

import math
import os
import shutil
from functools import lru_cache
from pathlib import Path

import chess
import chess.engine


def stockfish_path():
    """Resolve native UCI executable without requiring a specific platform."""
    candidates = (
        os.environ.get("STOCKFISH_PATH"),
        shutil.which("stockfish"),
        "/opt/homebrew/bin/stockfish",
        "/usr/games/stockfish",
    )
    for path in candidates:
        if path and Path(path).is_file() and os.access(path, os.X_OK):
            return path
    raise FileNotFoundError("Stockfish not found. Install it or set STOCKFISH_PATH.")


@lru_cache(maxsize=256)
def review(history, player=chess.BLACK):
    board = chess.Board()
    for uci in history:
        board.push_uci(uci)
    if not history or board.turn == player:
        raise ValueError("Choose a completed player move to review.")
    played = board.pop()
    previous = board.copy()
    preceding = previous.pop() if previous.move_stack else None
    limit = chess.engine.Limit(depth=20)
    with chess.engine.SimpleEngine.popen_uci(stockfish_path()) as engine:
        before = engine.analyse(previous, limit) if preceding else None
        best = engine.analyse(board, limit)
        best_move = best["pv"][0]
        actual = (
            best
            if best_move == played
            else engine.analyse(board, limit, root_moves=[played])
        )

    def score(info):
        return info["score"].pov(player)

    def display(info):
        value = score(info)
        if value.is_mate():
            side = chess.COLOR_NAMES[player if value.mate() > 0 else not player].title()
            return f"{side} mates in {abs(value.mate())}"
        return f"{value.score()/100:+.2f}"

    def numeric(info):
        return score(info).score(mate_score=100000)

    # Mate distances are not centipawns. Preserving a forced win is sufficient.
    def significant(better, worse):
        a, b = score(better), score(worse)
        if a.is_mate() and b.is_mate():
            return a.mate() > 0 > b.mate()
        return numeric(better) - numeric(worse) >= 100

    opportunity = bool(before and significant(best, before))
    missed = significant(best, actual)
    if opportunity:
        verdict = "Missed chance" if missed else "Chance taken"
    elif missed:
        verdict = "Stronger move available"
    else:
        verdict = (
            "Engine’s first choice" if played == best_move else "Playable alternative"
        )
    return dict(
        verdict=verdict,
        opportunity=opportunity,
        preceding=previous.variation_san([preceding]) if preceding else None,
        before=display(before) if before else None,
        played=board.variation_san([played]),
        actual=display(actual),
        best=board.variation_san([best_move]),
        available=display(best),
        line=board.variation_san(best["pv"][:6]),
        played_line=board.variation_san(actual["pv"][:6]),
    )


@lru_cache(maxsize=512)
def evaluate(history, player=chess.BLACK):
    board = chess.Board()
    for move in history:
        board.push_uci(move)
    outcome = board.outcome()
    if outcome:
        if outcome.winner is None:
            return dict(label="Draw", black_share=50)
        return dict(
            label=outcome.result(),
            black_share=100 if outcome.winner == chess.BLACK else 0,
        )
    with chess.engine.SimpleEngine.popen_uci(stockfish_path()) as engine:
        info = engine.analyse(board, chess.engine.Limit(depth=20))
    score = info["score"].pov(player)
    if score.is_mate():
        mate = score.mate()
        return dict(
            label=f"{chess.COLOR_NAMES[player if mate > 0 else not player].title()} mates in {abs(mate)}",
            black_share=100 if (mate > 0) != player else 0,
        )
    pawns = score.score() / 100
    return dict(
        label=f"{pawns:+.2f}",
        black_share=50 + 48 * math.tanh((-pawns if player else pawns) / 4),
    )

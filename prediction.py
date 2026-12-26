"""Move priors for opponent modelling.

The neural dependency is loaded lazily so that profile tests and the
synthetic demonstration do not require a model checkpoint.
"""

from functools import lru_cache
from threading import Lock

import chess

_LOCK = Lock()


def uniform_prior(board: chess.Board) -> dict[str, float]:
    """A deliberately uninformative baseline, not a human-move model."""
    moves = list(board.legal_moves)
    return {move.uci(): 1 / len(moves) for move in moves} if moves else {}


@lru_cache(maxsize=2)
def _network(model: str):
    import torch
    from maia3.uci import Maia3UCIEngine, parse_args

    torch.set_num_threads(2)
    config = parse_args(
        ["--model", model, "--elo", "1800", "--device", "cpu", "--use_uci_history"]
    )
    engine = Maia3UCIEngine(config)
    engine.ensure_model_loaded()
    return engine


def maia_prior(board: chess.Board, model: str = "5m", rating: int = 1800):
    """Score every legal move using the pinned Maia-3 inference implementation."""
    if board.is_game_over():
        return {}
    try:
        import torch
        from maia3.uci import mirror_move
    except ImportError as exc:
        raise RuntimeError(
            "Maia-3 is not installed. Install requirements.txt or launch with --demo."
        ) from exc

    # Maia's UCI object stores mutable history. Serialize inference per process.
    with _LOCK, torch.inference_mode():
        engine = _network(model)
        history = " ".join(move.uci() for move in board.move_stack)
        engine.cmd_position(
            "position startpos" + (" moves " + history if history else "")
        )
        tokens = engine._tokens_from_history(engine.history).unsqueeze(0)
        elo = torch.tensor([rating])
        logits, _, _ = engine.model(tokens, elo, elo)
        moves = list(board.legal_moves)
        indices = [
            engine.all_moves_dict[move.uci() if board.turn else mirror_move(move.uci())]
            for move in moves
        ]
        probs = logits[0, indices].float().softmax(0).tolist()
        return dict(zip((move.uci() for move in moves), probs))

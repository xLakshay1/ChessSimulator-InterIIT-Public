"""Convert an owned/permitted black-player local PGN archive to training JSON."""

import json
from pathlib import Path
import chess
from profile_model import load_pgn

root = Path(__file__).resolve().parent / "local_data"
games = load_pgn(root / "profile-black.pgn", chess.BLACK)
out = []
for g in games:
    board = chess.Board()
    san = []
    for u in g["moves"]:
        move = board.parse_uci(u)
        san.append(board.san(move))
        board.push(move)
    out.append({"san": san, "date": g["date"], "time_class": g["tc"]})
if not out:
    raise SystemExit("No valid games in local_data/profile-black.pgn")
(root / "profile_black.json").write_text(json.dumps(out))
print(f"Prepared {len(out)} games.")

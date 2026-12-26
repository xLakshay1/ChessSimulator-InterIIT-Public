"""Produce the finite Stockfish table used by the browser walkthrough."""

import json
import chess
import chess.engine
from coach import stockfish_path


def analyse(engine, board):
    result = engine.analyse(board, chess.engine.Limit(depth=15))
    return result["score"].white().score(mate_score=10000)


def table(engine):
    root = chess.Board()
    for san in "e4 e5 Nf3 Nc6 Bc4 Nf6".split():
        root.push_san(san)
    result = {}
    for move in ("d3", "Ng5", "d4"):
        board = root.copy()
        board.push_san(move)
        row = {"base": analyse(engine, board), "replies": {}}
        for reply in ("d5", "Bc5", "Nxe4"):
            child = board.copy()
            child.push_san(reply)
            row["replies"][reply] = analyse(engine, child)
        result[move] = row
    return result


if __name__ == "__main__":
    with chess.engine.SimpleEngine.popen_uci(stockfish_path()) as engine:
        engine.configure({"Threads": 1, "Hash": 32})
        print(json.dumps(table(engine)))

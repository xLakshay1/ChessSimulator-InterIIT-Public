"""Local chess rehearsal and analysis using Maia-3 and user-supplied PGN files."""

import json
import random
import math
import io
import chess.pgn
import webbrowser
from threading import Lock
from collections import Counter, defaultdict
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import chess
from coach import evaluate, review, stockfish_path
from analysis_moves import analyze_moves
from profile_model import ArchiveModel, load_pgn
from conditional_model import ConditionalModel
import chess.engine
from prediction import maia_prior, uniform_prior
from synthetic_data import synthetic_games

ROOT = Path(__file__).resolve().parent
LOCAL_DATA = ROOT / "local_data"
PRIOR = 4  # equivalent games of prior; a fixed public-edition default


CACHE_LOCK = Lock()
JOB_LOCK = Lock()
JOBS = {}
PROGRESS = {}
ANALYSIS_CACHE = {}
PROFILE_PRIOR = 4
DEMO = False
PERSONALIZED = ("profile-white", "profile-black")
WHITE_TRAINEE = ("maia-black", "profile-black")


def make_book(games, color=chess.WHITE):
    book = defaultdict(Counter)
    for game in games:
        board = chess.Board()
        seen = set()
        for san in game["san"]:
            move = board.parse_san(san)
            key = board.epd()
            if board.turn == color and key not in seen:
                book[key][move.uci()] += 1
                seen.add(key)
            board.push(move)
    return book


def policy(board, model="5m", rating=1800):
    return uniform_prior(board) if DEMO else maia_prior(board, model, rating)


@lru_cache(maxsize=2)
def profile_model(opponent):
    color = chess.WHITE if opponent == "profile-white" else chess.BLACK
    games = (
        synthetic_games(120, color=color)
        if DEMO
        else load_pgn(LOCAL_DATA / (opponent + ".pgn"), color)
    )
    model = ArchiveModel(games, color)
    model.metrics = {
        "status": (
            "Synthetic archive + uniform prior"
            if DEMO
            else "Local archive + Maia; not independently validated"
        ),
        "games": len(games),
    }
    # Optional chronological likelihood-ratio model for the black profile.
    if (
        not DEMO
        and color == chess.BLACK
        and (LOCAL_DATA / "profile_model.json").exists()
        and games
    ):
        san_games = []
        for g in games:
            board = chess.Board()
            san = []
            for u in g["moves"]:
                m = board.parse_uci(u)
                san.append(board.san(m))
                board.push(m)
            san_games.append(dict(san=san, date=g["date"], time_class=g["tc"]))
        return ConditionalModel(san_games, LOCAL_DATA / "profile_model.json")
    return model


def opponent_probabilities(board, opponent, rating=1800):
    base = policy(board, "79m" if opponent in PERSONALIZED else "5m", rating)
    return (
        profile_model(opponent).predict(board, base)
        if opponent in PERSONALIZED
        else base
    )


def rank(probs, counts, prior):
    n = sum(counts.values())
    return sorted(
        ((m, (prior * p + counts.get(m, 0)) / (prior + n)) for m, p in probs.items()),
        key=lambda item: -item[1],
    )


def play(
    history, book, opponent="maia-white", alternative=None, mode="realistic", elo=1800
):
    white_trainee = opponent in WHITE_TRAINEE
    personalized = opponent in PERSONALIZED
    board = chess.Board()
    for uci in history:
        board.push_uci(uci)
    if history and board.turn != (not white_trainee):
        raise ValueError("Expected a completed player move.")
    forecast = []
    total = 0
    if board.turn == (not white_trainee) and not board.is_game_over():
        counts = book.get(board.epd(), Counter())
        total = sum(counts.values())
        probs = opponent_probabilities(board, opponent, elo)
        ranked = (
            sorted(probs.items(), key=lambda x: -x[1])
            if personalized
            else rank(probs, counts, PRIOR)
        )
        for uci, probability in ranked[:4]:
            move = chess.Move.from_uci(uci)
            forecast.append(
                dict(uci=uci, san=board.san(move), p=probability, games=counts[uci])
            )
        if alternative:
            reply = alternative
        elif personalized:
            reply = random.choices(
                [u for u, p in ranked], weights=[p for u, p in ranked]
            )[0]
        elif mode == "likely":
            reply = ranked[0][0]
        elif mode == "drill":
            pool = ranked[:4]
            reply = random.choice(pool)[0]
        elif mode == "challenging":
            pool = ranked[:5]
            with chess.engine.SimpleEngine.popen_uci(stockfish_path()) as sf:
                infos = sf.analyse(
                    board,
                    chess.engine.Limit(depth=12),
                    root_moves=[chess.Move.from_uci(u) for u, p in pool],
                    multipv=len(pool),
                )
            values = {
                i["pv"][0].uci(): i["score"].pov(board.turn).score(mate_score=10000)
                for i in infos
            }
            best = max(values.values())
            reply = random.choices(
                [u for u, p in pool],
                weights=[
                    p * math.exp(max(-30, (values[u] - best) / 80)) for u, p in pool
                ],
            )[0]
        else:
            reply = random.choices(
                [u for u, p in ranked], weights=[p for u, p in ranked]
            )[0]
        if chess.Move.from_uci(reply) not in board.legal_moves:
            raise ValueError("Illegal opponent reply.")
        if reply not in {item["uci"] for item in forecast}:
            forecast.append(
                dict(
                    uci=reply,
                    san=board.san(chess.Move.from_uci(reply)),
                    p=dict(ranked)[reply],
                    games=counts[reply],
                )
            )
        board.push_uci(reply)
    outcome = board.outcome()
    return dict(
        opponent=opponent,
        history=[m.uci() for m in board.move_stack],
        fen=board.fen(),
        check=board.is_check(),
        legal=[m.uci() for m in board.legal_moves] if not outcome else [],
        san=board.root().variation_san(board.move_stack),
        forecast=forecast,
        total=total,
        result=(
            f"{outcome.result()} · {outcome.termination.name.lower().replace('_',' ')}"
            if outcome
            else ""
        ),
    )


class Handler(BaseHTTPRequestHandler):
    def send(self, data, mime, status=200):
        try:
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        self.path = self.path.split("?", 1)[0]
        if self.path in ("/", "/maia-black", "/profile-white", "/profile-black"):
            self.send((ROOT / "board.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/runtime-config.js":
            self.send(
                (
                    "window.rehearsalConfig = " + json.dumps({"demo": DEMO}) + ";"
                ).encode(),
                "text/javascript",
            )
        elif self.path == "/board.js":
            self.send((ROOT / "board.js").read_bytes(), "text/javascript")
        elif self.path == "/practice.css":
            self.send((ROOT / "practice.css").read_bytes(), "text/css")
        elif self.path in {
            "/vendor/chessground/" + name
            for name in (
                "chessground.js",
                "chessground.base.css",
                "chessground.brown.css",
                "chessground.cburnett.css",
            )
        }:
            mime = "text/javascript" if self.path.endswith(".js") else "text/css"
            self.send((ROOT / self.path[1:]).read_bytes(), mime)
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path not in (
            "/play",
            "/coach",
            "/eval",
            "/analysis",
            "/position",
            "/cancel",
            "/progress",
            "/opening",
            "/import",
            "/forecast",
        ):
            return self.send_error(404)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 24000:
                raise ValueError("Invalid game length")
            payload = json.loads(self.rfile.read(size))
            if not isinstance(payload, dict):
                raise ValueError("Expected a JSON object")
            opponent = payload.get("opponent", "maia-white")
            if opponent not in self.server.books and self.path not in (
                "/progress",
                "/cancel",
                "/position",
                "/eval",
                "/coach",
            ):
                raise ValueError("Unknown opponent")
            history = payload.get("history")
            if not isinstance(history, list) or not all(
                isinstance(m, str) for m in history
            ):
                raise ValueError("Invalid move list")
            rating = max(1100, min(2600, int(payload.get("rating", 1800))))
            if self.path == "/import":
                game = chess.pgn.read_game(io.StringIO(str(payload.get("pgn", ""))))
                if (
                    game is None
                    or game.errors
                    or game.board().fen() != chess.Board().fen()
                ):
                    raise ValueError(
                        "Import a valid PGN from the standard starting position."
                    )
                variations = []
                stack = [(game, chess.Board(), [], [])]
                nags = {1: "!", 2: "?", 3: "!!", 4: "??", 5: "!?", 6: "?!"}
                while stack:
                    node, board, prefix, moves = stack.pop()
                    if prefix:
                        variations.append(
                            dict(
                                history=prefix,
                                moves=moves,
                                comment=getattr(node, "comment", None)
                                or " ".join(getattr(node, "comments", [])),
                                nag=next(
                                    (nags[n] for n in sorted(node.nags) if n in nags),
                                    "",
                                ),
                            )
                        )
                        if len(variations) > 2500:
                            raise ValueError(
                                "PGN is too large for the local variation tree."
                            )
                    for child in reversed(node.variations):
                        move = child.move
                        b = board.copy()
                        san = b.san(move)
                        b.push(move)
                        stack.append(
                            (
                                child,
                                b,
                                prefix + [move.uci()],
                                moves + [dict(uci=move.uci(), san=san, fen=b.fen())],
                            )
                        )
                data = {
                    "history": [m.uci() for m in game.mainline_moves()],
                    "variations": variations,
                }
            elif self.path == "/forecast":
                board = chess.Board()
                for uci in history:
                    board.push_uci(uci)
                if board.is_game_over() or board.turn == (opponent in WHITE_TRAINEE):
                    data = dict(forecast=[], total=0)
                else:
                    counts = self.server.books[opponent].get(board.epd(), Counter())
                    probs = opponent_probabilities(board, opponent, rating)
                    ranked = (
                        sorted(probs.items(), key=lambda x: -x[1])
                        if opponent in PERSONALIZED
                        else rank(probs, counts, PRIOR)
                    )
                    data = dict(
                        forecast=[
                            dict(
                                uci=u,
                                san=board.san(chess.Move.from_uci(u)),
                                p=p,
                                games=counts.get(u, 0),
                            )
                            for u, p in ranked[:8]
                        ],
                        total=sum(counts.values()),
                    )
            elif self.path == "/opening":
                board = chess.Board()
                for u in history:
                    board.push_uci(u)
                trainee = opponent in WHITE_TRAINEE
                book = self.server.books[opponent]

                def explore_opening(b, remaining, reach):
                    if not remaining or b.is_game_over():
                        return []
                    if b.turn == trainee:
                        with chess.engine.SimpleEngine.popen_uci(
                            stockfish_path()
                        ) as sf:
                            info = sf.analyse(b, chess.engine.Limit(depth=10))
                        ranked = [(info["pv"][0].uci(), 1.0)]
                    else:
                        probs = opponent_probabilities(b, opponent, rating)
                        ranked = (
                            sorted(probs.items(), key=lambda x: -x[1])
                            if opponent in PERSONALIZED
                            else rank(probs, book.get(b.epd(), Counter()), PRIOR)
                        )[:3]
                    nodes = []
                    for u, p in ranked:
                        m = chess.Move.from_uci(u)
                        san = b.san(m)
                        child = b.copy()
                        child.push(m)
                        nodes.append(
                            dict(
                                uci=u,
                                san=san,
                                p=p,
                                reach=reach * p,
                                history=[m.uci() for m in child.move_stack],
                                children=explore_opening(
                                    child, remaining - 1, reach * p
                                ),
                            )
                        )
                    return nodes

                data = {"tree": explore_opening(board, 4, 1.0)}
            elif self.path == "/progress":
                with JOB_LOCK:
                    data = PROGRESS.get(
                        (str(payload.get("client")), str(payload.get("job"))), {}
                    )
            elif self.path == "/cancel":
                with JOB_LOCK:
                    client = str(payload.get("client", "default"))
                    new_job = str(payload.get("job", ""))
                    previous = JOBS.get(client, "")
                    if not (
                        new_job.isdigit()
                        and previous.isdigit()
                        and int(new_job) < int(previous)
                    ):
                        JOBS[client] = new_job
                        for k in list(PROGRESS):
                            if k[0] == client:
                                PROGRESS.pop(k, None)
                data = {"ok": True}
            elif self.path == "/position":
                board = chess.Board()
                moves = []
                for uci in history:
                    move = board.parse_uci(uci)
                    san = board.san(move)
                    board.push(move)
                    moves.append(dict(uci=uci, san=san, fen=board.fen()))
                outcome = board.outcome()
                data = dict(
                    history=history,
                    fen=board.fen(),
                    check=board.is_check(),
                    legal=[m.uci() for m in board.legal_moves] if not outcome else [],
                    moves=moves,
                    result=outcome.result() if outcome else "",
                )
            elif self.path == "/play":
                alternative = (
                    payload.get("alternative") if isinstance(payload, dict) else None
                )
                data = play(
                    history,
                    self.server.books[opponent],
                    opponent,
                    alternative,
                    payload.get("mode", "realistic"),
                    rating,
                )
                data["sample"] = self.server.samples[opponent]
                if opponent in PERSONALIZED:
                    data["modelInfo"] = profile_model(opponent).metrics
            elif self.path == "/analysis":

                def predict(board):
                    return opponent_probabilities(board, opponent, rating)

                depth = max(12, min(30, int(payload.get("depth", 22))))
                threads = max(1, min(8, int(payload.get("threads", 4))))
                hash_mb = max(64, min(1024, int(payload.get("hash", 512))))
                stage = payload.get("stage", "exploit")
                if stage not in ("engine", "exploit"):
                    raise ValueError("Unknown analysis stage")
                client = str(payload.get("client", "default"))
                job = str(payload.get("job", ""))

                def cancelled():
                    with JOB_LOCK:
                        return JOBS.get(client, job) != job

                def publish(update):
                    with JOB_LOCK:
                        if JOBS.get(client, job) == job:
                            PROGRESS[(client, job)] = update
                            while len(PROGRESS) > 128:
                                PROGRESS.pop(next(iter(PROGRESS)))

                multi = bool(payload.get("multi", False))
                pv_count = max(2, min(5, int(payload.get("pvCount", 3))))
                key = (
                    opponent,
                    tuple(history),
                    depth,
                    threads,
                    hash_mb,
                    stage,
                    rating,
                    multi,
                    pv_count,
                )
                if cancelled():
                    raise InterruptedError("Analysis superseded")
                with CACHE_LOCK:
                    data = ANALYSIS_CACHE.get(key)
                if data is None:
                    data = analyze_moves(
                        history,
                        opponent in WHITE_TRAINEE,
                        self.server.books[opponent],
                        predict,
                        PROFILE_PRIOR if opponent in PERSONALIZED else PRIOR,
                        depth,
                        stage,
                        threads,
                        hash_mb,
                        cancelled,
                        publish,
                        multi,
                        personalized=opponent in PERSONALIZED,
                        pv_count=pv_count,
                    )
                    with CACHE_LOCK:
                        if len(ANALYSIS_CACHE) >= 128:
                            ANALYSIS_CACHE.pop(next(iter(ANALYSIS_CACHE)))
                        ANALYSIS_CACHE[key] = data
            else:
                analyze = review if self.path == "/coach" else evaluate
                data = analyze(tuple(history), opponent in WHITE_TRAINEE)
            self.send(json.dumps(data).encode(), "application/json")
        except InterruptedError as exc:
            self.send(str(exc).encode(), "text/plain", 409)
        except (OSError, RuntimeError, chess.engine.EngineError) as exc:
            self.send(str(exc).encode(), "text/plain", 503)
        except (TypeError, ValueError) as exc:
            self.send(str(exc).encode(), "text/plain", 400)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=51175)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Use a synthetic archive and uniform move prior; no Maia checkpoint needed.",
    )
    args = parser.parse_args()
    DEMO = args.demo
    if not (ROOT / "vendor/chessground/chessground.js").exists():
        parser.error("Run npm install && npm run build:board before launching.")
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.books = {"maia-white": {}, "maia-black": {}}
    server.samples = {"maia-white": 0, "maia-black": 0}
    for name in PERSONALIZED:
        model = profile_model(name)
        server.books[name] = model.raw
        server.samples[name] = model.games
    url = f"http://127.0.0.1:{server.server_port}/"
    print(url, flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    server.serve_forever()

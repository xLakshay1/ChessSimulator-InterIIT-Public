"""Train and evaluate on chronological game splits; scipy/numpy needed only to retrain."""

import json, math, sys
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
from scipy.sparse import csr_matrix
from scipy.optimize import minimize
import chess
from conditional_model import features, game_weight, archive_books, softmax

ROOT = Path(__file__).resolve().parent
games = sorted(
    json.loads((ROOT / "local_data" / "profile_black.json").read_text()),
    key=lambda x: x["date"],
)
n = len(games)
cut1 = int(0.70 * n)
cut2 = int(0.85 * n)
if n < 20:
    raise SystemExit("Provide at least 20 local games for chronological training.")
vocab = {}


def dataset(subset, color, reference, learn=False):
    indices = []
    indptr = [0]
    starts = []
    chosen = []
    weights = []
    keys = []
    ucis = []
    plies = []
    for g in subset:
        b = chess.Board()
        weight = game_weight(g, reference)
        for san in g["san"]:
            played = b.parse_san(san)
            if b.turn == color:
                moves = list(b.legal_moves)
                starts.append(len(indptr) - 1)
                chosen.append(starts[-1] + moves.index(played))
                keys.append(b.epd())
                ucis.append([m.uci() for m in moves])
                plies.append(b.fullmove_number)
                weights.append(weight)
                for m in moves:
                    fs = features(b, m)
                    if learn:
                        ids = [vocab.setdefault(f, len(vocab)) for f in fs]
                    else:
                        ids = [vocab[f] for f in fs if f in vocab]
                    indices.extend(ids)
                    indptr.append(len(indices))
            b.push(played)
    return (
        np.array(indices, dtype=np.int32),
        np.array(indptr, dtype=np.int32),
        np.array(starts),
        np.array(chosen),
        np.array(weights),
        keys,
        ucis,
        plies,
    )


def matrix(ds):
    i, p, *_ = ds
    return csr_matrix(
        (np.ones(len(i), dtype=np.float64), i, p), shape=(len(p) - 1, len(vocab))
    )


def fit(ds):
    X = matrix(ds)
    _, _, starts, chosen, w, *_ = ds
    sizes = np.diff(np.r_[starts, X.shape[0]])

    def obj(theta):
        logits = X @ theta
        peak = np.maximum.reduceat(logits, starts)
        e = np.exp(logits - np.repeat(peak, sizes))
        totals = np.add.reduceat(e, starts)
        prob = e / np.repeat(totals, sizes)
        loss = np.dot(w, peak + np.log(totals) - logits[chosen]) + 3 * np.dot(
            theta, theta
        )
        err = prob * np.repeat(w, sizes)
        err[chosen] -= w
        grad = X.T @ err + 6 * theta
        return loss, grad

    fit = minimize(
        obj,
        np.zeros(len(vocab)),
        jac=True,
        method="L-BFGS-B",
        options={"maxiter": 45, "ftol": 1e-7},
    )
    print("fit", len(starts), "moves", len(vocab), "features", fit.nit, flush=True)
    return fit.x


def evaluate(ds, ref, pers, books, legacy, config, details=False):
    X = matrix(ds)
    _, _, starts, chosen, _, keys, ucis, plies = ds
    base = X @ ref
    delta = X @ (pers - ref)
    ends = np.r_[starts[1:], X.shape[0]]
    strength, prior, kind = config
    loss = top1 = top3 = 0
    off = [0, 0.0, 0, 0]
    opening = [0, 0.0, 0, 0]
    for i, (a, b) in enumerate(zip(starts, ends)):
        z = base[a:b] + np.clip(strength * delta[a:b], -2, 2)
        p = np.array(softmax(z.tolist()))
        counts = (
            (legacy if kind == "legacy" else books).get(keys[i], {})
            if kind != "none"
            else {}
        )
        c = np.array([counts.get(u, 0) for u in ucis[i]])
        p = (prior * p + c) / (prior + c.sum())
        k = chosen[i] - a
        l = -math.log(max(1e-15, p[k]))
        h = int(np.argmax(p) == k)
        t = int(k in np.argsort(p)[-3:])
        loss += l
        top1 += h
        top3 += t
        if keys[i] not in books:
            off[0] += 1
            off[1] += l
            off[2] += h
            off[3] += t
        if plies[i] <= 12:
            opening[0] += 1
            opening[1] += l
            opening[2] += h
            opening[3] += t
    total = len(starts)
    result = {
        "moves": total,
        "log_loss": round(loss / total, 4),
        "top1": round(top1 / total, 4),
        "top3": round(top3 / total, 4),
    }
    for label, values in [("unseen", off), ("opening", opening)]:
        count, l, h, t = values
        if count:
            result[label] = {
                "moves": count,
                "log_loss": round(l / count, 4),
                "top1": round(h / count, 4),
                "top3": round(t / count, 4),
            }
    return result


def refit(out):
    """Freeze held-out metrics and refit coefficients on all available games."""
    if "holdout_delta" not in out:
        out["holdout_delta"] = {
            f: round(out["personal"][f] - out["reference"][f], 7)
            for f in out["personal"]
        }
    personal = dataset(games, chess.BLACK, games[-1]["date"], True)
    population = dataset(games, chess.WHITE, games[-1]["date"], True)
    p = fit(personal)
    r = fit(population)
    out["delta"] = {f: round(float(p[i] - r[i]), 7) for f, i in vocab.items()}
    out["fit_games"] = len(games)
    out.pop("personal", None)
    out.pop("reference", None)
    (ROOT / "local_data" / "profile_model.json").write_text(
        json.dumps(out, separators=(",", ":"))
    )


if __name__ == "__main__":
    if "--refit" in sys.argv:
        refit(json.loads((ROOT / "local_data" / "profile_model.json").read_text()))
        sys.exit(0)
    print("split", cut1, cut2 - cut1, n - cut2, flush=True)
    tr = games[:cut1]
    val = games[cut1:cut2]
    hold = games[cut2:]
    reference = tr[-1]["date"]
    personal = dataset(tr, chess.BLACK, reference, True)
    population = dataset(tr, chess.WHITE, reference, True)
    print("features collected", len(vocab), flush=True)
    p = fit(personal)
    r = fit(population)
    v = dataset(val, chess.BLACK, reference)
    _, book = archive_books(tr)
    legacy, _ = archive_books(tr[-80:])
    configs = [(s, k, "weighted") for s in (0.25, 0.5, 0.75, 1.0) for k in (1, 2, 4, 8)]
    scores = [(evaluate(v, r, p, book, legacy, c)["log_loss"], c) for c in configs]
    score, config = min(scores)
    print("validation", score, config, flush=True)
    # Freeze before opening chronological holdout.
    h = dataset(hold, chess.BLACK, reference)
    metrics = {
        label: evaluate(h, r, p, book, legacy, c)
        for label, c in [
            ("reference", (0, 4, "none")),
            ("old_book_proxy", (0, 4, "legacy")),
            ("personalized", config),
        ]
    }
    print(json.dumps(metrics, indent=2), flush=True)
    out = {
        "version": 1,
        "strength": config[0],
        "book_prior": config[1],
        "train_games": len(tr),
        "validation_games": len(val),
        "holdout_games": len(hold),
        "metrics": metrics,
        "personal": {f: round(float(p[i]), 7) for f, i in vocab.items()},
        "reference": {f: round(float(r[i]), 7) for f, i in vocab.items()},
    }
    (ROOT / "local_data" / "profile_model.json").write_text(
        json.dumps(out, separators=(",", ":"))
    )
    refit(out)

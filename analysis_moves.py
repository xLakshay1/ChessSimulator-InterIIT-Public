"""Offline rehearsal analysis; all scores are from the trainee's perspective."""

import chess
import chess.engine
from coach import stockfish_path


def analyze_moves(
    history,
    player,
    book,
    predict,
    prior,
    depth=22,
    stage="exploit",
    threads=4,
    hash_mb=512,
    cancelled=lambda: False,
    publish=lambda data: None,
    multi=False,
    personalized=False,
    pv_count=3,
):
    board = chess.Board()
    for uci in history:
        board.push_uci(uci)
    if board.is_game_over():
        return dict(engine=[], exploit=[], candidates=0)

    def cp(info):
        return info["score"].pov(player).score(mate_score=10000)

    def label(info):
        s = info["score"].pov(player)
        return f"M{s.mate():+d}" if s.is_mate() else f"{s.score()/100:+.2f}"

    def line(position, pv):
        b = position.copy()
        result = []
        for move in pv[:10]:
            san = b.san(move)
            b.push(move)
            result.append(dict(uci=move.uci(), san=san, fen=b.fen()))
        return result

    def check():
        if cancelled():
            raise InterruptedError("Analysis superseded or stopped")

    screen_depth = min(18, max(10, depth - 6))
    reply_depth = min(20, max(12, depth - 3))
    verify_depth = min(30, max(reply_depth, depth))
    wants_exploit = stage == "exploit" and board.turn == player
    provisional = []
    phase = "quick_engine" if wants_exploit else "engine"
    with chess.engine.SimpleEngine.popen_uci(stockfish_path()) as engine:
        engine.configure({"Threads": threads, "Hash": hash_mb})

        def search(position, limit, progress=False, **kwargs):
            check()
            with engine.analysis(position, limit, **kwargs) as stream:
                last_depth = 0
                for info in stream:
                    if cancelled():
                        stream.stop()
                        raise InterruptedError("Analysis superseded or stopped")
                    if progress:
                        batch = stream.multipv
                        if len(batch) == kwargs["multipv"] and all(
                            "pv" in i and "score" in i for i in batch
                        ):
                            d = min(i.get("depth", 0) for i in batch)
                            if d >= 6 and d > last_depth:
                                last_depth = d
                                publish(
                                    dict(
                                        engine=[
                                            dict(
                                                uci=i["pv"][0].uci(),
                                                score=label(i),
                                                cp=cp(i),
                                                line=line(position, i["pv"]),
                                            )
                                            for i in batch
                                            if i["pv"]
                                        ],
                                        depth=d,
                                        stage=stage,
                                        exploit=provisional,
                                        candidates=0,
                                        reply_depth=reply_depth,
                                        verify_depth=verify_depth,
                                        partial=True,
                                        phase=phase,
                                    )
                                )
                return stream.multipv if "multipv" in kwargs else stream.info

        def engine_meta(top):
            return dict(
                engine=[
                    dict(
                        uci=i["pv"][0].uci(),
                        score=label(i),
                        cp=cp(i),
                        line=line(board, i["pv"]),
                    )
                    for i in top
                ],
                depth=min(i.get("depth", depth) for i in top),
                reply_depth=reply_depth,
                verify_depth=verify_depth,
                stage=stage,
            )

        def ranked(items):
            return sorted(items, key=lambda x: (x["net"], x["gain"]), reverse=True)

        def push_progress(meta, items, phase, completed, total):
            nonlocal provisional
            provisional = ranked(items)[:2]
            publish(
                dict(
                    **meta,
                    exploit=provisional,
                    candidates=total,
                    partial=True,
                    phase=phase,
                    completed=completed,
                )
            )

        n_pv = min(pv_count, board.legal_moves.count())
        if not wants_exploit:
            top = search(
                board, chess.engine.Limit(depth=depth), progress=True, multipv=n_pv
            )
            return dict(**engine_meta(top), exploit=[], candidates=0)

        def assess(move, search_depth, best, time_budget, lookahead=False):
            check()
            b = board.copy()
            b.push(move)
            if b.is_game_over():
                return None
            baseline = search(
                b, chess.engine.Limit(depth=search_depth, time=time_budget)
            )
            base = cp(baseline)
            # Do not recommend losing forced wins or moves sacrificing more than 1.25 pawns.
            cost = max(0, best - base)
            if (
                cost > 125
                or (best >= 9000 and base < 9000)
                or (base <= -9000 and best > -9000)
            ):
                return None
            counts = book.get(b.epd(), {})
            n = sum(counts.values())
            probs = predict(b)
            ranked = sorted(
                (
                    probs.items()
                    if personalized
                    else (
                        (u, (prior * p + counts.get(u, 0)) / (prior + n))
                        for u, p in probs.items()
                    )
                ),
                key=lambda x: -x[1],
            )
            actual_depth = baseline.get("depth", 0)
            gain = 0.0
            mass = 0.0
            replies = []
            blunder = 0.0
            follow = 0.0
            for u, p in ranked[:5]:
                reply = chess.Move.from_uci(u)
                info = search(
                    b,
                    chess.engine.Limit(depth=search_depth, time=time_budget),
                    root_moves=[reply],
                )
                actual_depth = min(actual_depth, info.get("depth", 0))
                # Cap extreme mate-value swings for ranking; report actual engine label.
                loss = min(1000, max(0, cp(info) - base))
                gain += p * loss
                mass += p
                if loss >= 100:
                    blunder += p
                if multi and lookahead and len(replies) < 2:
                    child = b.copy()
                    child.push(reply)
                    if not child.is_game_over():
                        continuation = search(
                            child, chess.engine.Limit(depth=12, time=0.4)
                        )
                        child.push(continuation["pv"][0])
                        if not child.is_game_over():
                            baseline2 = cp(
                                search(child, chess.engine.Limit(depth=12, time=0.4))
                            )
                            counts2 = book.get(child.epd(), {})
                            probs2 = predict(child)
                            total2 = sum(counts2.values())
                            ranked2 = sorted(
                                (
                                    probs2.items()
                                    if personalized
                                    else (
                                        (
                                            u,
                                            (prior * q + counts2.get(u, 0))
                                            / (prior + total2),
                                        )
                                        for u, q in probs2.items()
                                    )
                                ),
                                key=lambda x: -x[1],
                            )[:3]
                            for u2, q2 in ranked2:
                                info2 = search(
                                    child,
                                    chess.engine.Limit(depth=12, time=0.4),
                                    root_moves=[chess.Move.from_uci(u2)],
                                )
                                follow += (
                                    p * q2 * min(1000, max(0, cp(info2) - baseline2))
                                )
                replies.append(
                    dict(
                        san=b.san(reply),
                        p=p,
                        score=label(info),
                        loss=round(loss / 100, 2),
                        line=line(board, [move] + info["pv"]),
                    )
                )
                if mass >= 0.90:
                    break
            return dict(
                depth=actual_depth,
                preliminary=not lookahead,
                uci=move.uci(),
                san=board.san(move),
                score=label(baseline),
                gain=round(gain / 100, 2),
                cost=round(cost / 100, 2),
                net=round((gain - cost + follow) / 100, 2),
                blunder=blunder,
                follow=round(follow / 100, 2),
                coverage=mass,
                sample=n,
                replies=replies,
                line=(
                    replies[0]["line"]
                    if replies
                    else line(board, [move] + baseline["pv"])
                ),
            )

        # First pass: use shallow, bounded searches to get useful green arrows
        # before the user's (potentially very deep) main engine search finishes.
        quick_depth = min(10, depth)
        top = search(
            board, chess.engine.Limit(depth=quick_depth), progress=True, multipv=n_pv
        )
        meta = engine_meta(top)
        quick_moves = [i["pv"][0] for i in top]
        quick = []
        push_progress(meta, quick, "quick_exploit", 0, len(quick_moves))
        for index, move in enumerate(quick_moves, 1):
            item = assess(move, quick_depth, cp(top[0]), 0.18)
            if item is not None:
                quick.append(item)
            push_progress(meta, quick, "quick_exploit", index, len(quick_moves))

        # Keep the quick green arrows visible as the blue lines deepen.
        phase = "deep_engine"
        push_progress(meta, quick, phase, 0, 0)
        top = search(
            board, chess.engine.Limit(depth=depth), progress=True, multipv=n_pv
        )
        meta = engine_meta(top)
        best = cp(top[0])
        push_progress(meta, quick, "shortlist", 0, 0)
        shallow = search(
            board,
            chess.engine.Limit(depth=screen_depth, time=2.0),
            multipv=min(10, board.legal_moves.count()),
        )
        candidates = list(
            dict.fromkeys(
                [i["pv"][0] for i in top]
                + [i["pv"][0] for i in shallow[:8]]
                + quick_moves
            )
        )[:8]
        results = []
        remaining = {m.uci() for m in candidates}
        for index, move in enumerate(candidates, 1):
            item = assess(move, reply_depth, best, 0.6)
            remaining.discard(move.uci())
            if item is not None:
                results.append(item)
            pool = results + [x for x in quick if x["uci"] in remaining]
            push_progress(meta, pool, "screening", index, len(candidates))
        results = ranked(results)
        verified = []
        pending = results[:3]
        for index, item in enumerate(results[:3], 1):
            refined = assess(
                chess.Move.from_uci(item["uci"]),
                verify_depth,
                best,
                1.5,
                lookahead=True,
            )
            if refined is not None:
                verified.append(refined)
            pending = pending[1:]
            push_progress(
                meta, verified + pending, "verification", index, min(3, len(results))
            )
        return dict(
            **meta,
            exploit=ranked(verified)[:2],
            candidates=len(candidates),
            phase="complete",
        )

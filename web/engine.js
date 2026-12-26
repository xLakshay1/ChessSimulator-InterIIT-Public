import { Chess } from "./rules.js";
let profile = 0,
  snapshot = null;
const notation = (m) => m.from + m.to + (m.promotion || "");
function replay(h) {
  const b = new Chess();
  for (const u of h) b.move(u);
  return b;
}
function boardState(h) {
  const b = new Chess(),
    moves = h.map((uci) => {
      const { san } = b.move(uci);
      return { uci, san, fen: b.fen() };
    });
  const result = b.isCheckmate()
    ? b.turn() === "w"
      ? "0-1"
      : "1-0"
    : b.isDraw()
      ? "½-½"
      : "";
  return {
    history: h,
    fen: b.fen(),
    moves,
    check: b.inCheck(),
    legal: result ? [] : b.moves({ verbose: true }).map(notation),
    result,
    san: moves.map((m) => m.san).join(" "),
  };
}
function forecastAt(h, index = profile) {
  const rows = profiles.forecasts[h.join(" ")]?.[index] || [];
  const b = replay(h);
  return {
    total: rows.reduce((s, r) => s + r[2], 0),
    forecast: rows
      .slice(0, 6)
      .map(([uci, p, games]) => ({
        uci,
        p,
        games,
        san: new Chess(b.fen()).move(uci).san,
      })),
  };
}
function choices(h) {
  const prefix = h.length ? h.join(" ") + " " : "";
  return Object.keys(profiles.forecasts)
    .filter((k) => k.startsWith(prefix) && k.length === prefix.length + 4)
    .map((k) => k.slice(prefix.length));
}
const labelCp = (v) => (v >= 0 ? "+" : "") + (v / 100).toFixed(2);
let queue = Promise.resolve(),
  worker;
const cache = new Map();
function analyse(h, depth, n = 1, only = "", signal) {
  const key = [h.join(" "), depth, n, only].join("|");
  const run = async () => {
    signal?.throwIfAborted();
    if (cache.has(key)) return cache.get(key);
    const board = replay(h);
    if (board.isGameOver()) return [];
    if (!worker) {
      worker = new Worker("./engine.js");
      worker.postMessage("uci");
      worker.postMessage("setoption name Hash value 32");
    }
    const result = await new Promise((resolve, reject) => {
      const rows = new Map();
      const cleanup = () => {
        clearTimeout(timeout);
        signal?.removeEventListener("abort", abort);
        worker.onmessage = null;
        worker.onerror = null;
      };
      function abort() {
        worker.postMessage("stop");
      }
      function fail() {
        cleanup();
        worker.terminate();
        worker = null;
        reject(new Error("Stockfish stopped. Resume to retry."));
      }
      const timeout = setTimeout(fail, 45000);
      worker.onerror = fail;
      signal?.addEventListener("abort", abort);
      worker.onmessage = ({ data: s }) => {
        if (s.startsWith("bestmove")) {
          cleanup();
          if (signal?.aborted) return reject(signal.reason);
          if (!rows.size) return reject(new Error("No engine score"));
          return resolve(
            [...rows.entries()]
              .sort((a, b) => a[0] - b[0])
              .map(([, row]) => row),
          );
        }
        const match = s.match(
          /depth (\d+).*?multipv (\d+) score (cp|mate) (-?\d+).*? pv (.+)/,
        );
        if (!match) return;
        const [, d, rank, kind, value, pv] = match;
        const x = Number(value) * (board.turn() === "b" ? 1 : -1);
        const cp = kind === "cp" ? x : Math.sign(x) * (10000 - Math.abs(x));
        rows.set(+rank, {
          cp,
          depth: +d,
          score: kind === "cp" ? labelCp(cp) : "M" + (x > 0 ? "+" : "") + x,
          pv: pv.trim().split(" ").slice(0, 9),
        });
      };
      worker.postMessage("setoption name MultiPV value " + n);
      worker.postMessage("setoption name Clear Hash");
      worker.postMessage(
        "position startpos" + (h.length ? " moves " + h.join(" ") : ""),
      );
      worker.postMessage(
        "go depth " + depth + (only ? " searchmoves " + only : ""),
      );
    });
    for (const row of result) {
      const b = new Chess(board.fen());
      row.uci = row.pv[0];
      row.line = row.pv.map((uci) => ({
        uci,
        san: b.move(uci).san,
        fen: b.fen(),
      }));
    }
    if (cache.size >= 500) cache.delete(cache.keys().next().value);
    cache.set(key, result);
    return result;
  };
  const job = queue.then(run);
  queue = job.catch(() => {});
  return job;
}
async function search({ history: h, depth, pvCount, stage }, signal) {
  const engine = await analyse(h, depth, pvCount, "", signal);
  const candidates = stage === "exploit" ? choices(h) : [];
  const limit = Math.min(depth, 12);
  const result = {
    engine,
    depth,
    exploit: [],
    candidates: candidates.length,
    reply_depth: limit,
    verify_depth: limit,
    reason:
      "Outside the prepared branches. Blue lines are live Stockfish. Restart a line for opponent forecasts.",
    comparisons: [],
  };
  snapshot = { ...result, phase: "screening" };
  const root = replay(h);
  for (const u of candidates) {
    const after = [...h, u];
    const [base] = await analyse(after, limit, 1, "", signal);
    const cost = Math.max(0, engine[0].cp - base.cp);
    const san = new Chess(root.fen()).move(u).san;
    const forecasts = [forecastAt(after, 0), forecastAt(after, 1)];
    const forecastsForBoth = forecasts.map((f) => f.forecast.slice(0, 3));
    const scored = {};
    for (const { uci } of forecastsForBoth.flat()) {
      if (!scored[uci]) {
        const [r] = await analyse(after, limit, 1, uci, signal);
        scored[uci] = r;
      }
    }
    const eligible =
      cost <= 125 &&
      !(engine[0].cp >= 9000 && base.cp < 9000) &&
      !(base.cp <= -9000 && engine[0].cp > -9000);
    const pair = forecastsForBoth.map((list, index) => {
      let gain = 0,
        coverage = 0,
        blunder = 0;
      const replies = list.map((item) => {
        const r = scored[item.uci];
        const loss = Math.min(1000, Math.max(0, r.cp - base.cp));
        gain += loss * item.p;
        coverage += item.p;
        if (loss >= 100) blunder += item.p;
        return {
          ...item,
          loss: loss / 100,
          score: r.score,
          line: [{ uci: u, san, fen: replay(after).fen() }, ...r.line],
        };
      });
      return {
        uci: u,
        san,
        score: base.score,
        gain: gain / 100,
        net: (gain - cost) / 100,
        cost: cost / 100,
        coverage,
        blunder,
        sample: forecasts[index].total,
        depth: limit,
        replies,
        eligible,
      };
    });
    result.comparisons.push(pair);
    if (eligible) result.exploit.push(pair[profile]);
    result.exploit.sort((a, b) => b.net - a.net);
    result.exploit = result.exploit.slice(0, 2);
    snapshot = {
      ...result,
      completed: result.comparisons.length,
      phase: "screening",
    };
  }
  if (candidates.length)
    result.reason = "All covered moves exceeded the safety limit.";
  return { ...result, phase: "complete" };
}
async function opening(h, remaining = 4, reach = 1) {
  if (!remaining || replay(h).isGameOver()) return [];
  const whiteTurn = h.length % 2 === 0;
  const rows = whiteTurn
    ? forecastAt(h).forecast.slice(0, 3)
    : choices(h).map((uci) => ({ uci, p: 1, san: replay(h).move(uci).san }));
  return Promise.all(
    rows.map(async (item) => {
      const history = [...h, item.uci],
        prob = reach * item.p;
      return {
        ...item,
        history,
        reach: prob,
        children: await opening(history, remaining - 1, prob),
      };
    }),
  );
}
async function dispatch(path, body, signal) {
  const h = body.history;
  switch (path) {
    case "/position":
      return boardState(h);
    case "/analysis":
      return search(body, signal);
    case "/cancel":
      snapshot = null;
      return {};
    case "/progress":
      return snapshot || {};
    case "/forecast":
      return forecastAt(h);
    case "/opening":
      return { tree: await opening(h) };
    case "/import": {
      const b = new Chess();
      b.loadPgn(body.pgn);
      const history = b.history({ verbose: true }).map(notation);
      return { history, variations: [boardState(history)] };
    }
    case "/play": {
      const f = forecastAt(h);
      let reply = body.alternative || f.forecast[0]?.uci;
      if (!reply && !replay(h).isGameOver())
        reply = (await analyse(h, 10))[0]?.uci;
      return {
        ...boardState(reply ? [...h, reply] : h),
        ...f,
        opponent,
        sample: profiles.sizes[profile],
      };
    }
    case "/coach": {
      const before = h.slice(0, -1);
      const [best] = await analyse(before, 12);
      const [actual] = await analyse(before, 12, 1, h.at(-1));
      const diff = best.cp - actual.cp;
      return {
        best: best.line[0].san,
        played: actual.line[0].san,
        available: best.score,
        actual: actual.score,
        verdict:
          diff >= 100
            ? "Missed chance"
            : diff >= 35
              ? "Stronger move available"
              : "Within 0.35 pawns of best",
        line: best.line.map((m) => m.san).join(" "),
        played_line: actual.line.map((m) => m.san).join(" "),
      };
    }
    default:
      throw Error("Unknown request");
  }
}
async function api(path, options) {
  try {
    return Response.json(
      await dispatch(path, JSON.parse(options.body), options.signal),
    );
  } catch (e) {
    if (e.name === "AbortError") throw e;
    return new Response(e.message, { status: 400 });
  }
}

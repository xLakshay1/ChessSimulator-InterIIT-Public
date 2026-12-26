const $ = (id) => document.getElementById(id);
const opponent =
  location.pathname === "/" ? "maia-white" : location.pathname.slice(1);
const white = opponent.endsWith("-black");
const personalized = opponent.startsWith("profile-");
const demo = window.rehearsalConfig?.demo === true;
$("demoBadge").hidden = !demo;
if (demo) {
  document
    .querySelectorAll("nav a")
    .forEach(
      (a) =>
        (a.textContent = a.textContent
          .replace("Maia", "Uniform")
          .replace("Custom", "Synthetic")),
    );
}
const name = personalized
    ? demo
      ? "Synthetic profile"
      : "Custom profile"
    : demo
      ? "Uniform prior"
      : "Maia",
  side = white ? "White" : "Black";
const requestBody = (history, alternative) =>
  JSON.stringify({
    history,
    opponent,
    alternative,
    mode: personalized ? "realistic" : $("mode").value,
    rating: personalized ? 1800 : Number($("rating").value),
  });
if (personalized) {
  $("mode").style.display = "none";
  $("ratingControl").style.display = "none";
  $("personalizedLabel").hidden = false;
}
document.body.classList.toggle("white-view", white);
document
  .querySelector('nav a[href="' + location.pathname + '"]')
  .setAttribute("aria-current", "page");
document.title = $("heading").textContent = "Play " + name;
$("side").textContent = "Inter IIT · You play " + side;
$("board").setAttribute("aria-label", "Chessboard from " + side + "’s side");
$("decision").textContent = name + "’s last decision";
$("coach").checked = personalized;
$("opponentLabel").textContent = name;
$("playerDisk").classList.toggle("light", white);
$("oppDisk").classList.toggle("light", !white);
let turns = [],
  ground,
  busy = false,
  error = "",
  preview = false;
let branch = null,
  cursor = 0,
  branchRequest = 0,
  orientation = white ? "white" : "black";
const storageKey = "chess-practice-v2-" + (demo ? "demo-" : "") + opponent;
function readLocal(key, fallback) {
  try {
    return JSON.parse(localStorage.getItem(storageKey + "-" + key)) ?? fallback;
  } catch (e) {
    return fallback;
  }
}
function writeLocal(key, value) {
  try {
    localStorage.setItem(storageKey + "-" + key, JSON.stringify(value));
  } catch (e) {}
}
let savedLines = readLocal("lines", []),
  savedGames = readLocal("games", []),
  drills = readLocal("drills", []),
  evalHistory = readLocal("evals", {});
function rememberLine(history, moves) {
  const key = history.join(" ");
  if (!history.length || savedLines.some((x) => x.key === key)) return;
  savedLines.push({
    key,
    history: history.slice(),
    name: moves.map((m) => m.san).join(" "),
  });
  if (savedLines.length > 200) savedLines.shift();
  writeLocal("lines", savedLines);
}
function saveGame() {
  try {
    localStorage.setItem(
      storageKey,
      JSON.stringify(
        turns.map(
          ({
            history,
            fen,
            legal,
            san,
            forecast,
            total,
            result,
            sample,
            modelInfo,
            playerHistory,
          }) => ({
            history,
            fen,
            legal,
            san,
            forecast,
            total,
            result,
            sample,
            modelInfo,
            playerHistory,
          }),
        ),
      ),
    );
  } catch (e) {}
}
// One persistent tree, with live practice and free analysis kept separate.
const rootFen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const tree = new Map([
  [
    "",
    {
      history: [],
      fen: rootFen,
      children: [],
      san: "",
      comment: "",
      nag: "",
      shapes: [],
    },
  ],
]);
for (const n of readLocal("tree", [])) {
  if (Array.isArray(n.history) && Array.isArray(n.children) && n.history.length)
    tree.set(n.history.join(" "), { ...n, legal: undefined });
}
const root = tree.get("");
root.shapes = readLocal("rootShapes", []);
root.children = [...tree.values()]
  .filter((n) => n.history.length === 1)
  .map((n) => n.history.join(" "));
const rootOrder = readLocal("rootOrder", []);
root.children.sort(
  (a, b) =>
    (rootOrder.includes(a) ? rootOrder.indexOf(a) : 9999) -
    (rootOrder.includes(b) ? rootOrder.indexOf(b) : 9999),
);
const keyOf = (h) => h.join(" ");
const liveKey = () => keyOf(turns.at(-1)?.history || []);
const parentKey = (k) => k.split(" ").slice(0, -1).join(" ");
let selectedKey = "",
  preferred = readLocal("preferred", {}),
  navigationPending = false;
function persistTree() {
  writeLocal("rootShapes", root.shapes || []);
  writeLocal("rootOrder", root.children);
  writeLocal("selection", preview ? selectedKey : null);
  writeLocal(
    "tree",
    [...tree.values()]
      .filter((n) => n.history.length)
      .map(({ history, fen, children, san, comment, nag, shapes }) => ({
        history,
        fen,
        children,
        san,
        comment,
        nag,
        shapes,
      })),
  );
  writeLocal("preferred", preferred);
}
function active() {
  return preview && branch ? branch.positions[cursor] : turns.at(-1);
}
function linkPath(history, moves = []) {
  for (let i = 0; i < history.length; i++) {
    const h = history.slice(0, i + 1),
      k = keyOf(h),
      p = tree.get(keyOf(h.slice(0, -1))),
      m = moves[i] || {};
    let n = tree.get(k);
    if (!n) {
      n = {
        history: h,
        san: m.san || h.at(-1),
        fen: m.fen,
        children: [],
        comment: "",
        nag: "",
        shapes: [],
      };
      tree.set(k, n);
    } else {
      if (m.san) n.san = m.san;
      if (m.fen) n.fen = m.fen;
    }
    if (!p.children.includes(k)) p.children.push(k);
  }
}
function syncLive() {
  const state = turns.at(-1);
  if (!state) return;
  const tokens = (state.san || "")
    .split(/\s+/)
    .filter((t) => t && !/^\d+\.+$/.test(t));
  linkPath(
    state.history,
    tokens.map((san) => ({ san })),
  );
  const n = tree.get(liveKey());
  if (n) {
    n.fen = state.fen;
    n.legal = state.legal;
    n.result = state.result;
    n.check = state.check;
  }
  persistTree();
}
function chosenChild(k) {
  const n = tree.get(k);
  return n?.children.includes(preferred[k]) ? preferred[k] : n?.children[0];
}
function routeFor(k) {
  const h = tree.get(k)?.history || [];
  const route = [""];
  for (let i = 1; i <= h.length; i++) {
    const next = keyOf(h.slice(0, i));
    preferred[route.at(-1)] = next;
    route.push(next);
  }
  let next = chosenChild(k);
  while (next && tree.has(next)) {
    route.push(next);
    next = chosenChild(next);
  }
  return route;
}
function controls() {
  const n = active(),
    k = preview ? selectedKey : liveKey();
  $("first").disabled = busy || !n?.history.length;
  $("prev").disabled = $("first").disabled;
  $("next").disabled = busy || !preview || !chosenChild(k);
  $("last").disabled = $("next").disabled;
  $("resume").hidden = !preview;
  $("analysisMode").hidden = preview;
  $("annotate").disabled = busy || !k;
  $("promoteLine").disabled = busy || !k;
  $("deleteLine").disabled =
    busy || !k || liveKey() === k || liveKey().startsWith(k + " ");
}
function drawTree() {
  const out = $("moves");
  out.replaceChildren();
  const activeKey = preview ? selectedKey : liveKey(),
    main = liveKey();
  const start = document.createElement("button");
  start.className = "treeStart" + (!activeKey ? " current" : "");
  start.textContent = "Start";
  start.onclick = () => selectNode("");
  out.append(start);
  function button(k) {
    const n = tree.get(k),
      b = document.createElement("button");
    b.className =
      "treeMove" +
      (k === activeKey ? " current" : "") +
      (main === k || main.startsWith(k + " ") ? " liveMove" : "");
    b.textContent = n.san + (n.nag ? " " + n.nag : "");
    b.dataset.key = k;
    b.title = n.comment || "Select " + n.san;
    b.onclick = () => selectNode(k);
    b.oncontextmenu = (e) => {
      e.preventDefault();
      selectNode(k).then(() => editAnnotation());
    };
    return b;
  }
  function line(parent, k, depth = 0) {
    let current = k;
    while (tree.get(current)?.children.length) {
      const children = tree.get(current).children.filter((x) => tree.has(x));
      if (!children.length) return;
      const primary = children[0],
        n = tree.get(primary),
        row = document.createElement("div");
      row.className = "treeRow";
      const num = document.createElement("span");
      num.className = "moveNumber";
      num.textContent =
        Math.ceil(n.history.length / 2) + (n.history.length % 2 ? "." : "…");
      row.append(num, button(primary));
      if (n.comment) {
        const c = document.createElement("span");
        c.className = "moveComment";
        c.textContent = n.comment;
        row.append(c);
      }
      parent.append(row);
      for (const alt of children.slice(1)) {
        const a = tree.get(alt),
          group = document.createElement("div");
        group.className = "variationGroup";
        const r = document.createElement("div");
        r.className = "treeRow";
        const number = document.createElement("span");
        number.className = "moveNumber";
        number.textContent =
          Math.ceil(a.history.length / 2) + (a.history.length % 2 ? "." : "…");
        r.append(number, button(alt));
        if (a.comment) {
          const c = document.createElement("span");
          c.className = "moveComment";
          c.textContent = a.comment;
          r.append(c);
        }
        group.append(r);
        if (depth < 80) line(group, alt, depth + 1);
        parent.append(group);
      }
      current = primary;
    }
  }
  line(out, "");
  const selected = out.querySelector(".current");
  if (selected) {
    const top =
      selected.getBoundingClientRect().top - out.getBoundingClientRect().top;
    if (top < 0 || top > out.clientHeight - 32)
      selected.scrollIntoView({ block: "nearest" });
  }
  drawGraph();
}
function drawGraph() {
  const out = $("positionGraph");
  out.replaceChildren();
  const route = routeFor(preview ? selectedKey : liveKey());
  for (const k of route) {
    const v = evalHistory[k];
    const b = document.createElement("button");
    b.className =
      "evalPoint" +
      (k === (preview ? selectedKey : liveKey()) ? " current" : "");
    b.title =
      (tree.get(k)?.san || "Start") +
      " · " +
      (v === undefined ? "not analyzed" : v.toFixed(2));
    b.style.setProperty(
      "--bar",
      v === undefined ? "0%" : Math.min(48, Math.abs(v) * 8) + "%",
    );
    b.classList.add(
      v === undefined ? "unknown" : v >= 0 ? "positive" : "negative",
    );
    b.onclick = () => selectNode(k);
    out.append(b);
  }
}
async function selectNode(k) {
  if (busy || !tree.has(k)) return;
  selectedKey = k;
  const route = routeFor(k);
  branch = {
    positions: route.map((x) => tree.get(x)),
    history: tree.get(route.at(-1)).history,
  };
  cursor = route.indexOf(k);
  preview = true;
  persistTree();
  await renderBranch();
}
async function explore(history, at = history.length) {
  if (busy) return;
  const id = ++branchRequest;
  navigationPending = true;
  cancelSearch();
  $("status").textContent = "Loading variation…";
  try {
    const r = await fetch("/position", {
      method: "POST",
      body: requestBody(history),
    });
    if (!r.ok) throw Error(await r.text());
    const data = await r.json();
    if (id !== branchRequest) return;
    linkPath(history, data.moves);
    Object.assign(tree.get(keyOf(history)), {
      fen: data.fen,
      legal: data.legal,
      result: data.result,
      check: data.check,
    });
    rememberLine(history, data.moves);
    await selectNode(
      keyOf(history.slice(0, Math.max(0, Math.min(at, history.length)))),
    );
  } catch (e) {
    if (id === branchRequest)
      $("status").textContent = "Variation unavailable: " + e.message;
  } finally {
    if (id === branchRequest) navigationPending = false;
  }
}
async function renderBranch() {
  if (!preview || !branch) return;
  const state = active(),
    id = ++branchRequest;
  navigationPending = true;
  drawTree();
  controls();
  $("status").textContent = "Loading position…";
  if (ground) {
    ground.stop();
    ground.setAutoShapes([]);
  }
  cancelSearch();
  try {
    if (!state.legal) {
      const r = await fetch("/position", {
        method: "POST",
        body: requestBody(state.history),
      });
      if (!r.ok) throw Error(await r.text());
      const d = await r.json();
      if (id !== branchRequest) return;
      linkPath(d.history, d.moves);
      Object.assign(state, {
        fen: d.fen,
        legal: d.legal,
        result: d.result,
        check: d.check,
      });
    }
    if (id !== branchRequest) return;
    const dests = new Map();
    for (const m of state.legal || []) {
      const a = m.slice(0, 2),
        b = m.slice(2, 4);
      if (!dests.has(a)) dests.set(a, []);
      if (!dests.get(a).includes(b)) dests.get(a).push(b);
    }
    const color = state.history.length % 2 ? "black" : "white",
      last = state.history.at(-1);
    ground.set({
      fen: state.fen,
      orientation,
      turnColor: color,
      check: !!state.check,
      lastMove: last ? [last.slice(0, 2), last.slice(2, 4)] : [],
      movable: {
        free: false,
        color: state.result ? undefined : color,
        dests,
        events: { after: onBoardMove },
      },
    });
    ground.setShapes(state.shapes || []);
    $("status").textContent =
      "Free analysis · " + (state.result || color + " to move");
    navigationPending = false;
    showAnalysis(state);
    showEvaluation(state);
    drawTree();
    controls();
    if (!$("opponentPanel").hidden) showBranchForecast(state);
    persistTree();
  } catch (e) {
    if (id === branchRequest) {
      navigationPending = false;
      $("status").textContent = e.message;
    }
  }
}
function navigate(n) {
  if (busy) return;
  if (!preview) {
    syncLive();
    const h = turns.at(-1)?.history || [];
    selectNode(keyOf(h.slice(0, Math.max(0, Math.min(n, h.length)))));
    return;
  }
  const v =
    branch.positions[Math.max(0, Math.min(n, branch.positions.length - 1))];
  if (v) selectNode(keyOf(v.history));
}
function resume() {
  ++branchRequest;
  navigationPending = false;
  preview = false;
  branch = null;
  render();
}
$("first").onclick = () => navigate(0);
$("prev").onclick = () =>
  navigate((preview ? cursor : turns.at(-1).history.length) - 1);
$("next").onclick = () => navigate(cursor + 1);
$("last").onclick = () =>
  navigate(branch ? branch.positions.length - 1 : turns.at(-1).history.length);
$("resume").onclick = resume;
$("analysisMode").onclick = () => {
  syncLive();
  selectNode(liveKey());
};
$("flip").onclick = () => {
  orientation = orientation === "white" ? "black" : "white";
  ground.set({ orientation });
  document.body.classList.toggle("white-view", orientation === "white");
};
function editAnnotation() {
  const n = tree.get(preview ? selectedKey : liveKey());
  if (!n?.history.length) return;
  const c = prompt("Comment for " + n.san, n.comment || "");
  if (c === null) return;
  const nag = prompt(
    "Annotation: !, ?, !!, ??, !?, ?! (blank clears)",
    n.nag || "",
  );
  if (nag === null) return;
  n.comment = c;
  n.nag = ["!", "?", "!!", "??", "!?", "?!"].includes(nag) ? nag : "";
  persistTree();
  drawTree();
}
$("annotate").onclick = editAnnotation;
$("promoteLine").onclick = () => {
  let k = preview ? selectedKey : liveKey();
  while (k) {
    const p = parentKey(k),
      n = tree.get(p);
    n.children = [k, ...n.children.filter((x) => x !== k)];
    k = p;
  }
  persistTree();
  drawTree();
};
$("deleteLine").onclick = () => {
  const k = selectedKey;
  if (
    !preview ||
    !k ||
    liveKey() === k ||
    liveKey().startsWith(k + " ") ||
    !confirm("Delete this variation and its descendants?")
  )
    return;
  const p = parentKey(k);
  tree.get(p).children = tree.get(p).children.filter((x) => x !== k);
  for (const key of [...tree.keys()])
    if (key === k || key.startsWith(k + " ")) tree.delete(key);
  persistTree();
  selectNode(p);
};
function pgnTree() {
  function notation(k, alternatives = true) {
    const n = tree.get(k),
      num =
        Math.ceil(n.history.length / 2) + (n.history.length % 2 ? "." : "...");
    let s =
      num +
      " " +
      n.san +
      (n.nag
        ? " " +
          ({
            "!": "$1",
            "?": "$2",
            "!!": "$3",
            "??": "$4",
            "!?": "$5",
            "?!": "$6",
          }[n.nag] || "")
        : "") +
      (n.comment ? " {" + n.comment.replace(/[{}]/g, "") + "}" : "");
    if (alternatives) {
      const p = tree.get(parentKey(k));
      for (const a of p.children.filter((x) => x !== k))
        s += " (" + notation(a, false) + ")";
    }
    if (n.children.length) s += " " + notation(n.children[0]);
    return s;
  }
  return (
    '[Event "Offline analysis"]\n[Result "*"]\n\n' +
    (root.children.length ? notation(root.children[0]) + " " : "") +
    "*"
  );
}
async function copyText(value, label) {
  try {
    await navigator.clipboard.writeText(value);
    $("status").textContent = label + " copied";
  } catch (e) {
    prompt("Copy " + label, value);
  }
}
$("export").onclick = () => copyText(pgnTree(), "PGN");
$("copyFen").onclick = async () => {
  const state = active();
  if (!state) return;
  try {
    const r = await fetch("/position", {
      method: "POST",
      body: requestBody(state.history),
    });
    if (!r.ok) throw Error(await r.text());
    copyText((await r.json()).fen, "FEN");
  } catch (e) {
    $("status").textContent = e.message;
  }
};
document.addEventListener("keydown", (e) => {
  if (
    e.target.matches("input,textarea,select") ||
    e.altKey ||
    e.ctrlKey ||
    e.metaKey ||
    busy ||
    $("prepDialog").open
  )
    return;
  const buttons = {
    ArrowLeft: "prev",
    ArrowRight: "next",
    Home: "first",
    End: "last",
    Escape: "resume",
  };
  if (buttons[e.key]) {
    e.preventDefault();
    $(buttons[e.key]).click();
  } else if (
    preview &&
    ["ArrowUp", "ArrowDown"].includes(e.key) &&
    selectedKey
  ) {
    e.preventDefault();
    const siblings = tree.get(parentKey(selectedKey)).children,
      i = siblings.indexOf(selectedKey);
    selectNode(
      siblings[
        (i + (e.key === "ArrowUp" ? -1 : 1) + siblings.length) % siblings.length
      ],
    );
  }
});
const analysisCache = new Map(),
  latestByPosition = new Map();
$("settingsToggle").onclick = () => {
  $("settingsPanel").hidden = !$("settingsPanel").hidden;
};
$("quickStop").onclick = () => $("stopSearch").click();
const tabs = {
  coachTab: "coaching",
  opponentTab: "opponentPanel",
  explorerTab: "explorerPanel",
  detailsTab: "detailsPanel",
};
for (const [tab, panel] of Object.entries(tabs))
  $(tab).onclick = () => {
    for (const [t, p] of Object.entries(tabs)) {
      $(p).hidden = t !== tab;
      $(t).classList.toggle("selected", t === tab);
    }
    if (tab === "opponentTab" && preview && active())
      showBranchForecast(active());
  };
if (personalized) $("opponentTab").click();
const client = crypto.randomUUID ? crypto.randomUUID() : String(Math.random());
let searchJob = 0,
  runningKey = "",
  stopped = false,
  searchController = null;
const settings = () => ({
  depth: Math.max(12, Math.min(30, Number($("depth").value) || 22)),
  threads: Math.max(1, Math.min(8, Number($("threads").value) || 4)),
  hash: Number($("hash").value),
  rating: personalized ? 1800 : Number($("rating").value),
  multi: $("multi").checked,
  pvCount: Number($("pvCount").value),
});
function cancelSearch() {
  searchJob++;
  runningKey = "";
  if (searchController) searchController.abort();
  return fetch("/cancel", {
    method: "POST",
    body: JSON.stringify({
      history: [],
      opponent,
      client,
      job: String(searchJob),
    }),
  }).catch(() => {});
}
function searchKey(state) {
  return state.history.join(" ") + "|" + JSON.stringify(settings());
}
function positionKey(state) {
  return state.history.join(" ");
}
function isOurTurn(state) {
  return (state.history.length % 2 === 0) === white;
}
function progressLabel(data, cfg) {
  const count = data.candidates
    ? " (" + (data.completed || 0) + "/" + data.candidates + ")"
    : "";
  switch (data.phase) {
    case "quick_engine":
      return "Finding initial engine moves…";
    case "quick_exploit":
      return "Testing likely " + name + " replies" + count + "…";
    case "deep_engine":
      return "Deepening Stockfish · " + data.depth + " / " + cfg.depth;
    case "shortlist":
      return "Finding additional exploit candidates…";
    case "screening":
      return "Screening exploit candidates" + count + "…";
    case "verification":
      return "Verifying exploit moves" + count + "…";
    default:
      return "Depth " + data.depth + " / " + cfg.depth;
  }
}
function emptyExploitMessage(state) {
  if (!isOurTurn(state))
    return name + " to move — exploit analysis is for your moves.";
  if (state.analysisError)
    return "Exploit analysis failed: " + state.analysisError;
  if (stopped) return "Exploit search paused. Select Resume to continue.";
  const a = state.analysis;
  if (analysisCache.has(searchKey(state)))
    return "No qualifying exploit moves within the 1.25-pawn safety limit.";
  if (a?.phase === "quick_exploit")
    return "Testing first candidates against " + name + "…";
  if (
    a?.phase === "deep_engine" ||
    a?.phase === "shortlist" ||
    a?.phase === "screening" ||
    a?.phase === "verification"
  )
    return "No qualifying move yet. Checking more candidates…";
  return "Finding quick exploit candidates…";
}
function applySnapshot(state, key, data) {
  if (!data?.engine?.length) return;
  const prev = state.analysis;
  const same = prev && state.analysisPosition === positionKey(state);
  // Never replace a deeper engine result with a shallower snapshot from the same position.
  const engine = same && prev.depth > data.depth ? prev.engine : data.engine;
  const depth = same ? Math.max(prev.depth || 0, data.depth || 0) : data.depth;
  const exploit = data.exploit || [];
  state.analysis = { ...data, engine, depth, exploit };
  state.analysisKey = key;
  state.analysisPosition = positionKey(state);
  latestByPosition.set(positionKey(state), state.analysis);
  if (latestByPosition.size > 128)
    latestByPosition.delete(latestByPosition.keys().next().value);
  if (active() === state) {
    showEvaluation(state);
    showAnalysis(state);
  }
}
function startSearch(state, key) {
  const cfg = settings();
  state.analysisError = "";
  const cancellation = cancelSearch();
  const job = searchJob;
  runningKey = key;
  searchController = new AbortController();
  const signal = searchController.signal;
  (async () => {
    let poll = null;
    try {
      await cancellation;
      if (job !== searchJob) return;
      let lastSnapshot = "";
      let polling = false;
      let finished = false;
      poll = setInterval(async () => {
        if (polling || job !== searchJob) return;
        polling = true;
        try {
          const r = await fetch("/progress", {
            method: "POST",
            signal,
            body: JSON.stringify({
              history: [],
              opponent,
              client,
              job: String(job),
            }),
          });
          if (!r.ok) return;
          const data = await r.json();
          if (finished || job !== searchJob || !data.engine) return;
          const signature = JSON.stringify(data);
          if (signature === lastSnapshot) return;
          lastSnapshot = signature;
          applySnapshot(state, key, data);
          $("searchProgress").textContent = progressLabel(data, cfg);
        } catch (e) {
        } finally {
          polling = false;
        }
      }, 350);
      $("searchProgress").textContent = "Searching…";
      const stage = isOurTurn(state) ? "exploit" : "engine";
      const r = await fetch("/analysis", {
        method: "POST",
        signal,
        body: JSON.stringify({
          history: state.history,
          opponent,
          client,
          job: String(job),
          ...cfg,
          stage,
        }),
      });
      if (!r.ok) throw Error(await r.text());
      const data = await r.json();
      if (job !== searchJob) return;
      finished = true;
      clearInterval(poll);
      poll = null;
      applySnapshot(state, key, data);
      analysisCache.set(key, state.analysis);
      if (active() === state) showAnalysis(state);
      if (analysisCache.size > 128)
        analysisCache.delete(analysisCache.keys().next().value);
      $("searchProgress").textContent =
        "Depth " + state.analysis.depth + " · complete";
    } catch (err) {
      if (job === searchJob) {
        $("searchProgress").textContent =
          "Analysis interrupted: " + err.message;
        stopped = true;
        state.analysisError = err.message;
        $("stopSearch").textContent = $("quickStop").textContent = "Resume";
        if (active() === state) showAnalysis(state);
      }
    } finally {
      if (poll !== null) clearInterval(poll);
      if (job === searchJob) runningKey = "";
    }
  })();
}
$("stopSearch").onclick = () => {
  stopped = !stopped;
  $("stopSearch").textContent = $("quickStop").textContent = stopped
    ? "Resume"
    : "Stop";
  if (stopped) {
    cancelSearch();
    $("searchProgress").textContent = "Paused";
  } else if (active()) showAnalysis(active());
};
function refreshSearch() {
  stopped = false;
  $("stopSearch").textContent = $("quickStop").textContent = "Stop";
  if (active()) showAnalysis(active());
}
for (const id of ["depth", "threads", "hash", "rating", "multi", "pvCount"])
  $(id).onchange = () => {
    savePrefs();
    refreshSearch();
  };
$("deepSearch").onclick = () => {
  $("depth").value = 28;
  refreshSearch();
};

$("exploitHeading").textContent = "Exploit " + name + " · top 2";
function arrows(state) {
  if (!ground || !state) return;
  const a = state.analysis;
  const shapes = [];
  if (a && !busy && !state.result && !$("blind").checked) {
    if ($("blueArrows").checked)
      a.engine.forEach((item, i) =>
        shapes.push({
          orig: item.uci.slice(0, 2),
          dest: item.uci.slice(2, 4),
          brush: i === 0 ? "blue" : "paleBlue",
          modifiers: { lineWidth: [10, 6, 3][i] || 3 },
        }),
      );
    if ($("greenArrows").checked)
      a.exploit.forEach((item, i) =>
        shapes.push({
          orig: item.uci.slice(0, 2),
          dest: item.uci.slice(2, 4),
          brush: i === 0 ? "green" : "paleGreen",
          modifiers: { lineWidth: i === 0 ? 9 : 5 },
        }),
      );
  }
  ground.setAutoShapes(shapes);
}
function previewMove(state, move, seq) {
  if (busy || navigationPending || active() !== state) return;
  const i = seq.indexOf(move);
  explore(
    [...state.history, ...seq.map((m) => m.uci)],
    state.history.length + i + 1,
  );
}

for (const id of ["blueArrows", "greenArrows"])
  $(id).onchange = () => {
    savePrefs();
    arrows(active());
  };
const expandedReplies = new Set();
function showAnalysis(state) {
  $("engineHeading").textContent = "Stockfish · top " + $("pvCount").value;
  const key = searchKey(state);
  const e = $("engineLines"),
    x = $("exploitLines"),
    note = $("analysisNote");
  e.replaceChildren();
  x.replaceChildren();
  if ($("blind").checked) {
    if (runningKey) cancelSearch();
    arrows(state);
    return;
  }
  if (state.result || busy || navigationPending) {
    if (runningKey) cancelSearch();
    note.textContent = state.result
      ? "Game finished."
      : "Waiting for opponent…";
    arrows(state);
    return;
  }
  if (state.analysisKey !== key) {
    state.analysis =
      analysisCache.get(key) || latestByPosition.get(positionKey(state));
    state.analysisKey = key;
    state.analysisPosition = positionKey(state);
  }
  if (runningKey && runningKey !== key && (stopped || analysisCache.has(key)))
    cancelSearch();
  if (!stopped && !analysisCache.has(key) && runningKey !== key)
    startSearch(state, key);
  else if (analysisCache.has(key))
    $("searchProgress").textContent =
      "Depth " + (state.analysis?.depth || settings().depth) + " · cached";
  if (!state.analysis) {
    e.textContent = stopped ? "Analysis paused" : "Calculating engine lines…";
    x.textContent = emptyExploitMessage(state);
    note.textContent = "";
    arrows(state);
    return;
  }
  function pv(parent, seq) {
    const row = document.createElement("div");
    row.className = "pv";
    for (const m of seq) {
      const b = document.createElement("button");
      b.textContent = m.san;
      b.title = "Preview position after " + m.san;
      b.onclick = () => previewMove(state, m, seq);
      row.append(b);
    }
    parent.append(row);
  }
  for (const item of state.analysis.engine) {
    const row = document.createElement("div");
    row.className = "analysisRow";
    const score = document.createElement("b");
    score.className = "engineScore";
    score.textContent = item.score;
    row.append(score);
    pv(row, item.line);
    e.append(row);
  }
  for (const item of state.analysis.exploit) {
    const row = document.createElement("div");
    row.className = "analysisRow";
    const score = document.createElement("b");
    score.className = "exploitScore";
    score.title = "Explore this move";
    score.onclick = () => explore([...state.history, item.uci]);
    score.textContent =
      item.san +
      (item.preliminary ? " · ~" : "") +
      " · net " +
      (item.net >= 0 ? "+" : "") +
      item.net.toFixed(2);
    row.append(score);
    const info = document.createElement("small");
    info.textContent =
      (item.depth ? "Reply depth ≥" + item.depth + " · " : "") +
      "Expected loss " +
      item.gain.toFixed(2) +
      " · cost " +
      item.cost.toFixed(2) +
      " · coverage " +
      Math.round(item.coverage * 100) +
      "% · " +
      item.sample +
      " recorded" +
      (item.blunder !== undefined
        ? " · ≥1 pawn error " + Math.round(item.blunder * 100) + "%"
        : "") +
      (item.follow ? " · follow-up +" + item.follow.toFixed(2) : "");
    row.append(info);
    const detail = document.createElement("details");
    detail.open = expandedReplies.has(item.uci);
    detail.ontoggle = () => {
      if (detail.open) expandedReplies.add(item.uci);
      else expandedReplies.delete(item.uci);
    };
    const summary = document.createElement("summary");
    summary.textContent = "Likely replies";
    detail.append(summary);
    row.append(detail);
    for (const reply of item.replies) {
      const label = document.createElement("small");
      label.textContent =
        reply.san + " " + Math.round(reply.p * 100) + "% · eval " + reply.score;
      detail.append(label);
      pv(detail, reply.line);
    }
    x.append(row);
  }
  if (!state.analysis.exploit.length)
    x.textContent = emptyExploitMessage(state);
  else if (state.analysisError) {
    const msg = document.createElement("small");
    msg.textContent = "Refinement failed: " + state.analysisError;
    x.append(msg);
  }
  note.textContent =
    "Depth " +
    state.analysis.depth +
    " · " +
    state.analysis.candidates +
    " exploit candidates";
  note.title =
    "Target reply depth " +
    state.analysis.reply_depth +
    " / verification " +
    state.analysis.verify_depth +
    " · unsearched replies assumed optimal";
  arrows(state);
}
function showCoach(state) {
  const panel = $("feedback");
  panel.replaceChildren();
  if (!$("coach").checked || $("blind").checked) return;
  function line(text) {
    const p = document.createElement("p");
    p.textContent = text;
    panel.append(p);
  }
  if (!state.playerHistory) {
    line("Play a " + side + " move to get feedback.");
    return;
  }
  if (!state.review) {
    line(state.coachError || "Stockfish is reviewing your move…");
    if (!state.pending && !state.coachError) {
      state.pending = true;
      fetch("/coach", {
        method: "POST",
        body: requestBody(state.playerHistory),
      })
        .then(async (r) => {
          if (!r.ok) throw Error(await r.text());
          state.review = await r.json();
        })
        .catch(() => {
          state.coachError = "Analysis unavailable. Toggle the coach to retry.";
        })
        .finally(() => {
          state.pending = false;
          if (turns.at(-1) === state) showCoach(state);
        });
    }
    return;
  }
  const c = state.review;
  if (
    c.verdict === "Missed chance" ||
    c.verdict === "Stronger move available"
  ) {
    const h = state.playerHistory.slice(0, -1),
      key = h.join(" ");
    if (!drills.some((d) => d.key === key)) {
      drills.push({
        key,
        history: h,
        best: c.best,
        verdict: c.verdict,
        attempts: 0,
      });
      writeLocal("drills", drills);
    }
  }
  const title = document.createElement("h2");
  title.textContent = c.verdict;
  panel.append(title);
  line(
    (c.preceding ? "After " + c.preceding + " · " : "") +
      "You played " +
      c.played +
      " (" +
      c.actual +
      ")",
  );
  if (c.opportunity)
    line(
      name +
        "’s reply improved your evaluation from " +
        c.before +
        " to " +
        c.available +
        ".",
    );
  line("Stockfish: " + c.line + " (" + c.available + ")");
  if (c.best !== c.played) line("Your line: " + c.played_line);
  const note = document.createElement("small");
  note.textContent =
    "Depth 20 · Scores from " +
    side +
    "’s side · Chance threshold 1 pawn or a change in forced mate.";
  panel.append(note);
}
$("coach").onchange = () => {
  const state = turns.at(-1);
  if (state) {
    state.coachError = "";
    showCoach(state);
  }
};
function showEvaluation(state) {
  if ($("blind").checked) {
    $("evaluation").textContent = "Evaluation hidden";
    $("eval-track").classList.add("pending");
    return;
  }
  const item = state.analysis?.engine?.[0];
  const k = keyOf(state.history);
  let pawns = item ? item.cp / 100 : evalHistory[k];
  if (item) {
    evalHistory[k] = pawns;
    writeLocal("evals", evalHistory);
  }
  $("eval-track").classList.toggle("pending", !Number.isFinite(pawns));
  $("evaluation").textContent = Number.isFinite(pawns)
    ? "Evaluation " +
      (item?.score || (pawns >= 0 ? "+" : "") + pawns.toFixed(2)) +
      " · " +
      side +
      " perspective"
    : state.result || "Evaluating…";
  if (Number.isFinite(pawns)) {
    const blackShare = 50 + 48 * Math.tanh((white ? -pawns : pawns) / 4);
    $("eval-fill").style.height = blackShare + "%";
    $("eval-score").textContent =
      item?.score || (pawns >= 0 ? "+" : "") + pawns.toFixed(1);
  } else $("eval-score").textContent = "";
  drawGraph();
}
function renderForecast(state) {
  $("support").textContent = state.forecast?.length
    ? state.total
      ? state.total + " archived game(s) reached this position."
      : personalized
        ? "Unseen position · personalized prediction."
        : demo
          ? "Unseen position · uniform demonstration prior."
          : "Unseen position · Maia prediction."
    : state.result
      ? "Game finished."
      : "Play a move to predict the opponent response.";
  $("options").replaceChildren();
  for (const item of state.forecast || []) {
    const row = document.createElement("div");
    row.className = "row";
    const label = document.createElement("b");
    label.textContent = item.san;
    const n = document.createElement("small");
    n.textContent = item.games + " recorded";
    label.append(n);
    const bar = document.createElement("span");
    bar.className = "bar";
    const fill = document.createElement("i");
    fill.style.width = 100 * item.p + "%";
    bar.append(fill);
    const pct = document.createElement("span");
    pct.textContent = Math.round(100 * item.p) + "%";
    row.append(label, bar, pct);
    const b = document.createElement("button");
    b.className = "action branch";
    b.textContent = preview ? "Explore" : "Practise";
    b.disabled = busy;
    b.onclick = () =>
      preview ? explore([...state.history, item.uci]) : play(null, item.uci);
    if (preview || item.uci !== state.history.at(-1)) row.append(b);
    $("options").append(row);
  }
}
async function showBranchForecast(state) {
  if ($("blind").checked) return;
  $("decision").textContent = name + " · current position";
  $("options").replaceChildren();
  if (isOurTurn(state) || state.result) {
    $("support").textContent = state.result
      ? "Game finished."
      : "Your move. Explore any move to see " + name + "’s response.";
    return;
  }
  if (state.branchForecast) {
    renderForecast(state.branchForecast);
    return;
  }
  $("support").textContent = "Predicting legal replies…";
  try {
    const r = await fetch("/forecast", {
      method: "POST",
      body: requestBody(state.history),
    });
    if (!r.ok) throw Error(await r.text());
    const data = await r.json();
    state.branchForecast = { ...data, history: state.history };
    if (active() === state && preview) renderForecast(state.branchForecast);
  } catch (e) {
    if (active() === state)
      $("support").textContent = "Prediction unavailable: " + e.message;
  }
}
function render() {
  const state = turns.at(-1);
  if (!state) return;
  preview = false;
  syncLive();
  showEvaluation(state);
  showCoach(state);
  const last = state.history.at(-1) || "";
  const dests = new Map();
  for (const move of state.legal) {
    const from = move.slice(0, 2),
      to = move.slice(2, 4);
    if (!dests.has(from)) dests.set(from, []);
    if (!dests.get(from).includes(to)) dests.get(from).push(to);
  }
  const config = {
    fen: state.fen,
    orientation,
    turnColor: side.toLowerCase(),
    check: !!state.check,
    lastMove: last ? [last.slice(0, 2), last.slice(2, 4)] : undefined,
    coordinates: true,
    movable: {
      free: false,
      color: busy ? undefined : side.toLowerCase(),
      dests,
      events: { after: onBoardMove },
    },
    premovable: { enabled: false },
    drawable: {
      enabled: true,
      onChange: (shapes) => {
        const n = tree.get(keyOf(active()?.history || []));
        if (n) {
          n.shapes = shapes;
          persistTree();
        }
      },
    },
    animation: { enabled: true, duration: 180 },
  };
  if (!ground) ground = LichessBoard.Chessground($("board"), config);
  else if (busy) ground.stop();
  else ground.set(config);
  showAnalysis(state);
  showEvaluation(state);
  if (ground) ground.setShapes(tree.get(liveKey())?.shapes || []);
  drawTree();
  $("model").textContent = demo
    ? personalized
      ? "Synthetic archive · " +
        (state.sample || 0) +
        " generated games · uniform prior"
      : "Uniform legal-move prior · demonstration only"
    : personalized
      ? "Local archive · " +
        (state.sample || 0) +
        " games · conditional repertoire + Maia-3 79M · unvalidated"
      : "Maia-3 5M · general human move prior";
  $("decision").textContent = name + "’s last decision";
  renderForecast(state);
  $("status").textContent =
    error ||
    state.result ||
    (busy
      ? name + " is thinking…"
      : "Your move as " + side + ". Select a piece.");
  $("undo").disabled = busy || turns.length < 2;
  $("reset").disabled = busy;
  controls();
}
function onBoardMove(from, to) {
  if (navigationPending || busy || !active()?.legal) return;
  const matches = active().legal.filter((m) => m.startsWith(from + to));
  if (matches.length === 1) return submitMove(matches[0]);
  if (!matches.length) return preview ? renderBranch() : render();
  ground.stop();
  $("promote").replaceChildren();
  for (const m of matches) {
    const b = document.createElement("button");
    b.className = "action";
    b.textContent =
      "Promote to " + { q: "queen", r: "rook", b: "bishop", n: "knight" }[m[4]];
    b.onclick = () => submitMove(m);
    $("promote").append(b);
  }
}
function submitMove(m) {
  if (
    drillActive &&
    preview &&
    active().history.join(" ") === drillActive.key
  ) {
    const d = drillActive;
    drillActive = null;
    d.attempts = (d.attempts || 0) + 1;
    writeLocal("drills", drills);
    const selected = m;
    fetch("/position", {
      method: "POST",
      body: requestBody([...active().history, m]),
    })
      .then((r) => r.json())
      .then((data) => {
        const san = data.moves?.at(-1)?.san || selected;
        alert("Your move: " + san + " · Engine recommendation: " + d.best);
        $("blind").checked = false;
        blindMode();
      });
  }
  if (preview) {
    $("promote").replaceChildren();
    return explore([...active().history, m]);
  }
  return play(m);
}
$("keyboard").onsubmit = (e) => {
  e.preventDefault();
  if (busy) return;
  const field = $("moveInput"),
    move = field.value.trim().toLowerCase();
  if (active()?.legal.includes(move)) {
    field.value = "";
    submitMove(move);
  } else {
    $("status").textContent = "Enter a legal move such as d2d4.";
  }
};
async function play(move, alternative) {
  if (busy) return;
  ++branchRequest;
  navigationPending = false;
  preview = false;
  busy = true;
  error = "";
  $("promote").replaceChildren();
  render();
  try {
    const history = alternative
      ? turns.at(-1).history.slice(0, -1)
      : move
        ? [...turns.at(-1).history, move]
        : [];
    const response = await fetch("/play", {
      method: "POST",
      body: requestBody(history, alternative),
    });
    if (!response.ok) throw Error(await response.text());
    const next = await response.json();
    if (alternative) turns.pop();
    else if (!move) turns = [];
    if (history.length) next.playerHistory = history;
    turns.push(next);
    saveGame();
  } catch (e) {
    error = "Could not load the move. " + e.message;
    $("status").textContent = error;
  } finally {
    busy = false;
    render();
  }
}
$("undo").onclick = () => {
  if (preview) {
    resume();
    return;
  }
  if (turns.length < 2) return;
  turns.pop();
  saveGame();
  error = "";
  $("promote").replaceChildren();
  render();
};
$("reset").onclick = () => {
  if (confirm("Start a new practice game?")) {
    ++branchRequest;
    branch = null;
    play(null);
  }
};
function savePrefs() {
  writeLocal(
    "prefs",
    Object.fromEntries(
      [
        "depth",
        "threads",
        "hash",
        "rating",
        "mode",
        "multi",
        "blind",
        "pvCount",
        "blueArrows",
        "greenArrows",
      ].map((id) => [
        id,
        $(id).type === "checkbox" ? $(id).checked : $(id).value,
      ]),
    ),
  );
}
for (const [id, value] of Object.entries(readLocal("prefs", {}))) {
  if ($(id)) {
    if ($(id).type === "checkbox") $(id).checked = !!value;
    else $(id).value = value;
  }
}
function blindMode() {
  savePrefs();
  document.body.classList.toggle("blind-mode", $("blind").checked);
  if ($("blind").checked) {
    cancelSearch();
    if (active()) arrows(active());
  } else if (active()) {
    showAnalysis(active());
    showEvaluation(active());
    showCoach(turns.at(-1));
  }
}
$("blind").onchange = blindMode;
$("mode").onchange = savePrefs;
function renderPrep() {
  const lines = $("savedLines"),
    games = $("savedGames"),
    graph = $("evalGraph");
  lines.replaceChildren();
  games.replaceChildren();
  graph.replaceChildren();
  for (const x of savedLines.slice().reverse()) {
    const row = document.createElement("div"),
      b = document.createElement("button"),
      del = document.createElement("button");
    b.className = del.className = "action";
    b.textContent = x.name;
    b.onclick = () => {
      $("prepDialog").close();
      explore(x.history);
    };
    del.textContent = "×";
    del.onclick = () => {
      savedLines = savedLines.filter((y) => y.key !== x.key);
      writeLocal("lines", savedLines);
      renderPrep();
    };
    row.append(b, del);
    lines.append(row);
  }
  for (const x of savedGames.slice().reverse()) {
    const b = document.createElement("button");
    b.className = "action";
    b.textContent = x.name;
    b.onclick = () => {
      if (busy || !confirm("Load saved practice game?")) return;
      turns = x.turns;
      saveGame();
      $("prepDialog").close();
      resume();
    };
    games.append(b);
  }
  const h = turns.at(-1)?.history || [];
  for (let i = 0; i <= h.length; i++) {
    const val = evalHistory[h.slice(0, i).join(" ")];
    if (val === undefined) continue;
    const b = document.createElement("button");
    b.className = "graphBar";
    b.style.height = 10 + Math.min(65, Math.abs(val) * 12) + "px";
    b.style.background = val >= 0 ? "#8cae70" : "#c87970";
    b.title = "Ply " + i + ": " + val;
    b.textContent = i;
    b.onclick = () => {
      $("prepDialog").close();
      navigate(i);
    };
    graph.append(b);
  }
  $("prepStatus").textContent =
    drills.length +
    " missed-chance positions saved · " +
    savedLines.length +
    " analysis lines";
}
$("prepOpen").onclick = () => {
  renderPrep();
  $("prepDialog").showModal();
};
$("prepClose").onclick = () => $("prepDialog").close();
$("saveSession").onclick = () => {
  if (!turns.length || busy) return;
  const name = prompt("Game name", new Date().toLocaleString());
  if (!name) return;
  const clean = turns.map(
    ({
      history,
      fen,
      legal,
      san,
      forecast,
      total,
      result,
      sample,
      modelInfo,
      playerHistory,
    }) => ({
      history,
      fen,
      legal,
      san,
      forecast,
      total,
      result,
      sample,
      modelInfo,
      playerHistory,
    }),
  );
  savedGames.push({ name, turns: clean });
  writeLocal("games", savedGames);
  renderPrep();
};
$("importPGN").onclick = async () => {
  const pgn = prompt("Paste a PGN from the starting position");
  if (!pgn) return;
  try {
    const r = await fetch("/import", {
      method: "POST",
      body: JSON.stringify({ history: [], opponent, pgn }),
    });
    if (!r.ok) throw Error(await r.text());
    const d = await r.json();
    for (const v of d.variations || []) {
      linkPath(v.history, v.moves);
      const node = tree.get(keyOf(v.history));
      if (node) {
        node.comment = v.comment || "";
        node.nag = v.nag || "";
      }
    }
    persistTree();
    $("prepDialog").close();
    explore(d.history);
  } catch (e) {
    $("prepStatus").textContent = e.message;
  }
};
$("openingRun").onclick = async () => {
  if (!active() || busy) return;
  const btn = $("openingRun");
  btn.disabled = true;
  $("openingTree").textContent = "Calculating conditional opening branches…";
  try {
    const r = await fetch("/opening", {
      method: "POST",
      body: requestBody(active().history),
    });
    if (!r.ok) throw Error(await r.text());
    const d = await r.json();
    const root = $("openingTree");
    root.replaceChildren();
    function tree(nodes, parent) {
      for (const n of nodes) {
        const box = document.createElement("div");
        box.className = "treeNode";
        const b = document.createElement("button");
        b.className = "action";
        b.textContent = n.san + " · " + Math.round(n.reach * 100) + "% reach";
        b.onclick = () => {
          $("prepDialog").close();
          explore(n.history);
        };
        box.append(b);
        parent.append(box);
        tree(n.children, box);
      }
    }
    tree(d.tree, root);
  } catch (e) {
    $("openingTree").textContent = e.message;
  } finally {
    btn.disabled = false;
  }
};
$("exploreCurrent").onclick = async () => {
  const state = active();
  if (!state) return;
  const btn = $("exploreCurrent"),
    out = $("inlineOpening");
  btn.disabled = true;
  out.textContent = "Calculating branches…";
  try {
    const r = await fetch("/opening", {
      method: "POST",
      body: requestBody(state.history),
    });
    if (!r.ok) throw Error(await r.text());
    const d = await r.json();
    out.replaceChildren();
    function rows(nodes, parent) {
      for (const n of nodes) {
        const group = document.createElement("div");
        group.className = "treeNode";
        const b = document.createElement("button");
        b.className = "action";
        b.textContent = n.san + " · " + Math.round(100 * n.reach) + "% reach";
        b.onclick = () => explore(n.history);
        group.append(b);
        parent.append(group);
        if (n.children?.length) rows(n.children, group);
      }
    }
    rows(d.tree, out);
  } catch (e) {
    out.textContent = e.message;
  } finally {
    btn.disabled = false;
  }
};
let drillActive = null;
$("drillNext").onclick = () => {
  if (!drills.length) {
    $("prepStatus").textContent =
      "No missed chances yet. Play practice games with coach enabled.";
    return;
  }
  drillActive = drills
    .slice()
    .sort((a, b) => (a.attempts || 0) - (b.attempts || 0))[0];
  $("prepDialog").close();
  $("blind").checked = true;
  blindMode();
  explore(drillActive.history);
};
let clockEnd = 0,
  clockTimer = null,
  clockRemaining = 0;
$("clockStart").onclick = () => {
  clockRemaining = Math.max(1, Number($("clockMinutes").value) || 15) * 60;
  clockEnd = Date.now() + clockRemaining * 1000;
  clearInterval(clockTimer);
  clockTimer = setInterval(() => {
    const remaining = Math.max(0, Math.ceil((clockEnd - Date.now()) / 1000));
    $("clockStart").textContent =
      "Timer " +
      Math.floor(remaining / 60) +
      ":" +
      String(remaining % 60).padStart(2, "0");
    $("side").textContent =
      "Practice timer · " +
      Math.floor(remaining / 60) +
      ":" +
      String(remaining % 60).padStart(2, "0");
    if (!remaining) clearInterval(clockTimer);
  }, 250);
  $("prepDialog").close();
};
document.addEventListener("keydown", (e) => {
  if (
    e.target.matches("input,textarea,select") ||
    e.ctrlKey ||
    e.metaKey ||
    e.altKey
  )
    return;
  if (e.key === "b") {
    $("blind").checked = !$("blind").checked;
    blindMode();
  }
  if (e.key === "s") $("quickStop").click();
});
document.body.classList.toggle("blind-mode", $("blind").checked);
try {
  const saved = JSON.parse(localStorage.getItem(storageKey) || "[]");
  if (
    Array.isArray(saved) &&
    saved.length &&
    saved.every(
      (s) =>
        Array.isArray(s.history) &&
        Array.isArray(s.legal) &&
        typeof s.fen === "string",
    )
  )
    turns = saved;
} catch (e) {}
if (turns.length) {
  const selection = readLocal("selection", null);
  render();
  if (selection !== null && tree.has(selection)) selectNode(selection);
} else play(null);

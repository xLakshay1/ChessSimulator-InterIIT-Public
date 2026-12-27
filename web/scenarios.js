const scenarios = {
  italian: "e4 e5 Nf3 Nc6 Bc4",
  sicilian: "e4",
  dragon: "e4 c5 Nf3 g6 d4 cxd4 Qxd4",
  surprise: "e4 c5 Nf3 g6 d4 cxd4 Qxd4 Nc6 Qa4 Bg7 Qb3",
};
function routeSAN(san) {
  const g = new Chess();
  return san.split(" ").map((m) => notation(g.move(m)));
}
function updateLesson(state) {
  const h = state.history;
  let text =
    "Blue lines assume best defence. Green moves use this profile’s likely replies. Select a green move to explore it.";
  if (h.length % 2 === 0)
    text = profiles.forecasts[h.join(" ")]
      ? "White to move. Open Opponent to try a predicted reply."
      : "No profile data here. Use the engine to work out a fallback.";
  else if (!choices(h).length)
    text =
      "Outside the sample. Live Stockfish takes over. No opponent probabilities are invented.";
  else if (h.join(" ") === routeSAN(scenarios.italian).join(" "))
    text =
      "After 3…Bc5, A plays 4.b4 in 12 of 14 games. B prefers 4.c3. Open Compare profiles to see when the recommendation changes.";
  else if (h.length === 1)
    text =
      "After 1…c5, which knight will White develop? Switch profiles and compare the two branches before choosing what to rehearse.";
  else if (h.join(" ") === routeSAN(scenarios.dragon).join(" "))
    text =
      "Try 4…Nc6 and follow the queen. Check whether you also need to prepare for 4.Nxd4 by stepping back one move.";
  if (h.join(" ") === routeSAN(scenarios.surprise).join(" "))
    text =
      "I prepared for 2.Nc3. After 2.Nf3 I reached this type of position and missed …d5. Compare the central break with chasing the queen. This is a reconstruction.";
  $("lesson").textContent = text;
}
function refreshComparison() {
  const box = $("comparison");
  box.replaceChildren();
  const state = active();
  if (!state) return;
  const h = state.history;
  const add = (tag, text) => {
    const child = document.createElement(tag);
    child.textContent = text;
    box.append(child);
    return child;
  };
  add(
    "p",
    "A has " +
      profiles.sizes[0] +
      " generated games, B has " +
      profiles.sizes[1] +
      ". In practice White plays its highest-probability reply. Use Opponent to try alternatives.",
  );
  if ($("blind").checked) {
    add("p", "Turn off Blind to reveal the analysis.");
    return;
  }
  const rows = state.analysis?.comparisons || [];
  if (rows.length && rows.length === choices(h).length) {
    const eligible = rows.filter((pair) => pair[0].eligible);
    // Upper envelope of the candidate scores as the opponent distribution
    // moves from A to B. Costs stay fixed across this counterfactual.
    const score = (pair, t) => pair[0].net * (1 - t) + pair[1].net * t;
    const best = (t) =>
      eligible.reduce((a, b) => (score(a, t) >= score(b, t) ? a : b));
    const cuts = [0, 1];
    for (const a of eligible)
      for (const b of eligible) {
        const d = a[0].net - b[0].net;
        const t = d / (d + b[1].net - a[1].net);
        if (t > 0 && t < 1) cuts.push(t);
      }
    if (eligible.length > 1) {
      const sorted = [...new Set(cuts)].sort((a, b) => a - b);
      const changes = [];
      let previous;
      for (let i = 1; i < sorted.length; i++) {
        const t = sorted[i - 1],
          winner = best((t + sorted[i]) / 2);
        if (winner !== previous)
          changes.push(
            (previous ? "switch to …" : "Start with …") +
              winner[0].san +
              (previous ? " at " + (100 * t).toFixed(1) + "% B" : " against A"),
          );
        previous = winner;
      }
      add(
        "p",
        changes.join(", ") +
          (changes.length === 1 ? " and keep it through 100% B." : ".") +
          " This mixes the two reply distributions while holding the engine scores fixed. The crossover depends on search depth and the three replies scored for each profile.",
      ).className = "insight";
    }
  }
  const options =
    h.length % 2
      ? choices(h).sort((a, b) => Number(b === "f8c5") - Number(a === "f8c5"))
      : [""];
  if (
    !options.length ||
    (!(h.length % 2) && !profiles.forecasts[h.join(" ")])
  ) {
    add("p", "No covered branch here. Restart a line to compare the profiles.");
    return;
  }
  for (const u of options) {
    const after = u ? [...h, u] : h;
    const pair = rows.find((items) => items[0].uci === u);
    add(
      "h3",
      u
        ? replay(h).move(u).san +
            " · " +
            (pair
              ? "cost " +
                pair[0].cost.toFixed(2) +
                " pawns" +
                (pair[0].eligible ? "" : " · rejected by safety limit")
              : "checking engine cost…")
        : "White to move",
    );
    for (const index of [0, 1]) {
      const { forecast, total } = forecastAt(after, index);
      const result = pair?.[index];
      add(
        "b",
        (index ? "B" : "A") +
          " · " +
          total +
          " games" +
          (result
            ? " · expected loss " +
              result.gain.toFixed(2) +
              " · net " +
              labelCp(100 * result.net)
            : ""),
      );
      const line = add("div", "");
      for (const f of forecast.slice(0, 3)) {
        const btn = document.createElement("button");
        btn.className = "action";
        const r = result?.replies.find((r) => r.uci === f.uci);
        btn.textContent =
          f.san +
          " " +
          (f.p * 100).toFixed(1) +
          "%" +
          (r ? " · +" + r.loss.toFixed(2) : "");
        btn.onclick = () => {
          $("compare").close();
          explore([...after, f.uci]);
        };
        line.append(btn);
      }
      if (result) {
        const r = result.replies.reduce((a, b) =>
          a.loss * a.p > b.loss * b.p ? a : b,
        );
        if (r.loss * r.p >= 0.01)
          add(
            "small",
            r.san +
              " contributes " +
              (r.p * r.loss).toFixed(2) +
              " pawns of the expected loss (" +
              r.games +
              " recorded).",
          );
      }
    }
  }
  add(
    "p",
    "Select any reply to inspect it on the board. The number after its probability is what White gives up relative to the engine defence.",
  );
}
$("explain").onclick = () => {
  refreshComparison();
  $("compare").showModal();
};
$("closeCompare").onclick = () => $("compare").close();
function changeProfile(index) {
  if (busy) return;
  cancelSearch();
  profile = index;
  opponent = index ? "profile-b" : "profile-a";
  name = index ? "Profile B" : "Profile A";
  $("profileA").setAttribute("aria-pressed", !index);
  $("profileB").setAttribute("aria-pressed", !!index);
  $("heading").textContent = "Play " + name;
  $("opponentLabel").textContent = name + " · synthetic";
  $("exploitHeading").textContent = "Exploit " + name + " · top 2";
  analysisCache.clear();
  latestByPosition.clear();
  for (const s of [...turns, ...tree.values()]) {
    delete s.analysis;
    delete s.analysisKey;
    delete s.branchForecast;
    if (s.forecast) Object.assign(s, forecastAt(s.history.slice(0, -1)));
  }
  stopped = false;
  if (preview) renderBranch();
  else render();
}
function restartLine() {
  if (busy) return;
  const h = routeSAN(scenarios[$("scenario").value]);
  turns = [];
  for (let n = 1; n <= h.length; n += 2) {
    const prefix = h.slice(0, n);
    turns.push({
      ...boardState(prefix),
      ...forecastAt(prefix.slice(0, -1)),
      opponent,
    });
  }
  preview = false;
  branch = null;
  error = "";
  navigationPending = false;
  branchRequest++;
  $("opponentTab").click();
  changeProfile(profile);
}
$("profileA").onclick = () => changeProfile(0);
$("profileB").onclick = () => changeProfile(1);
$("restart").onclick = $("scenario").onchange = restartLine;
for (const id of ["threads", "hash", "multi"])
  $(id).closest("label").hidden = true;
$("deepSearch").hidden = true;
$("importPGN").textContent = "Import main line";
$("prepOpen").title = "Save variations, import a PGN or start a clock";
$("depth").value = 13;
$("blind").checked = false;
document.body.classList.remove("blind-mode");
restartLine();

// Keep less frequent controls reachable without crowding the board on phones.
const mobileBoard = matchMedia("(max-width: 899px)");
const extra = document.createElement("div");
extra.id = "extraTools";
const more = document.createElement("button");
more.className = "action";
more.textContent = "More";
more.setAttribute("aria-controls", extra.id);
function toggleTools(open) {
  extra.hidden = !open;
  more.setAttribute("aria-expanded", String(open));
}
more.onclick = () => toggleTools(extra.hidden);
function arrangeTools() {
  if (mobileBoard.matches) {
    $("flip").after(more, extra);
    extra.append($("export"), $("copyFen"), $("reset"), $("keyboard"));
    toggleTools(false);
  } else {
    $("flip").after(...extra.children);
    extra.remove();
    more.remove();
  }
}
mobileBoard.addEventListener("change", arrangeTools);
if (mobileBoard.matches) arrangeTools();

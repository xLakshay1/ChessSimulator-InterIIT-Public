"""Build the Pages edition from the same UI sources as the local server."""

from pathlib import Path
import json
import shutil

root = Path(__file__).resolve().parents[1]
web = root / "web"
out = root / "site"
out.mkdir(exist_ok=True)
deps = web / "node_modules"
shutil.copytree(
    root / "vendor/chessground", out / "vendor/chessground", dirs_exist_ok=True
)
shutil.copytree(
    root / "node_modules/@lichess-org/chessground/src",
    out / "vendor/chessground/src",
    dirs_exist_ok=True,
)
for src, dst in [
    ("chess.js/dist/esm/chess.js", "rules.js"),
    ("chess.js/LICENSE", "chess-license.txt"),
    ("stockfish/Copying.txt", "stockfish-license.txt"),
    ("stockfish/AUTHORS", "authors.txt"),
]:
    shutil.copyfile(deps / src, out / dst)
for ext in ["js", "wasm"]:
    shutil.copyfile(
        deps / f"stockfish/src/stockfish-17.1-lite-single-03e3232.{ext}",
        out / f"engine.{ext}",
    )
shutil.copyfile(root / "practice.css", out / "practice.css")
html = (
    (root / "board.html")
    .read_text()
    .replace('href="/', 'href="./')
    .replace('src="/', 'src="./')
)
html = html[: html.index("<nav")] + """
<nav aria-label="Practice opponent">
<button id="profileA">Profile A · White</button>
<button id="profileB">Profile B · White</button>
<select id="scenario" aria-label="Choose opening">
<option value="italian">Italian · 3.Bc4</option>
<option value="sicilian">Sicilian · 1.e4</option>
<option value="dragon">Accelerated Dragon · 4.Qxd4</option>
<option value="surprise">Sicilian · 6.Qb3</option>
</select>
<button id="restart">Restart line</button>
<button id="explain">Compare profiles</button>
<a href="https://github.com/xLakshay1/ChessSimulator-InterIIT-Public">Source</a>
</nav>""" + html[html.index("</nav>") + 6 :]
html = html.replace("</head>", '<link rel="stylesheet" href="./web.css?v=2"></head>')
html = html.replace(
    'id="personalizedLabel" hidden>Personalized prediction',
    'id="personalizedLabel" hidden>Synthetic games · Maia-3',
)
html = html.replace('value="22"', 'value="13"').replace('max="30"', 'max="18"')
html = html.replace(
    '<div id="liveAnalysis">', '<div id="liveAnalysis"><div id="lesson"></div>'
)
html = html[: html.index('<script src="./runtime-config')] + """
<dialog id="compare"><div class="treeHeader"><h2>Same position, different opponents</h2><button id="closeCompare" class="action">Close</button></div><div id="comparison"></div>
<p>Both profiles are fictional. Their move probabilities come from the same Maia-3 5M prior at 1800, adjusted with different generated games. The browser uses Stockfish 17.1 Lite for each line. Scores are in pawns from Black’s side.</p>
<p>For each candidate, multiply each reply’s probability by the evaluation gain over best defence, then subtract the engine cost of the candidate once. Gains are capped at ten pawns. Replies outside the shortlist contribute zero. A rare mistake can dominate the score, so check the sample count and the strongest defence before committing.</p>
<a href="https://github.com/xLakshay1/ChessSimulator-InterIIT-Public/blob/main/THIRD_PARTY_NOTICES.md">Source and licences</a> · <a href="./stockfish-license.txt">GPL</a> · <a href="./authors.txt">Authors</a> · <a href="./chess-license.txt">chess.js</a> · <a href="./vendor/chessground/LICENSE">Chessground</a> · <a href="./stockfish-source.zip">Stockfish.js source</a></dialog>
<script type="module" src="./app.js?v=2"></script></body></html>"""
(out / "index.html").write_text(html)

js = (root / "board.js").read_text()
js = """const $ = id=>document.getElementById(id)
let opponent="profile-a", name="Profile A"
const demo=false, white=false, personalized=true, side="Black"
""" + js[js.index("const requestBody") :]
js = (
    js[: js.index("document\n  .querySelector('nav")]
    + js[js.index("document.title =") :]
)
js = js.replace('fetch("/', 'api("/').replace(
    "const storageKey =", 'const storageKey = "web-v3-" +'
)
js = js.replace(
    'Math.min(30, Number($("depth").value) || 22)',
    'Math.min(18, Number($("depth").value) || 13)',
)
js = js.replace("Depth 20 · Scores", "Depth 12 · Scores").replace(
    '$("coach").checked = personalized;', '$("coach").checked = false;'
)
js = js.replace(
    'return "No qualifying exploit moves within the 1.25-pawn safety limit.";',
    'return a?.reason || "No qualifying moves within the 1.25-pawn safety limit.";',
)
js = js.replace('"Expected loss "', '"Opponent loss "').replace(
    '"Likely replies";',
    '"Likely replies · " + item.replies.slice(0,2).map(r=>r.san+" "+Math.round(100*r.p)+"%").join(" / ");',
)
js = js.replace(
    "function showAnalysis(state) {",
    "function showAnalysis(state) {\n  updateLesson(state);",
)
js = (
    js.replace("state.sample || 0", "profiles.sizes[profile]")
    .replace("Local archive · ", "Synthetic archive · ")
    .replace(
        "conditional repertoire + Maia-3 79M · unvalidated",
        "empirical adaptation + Maia-3 5M. Only covered openings have forecasts. Elsewhere practice uses Stockfish.",
    )
)
js = js.replace(
    '"Play a move to predict the opponent response."',
    '"Outside the prepared repertoire. Stockfish can still analyse this position."',
)
js = js[: js.rindex("try {\n  const saved = JSON.parse(localStorage")]
js = js.replace(
    "latestByPosition.set(positionKey(state), state.analysis);",
    'latestByPosition.set(positionKey(state), state.analysis); if ($("compare").open) refreshComparison();',
)
# Keep the current move visible inside the notation pane. scrollIntoView
# also scrolls the entire page on phones, taking the board out of reach.
js = js.replace(
    'selected.scrollIntoView({ block: "nearest" });',
    'out.scrollTop += top < 0 ? top : top + 32 - out.clientHeight;',
)
profiles = json.loads((web / "profiles.json").read_text())
(out / "app.js").write_text(
    "const profiles="
    + json.dumps(profiles)
    + ";\n"
    + (web / "engine.js").read_text()
    + "\n"
    + js
    + "\n"
    + (web / "scenarios.js").read_text()
)
shutil.copyfile(web / "web.css", out / "web.css")

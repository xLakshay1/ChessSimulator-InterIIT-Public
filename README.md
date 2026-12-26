# ChessSimulator — Inter IIT

**[Try a position in your browser](https://xlakshay1.github.io/ChessSimulator-InterIIT-Public/)** · [Results on public games](docs/study.md) · [Run locally](#quick-start)

I built the original simulator to prepare for my opponents at the Inter IIT Sports Meet, where I played Board 1 for IIT (ISM) Dhanbad and scored 5/6. I wanted to rehearse the lines my next opponent was actually likely to play.

This repository is the generalized public implementation. It retains the probability model, training pipeline, exploit search and practice interface, but not the individual player archives or trained parameters from the tournament.

![Opponent preparation workspace showing engine lines, exploit arrows and predicted replies](docs/workspace.png)

*Actual running demo: a synthetic opponent and uniform prior with Stockfish analysis. The screenshot shows progressive search, not tournament-specific predictions.*

## A decision on move four

**[Try the interactive opening example](https://xlakshay1.github.io/ChessSimulator-InterIIT-Public/)** · [Source](docs/index.html) · [Generate engine scores](demo_scores.py)

After 1.e4 e5 2.Nf3 Nc6 3.Bc4 Nf6, Stockfish 17.1 Lite at depth 15 rated 4.d3 at +0.29 and 4.d4 at +0.10. But after 4.d4 Bc5, White can take the bishop. How often would Black have to play that way for you to choose the sharper line?

Using these precomputed scores, 4.d4 overtakes 4.d3 when the hypothetical chance of …Bc5 exceeds 19/423, about 4.5%. The slider applies the same probability to each candidate. The full application below evaluates positions locally with a wider search.

## Does the player history help?

On 665 held-out opening decisions, the personalised model got **326 first choices right**, compared with **307 for Maia-3 alone**. It gained 22 correct guesses in familiar positions and lost three in new ones. The simpler repertoire blend actually got the most first choices right (328). The full model had the best top-three coverage and log loss.

[Read the experiment, calibration plots and a preparation miss](docs/study.md) · [Reproduce the run](.github/workflows/public-study.yml)

This small public sample is separate from my tournament games. The holdout applies to the player profiles. Maia's pretraining overlap is unknown.

## The problem

A conventional engine chooses moves assuming optimal replies. Against a particular human opponent, a slightly inferior move can be preferable if their likely responses lead to a larger expected advantage. The model estimates that trade-off without recommending moves that sacrifice too much objective evaluation.

## Method

### 1. Opponent-conditioned move probabilities

For position $s$, let $q(m\mid s)$ be Maia-3's probability of legal move $m$. I use a time-weighted repertoire and color-relative move features to adapt this prior:

```math
\widetilde q(m\mid s)\propto q(m\mid s)\exp\big(C_{[-1,1]}(\lambda\delta^\top f(s,m))\big)
```

```math
p(m\mid s)=\frac{\alpha\widetilde q(m\mid s)+c_w(s,m)}{\alpha+\sum_{m'}c_w(s,m')}
```

Throughout this section, $C_{[l,u]}(x)=\min(u,\max(l,x))$ clips a value to the indicated range. Here $c_w$ is the weighted count of past moves in the same position and $f$ describes properties such as piece choice, destination, captures, checks and opening phase. The default empirical profile estimates feature corrections from chosen-versus-available moves. An optional regularized conditional-logit trainer estimates a more flexible likelihood-ratio correction.

### 2. Exploit search

Let $V^*$ be the engine's best evaluation at the current position, $V(a)$ its evaluation after candidate $a$, and $V(a,b)$ its evaluation after opponent reply $b$, all from the trainee's perspective.

```math
J(a)\approx\sum_{b\in B(a)}p(b\mid s_a) C_{[0,1000]}[V(a,b)-V(a)]-\max(0,V^{*}-V(a)).
```

The search considers a bounded shortlist of replies and reports probability coverage; unexamined mass contributes zero to this estimate. It rejects candidates costing more than 125 centipawns or losing a forced win, progressively deepens the Stockfish search, and optionally adds an approximate second-response gain. This is a practical ranking heuristic, not an exact game-theoretic optimum.

[Full model and evaluation methodology](docs/methodology.md).

## Practice workspace

- Play a general Maia opponent or a custom model built from a local game archive.
- Compare Stockfish's top lines with practical exploit candidates and probable replies.
- Explore opening branches and annotated variations, import/export PGNs, save lines and train missed chances.
- View progressive analysis, choose search depth, and switch to blind practice.

## Quick start

Requirements: Python 3.10+, Node.js 20+, Git and Stockfish on PATH. On macOS: `brew install stockfish`. On Ubuntu: `sudo apt-get install stockfish`. If necessary, set `STOCKFISH_PATH` to the UCI executable.

**Try the lightweight demo first** (synthetic opponents, uniform move prior, real Stockfish analysis; no neural checkpoint required):

```bash
git clone https://github.com/xLakshay1/ChessSimulator-InterIIT-Public.git
cd ChessSimulator-InterIIT-Public
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-demo.txt
npm ci
npm run build:board
python simulator.py --demo
```

Open http://127.0.0.1:51175 if the browser does not open automatically. On Windows activate using `.venv\Scripts\activate`.

**For actual Maia-3 predictions**, install the full requirements and start without `--demo`:

```bash
python -m pip install -r requirements.txt
python simulator.py
```

The first inference downloads the upstream checkpoint. General practice uses the 5M model; custom profiles use 79M. The inference repository is pinned to a commit. CPU inference and deeper engine searches can take time. The application listens on loopback only.

### Build your own opponent model

Place PGNs you have permission to use in the ignored `local_data/` directory. Use `profile-white.pgn` if your target played White or `profile-black.pgn` if they played Black. Include only games where the target played that color. Set the optional `TimeClass` header (classical, rapid, blitz, daily); absent values use classical weighting.

Restart and select a custom profile. Without an archive, predictions revert to Maia. Demo mode instead uses the explicitly synthetic archive and uniform prior. For the more flexible Black-profile conditional-logit trainer:

```bash
python prepare_training.py
python train_profile.py
python evaluate_profile.py --limit 250
```

## Synthetic regression check

The public release includes a seeded synthetic experiment to check the archive adaptation pipeline using a chronological 140-game training / 60-game holdout split (480 held-out moves).

| Prior and adaptation | Top 1 | Top 3 | Log loss ↓ |
|---|---:|---:|---:|
| Uniform legal-move prior | 2.92% | 8.13% | 3.293 |
| Prior + weighted repertoire | 3.96% | 11.25% | 3.295 |
| Prior + repertoire + features | 11.88% | 33.13% | 2.953 |

The combined policy reduced log loss by 10.3% relative to the uniform baseline; the repertoire-only variant did not improve log loss. **These are results on an intentionally biased synthetic opponent, not a claim about Maia-3 or tournament-opponent forecast accuracy.** The real tournament data and trained parameters remain private.

Reproduce the exact report, including seen/unseen positions:

```bash
python benchmark_profiles.py
python -m unittest discover -s tests -v
```

Or evaluate your own PGN archive against actual Maia predictions:

```bash
python benchmark_profiles.py --pgn local_data/profile-white.pgn --color white --prior maia
```

[Machine-readable synthetic benchmark](docs/synthetic-benchmark.json) · [Evaluation protocol and limitations](docs/methodology.md)

## Repository map

| Component | Responsibility |
|---|---|
| `prediction.py` | Lazy Maia-3 inference; uniform demonstration baseline |
| `profile_model.py` | Empirical game weighting, repertoire, move features |
| `conditional_model.py`, `train_profile.py` | Conditional-logit correction and chronological training |
| `analysis_moves.py`, `coach.py` | Stockfish candidate search, scoring and coaching |
| `simulator.py` | Local HTTP service, practice and analysis endpoints |
| `board.html`, `board.js`, `practice.css` | Browser practice workspace |
| `benchmark_profiles.py`, `evaluate_profile.py`, `tests/` | Evaluation, ablation and regression tests |

## Responsible use and license

For **pre-game preparation and post-game analysis only**. Do not use this software for assistance during ongoing competitive or rated games.

Original application code: GNU AGPL-3.0-only ([LICENSE](LICENSE)). Dependencies retain their upstream licenses; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for sources and Maia-3 research attribution. Independent project, not affiliated with Lichess, Chess.com, Stockfish, Maia or Inter IIT organizers.

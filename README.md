# ChessSimulator — Inter IIT

A local chess opponent-rehearsal and analysis tool originally developed by Lakshay Kumar Ganda for the Inter IIT Sports Meet chess tournament. It combines engine evaluation with estimates of how a human opponent is likely to respond, so that opening preparation can focus on realistic lines rather than only optimal play.

I used the original private version for my Board 1 tournament preparation, finishing 5/6. This is a generalized, privacy-preserving public edition; it does not include tournament opponents' games, names, accounts, trained coefficients or private repository history.

## What it does

- **Human move prediction:** Maia-3 supplies an Elo-conditioned probability distribution over legal moves.
- **Opponent-conditioned preparation:** import a local PGN archive; a recency- and time-control-weighted empirical opening book and conditional move features adapt the prior to the archive.
- **Exploit search:** Stockfish evaluates plausible opponent replies and ranks practical candidate moves by expected gain relative to engine-optimal play, while penalizing the candidate's evaluation cost. It supports MultiPV, progressive analysis, cancellation and optional two-reply lookahead.
- **Practice workspace:** opening exploration, realistic or most-likely replies, blind training, engine coaching, annotated PGN variations, saved lines and missed-chance drills.
- **Training and evaluation:** an optional chronological split fits a regularized conditional move-choice correction; a separate benchmark compares the resulting hybrid with the Maia prior on held-out positions.

These are heuristic predictions, not guarantees of what someone will play. There are no claimed public-edition accuracy metrics.

## Setup

Prerequisites: Python 3.10+, Git, Node.js 20+, npm, and an installed Stockfish executable available on PATH. The 79M Maia model is used for custom profiles; first use may require a model download and more memory than the 5M baseline.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
npm install
npm run build:board
python simulator.py
```

On macOS, install Stockfish with `brew install stockfish`. On Windows, activate the virtual environment using `.venv\Scripts\activate` and put Stockfish on PATH. Open http://127.0.0.1:51175 if your browser does not open automatically.

The board assets are built locally from the pinned Chessground package rather than redistributing an unidentified compiled bundle. Maia downloads official model weights on first use. The program listens on loopback only; it is not designed for internet deployment.

## Train against a custom profile

1. Place PGNs you own or have permission to use in the ignored `local_data/` folder.
2. Use `profile-white.pgn` for games where the target played White (you practice Black), or `profile-black.pgn` for games where the target played Black (you practice White). Only include games in which the target played the chosen color. Set a `TimeClass` PGN header to classical, rapid or blitz if known; otherwise classical weighting is used.
3. Restart the server and choose a custom profile. With no archive it falls back to the Maia prior.

Optional chronological fitting for the Black profile:

```bash
python prepare_training.py
python train_profile.py
python evaluate_profile.py --limit 250
```

Use enough dated legal standard games for meaningful train/validation/holdout sets (the fitting script requires at least 20). The feature-only validation is a proxy; the separate benchmark uses the actual Maia hybrid. Dates, player headers and game archives are not published by this project; local profile outputs are ignored by Git.

## Responsible use

This project is for **pre-game training and post-game analysis only**. Never use it for engine assistance during an ongoing rated, tournament or competitive game. Respect the tournament's fair-play rules and applicable platform terms.

## License and credits

Original application code is licensed under **GNU AGPL-3.0-only**; see [LICENSE](LICENSE). External components retain their own licenses. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for source links, attribution and license details.

Independent project; not affiliated with or endorsed by Lichess, Chess.com, Stockfish, the Maia research team, or Inter IIT organizers.

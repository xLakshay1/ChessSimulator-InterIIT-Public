# How much can a few earlier games tell us?

I used the 100-game Lichess sample distributed with [chess.js 1.4.0](https://www.npmjs.com/package/chess.js/v/1.4.0). The script checks the file digest and keeps player names in memory only.

For each returning player with the same colour, I held out their last game by UTC start time. The sample covers a single date. Only the first 24 plies of each game enter the experiment. All earlier games receive equal weight. The 57 player-colour groups contribute 665 decisions. Both players in a game may qualify, and decisions within games are correlated.

| Model | Top 1 | Top 3 | Mean negative log probability ↓ |
|---|---:|---:|---:|
| Uniform over legal moves | 2.26% | 6.77% | 3.407 |
| + previous moves at this position | 12.93% | 17.44% | 3.190 |
| + move features | 24.06% | 40.90% | 3.114 |

**Where the gain comes from.** The full model gets 71 of 88 familiar positions right on the first try, versus 89 of 577 unfamiliar ones. Only the latter group tests generalisation beyond the opening book. Equal probabilities break ties alphabetically by UCI, so the uniform baseline's top choices are arbitrary. Log loss avoids that problem.

![Observed frequency against confidence in the top prediction](calibration.svg)

Each point pools forecasts in a ten percentage point bin. Larger markers represent more decisions. In the fullest bin for the adapted model, confidence averaged 4.1% but 15.1% of the 564 choices matched. The two highest occupied bins contain one example each. The model is underconfident on much of this sample. A predicted probability should be treated cautiously when ranking lines.

The uniform baseline is deliberately weak. This test cannot establish that personalisation beats Maia, or predict the outcome of an over-the-board game. [All bins and splits](public-results.json).

## Reproduce

From the repository root, with the demo dependencies installed, run the following in a POSIX shell. The npm archive is only used to extract the game records.

```sh
mkdir -p local_data
npm pack chess.js@1.4.0 --ignore-scripts --pack-destination local_data
tar -xOf local_data/chess.js-1.4.0.tgz package/benchmarks/benchmark.pgn > local_data/sample.pgn
python public_eval.py local_data/sample.pgn > local_data/check.json
diff docs/public-results.json local_data/check.json
python -m pip install matplotlib
python plot_calibration.py local_data/check.json local_data/check.svg
```

With the full requirements and access to Maia's checkpoint, run the same split with a fixed rating of 1800 for both sides.

```sh
python public_eval.py local_data/sample.pgn --maia > local_data/maia.json
python plot_calibration.py local_data/maia.json local_data/maia.svg
```

## A preparation miss

I had Black in my last round. After 1.e4 c5 I'd spent my time on 2.Nc3. My opponent played 2.Nf3 and I was already out of my preparation. I lost that game. I don't have a saved pre-game probability for the move, so I can't attribute the miss to the model. I can identify the preparation mistake. I needed a fallback against the other main line before spending more time on the branch I expected.

# Model and evaluation methodology

## Scope

The original implementation was a tournament preparation tool. The public edition generalizes the workflow, not the six original opponent profiles. It should not be expected to reproduce the same move probabilities out of the box.

## Conditional policy

1. **Prior:** Maia-3 logits are restricted to legal moves and softmax-normalized at the supplied Elo. The lightweight demo substitutes a uniform legal-move prior.
2. **Archive:** Positions are keyed by EPD. Each distinct position is counted at most once per game. In the empirical model, classical/rapid/blitz/daily games have weights 1.5/1/0.25/0.15; unknown time classes have weight 0.1. These weights decay by half for every 365 days relative to the most recent game in the training archive. The model supports locally supplied OTB weighting internally, but PGN import uses the local source category.
3. **Feature correction:** For each feature, compare the weighted count among played moves with expected exposure under uniform choice among all legal moves, with additive smoothing of 10. The log ratio is multiplied by 0.12, summed over the candidate's features and clipped to [-1,1]. The empirical policy then adds these log corrections to the log prior and normalizes.
4. **Repertoire:** Blend the corrected prior with the weighted empirical counts in the current position using a prior strength of 4. If the position is unseen, the blend reduces to the feature-adjusted prior.
5. **Optional conditional logit:** Fit separate sparse conditional-choice models to the target Black moves and their White opponents' moves. Each fit minimizes time-weighted cross-entropy over legal choices plus an L2 penalty. Subtract the reference coefficients from the target coefficients; clip the scaled difference at inference to [-2,2]. The validation set selects strength and book prior from a fixed grid. Holdout coefficients and metrics are frozen before an all-game production refit.

The opposing-color reference is only a proxy population, not a representative sample of all chess players. Feature corrections are heuristic and not guaranteed to improve forecasts for every player.

## Practical exploitation

All scores in the objective are centipawns from the trainee's perspective. For each candidate, the search:

- Computes an engine baseline for the position after the candidate.
- Rejects candidates costing more than 125 cp or losing a forced win.
- Evaluates up to five likely opponent replies, stopping at 90% covered probability if reached.
- Sums predicted reply probability times improvement over the candidate's minimax baseline, clipped to [0,1000] cp.
- Subtracts the candidate's loss relative to the best engine move.
- Optionally estimates the additional gain from a second opponent response along the engine's continuation for up to two primary replies and three secondary replies.

A quick search supplies provisional arrows while a deeper search identifies and verifies candidates. The final score is an estimate based on bounded searches and unexamined probability mass is assigned zero gain. Finite engine depth and clipping mean the computed value is not necessarily a mathematical lower bound on the exact long-run expected evaluation.

## Evaluation protocol

### Public empirical ablation

`benchmark_profiles.py` splits whole games chronologically (first 70% train, last 30% holdout). It builds the archive only from training games, with no updates during holdout. For each target move it compares:

- fixed prior;
- prior blended with weighted opening counts;
- prior corrected with features, then blended with opening counts.

Metrics: top-1 and top-3 exact move hit rates, and average negative log probability of the observed move. Ties are broken deterministically by UCI move string. Seen/unseen reports are separated by whether the training archive contains that position. The script can use a real, user-provided PGN and Maia prior; the included report instead uses uniform probabilities and 200 seeded generated games (seed 17). The generator deliberately weights simple positional features to create a stable artificial tendency. The test demonstrates pipeline behavior, not generalization to authentic human games. No raw opponent archives are shared.

### Trained conditional model

`train_profile.py` uses a 70/15/15 chronological partition, fitting features on train and selecting parameters on validation. Its internal held-out proxy uses the feature-level reference rather than Maia. `evaluate_profile.py` separately evaluates the frozen coefficients on held-out positions with Maia-3 and compares them with the neural prior and the earlier opening-book blend. It never uses the all-game refit when scoring the holdout. Users must use the same archive when evaluating.

## Known limitations

- Private tournament data are not available for independent reproduction, and no private opponent-specific accuracy numbers are reported.
- Elo estimates, the empirical weighting scheme, finite search depth and a player's repertoire can all be imperfect or change over time.
- The default public profile is not calibrated on a population of real players.
- Conditional-logit training requires substantially more data than the minimum accepted by the script.
- The neural engine uses the pinned upstream inference interface; heavyweight model downloads and performance depend on the user's machine.
- Engine centipawns are not a probability of winning and the exploitation objective is not a guarantee of stronger tournament results.

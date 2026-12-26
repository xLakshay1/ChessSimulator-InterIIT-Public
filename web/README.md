# Browser rehearsal board

Run from the root of a clean checkout with Node 24 and Python 3.12.

```sh
npm ci
npm run build:board
npm ci --prefix web --ignore-scripts
python web/build.py
python -m http.server 8080 --directory site
```

Open http://localhost:8080/. Before redistribution include the matching Stockfish source archive as in [the deployment workflow](../.github/workflows/pages.yml). See the [third-party notices](../THIRD_PARTY_NOTICES.md).

The build uses the local practice page, styles and move tree. A browser adapter supplies chess.js rules and a single-threaded Stockfish worker. The [profile generator](../export_openings.py) runs Maia-3 5M at 1800 on generated repertoires. Run the Opening profiles workflow to regenerate the JSON, then review the artifact before replacing profiles.json.

Practice plays the highest-probability reply on covered lines. Choose another reply in Opponent or Compare profiles. Outside the sample the engine replies at depth 10. PGN import reads the main line.

The green ranking scores the three most probable replies per profile at depth up to 12. Unscored replies get zero gain. It subtracts the estimated engine cost and filters moves costing over 125 centipawns or failing the mate check. It omits the server’s deeper second-response search.

Compare profiles interpolates each candidate’s two net scores and finds the best eligible candidate between successive intersections. The switch point measures sensitivity to a mixture of the two reply policies, including their limited coverage. It is neither a confidence level nor an estimated probability of winning.

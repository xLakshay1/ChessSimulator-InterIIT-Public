# Third-party notices

Original application copyright © 2026 Lakshay Kumar Ganda, AGPL-3.0-only. This license does not relicense dependencies, upstream model weights, or externally sourced game data.

| Component | Upstream source | License / notice |
| --- | --- | --- |
| Chessground | https://github.com/lichess-org/chessground | GPL-3.0-or-later. Board JS and CSS are generated locally from @lichess-org/chessground 10.5.0 using build-board.mjs, including its upstream source and license. |
| python-chess | https://github.com/niklasf/python-chess | GPL-3.0-or-later; install from Python package registry. |
| Stockfish | https://github.com/official-stockfish/Stockfish | GPL-3.0; the local application uses an external UCI executable. |
| Stockfish.js | https://github.com/nmrugg/stockfish.js | The browser build serves 17.1 Lite single-threaded, GPL-3.0, with [source](https://xlakshay1.github.io/ChessSimulator-InterIIT-Public/stockfish-source.zip), [authors](https://xlakshay1.github.io/ChessSimulator-InterIIT-Public/authors.txt) and [license](https://xlakshay1.github.io/ChessSimulator-InterIIT-Public/stockfish-license.txt). |
| chess.js | https://github.com/jhlywa/chess.js | 1.4.0, [BSD-2-Clause](https://xlakshay1.github.io/ChessSimulator-InterIIT-Public/chess-license.txt). |
| Maia-3 | https://github.com/CSSLab/maia3 | AGPL-3.0; official inference implementation. Model weights are downloaded separately; see their model cards for terms. |
| PyTorch | https://github.com/pytorch/pytorch | BSD-style license |
| NumPy | https://github.com/numpy/numpy | BSD-3-Clause |
| SciPy | https://github.com/scipy/scipy | BSD-3-Clause |
| esbuild | https://github.com/evanw/esbuild | MIT |

Chessground's corresponding source is the pinned upstream package (including TypeScript source) and [upstream repository](https://github.com/lichess-org/chessground); the build script and all local JavaScript are provided. If you redistribute built assets or the application, retain the appropriate license and attribution notices and provide corresponding source as required.

Maia-3 citation (as requested by its authors): Daniel Monroe, George Eilender, Philip Chalmers, Zhenwei Tang and Ashton Anderson, *Chessformer: A Unified Architecture for Chess Modeling* (2026), https://openreview.net/forum?id=2ltBRzEHyd.

Lichess database exports are CC0: https://database.lichess.org/. Chess.com public API usage conditions: https://support.chess.com/en/articles/9650547-what-is-the-pubapi-and-how-do-i-use-it. No third-party game archive or standalone board assets are committed. The local board build obtains assets from Chessground. The workspace screenshot depicts the Cburnett piece set by Colin M.L. Burnett (GPL-2.0-or-later), rendered from the upstream package; see https://github.com/lichess-org/lila/blob/master/COPYING.md and https://github.com/lichess-org/lila/tree/master/public/piece/cburnett for the artwork and attribution. Users are responsible for using game data appropriately.

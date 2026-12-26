"""Draw a reliability plot from a public_eval.py report."""

import json
import sys
import matplotlib.pyplot as plt

plt.rcParams["svg.fonttype"] = "none"

report = json.load(open(sys.argv[1], encoding="utf8"))
fig, ax = plt.subplots(figsize=(7.2, 4.3), layout="constrained")
ax.plot([0, 1], [0, 1], "--", color="#999999", label="Perfect calibration")
for name, colour, marker in zip(
    ("baseline", "book", "full"), ("#7855ad", "#dc7226", "#007765"), ("s", "^", "o")
):
    bins = report["methods"][name]["calibration"]
    ax.scatter(
        [b["predicted"] for b in bins],
        [b["observed"] for b in bins],
        s=[30 + b["n"] ** 0.75 for b in bins],
        label=name,
        marker=marker,
        color=colour,
        alpha=0.75,
        edgecolors="white",
    )
ax.set(
    xlabel="Mean confidence in first choice",
    ylabel="Fraction played",
    title="First-choice calibration  /  " + report["prior"] + " prior",
)
ax.spines[["top", "right"]].set_visible(False)
ax.legend(loc="lower right", frameon=False)
fig.savefig(sys.argv[2], dpi=155)

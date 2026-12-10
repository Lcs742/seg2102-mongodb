"""Plot isolated order-operation timings from the packaged analysis CSV.

From the package root, run: python analysis/plot_order_operations.py
Matplotlib is the only extra dependency. The CSV and image default to files
beside this script. Use --csv and --out to override those paths.
"""

import argparse
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator


OPERATIONS = {
    "get_order": "Get full order",
    "history10": "Latest 10 orders",
    "create_order": "Create order",
    "update_item": "Update one item",
}
SERIES = [
    ("E", "Embedded", "o", "#225E86", -0.14),
    ("R", "Referenced", "D", "#8F4619", 0.14),
]


def read_timings(path):
    """Select single-operation evaluation runs, excluding mixed workload rows."""
    rows = {}
    with path.open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            if (row["phase"], row["orders"], row["operation"]) != ("evaluation", "10000", "all"):
                continue
            op, model = row["workload"], row["layout"]
            if op not in OPERATIONS or model not in ("E", "R"):
                continue
            key = (op, model)
            if key in rows:
                raise ValueError(f"Duplicate evaluation summary for {op}, {model}")
            low, average, high = (float(row[field]) for field in
                                  ("min_run_mean_ms", "mean_ms", "max_run_mean_ms"))
            if not 0 <= low <= average <= high:
                raise ValueError(f"Invalid run-mean range for {op}, {model}")
            rows[key] = (low, average, high)

    for op in OPERATIONS:
        for model in ("E", "R"):
            if (op, model) not in rows:
                raise ValueError(f"Missing 10,000-order evaluation summary for {op}, {model}")
    return rows


def plot(rows, output):
    fig, ax = plt.subplots(figsize=(3.42, 2.15))
    fig.subplots_adjust(left=0.28, right=0.97, bottom=0.23, top=0.84)
    for model, label, marker, color, offset in SERIES:
        timings = [rows[op, model] for op in OPERATIONS]
        means = [average for low, average, high in timings]
        left_errors = [average - low for low, average, high in timings]
        right_errors = [high - average for low, average, high in timings]
        y = [i + offset for i in range(len(OPERATIONS))]
        ax.errorbar(
            means, y, xerr=[left_errors, right_errors], fmt=marker,
            ms=3.6, lw=0.9, capsize=2, capthick=0.8,
            color=color, ecolor=color, label=label, zorder=3,
        )

    ax.set_ylim(3.45, -0.48)
    ax.set_xlim(0, 4)
    ax.set_yticks(range(len(OPERATIONS)), labels=list(OPERATIONS.values()))
    ax.set_xlabel("Mean response time (ms)", fontsize=8, labelpad=3.5)
    ax.xaxis.set_major_locator(MultipleLocator(1))
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#dddddd", lw=0.6)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color("#595959")
    ax.spines["bottom"].set_linewidth(0.7)
    ax.tick_params(axis="y", labelsize=7.4, length=0, pad=3)
    ax.tick_params(axis="x", labelsize=7.3, length=2.5, width=0.65, pad=2.5)
    ax.legend(
        loc="lower center", bbox_to_anchor=(0.41, 1.035), ncol=2,
        fontsize=7.5, frameon=False, handlelength=1.2, columnspacing=1,
        handletextpad=0.35, borderaxespad=0,
    )
    fig.savefig(output, dpi=400, facecolor="white")
    plt.close(fig)


def main():
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=here / "latency_by_operation.csv")
    parser.add_argument("--out", type=Path, default=here / "operation.png")
    args = parser.parse_args()
    plot(read_timings(args.csv), args.out)


if __name__ == "__main__":
    main()

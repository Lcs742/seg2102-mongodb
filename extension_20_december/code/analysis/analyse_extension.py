"""Summarise the extension runs: a new calibration, a standard holdout, a drift holdout
and the concurrency study. Standard library only. Reads summary.json files; writes CSVs.

Usage (from the repository root):
  python analysis/analyse_extension.py --frozen FROZEN.json --holdout EVAL_DIR --drift DRIFT_DIR \
      --concurrency CONC_DIR --out analysis/extension
Any of --holdout, --drift and --concurrency may be left out.
"""
import argparse
import csv
import json
from pathlib import Path
import statistics

MODELS = ("embedded", "referenced", "hybrid_5", "hybrid_20", "hybrid_100")
SHORT = {"embedded": "E", "referenced": "R", "hybrid_5": "H5", "hybrid_20": "H20", "hybrid_100": "H100"}
MIXES = ("read_heavy", "balanced", "write_heavy")


def load(directory):
    d = Path(directory)
    meta = json.loads((d / "metadata.json").read_text())
    if meta.get("status") != "complete":
        raise SystemExit(f"{d} is not a complete run")
    return meta, json.loads((d / "summary.json").read_text())


def holdout(frozen, directory, label, out):
    meta, rows = load(directory)
    if meta["seed"] == frozen["calibration_seed"]:
        raise SystemExit("Holdout seed equals calibration seed")
    table = []
    print(f"\n{label.upper()} HOLDOUT  |  seed {meta['seed']}  |  item distribution {meta['item_distribution']}")
    print(f"{'Orders':>7} {'Mix':<12}{'Pick':<6}{'Fastest':<8}{'vs H20':>8}{'Gap':>7}  {'Pick<H20 runs':<14}{'Full p95/lim':<16}{'Hist p95/lim':<16}")
    for choice in frozen["choices"]:
        n, mix, pick = choice["dataset_orders"], choice["profile"], choice["tail_guarded_choice"]
        runs = {m: {r["run"]: r for r in rows if r["dataset_orders"] == n and r["workload"] == mix and r["model"] == m}
                for m in MODELS}
        if any(len(v) != meta["runs"] for v in runs.values()):
            raise SystemExit(f"Missing runs for {n} {mix}")
        mean = {m: statistics.mean(r["mean_ms"] for r in v.values()) for m, v in runs.items()}
        sd = {m: statistics.stdev(r["mean_ms"] for r in v.values()) for m, v in runs.items()}
        p95 = {m: {op: statistics.median(r["per_operation"][op]["p95_ms"] for r in v.values())
                   for op in ("get_order", "history10")} for m, v in runs.items()}
        best = min(MODELS, key=lambda m: mean[m])
        wins = sum(runs[pick][k]["mean_ms"] < runs["hybrid_20"][k]["mean_ms"] for k in runs[pick])
        lim = {op: 1.10 * p95["hybrid_20"][op] for op in p95[pick]}
        row = {"label": label, "orders": n, "mix": mix, "pick": SHORT[pick], "fastest": SHORT[best],
               "change_vs_H20_pct": round(100 * (mean[pick] / mean["hybrid_20"] - 1), 1),
               "gap_to_fastest_pct": round(100 * (mean[pick] / mean[best] - 1), 1),
               "pick_faster_than_H20_runs": f"{wins}/{meta['runs']}",
               "full_p95": round(p95[pick]["get_order"], 3), "full_limit": round(lim["get_order"], 3),
               "history_p95": round(p95[pick]["history10"], 3), "history_limit": round(lim["history10"], 3),
               **{f"mean_{SHORT[m]}": round(mean[m], 3) for m in MODELS},
               **{f"sd_{SHORT[m]}": round(sd[m], 3) for m in MODELS}}
        table.append(row)
        print(f"{n:>7,} {mix:<12}{row['pick']:<6}{row['fastest']:<8}{row['change_vs_H20_pct']:>+7.1f}%{row['gap_to_fastest_pct']:>6.1f}%  "
              f"{row['pick_faster_than_H20_runs']:<14}{row['full_p95']:.3f}/{row['full_limit']:.3f}    {row['history_p95']:.3f}/{row['history_limit']:.3f}")
    write(out / f"{label}_holdout.csv", table)


def concurrency(directory, out):
    meta, rows = load(directory)
    table = []
    print(f"\nCONCURRENCY  |  {meta['dataset_orders']:,} orders  |  {meta['runs']} runs  |  {meta['ops_per_client']} requests per client  |  {meta['cpu_count']} CPUs")
    print(f"{'Mix':<12}{'Clients':>8}  " + "".join(f"{SHORT[m]+' ops/s':>12}" for m in MODELS))
    for mix in meta["workloads"]:
        for c in meta["clients"]:
            row = {"mix": mix, "clients": c}
            for m in meta["models"]:
                sel = [r for r in rows if r["workload"] == mix and r["clients"] == c and r["model"] == m]
                if len(sel) != meta["runs"]:
                    raise SystemExit(f"Missing runs for {mix} {c} {m}")
                tp = [r["throughput_ops_s"] for r in sel]
                row[f"ops_s_{SHORT[m]}"] = round(statistics.mean(tp))
                row[f"ops_s_sd_{SHORT[m]}"] = round(statistics.stdev(tp)) if len(tp) > 1 else 0
                row[f"mean_ms_{SHORT[m]}"] = round(statistics.mean(r["mean_ms"] for r in sel), 3)
                row[f"p95_ms_{SHORT[m]}"] = round(statistics.median(r["p95_ms"] for r in sel), 3)
            table.append(row)
            print(f"{mix:<12}{c:>8}  " + "".join(f"{row.get('ops_s_'+SHORT[m], ''):>12}" for m in MODELS))
    write(out / "concurrency.csv", table)
    print("Full means, p95s and standard deviations are in concurrency.csv.")


def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--frozen")
    p.add_argument("--holdout")
    p.add_argument("--drift")
    p.add_argument("--concurrency")
    p.add_argument("--out", default="analysis/extension")
    a = p.parse_args()
    out = Path(a.out)
    if a.holdout or a.drift:
        if not a.frozen:
            raise SystemExit("--frozen is required with --holdout or --drift")
        frozen = json.loads(Path(a.frozen).read_text())
        if a.holdout:
            holdout(frozen, a.holdout, "standard", out)
        if a.drift:
            holdout(frozen, a.drift, "drift", out)
    if a.concurrency:
        concurrency(a.concurrency, out)
    print(f"\nCSV files written to {out}")


if __name__ == "__main__":
    main()

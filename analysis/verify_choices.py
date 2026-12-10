"""Independently verify the report's six layout comparisons from recorded operation times.

Run with Python 3.10 or newer. Optional: --results PATH points to the parent
of the phase directories and the two selection JSON files. No DB connection.
"""
import argparse
import csv
import hashlib
import json
import math
from datetime import datetime
from itertools import groupby, product
from pathlib import Path
from statistics import mean, median, quantiles

CANDIDATES = ("embedded", "referenced", "hybrid_5", "hybrid_20", "hybrid_100")
OPERATIONS = ("get_order", "history10", "create_order", "update_item")
READS = OPERATIONS[:2]
COUNTS = {"read_heavy": (900, 900, 100, 100), "balanced": (600, 400, 500, 500),
          "write_heavy": (200, 200, 800, 800)}
CASES = tuple(product((1000, 10000), COUNTS))
REPEATS = range(1, 6)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check(condition, message):
    if not condition:
        raise ValueError(message)


def close(actual, expected, label):
    if not math.isclose(actual, expected, rel_tol=1e-9, abs_tol=1e-9):
        raise ValueError(f"{label}: computed {actual}, recorded {expected}")


def key(row):
    return int(row["dataset_orders"]), row["workload"], row["model"], int(row["run"])


def metrics(values):
    # The inclusive percentile interpolates between adjacent sorted observations.
    return mean(values), quantiles(values, n=100, method="inclusive")[94]


def phase_directory(results, phase):
    completed = [p for p in results.glob(f"*_{phase}") if (p / "metadata.json").is_file()
                 and read(p / "metadata.json")["status"] == "complete"]
    check(len(completed) == 1, f"Expected one completed {phase} run under {results}")
    return completed[0]


def recompute(directory, phase, seed):
    meta = read(directory / "metadata.json")
    check((meta["phase"], meta["seed"], meta["runs"], meta["samples_per_case"]) ==
          (phase, seed, 5, 2000), f"{phase}: unexpected study settings")
    check(sorted(meta["dataset_sizes"]) == [1000, 10000], f"{phase}: unexpected sizes")
    expected = {(s, p, m, r) for (s, p), m, r in product(CASES, CANDIDATES, REPEATS)}
    published_rows = [r for r in read(directory / "summary.json") if r["workload"] in COUNTS]
    published = {key(r): r for r in published_rows}
    check(set(published) == expected and len(published_rows) == len(expected),
          f"{phase}: missing, extra or duplicate mixed summary")
    computed = {}
    with (directory / "samples.csv").open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for group, rows in groupby((r for r in reader if r["workload"] in COUNTS), key):
            check(group in expected and group not in computed, f"{phase}: invalid run {group}")
            saved = published[group]
            by_operation = {op: [] for op in OPERATIONS}
            mixed = []
            for i, row in enumerate(rows):
                label = f"{phase} {group} sample {i}"
                check(row["phase"] == phase and int(row["seed"]) == seed and
                      int(row["sample"]) == i, f"{label}: unexpected phase, seed or sample index")
                latency = float(row["latency_ms"])
                check(math.isfinite(latency) and latency >= 0, f"{label}: invalid latency")
                by_operation[row["operation"]].append(latency)
                mixed.append(latency)
            check(tuple(map(len, by_operation.values())) == COUNTS[group[1]],
                  f"{phase} {group}: unexpected mixed-operation counts")
            run_metrics = {}
            for label, values in (("mixed", mixed), *by_operation.items()):
                reference = saved if label == "mixed" else saved["per_operation"][label]
                check(len(values) == reference["n"], f"{phase} {group} {label}: sample count")
                avg, p95 = metrics(values)
                close(avg, reference["mean_ms"], f"{phase} {group} {label} mean")
                close(p95, reference["p95_ms"], f"{phase} {group} {label} p95")
                run_metrics[label] = (avg, p95)
            computed[group] = run_metrics
    check(set(computed) == expected, f"{phase}: incomplete mixed sample coverage")
    return meta, computed


def candidate_estimates(computed, size, profile):
    estimates = {}
    for model in CANDIDATES:
        runs = [computed[size, profile, model, n] for n in REPEATS]
        estimates[model] = {
            "mean_ms": mean(r["mixed"][0] for r in runs),
            "mixed_p95_by_run": [r["mixed"][1] for r in runs],
            "read_p95": {op: median(r[op][1] for r in runs) for op in READS},
        }
    return estimates


def case_map(rows):
    mapped = {(r["dataset_orders"], r["profile"]): r for r in rows}
    check(len(rows) == len(CASES) and set(mapped) == set(CASES),
          "Expected each of the six size/profile pairs exactly once")
    return mapped


def verify_case(case, calibration, evaluation, frozen, outcome):
    label = f"{case[0]} {case[1]}"
    cal = candidate_estimates(calibration, *case)
    held = candidate_estimates(evaluation, *case)
    limits = {op: 1.10 * cal["hybrid_20"]["read_p95"][op] for op in READS}
    eligible = [m for m in CANDIDATES if all(cal[m]["read_p95"][o] <= limits[o] for o in READS)]
    check(eligible == frozen["eligible_candidates"] and "hybrid_20" in eligible, label + " eligibility")
    for op in READS:
        close(limits[op], frozen["read_p95_limits_ms"][op + "_p95_ms"], label + " guard " + op)
    check(set(frozen["calibration_estimates"]) == set(CANDIDATES) and
          set(outcome["candidate_measurements"]) == set(CANDIDATES), label + " candidate coverage")
    for m in CANDIDATES:
        c = frozen["calibration_estimates"][m]
        e = outcome["candidate_measurements"][m]
        close(cal[m]["mean_ms"], c["mean_ms"], label + " calibration mean " + m)
        close(held[m]["mean_ms"], e["mean_of_run_means_ms"], label + " evaluation mean " + m)
        check(len(e["run_mixed_p95_ms"]) == len(REPEATS), label + " evaluation repetitions")
        for measured, recorded in zip(held[m]["mixed_p95_by_run"], e["run_mixed_p95_ms"]):
            close(measured, recorded, label + " evaluation mixed p95 " + m)
        for op in READS:
            close(cal[m]["read_p95"][op], c[op + "_p95_ms"], label + " calibration read p95 " + m)
            close(held[m]["read_p95"][op], e["median_read_p95_ms"][op], label + " evaluation read p95 " + m)
    # The frozen selector breaks exact ties alphabetically; the evaluation
    # comparator uses the fixed candidate order in the original protocol.
    best = min(CANDIDATES, key=lambda m: held[m]["mean_ms"])
    check(best == outcome["hindsight_best_observed_candidate"], label + " evaluation best")
    for method, pool in (("tail_guarded_choice", eligible), ("mean_only_choice", CANDIDATES)):
        selection = min(pool, key=lambda m: (cal[m]["mean_ms"], m))
        recorded = outcome["methods"][method]
        check(selection == frozen[method] == recorded["selected"], label + " " + method)
        value = held[selection]
        gap = 100 * (value["mean_ms"] / held[best]["mean_ms"] - 1)
        close(gap, recorded["empirical_candidate_gap_percent"], label + " gap")
        close(value["mean_ms"], recorded["observed"]["mean_of_run_means_ms"], label + " selected mean")
        frozen_breaches = [o for o in READS if value["read_p95"][o] > limits[o]]
        relative_breaches = [o for o in READS if value["read_p95"][o] > 1.10 * held["hybrid_20"]["read_p95"][o]]
        check(frozen_breaches == recorded["violations_of_frozen_calibration_limits"] and
              relative_breaches == recorded["holdout_relative_H20_tolerance_violations"],
              label + " read tolerance indicators")
        change = 100 * (value["mean_ms"] / held["hybrid_20"]["mean_ms"] - 1)
        print(f"{label} {method}: {selection}; best={best}; gap={gap:.3f}%; "
              f"vs H20={change:+.3f}%; over frozen={frozen_breaches}; over holdout H20={relative_breaches}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, help="override the results directory")
    args = parser.parse_args()
    kit = Path(__file__).resolve().parents[1]
    archive = kit / "recorded_runs"
    results = args.results or (archive if archive.is_dir() else kit / "experiment" / "results")
    frozen = read(results / "frozen_selection.json")
    evaluation = read(results / "selection_evaluation.json")
    cal_dir = phase_directory(results, "calibration")
    eval_dir = phase_directory(results, "evaluation")
    meta_c, cal = recompute(cal_dir, "calibration", 7101)
    meta_e, held = recompute(eval_dir, "evaluation", 9203)
    check(frozen["status"] == "frozen_before_holdout" and
          evaluation["status"] == "evaluated_on_actual_holdout_sequences" and
          evaluation["allow_drift"] is False, "Unexpected saved selection/evaluation status")
    check(meta_c == frozen["calibration_metadata"], "Frozen calibration metadata changed")
    check(frozen["calibration_seed"] == meta_c["seed"] == evaluation["calibration_seed"] and
          meta_e["seed"] == evaluation["evaluation_seed"], "Frozen/evaluation seed mismatch")
    moments = [meta_c["created_utc"], meta_c["completed_utc"], frozen["frozen_utc"],
               meta_e["created_utc"], meta_e["completed_utc"]]
    times = [datetime.fromisoformat(s) for s in moments]
    check(all(t.tzinfo is not None for t in times) and all(a < b for a, b in zip(times, times[1:])),
          "Phase timestamps do not establish an independent post-freeze evaluation")
    check(hashlib.sha256((cal_dir / "summary.json").read_bytes()).hexdigest() ==
          frozen["calibration_summary_sha256"], "Frozen calibration summary checksum mismatch")
    fixed = case_map(frozen["choices"])
    reports = case_map(evaluation["results"])
    for case in CASES:
        verify_case(case, cal, held, fixed[case], reports[case])
    print("Verified 300 mixed runs from 600,000 timed operations across both phases.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError) as error:
        raise SystemExit(f"Verification failed: {error}")

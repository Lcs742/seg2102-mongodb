"""Recompute the SEG2102 report from archived evidence, using Python 3.10+.

Run python analysis/verify_report.py --section all from the package root.
The --section option changes the display only. All checks run on every call.
The program reads the saved database checks and storage snapshots offline.
It does not start MongoDB or perform fresh benchmark measurements.
"""

import argparse
import csv
import hashlib
import json
import math
import runpy
from collections import Counter, defaultdict
from itertools import groupby, product
from pathlib import Path
from statistics import mean, median, stdev

LAYOUTS = {"embedded": "E", "referenced": "R", "hybrid_5": "H5",
           "hybrid_20": "H20", "hybrid_100": "H100"}
OPS = ("get_order", "history10", "create_order", "update_item")
MIXES = {"read_heavy": (900, 900, 100, 100), "balanced": (600, 400, 500, 500),
         "write_heavy": (200, 200, 800, 800)}
PILOT_MIXES = {"read_heavy": (14, 14, 1, 1), "balanced": (9, 6, 8, 7),
               "write_heavy": (3, 3, 12, 12)}
SIZES = (1000, 10000)
PHASES = {"pilot": (7101, (100,), 2, 30), "calibration": (7101, SIZES, 5, 2000),
          "evaluation": (9203, SIZES, 5, 2000)}
BANDS = {"small": (1, 8), "medium": (50, 200), "large": (500, 1000)}

# Regression targets transcribed from the expanded report. They serve only as
# comparisons. Console values always come from the archived measurement files.
# Each row corresponds to one size/mix pair, in the order in SIZES and MIXES.
# Table II: pick, fastest, change vs H20 (%), gap to fastest (%).
CHOICES = [
    ("E", "E", -30.4, 0.0), ("E", "H20", 8.5, 8.5), ("E", "H20", 5.6, 5.6),
    ("E", "E", -17.5, 0.0), ("H100", "E", 4.8, 5.4), ("H100", "E", 10.7, 14.1),
]
# Table III: mean time (ms) in E, R, H5, H20, H100 order.
MIXED_MEANS = [
    (0.699, 1.351, 1.355, 1.004, 0.985), (1.505, 1.913, 1.785, 1.387, 1.512),
    (1.982, 2.143, 2.184, 1.877, 2.068), (0.876, 1.522, 1.218, 1.062, 1.122),
    (1.504, 1.910, 1.853, 1.513, 1.585), (1.819, 2.207, 2.130, 1.874, 2.075),
]
# Table IV: full-order p95, its limit, history p95, its limit (ms).
READ_LIMITS = [
    (0.749, 1.413, 1.160, 4.225), (1.135, 1.359, 1.636, 4.146),
    (0.911, 1.517, 1.665, 4.956), (0.820, 1.266, 1.301, 3.838),
    (1.219, 1.304, 3.807, 3.955), (1.301, 1.147, 3.851, 3.822),
]
# Table V: starting orders, full-order reads, single-item updates, per layout.
ORDER_SIZES = {"small": (9500, 9453, 2611), "medium": (400, 437, 2974),
               "large": (100, 110, 4415)}
# Table VI: logical MiB, allocated collection KiB, index KiB.
STORAGE = {"E": (19.62, 4, 8), "R": (23.56, 3784, 7748), "H5": (23.45, 2876, 7744),
           "H20": (22.87, 3352, 5456), "H100": (22.60, 1300, 3644)}
ISOLATED_MEANS = {"E": (0.317, 0.687, 1.782, 2.813), "R": (0.718, 1.949, 2.651, 2.086)}


def equal(actual, expected, label):
    if actual != expected:
        raise ValueError(f"{label}: found {actual!r}, expected {expected!r}")


def close(actual, expected, label):
    if not math.isclose(actual, float(expected), abs_tol=1e-9, rel_tol=1e-9):
        raise ValueError(f"{label}: computed {actual}, recorded {expected}")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def index(rows, fields):
    result = {}
    for row in rows:
        key = tuple(row[field] for field in fields)
        if key in result:
            raise ValueError(f"Duplicate key {key}")
        result[key] = row
    return result


def csv_index(path, *fields):
    with path.open(encoding="utf-8-sig", newline="") as source:
        return index(csv.DictReader(source), fields)


def metrics(values, recorded, label):
    ordered = sorted(values)
    position = (len(ordered) - 1) * 0.95
    low, high = math.floor(position), math.ceil(position)
    p95 = ordered[low] + (ordered[high] - ordered[low]) * (position - low)
    result = {"n": len(values), "mean_ms": mean(values),
              "median_ms": median(ordered), "p95_ms": p95}
    for field, actual in result.items():
        close(actual, recorded[field], f"{label} {field}")
    return result


def sample_key(row):
    return int(row["dataset_orders"]), row["workload"], row["model"], int(row["run"])


def read_run(rows, label, phase, seed, workload, count):
    by_op = defaultdict(list)
    all_values = []
    sizes = defaultdict(list)
    slow = []
    for i, row in enumerate(rows):
        if (row["phase"], int(row["seed"]), int(row["sample"])) != (phase, seed, i):
            raise ValueError(f"{label} sample {i}: phase, seed or sequence differs")
        op = row["operation"]
        value = float(row["latency_ms"])
        if not math.isfinite(value) or value < 0 or op not in OPS:
            raise ValueError(f"{label} sample {i}: invalid time or operation")
        band = row["order_size_class"]
        if op == "history10":
            if band != "not_applicable" or row["order_item_count"]:
                raise ValueError(f"{label} sample {i}: unexpected history size")
        else:
            low, high = BANDS[band]
            if not low <= int(row["order_item_count"]) <= high:
                raise ValueError(f"{label} sample {i}: invalid item count for {band}")
        all_values.append(value)
        by_op[op].append(value)
        if workload in ("get_order", "update_item"):
            sizes[band].append(value)
        if value >= 1000:
            slow.append((i, band, value))
    equal(len(all_values), count, label + " sample count")
    if workload in MIXES:
        counts = PILOT_MIXES if phase == "pilot" else MIXES
        equal(tuple(len(by_op[op]) for op in OPS), counts[workload], label + " operation mix")
    else:
        equal(set(by_op), {workload}, label + " operation")
    return all_values, by_op, sizes, slow


def check_timings(directory, phase, latency_csv, size_samples, slow_updates):
    seed, sizes, repeats, count = PHASES[phase]
    workloads = (*OPS, *MIXES)
    expected = set(product(sizes, workloads, LAYOUTS, range(1, repeats + 1)))
    summaries = index(read(directory / "summary.json"), ("dataset_orders", "workload", "model", "run"))
    equal(len(summaries), len(expected), phase + " summary coverage")
    groups = defaultdict(list)
    total = 0
    with (directory / "samples.csv").open(encoding="utf-8", newline="") as source:
        for key, rows in groupby(csv.DictReader(source), sample_key):
            if key not in expected:
                raise ValueError(f"{phase}: unexpected or duplicate run {key}")
            expected.remove(key)
            n, workload, model, run = key
            code = LAYOUTS[model]
            label = f"{phase} {n} {workload} {code} run {run}"
            values, by_op, bands, slow = read_run(rows, label, phase, seed, workload, count)
            total += len(values)
            saved = summaries[key]
            equal(saved["operation_counts"], {op: len(v) for op, v in by_op.items()}, label + " counts")
            groups[n, workload, code, "all"].append((run, metrics(values, saved, label)))
            if workload in MIXES:
                for op, times in by_op.items():
                    part = metrics(times, saved["per_operation"][op], label + " " + op)
                    groups[n, workload, code, op].append((run, part))
            if phase == "evaluation" and n == 10000:
                for band, times in bands.items():
                    size_samples[code, workload, band].extend(times)
                if code == "H5" and workload == "update_item":
                    slow_updates.extend((run, *item) for item in slow)
    equal(len(expected), 0, phase + " missing runs")
    results = {}
    for key, runs in groups.items():
        n, workload, code, op = key
        archived = latency_csv.pop((phase, str(n), code, workload, op))
        measures = [values for run, values in sorted(runs)]
        means = [v["mean_ms"] for v in measures]
        stats = {"runs": len(runs), "timed": sum(v["n"] for v in measures),
                 "mean_ms": mean(means), "sd_run_means_ms": stdev(means),
                 "min_run_mean_ms": min(means), "max_run_mean_ms": max(means),
                 "median_run_medians_ms": median(v["median_ms"] for v in measures),
                 "median_run_p95_ms": median(v["p95_ms"] for v in measures)}
        for field, actual in stats.items():
            close(actual, archived[field], f"{phase} {key} {field}")
        results[key] = (stats["mean_ms"], stats["median_run_p95_ms"], means)
    return total, results


def check_mixed(computed, archive):
    cal = computed["calibration"]
    ev = computed["evaluation"]
    frozen = index(read(archive / "frozen_selection.json")["choices"], ("dataset_orders", "profile"))
    output = ["MIXED REQUESTS  |  Tables II-IV  |  evaluation means (ms)",
              "Orders  Mix               E       R      H5     H20    H100   Pick  Best"]
    guards = []
    codes = list(LAYOUTS.values())
    for i, (n, workload) in enumerate(product(SIZES, MIXES)):
        case = f"{n} {workload}"
        limits = [1.10 * cal[n, workload, "H20", op][1] for op in OPS[:2]]
        eligible = [code for code in codes if all(cal[n, workload, code, op][1] <= limit
                                                    for op, limit in zip(OPS, limits))]
        trial = {code: cal[n, workload, code, "all"][0] for code in codes}
        chosen = min(eligible, key=trial.get)
        equal(chosen, min(trial, key=trial.get), case + " mean-only choice")
        equal(chosen, LAYOUTS[frozen[n, workload]["tail_guarded_choice"]], case + " frozen choice")
        means = {code: ev[n, workload, code, "all"][0] for code in codes}
        best = min(means, key=means.get)
        delta = 100 * (means[chosen] / means["H20"] - 1)
        gap = 100 * (means[chosen] / means[best] - 1)
        equal((chosen, best, round(delta, 1), round(gap, 1)), CHOICES[i], case + " Table II")
        equal(tuple(round(v, 3) for v in means.values()), MIXED_MEANS[i], case + " Table III")
        pairs = [(ev[n, workload, chosen, op][1], 1.10 * ev[n, workload, "H20", op][1])
                 for op in OPS[:2]]
        equal(tuple(round(v, 3) for pair in pairs for v in pair), READ_LIMITS[i], case + " Table IV")
        mix = workload.replace("_", "-")
        output.append(f"{n:>6,}  {mix:<11} " + "".join(f"{x:8.3f}" for x in means.values())
                      + f"   {chosen:>4}  {best:>4}")
        flag = "OVER" if any(actual > limit for actual, limit in pairs) else "met"
        guards.append(f"{n:>6,}  {mix:<11} " + "   ".join(f"{a:5.3f} / {b:5.3f}" for a, b in pairs)
                      + f"    {flag}")
        if (n, workload) == (10000, "balanced"):
            changes = [a - b for a, b in zip(ev[n, workload, chosen, "all"][2],
                                               ev[n, workload, "H20", "all"][2])]
            equal((sum(v < 0 for v in changes), round(min(changes), 3), round(max(changes), 3)),
                  (1, -0.016, 0.144), case + " paired differences")
            equal(tuple(round(v, 3) for v in limits), (1.120, 3.792), "frozen read limits")
    return output + ["", "Selected read p95 / fresh H20 limit (ms)  |  median of five run p95s",
                     "Orders  Mix          Full order       Latest ten      Limits", *guards,
                     "PASS  30 means, six choices and 12 read p95 comparisons verified."]


def check_operations(evaluation, samples, slow, starting, directory):
    lines = ["ISOLATED TASKS  |  10,000 evaluation orders  |  Figure 3 and Table V",
             "Task                    E mean   R mean    E p95    R p95  (ms)"]
    for i, op in enumerate(OPS):
        pair = [evaluation[10000, op, code, "all"] for code in ("E", "R")]
        for code, (avg, p95, runs) in zip(("E", "R"), pair):
            equal(round(avg, 3), ISOLATED_MEANS[code][i], f"{code} {op} mean")
        lines.append(f"{op:<22}" + "".join(f"{v:9.3f}" for v in
                                           (pair[0][0], pair[1][0], pair[0][1], pair[1][1])))
    lines.extend(["p95 is the median of five run p95s. Each layout ran 10,000 requests per task.",
                  "", "Items/order       Starting orders     Full-order reads    Item updates"])
    for band, (lo, hi) in BANDS.items():
        for code in LAYOUTS.values():
            counts = (starting[band], len(samples[code, "get_order", band]),
                      len(samples[code, "update_item", band]))
            equal(counts, ORDER_SIZES[band], f"Table V {code} {band}")
        lines.append(f"{lo:>3}-{hi:<5} {counts[0]:>21,} {counts[1]:>20,} {counts[2]:>15,}")
    large = [mean(samples[code, "update_item", "large"]) for code in ("E", "R")]
    equal(tuple(round(x, 3) for x in large), (3.387, 2.100), "large-order update means")
    equal([(run, i, band) for run, i, band, value in slow],
          [(4, i, "large") for i in range(1792, 1795)], "H5 consecutive slow updates")
    seconds = [round(value / 1000, 2) for run, i, band, value in slow]
    equal(seconds, [5.23, 1.41, 5.52], "H5 update seconds")
    runs = evaluation[10000, "update_item", "H5", "all"][2]
    others = runs[:3] + runs[4:]
    equal(tuple(round(v, 2) for v in (runs[3], min(others), max(others))),
          (14.21, 2.48, 3.07), "H5 run means")
    plan = read(directory / "plans_10000_referenced.json")
    counts = [plan[query]["executionStats"]["totalDocsExamined"]
              for query in ("history_headers", "history_items_batched")]
    equal(counts, [10, 53], "saved customer history query")
    lines.append(f"Large-order updates: E {large[0]:.3f} ms, R {large[1]:.3f} ms.")
    lines.append(f"H5 run 4: {', '.join(map(str, seconds))} s on consecutive updates.")
    lines.append("PASS  Isolated timings, size counts, slow updates and query plan verified.")
    return lines


def verify_validation(directory, n, saved):
    # Require every expected fixture once, including both sides of each cutoff.
    expected = {(None, "unauthenticated_read_denied", None)}
    for model in LAYOUTS:
        for name in ("all_loaded_orders_equivalent_to_source", "retrieval_functions_equivalent",
                     "duplicate_order_id", "read_role_insert_denied", "readWrite_valid_create_allowed"):
            expected.add((model, name, None))
        if model != "embedded":
            expected.add((model, "orphan_detected_by_explicit_audit", None))
        counts = [2]
        if model.startswith("hybrid_"):
            counts.append(int(model.split("_")[1]) + 1)
        for count in counts:
            expected.add((model, "invalid_quantity_and_atomic_creation", count))
            expected.add((model, "valid_create_and_item_update", count))
    error_codes = {"duplicate_order_id": 11000, "read_role_insert_denied": 13,
                   "unauthenticated_read_denied": 13, "invalid_quantity_and_atomic_creation": 121}
    rows = read(directory / f"validation_{n}.json")
    for row in rows:
        name = row["test"]
        key = (row.get("model"), name, row.get("item_count"))
        if key not in expected or row["passed"] is not True:
            raise ValueError(f"{directory.name} {n}: unexpected, repeated or failed test {key}")
        expected.remove(key)
        if name in error_codes:
            equal(row["observed_error_code"], error_codes[name], name)
        if name == "all_loaded_orders_equivalent_to_source":
            equal(row["orders"], n, name)
        if name == "retrieval_functions_equivalent":
            equal(row["query_checks"], 40, name)
        if name == "orphan_detected_by_explicit_audit":
            equal(row["database_rejected_orphan_automatically"], False, name)
    equal(len(expected), 0, f"{directory.name} {n} missing validations")
    equal((len(rows), 0), (int(saved["passed"]), int(saved["failed"])), "validation_counts.csv")
    return len(rows)


def check_storage(snapshots, n, repeats, model, external, recorded):
    fields = {"logical_data_bytes": "size", "allocated_collection_bytes": "storageSize",
              "index_bytes": "totalIndexSize"}
    measurements = defaultdict(list)
    for repeat in range(1, repeats + 1):
        snapshot = snapshots.pop((n, model, repeat))
        collections = snapshot["collections"]
        equal(collections["orders"]["count"], n, "order headers")
        equal(collections.get("order_items", {}).get("count", 0), external, "separate item count")
        for name, field in fields.items():
            value = sum(c[field] for c in collections.values())
            equal(value, snapshot[name], f"{model} {name} snapshot sum")
            measurements[name].append(value)
    for name, values in measurements.items():
        for prefix, metric in (("", median), ("min_", min), ("max_", max)):
            close(metric(values), recorded[prefix + name], f"{model} {prefix}{name}")
    return tuple(median(measurements[name]) / unit for name, unit in
                 zip(fields, (1024 ** 2, 1024, 1024)))


def check_database(root, directories, totals):
    analysis = root / "analysis"
    validations = csv_index(analysis / "validation_counts.csv", "phase", "orders")
    storage = csv_index(analysis / "storage_bytes.csv", "phase", "orders", "layout")
    model_path = root / "experiment" / "model.py"
    digest = hashlib.sha256(model_path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    for directory in directories.values():
        equal(digest, read(directory / "metadata.json")["source_sha256"]["model.py"], "generator hash")
    make_orders = runpy.run_path(str(model_path))["make_orders"]
    lines = ["ARCHIVED DATABASE EVIDENCE  |  Tables V-VI",
             "Phase            Timed requests     Passed checks"]
    output = ["", "10,000 evaluation orders  |  medians of five post-load snapshots",
              "Layout   Embedded   Separate   Logical MiB   Collection KiB   Index KiB"]
    passed = 0
    for phase, directory in directories.items():
        seed, sizes, repeats, count = PHASES[phase]
        snapshots = index(read(directory / "storage.json"), ("dataset_orders", "model", "run"))
        phase_passed = 0
        for n in sizes:
            phase_passed += verify_validation(directory, n, validations.pop((phase, str(n))))
            allocation = read(directory / f"allocation_{n}.json")
            lengths = [len(order["items"]) for order in make_orders(n, seed)]
            size_counts = {k: sum(lo <= v <= hi for v in lengths) for k, (lo, hi) in BANDS.items()}
            equal((len(lengths), sum(lengths), size_counts),
                  (allocation["orders"], allocation["total_items"], allocation["size_class_counts"]),
                  f"{phase} {n} regenerated orders")
            target = phase == "evaluation" and n == 10000
            if target:
                starting = size_counts
                total_items = sum(lengths)
                equal(total_items, 164439, "evaluation items")
            for model, code in LAYOUTS.items():
                cutoff = {"E": math.inf, "R": 0, "H5": 5, "H20": 20, "H100": 100}[code]
                separate = [v for v in lengths if v > cutoff]
                placement = {"embedded": n - len(separate), "referenced": len(separate)}
                equal(Counter(placement), Counter(allocation["models"][model]), f"{code} placement")
                values = check_storage(snapshots, n, repeats, model, sum(separate),
                                       storage.pop((phase, str(n), code)))
                if target:
                    equal((round(values[0], 2), *values[1:]), STORAGE[code], f"{code} Table VI")
                    if code in ("H20", "H100"):
                        equal(placement["embedded"], {"H20": 9500, "H100": 9646}[code], code)
                    output.append(f"{code:<6} {placement['embedded']:>10,} {len(separate):>10,}"
                                  f" {values[0]:>13.2f} {values[1]:>16,.0f} {values[2]:>11,.0f}")
        equal(len(snapshots), 0, f"{phase} unexpected storage snapshots")
        passed += phase_passed
        lines.append(f"{phase:<15} {totals[phase]:>15,} {phase_passed:>17,}")
    equal((passed, len(storage), len(validations)), (230, 0, 0), "archived checks or extra evidence")
    lines.append(f"{'Total':<15} {sum(totals.values()):>15,} {passed:>17,}")
    output.append(f"{total_items:,} starting items. Separate counts refer to orders.")
    output.append(f"PASS  {passed} recorded checks, regenerated placements and storage totals verified.")
    return lines + output, starting


def verify(root):
    archive = root / "recorded_runs"
    latency = csv_index(root / "analysis" / "latency_by_operation.csv",
                        "phase", "orders", "layout", "workload", "operation")
    totals, computed, directories = {}, {}, {}
    size_samples, slow = defaultdict(list), []
    for phase, settings in PHASES.items():
        candidates = [p for p in archive.glob("*_" + phase) if p.is_dir()]
        equal(len(candidates), 1, f"expected one {phase} directory under {archive}")
        directory = directories[phase] = candidates[0]
        meta = read(directory / "metadata.json")
        equal((meta["status"], meta["phase"], meta["seed"], tuple(meta["dataset_sizes"]),
               meta["runs"], meta["samples_per_case"]), ("complete", phase, *settings),
              phase + " protocol")
        totals[phase], computed[phase] = check_timings(directory, phase, latency, size_samples, slow)
    equal(len(latency), 0, "extra latency summary rows")
    equal(totals, {"pilot": 2100, "calibration": 700000, "evaluation": 700000}, "report counts")
    equal(totals, read(root / "analysis" / "report_numbers.json")["raw_sample_counts"], "phase totals")
    checks, starting = check_database(root, directories, totals)
    operations = check_operations(computed["evaluation"], size_samples, slow, starting,
                                  directories["evaluation"])
    mixed = check_mixed(computed, archive)
    return {"operations": operations, "mixed": mixed, "checks": checks}


def main():
    parser = argparse.ArgumentParser(description="Recompute SEG2102 tables and examples from saved files.")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1],
                        help="package directory containing recorded_runs, analysis and experiment")
    parser.add_argument("--section", choices=("all", "operations", "mixed", "checks"), default="all",
                        help="select the displayed figures; all evidence is checked")
    args = parser.parse_args()
    reports = verify(args.root)
    print("\n\n".join("\n".join(lines) for name, lines in reports.items()
                      if args.section in ("all", name)))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, TypeError, csv.Error, ZeroDivisionError) as error:
        raise SystemExit(f"Verification failed: {error}") from None

"""Compare frozen choices against measured holdout candidate runs."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import statistics

MODELS = ("embedded", "referenced", "hybrid_5", "hybrid_20", "hybrid_100")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("frozen_selection")
    p.add_argument("evaluation_directory")
    p.add_argument("--out", default="results/selection_evaluation.json")
    p.add_argument("--allow-drift", action="store_true")
    args = p.parse_args()
    frozen = json.loads(Path(args.frozen_selection).read_text())
    directory = Path(args.evaluation_directory)
    meta = json.loads((directory / "metadata.json").read_text())
    rows = json.loads((directory / "summary.json").read_text())
    calibration = frozen["calibration_metadata"]
    if meta["status"] != "complete" or meta["phase"] != "evaluation":
        raise ValueError("Complete held-out evaluation results are required")
    if meta["runs"] < 3:
        raise ValueError("At least three evaluation repeats are required; pilot/smoke data are insufficient")
    if meta["seed"] == frozen["calibration_seed"]:
        raise ValueError("Holdout seed must differ from calibration")
    if datetime.fromisoformat(meta["created_utc"]) <= datetime.fromisoformat(frozen["frozen_utc"]):
        raise ValueError("Freeze choices before starting this evaluation run")
    stable = ["mongodb", "pymongo", "update_sampling", "write_concern", "profiles", "samples_per_case", "warmup_operations"]
    if not args.allow_drift:
        stable.append("item_distribution")
    for field in stable:
        if meta[field] != calibration[field]:
            raise ValueError(f"Configuration changed: {field}")
    for filename in ("study.py", "model.py"):
        if meta["source_sha256"].get(filename) != calibration["source_sha256"].get(filename):
            raise ValueError(f"Benchmark code changed between calibration and evaluation: {filename}")
    reports = []
    for choice in frozen["choices"]:
        size, profile = choice["dataset_orders"], choice["profile"]
        measured = {}
        for model in MODELS:
            matches = [r for r in rows if r["dataset_orders"] == size and r["workload"] == profile and r["model"] == model]
            if len(matches) != meta["runs"]:
                raise ValueError("Missing held-out mixed candidate measurements")
            for row in matches:
                for op in ("get_order", "history10"):
                    if row["per_operation"].get(op, {}).get("n", 0) < frozen["minimum_read_samples_per_operation_per_run"]:
                        raise ValueError(f"Insufficient held-out {op} samples for {profile}")
            measured[model] = {"mean_of_run_means_ms": statistics.mean(r["mean_ms"] for r in matches),
                "run_mixed_p95_ms": [r["p95_ms"] for r in matches],
                "run_sequential_ops_s": [r["serial_client_ops_s"] for r in matches],
                "median_read_p95_ms": {op: statistics.median(r["per_operation"][op]["p95_ms"] for r in matches)
                                       for op in ("get_order", "history10")}}
        best = min(measured, key=lambda m: measured[m]["mean_of_run_means_ms"])
        method_results = {}
        for method in ("tail_guarded_choice", "mean_only_choice"):
            selected = choice[method]
            reference = measured["hybrid_20"]["median_read_p95_ms"]
            method_results[method] = {"selected": selected, "observed": measured[selected],
                "empirical_candidate_gap_percent": 100 * (measured[selected]["mean_of_run_means_ms"] / measured[best]["mean_of_run_means_ms"] - 1),
                "violations_of_frozen_calibration_limits": [op for op in reference
                    if measured[selected]["median_read_p95_ms"][op] > choice["read_p95_limits_ms"][op + "_p95_ms"]],
                "holdout_relative_H20_tolerance_violations": [op for op in reference
                    if measured[selected]["median_read_p95_ms"][op] > 1.10 * reference[op]]}
        reports.append({"dataset_orders": size, "profile": profile, "methods": method_results,
                        "hindsight_best_observed_candidate": best, "candidate_measurements": measured})
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"status": "evaluated_on_actual_holdout_sequences", "allow_drift": args.allow_drift,
        "calibration_seed": frozen["calibration_seed"], "evaluation_seed": meta["seed"],
        "interpretation": "Choices are fixed before evaluation. The empirical candidate gap uses observed candidate means, not a true optimality guarantee. No weighting of p95 or throughput is used.",
        "results": reports}, indent=2))
    print(f"Held-out selection evaluation saved to {output}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, FileNotFoundError) as exc:
        raise SystemExit(f"Evaluation stopped: {exc}")

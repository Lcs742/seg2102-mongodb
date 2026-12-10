"""Freeze calibration choices before creating the holdout evaluation run."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics
from model import select_candidate

MODELS = ("embedded", "referenced", "hybrid_5", "hybrid_20", "hybrid_100")
PROFILES = ("read_heavy", "balanced", "write_heavy")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("calibration_directory")
    parser.add_argument("--out", default="results/frozen_selection.json")
    parser.add_argument("--min-read-samples", type=int, default=200)
    args = parser.parse_args()
    if args.min_read_samples < 200:
        raise ValueError("At least 200 read samples per operation per run are required for this protocol")
    source, output = Path(args.calibration_directory), Path(args.out)
    if output.exists():
        raise ValueError("Refusing to overwrite frozen choices; use a new filename for a new study")
    meta = json.loads((source / "metadata.json").read_text())
    rows = json.loads((source / "summary.json").read_text())
    if meta["status"] != "complete" or meta["phase"] != "calibration":
        raise ValueError("Complete calibration results are required")
    if meta["runs"] < 3:
        raise ValueError("At least three repeats are required; pilot/smoke data are insufficient")
    selections = []
    for size in meta["dataset_sizes"]:
        for profile in PROFILES:
            estimates = {}
            for model in MODELS:
                values = [r for r in rows if r["dataset_orders"] == size and r["model"] == model and r["workload"] == profile]
                if len(values) != meta["runs"]:
                    raise ValueError("Missing actual mixed calibration runs; use --mixed")
                for row in values:
                    for op in ("get_order", "history10"):
                        if row["per_operation"].get(op, {}).get("n", 0) < args.min_read_samples:
                            raise ValueError(f"Insufficient {op} samples for {profile}; increase --samples, do not infer a missing p95")
                estimates[model] = {"mean_ms": statistics.mean(r["mean_ms"] for r in values),
                    "get_order_p95_ms": statistics.median(r["per_operation"]["get_order"]["p95_ms"] for r in values),
                    "history10_p95_ms": statistics.median(r["per_operation"]["history10"]["p95_ms"] for r in values)}
            guarded, eligible, limits = select_candidate(estimates, True, .10)
            mean_only, _, _ = select_candidate(estimates, False, .10)
            selections.append({"dataset_orders": size, "profile": profile,
                "tail_guarded_choice": guarded, "mean_only_choice": mean_only,
                "eligible_candidates": eligible, "tail_guard_feasible": bool(eligible),
                "fixed_H20_baseline_feasible": "hybrid_20" in eligible, "fallback_used": False,
                "read_p95_limits_ms": limits, "calibration_estimates": estimates})
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"status": "frozen_before_holdout", "frozen_utc": datetime.now(timezone.utc).isoformat(),
        "calibration_seed": meta["seed"], "calibration_metadata": meta,
        "calibration_summary_sha256": hashlib.sha256((source / "summary.json").read_bytes()).hexdigest(),
        "method": "Minimize mean of measured mixed-run means; guarded choice constrains each read operation's median-of-run-p95 to <=110% of fixed H20 calibration value.",
        "guard_is": "predeclared experimental tolerance, not a service-level agreement",
        "minimum_read_samples_per_operation_per_run": args.min_read_samples,
        "choices": selections}, indent=2))
    print(f"Frozen choices saved to {output}. Run evaluation now with a different seed.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, FileNotFoundError) as exc:
        raise SystemExit(f"Selection was not frozen: {exc}")

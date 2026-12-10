"""Verify a 100-order mixed pilot from its raw requests, protocol and recorded checks."""
import argparse
import csv
from hashlib import sha256
from itertools import groupby, product
from pathlib import Path
from statistics import mean, median

from verify_report import (LAYOUTS, OPS, MIXES, equal, metrics, read, read_run,
                           sample_key, verify_validation)


def main():
    base = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path,
                        help="Pilot directory. Defaults to the dated evidence copy.")
    args = parser.parse_args()
    directory = args.directory
    if directory is None:
        candidates = list((base / "evidence" / "live-pilot").glob("*_pilot"))
        equal(len(candidates), 1, "Expected one evidence pilot")
        directory = candidates[0]
    meta = read(directory / "metadata.json")
    equal((meta["status"],meta["phase"],meta["dataset_sizes"],meta["runs"],meta["samples_per_case"]),
          ("complete","pilot",[100],2,30), "pilot configuration")
    for name, digest in meta["source_sha256"].items():
        equal(sha256((base / "experiment" / name).read_bytes()).hexdigest(), digest, name)
    checks = verify_validation(directory, 100, {"passed":46, "failed":0})
    expected = set(product([100], (*OPS, *MIXES), LAYOUTS, (1,2)))
    saved = read(directory / "summary.json")
    lookup = {sample_key(r):r for r in saved}
    equal(len(saved), len(expected), "summary count")
    total = 0
    measured = {}
    with (directory / "samples.csv").open(encoding="utf-8",newline="") as stream:
        for key, rows in groupby(csv.DictReader(stream),sample_key):
            if key not in expected:
                raise ValueError(f"Unexpected or repeated case {key}")
            expected.remove(key)
            n, workload, model, run = key
            values, _, _, _ = read_run(rows, str(key), "pilot", meta["seed"], workload, 30)
            measured[key] = metrics(values,lookup[key],str(key))
            total += len(values)
    equal(len(expected), 0, "missing cases")
    equal(total, 2100, "sample count")
    print("MONGODB PILOT    100 orders    Separate from the report measurements")
    print("Run directory   ",directory.name)
    print("Completed UTC   ",meta["completed_utc"])
    print(f"MongoDB {meta['mongodb']}   PyMongo {meta['pymongo']}   {meta['replica_set']} @ {meta['database_host']}")
    print(f"Verified {len(meta['source_sha256'])} source hashes and {checks} database checks.")
    print(f"{len(measured)} cases x 30 requests = {total:,} timed requests across all workloads.")
    print()
    print("Balanced workload, two runs of 30 requests per layout")
    print("Layout             Run 1 mean   Run 2 mean   Overall mean   Median run p95")
    for name in LAYOUTS:
        a,b = [measured[100,"balanced",name,i] for i in [1,2]]
        avg = mean([a["mean_ms"],b["mean_ms"]])
        p95 = median([a["p95_ms"],b["p95_ms"]])
        print(f"{name:<17}{a['mean_ms']:>10.3f} ms{b['mean_ms']:>10.3f} ms{avg:>12.3f} ms{p95:>13.3f} ms")
    print("PASS  Pilot timings agree with the recorded summaries.")


if __name__ == "__main__":
    main()

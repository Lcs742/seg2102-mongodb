"""Concurrent-client extension of the SEG2102 study. Real MongoDB measurements only.

Each case reloads the same starting orders, runs a single-client warm-up, then starts
C client processes together. Each process opens its own MongoClient and runs its own
shuffled request sequence of the chosen mix. The script records every request's
latency and the wall time from the first request to the last.

It reuses the unchanged functions in study.py and model.py, so a layout reads and
writes orders exactly as in the original study.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import multiprocessing as mp
from pathlib import Path
import platform
import random
import sys
import time

import pymongo

from model import make_orders, profile_schedule, summarise
from study import (BASE, DATABASES, PROFILES, action_inputs, client_for, database,
                   execute, reset_and_load, save_json)

CLOCK = time.CLOCK_MONOTONIC  # one clock shared by all processes on Linux


def now_ns():
    return time.clock_gettime_ns(CLOCK)


def worker(model, ops, barrier, queue, index):
    """Run one client's sequence after all clients are ready. Sends results once."""
    try:
        with client_for() as client:
            db = database(client, model)
            client.admin.command("ping")  # open a connection before the start signal
            barrier.wait(timeout=120)
            start = now_ns()
            latencies = []
            for op, source, new in ops:
                t0 = now_ns()
                execute(db, model, op, source, new)
                latencies.append((op, (now_ns() - t0) / 1_000_000))
            queue.put({"worker": index, "start_ns": start, "end_ns": now_ns(), "latencies": latencies, "error": None})
    except Exception as exc:  # reported to the parent, which stops the study
        queue.put({"worker": index, "error": f"{type(exc).__name__}: {exc}"})


def client_sequences(orders, workload, clients, per_client, seed, first_id, args):
    sequences = []
    for w in range(clients):
        wseed = seed + 1000 * (w + 1)
        schedule = profile_schedule(PROFILES[workload], per_client, wseed + 20)
        start_id = first_id + w * per_client  # disjoint order IDs for each client's creates
        inputs = action_inputs(orders, per_client, wseed + 40, start_id, args.distribution, "items")
        sequences.append([(op, source, new) for op, (source, new) in zip(schedule, inputs)])
    return sequences


def run_case(model, orders, workload, clients, repeat, args, writer, ctx):
    n = len(orders)
    seed = args.seed + repeat * 1009 + clients * 101
    with client_for() as client:
        db = database(client, model)
        reset_and_load(db, model, orders)
        warm_schedule = profile_schedule(PROFILES[workload], args.warmup, seed + 10)
        warm_inputs = action_inputs(orders, args.warmup, seed + 30, n + 1, args.distribution, "items")
        for op, (source, new) in zip(warm_schedule, warm_inputs):
            execute(db, model, op, source, new)
        start_orders = db.orders.count_documents({})
    sequences = client_sequences(orders, workload, clients, args.ops_per_client, seed,
                                 n + args.warmup + 1, args)
    barrier, queue = ctx.Barrier(clients), ctx.Queue()
    procs = [ctx.Process(target=worker, args=(model, seq, barrier, queue, i))
             for i, seq in enumerate(sequences)]
    for p in procs:
        p.start()
    results = [queue.get(timeout=args.case_timeout) for _ in procs]
    for p in procs:
        p.join(timeout=60)
    errors = [r["error"] for r in results if r.get("error")]
    if errors:
        raise RuntimeError(f"{model} {workload} {clients} clients: {errors[0]}")
    creates = sum(op == "create_order" for seq in sequences for op, _, _ in seq)
    with client_for() as client:
        end_orders = database(client, model).orders.count_documents({})
    if end_orders != start_orders + creates:
        raise RuntimeError(f"Order count check failed: {end_orders} != {start_orders} + {creates}")
    wall_ms = (max(r["end_ns"] for r in results) - min(r["start_ns"] for r in results)) / 1_000_000
    values, per_op = [], {}
    rows = []
    for r in sorted(results, key=lambda r: r["worker"]):
        for i, (op, ms) in enumerate(r["latencies"]):
            values.append(ms)
            per_op.setdefault(op, []).append(ms)
            rows.append({"dataset_orders": n, "run": repeat, "model": model, "workload": workload,
                         "clients": clients, "worker": r["worker"], "sample": i,
                         "operation": op, "latency_ms": ms})
    writer.writerows(rows)
    return {"dataset_orders": n, "run": repeat, "model": model, "workload": workload,
            "clients": clients, "ops_per_client": args.ops_per_client, **summarise(values),
            "wall_ms": wall_ms, "throughput_ops_s": len(values) * 1000 / wall_ms,
            "order_count_check": {"before": start_orders, "created": creates, "after": end_orders, "passed": True},
            "per_operation": {op: summarise(x) for op, x in per_op.items()}}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed", type=int, default=9411)
    p.add_argument("--size", type=int, default=10000)
    p.add_argument("--clients", type=lambda x: [int(v) for v in x.split(",")], default=[1, 4, 16])
    p.add_argument("--workloads", type=lambda x: x.split(","), default=list(PROFILES))
    p.add_argument("--models", type=lambda x: x.split(","), default=list(DATABASES))
    p.add_argument("--runs", type=int, default=5)
    p.add_argument("--ops-per-client", type=int, default=1000)
    p.add_argument("--warmup", type=int, default=100)
    p.add_argument("--distribution", choices=["standard", "drift"], default="standard")
    p.add_argument("--case-timeout", type=int, default=1800)
    args = p.parse_args()
    if platform.system() != "Linux":
        raise SystemExit("Run this through linux/linux_lab.py on Linux or WSL.")
    if args.seed in (7101, 9203):
        raise SystemExit("Use a seed not used by the original calibration (7101) or evaluation (9203).")
    unknown = [w for w in args.workloads if w not in PROFILES] + [m for m in args.models if m not in DATABASES]
    if unknown or min(args.clients + [args.runs, args.ops_per_client, args.warmup, args.size]) < 1:
        raise SystemExit(f"Invalid arguments: {unknown or 'counts must be positive'}")
    ctx = mp.get_context("fork")
    out = BASE / "results" / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ") + "_concurrency")
    out.mkdir(parents=True)
    metadata = {"status": "started", "phase": "concurrency", "created_utc": datetime.now(timezone.utc).isoformat(),
                "seed": args.seed, "dataset_orders": args.size, "clients": args.clients,
                "workloads": args.workloads, "models": args.models, "runs": args.runs,
                "ops_per_client": args.ops_per_client, "warmup_operations": args.warmup,
                "item_distribution": args.distribution, "client_model": "one OS process and one MongoClient per client",
                "python": sys.version, "pymongo": pymongo.version, "client_os": platform.platform(),
                "cpu_count": mp.cpu_count(),
                "source_sha256": {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in BASE.glob("*.py")}}
    with client_for() as client:
        metadata["mongodb"] = client.server_info()["version"]
    save_json(out / "metadata.json", metadata)
    orders = make_orders(args.size, args.seed, distribution=args.distribution)
    summaries = []
    fields = ["dataset_orders", "run", "model", "workload", "clients", "worker", "sample", "operation", "latency_ms"]
    with (out / "samples.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for repeat in range(1, args.runs + 1):
            rng = random.Random(args.seed + repeat)
            models = args.models[:]; rng.shuffle(models)
            for model in models:
                cases = [(w, c) for w in args.workloads for c in args.clients]
                rng.shuffle(cases)
                for workload, clients in cases:
                    row = run_case(model, orders, workload, clients, repeat, args, writer, ctx)
                    summaries.append(row)
                    handle.flush()
                    save_json(out / "summary.json", summaries)
                    print(f"run {repeat} | {model} | {workload} | {clients} clients: "
                          f"mean {row['mean_ms']:.3f} ms, p95 {row['p95_ms']:.3f} ms, {row['throughput_ops_s']:.0f} ops/s")
    metadata["status"] = "complete"
    metadata["completed_utc"] = datetime.now(timezone.utc).isoformat()
    save_json(out / "metadata.json", metadata)
    print(f"Finished. Evidence directory: {out}")


if __name__ == "__main__":
    try:
        main()
    except (pymongo.errors.PyMongoError, RuntimeError, AssertionError) as exc:
        raise SystemExit(f"Concurrency study stopped; do not report partial output: {type(exc).__name__}: {exc}")

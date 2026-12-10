"""Measured MongoDB experiment. No measurements are simulated or pre-filled."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
from itertools import groupby
import json
from pathlib import Path
import platform
import random
import statistics
import sys
from time import perf_counter_ns

import pymongo
from bson import BSON
from pymongo import MongoClient, WriteConcern
from pymongo.errors import DuplicateKeyError, OperationFailure, PyMongoError
from pymongo.read_concern import ReadConcern

from model import (make_orders, split_order, join_order, summarise, profile_schedule,
                   threshold, physical_order, header_is_embedded, logical_header, exact_order, size_class, is_embedded)

BASE = Path(__file__).resolve().parent
DATABASES = {m: f"seg2102_{m}" for m in ("embedded", "referenced", "hybrid_5", "hybrid_20", "hybrid_100")}
PROFILES = {
    "read_heavy": {"get_order": .45, "history10": .45, "create_order": .05, "update_item": .05},
    "balanced": {"get_order": .30, "history10": .20, "create_order": .25, "update_item": .25},
    "write_heavy": {"get_order": .10, "history10": .10, "create_order": .40, "update_item": .40},
}
WRITE_CONCERN = WriteConcern(w="majority", j=True, wtimeout=10000)
ITEM_PROPERTIES = {
    "lineNo": {"bsonType": ["int", "long"], "minimum": 1},
    "productId": {"bsonType": "string"},
    "quantity": {"bsonType": ["int", "long"], "minimum": 1},
    "unitPriceCents": {"bsonType": ["int", "long"], "minimum": 0},
    "fulfilmentStatus": {"enum": ["pending", "packed"]},
    "revision": {"bsonType": ["int", "long"], "minimum": 0},
}
ITEM_SCHEMA = {"bsonType": "object", "required": list(ITEM_PROPERTIES),
               "properties": ITEM_PROPERTIES}


def save_json(path: Path, data):
    path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")


def credentials():
    path = BASE / ".local" / "credentials.json"
    if not path.exists():
        raise RuntimeError("Run bootstrap.py after starting start-lab.ps1.")
    return json.loads(path.read_text())


def client_for(role="benchmark", authenticate=True):
    saved = credentials()
    # Hard guard: this starter only operates on its dedicated loopback lab.
    if saved["host"] != "localhost" or saved["port"] != 27018:
        raise RuntimeError("Expected dedicated localhost:27018 lab; refusing another target.")
    opts = dict(host="localhost", port=27018, replicaSet="seg2102", directConnection=True,
                serverSelectionTimeoutMS=10000, connectTimeoutMS=10000,
                socketTimeoutMS=30000, tz_aware=True, appname="SEG2102-study",
                retryWrites=True, w="majority", journal=True, wTimeoutMS=10000)
    if authenticate:
        account = saved["accounts"][role]
        opts.update(username=account["username"], password=account["password"], authSource="admin")
    return MongoClient(**opts)


def database(client, model):
    return client[DATABASES[model]].with_options(write_concern=WRITE_CONCERN)


def chunks(items, n=1000):
    for begin in range(0, len(items), n):
        yield items[begin:begin+n]


def reset_and_load(db, model, orders):
    """Rebuild only the two named experiment collections, never arbitrary databases."""
    if db.name != DATABASES[model]:
        raise RuntimeError("Refusing to reset a non-study database")
    db.drop_collection("orders")
    db.drop_collection("order_items")
    schema = {"bsonType": "object", "required": ["_id", "customerId", "createdAt", "status"],
              "properties": {"_id": {"bsonType": ["int", "long"]},
                  "customerId": {"bsonType": ["int", "long"], "minimum": 1},
                  "createdAt": {"bsonType": "date"}, "status": {"bsonType": "string"}}}
    if model == "embedded" or threshold(model) is not None:
        schema["properties"]["items"] = {"bsonType": "array", "minItems": 1, "items": ITEM_SCHEMA}
    if model == "embedded":
        schema["required"].append("items")
    if threshold(model) is not None:
        schema["required"].append("storageMode")
        schema["properties"]["storageMode"] = {"enum": ["embedded", "referenced"]}
        schema["properties"]["items"]["maxItems"] = threshold(model)
        schema["oneOf"] = [
            {"properties": {"storageMode": {"enum": ["embedded"]}}, "required": ["items"]},
            {"properties": {"storageMode": {"enum": ["referenced"]}}, "not": {"required": ["items"]}},
        ]
    db.create_collection("orders", validator={"$jsonSchema": schema},
                         validationLevel="strict", validationAction="error")
    db.orders.create_index([("customerId", 1), ("createdAt", -1), ("_id", -1)], name="customer_recent")
    if model != "embedded":
        item_schema = {"bsonType": "object", "required": ["_id", "orderId", *ITEM_PROPERTIES],
                       "properties": {"_id": {"bsonType": "string"},
                           "orderId": {"bsonType": ["int", "long"]}, **ITEM_PROPERTIES}}
        db.create_collection("order_items", validator={"$jsonSchema": item_schema},
                             validationLevel="strict", validationAction="error")
        db.order_items.create_index([("orderId", 1), ("lineNo", 1)], unique=True, name="order_line_unique")
    for batch in chunks(orders):
        split = [physical_order(model, o) for o in batch]
        db.orders.insert_many([x[0] for x in split], ordered=True)
        lines = [line for _, items in split for line in items]
        for item_batch in chunks(lines):
            db.order_items.insert_many(item_batch, ordered=True)


def get_order(db, model, oid):
    header = db.orders.find_one({"_id": oid})
    if header is None:
        return None
    if header_is_embedded(model, header):
        return logical_header(header)
    lines = list(db.order_items.find({"orderId": oid}).sort("lineNo", 1))
    return join_order(logical_header(header), lines)


def history10(db, model, cid):
    orders = list(db.orders.find({"customerId": cid}).sort([("createdAt", -1), ("_id", -1)]).limit(10))
    by_order = {o["_id"]: [] for o in orders if not header_is_embedded(model, o)}
    # One batched item query: not one additional query per returned order.
    if by_order:
        for line in db.order_items.find({"orderId": {"$in": list(by_order)}}):
            by_order[line["orderId"]].append(line)
    return [logical_header(o) if header_is_embedded(model, o)
            else join_order(logical_header(o), by_order[o["_id"]]) for o in orders]


def create_order(db, model, order):
    header, lines = physical_order(model, order)
    if not lines:
        db.orders.insert_one(header)
    else:
        with db.client.start_session() as session:
            def write(transaction_session):
                db.orders.insert_one(header, session=transaction_session)
                db.order_items.insert_many(lines, ordered=True, session=transaction_session)
            session.with_transaction(write, read_concern=ReadConcern("snapshot"),
                                     write_concern=WRITE_CONCERN)


def update_item(db, model, oid, line):
    # revision makes each acknowledged update a real change, even if status is already packed.
    embedded = model == "embedded"
    if threshold(model) is not None:
        header = db.orders.find_one({"_id": oid}, {"storageMode": 1})
        if header is None:
            raise RuntimeError("Missing order during hybrid update")
        embedded = header_is_embedded(model, header)
    if embedded:
        result = db.orders.update_one({"_id": oid, "items.lineNo": line},
                    {"$set": {"items.$.fulfilmentStatus": "packed"}, "$inc": {"items.$.revision": 1}})
    else:
        result = db.order_items.update_one({"orderId": oid, "lineNo": line},
                    {"$set": {"fulfilmentStatus": "packed"}, "$inc": {"revision": 1}})
    if result.matched_count != 1 or result.modified_count != 1:
        raise RuntimeError("Expected exactly one changed item")


def remove_order(db, model, oid):
    db.orders.delete_one({"_id": oid})
    if model != "embedded":
        db.order_items.delete_many({"orderId": oid})


def assert_rejected(operation, code):
    try:
        operation()
    except OperationFailure as exc:
        observed = exc.code
        if exc.details and exc.details.get("writeErrors"):
            observed = exc.details["writeErrors"][0]["code"]
        if observed != code:
            raise AssertionError(f"Expected error {code}, got {observed}") from exc
        return {"passed": True, "observed_error_code": observed}
    raise AssertionError(f"Expected rejection with error {code}; operation succeeded")


def logical_cursor(db, model):
    groups = iter(groupby(db.order_items.find({}).sort([("orderId", 1), ("lineNo", 1)]),
                         key=lambda line: line["orderId"])) if model != "embedded" else iter(())
    current = next(groups, None)
    for header in db.orders.find({}).sort("_id", 1):
        if header_is_embedded(model, header):
            assert current is None or current[0] != header["_id"], "Items stored in both locations"
            result = logical_header(header)
            assert is_embedded(model, result), "Incorrect embedded placement for threshold"
            yield result
        else:
            assert current is not None and current[0] == header["_id"], "Missing or orphan referenced items"
            result = join_order(logical_header(header), list(current[1]))
            assert not is_embedded(model, result), "Incorrect referenced placement for threshold"
            current = next(groups, None)
            yield result
    assert current is None, "Trailing orphan items"


def validate(client, orders):
    checks = []
    for model in DATABASES:
        db = database(client, model)
        count = 0
        for expected, actual in zip(orders, logical_cursor(db, model), strict=True):
            assert expected == actual
            count += 1
        checks.append({"test": "all_loaded_orders_equivalent_to_source", "model": model,
                       "passed": True, "orders": count})
        rng = random.Random(404)
        for source in rng.sample(orders, min(20, len(orders))):
            assert get_order(db, model, source["_id"]) == source
            expected_history = sorted([x for x in orders if x["customerId"] == source["customerId"]],
                                      key=lambda x: (x["createdAt"], x["_id"]), reverse=True)[:10]
            assert history10(db, model, source["customerId"]) == expected_history
        checks.append({"test": "retrieval_functions_equivalent", "model": model,
                       "passed": True, "query_checks": min(20, len(orders)) * 2})
        existing = physical_order(model, orders[0])[0]
        checks.append({"test": "duplicate_order_id", "model": model,
                       **assert_rejected(lambda: db.orders.insert_one(existing), 11000)})
        k = threshold(model)
        sizes = [2, k + 1] if k else [2]
        for item_count in sizes:
            new = exact_order(item_count, 9090, 900000001)
            invalid = exact_order(item_count, 8080, 900000002)
            invalid["items"][-1]["quantity"] = -1
            checks.append({"test": "invalid_quantity_and_atomic_creation", "model": model,
                           "item_count": item_count,
                           **assert_rejected(lambda: create_order(db, model, invalid), 121)})
            assert db.orders.count_documents({"_id": invalid["_id"]}) == 0
            if model != "embedded":
                assert db.order_items.count_documents({"orderId": invalid["_id"]}) == 0
            create_order(db, model, new)
            assert get_order(db, model, new["_id"]) == new
            update_item(db, model, new["_id"], 1)
            changed = get_order(db, model, new["_id"])["items"][0]
            assert changed["revision"] == 1 and changed["fulfilmentStatus"] == "packed"
            remove_order(db, model, new["_id"])
            checks.append({"test": "valid_create_and_item_update", "model": model,
                           "item_count": item_count, "passed": True})
        if model != "embedded":
            orphan = split_order(exact_order(1, 7070, 900000003))[1][0]
            db.order_items.insert_one(orphan)
            found = list(db.order_items.aggregate([
                {"$lookup": {"from": "orders", "localField": "orderId", "foreignField": "_id", "as": "parent"}},
                {"$match": {"parent": {"$size": 0}}}, {"$project": {"_id": 1}}]))
            assert found == [{"_id": orphan["_id"]}]
            db.order_items.delete_one({"_id": orphan["_id"]})
            checks.append({"test": "orphan_detected_by_explicit_audit", "model": model, "passed": True,
                           "database_rejected_orphan_automatically": False})
        with client_for("reader") as reader:
            read_db = database(reader, model)
            assert get_order(read_db, model, orders[0]["_id"]) == orders[0]
            record = physical_order(model, exact_order(2, 9090, 900000001))[0]
            checks.append({"test": "read_role_insert_denied", "model": model,
                           **assert_rejected(lambda: read_db.orders.insert_one(record), 13)})
        with client_for("writer") as writer:
            write_db = database(writer, model)
            for item_count in sizes:
                new = exact_order(item_count, 9090, 900000001)
                create_order(write_db, model, new)
                assert get_order(write_db, model, new["_id"]) == new
                remove_order(write_db, model, new["_id"])
            checks.append({"test": "readWrite_valid_create_allowed", "model": model, "passed": True})
    with client_for(authenticate=False) as nobody:
        db = database(nobody, "embedded")
        checks.append({"test": "unauthenticated_read_denied",
                       **assert_rejected(lambda: db.orders.find_one({}), 13)})
    return checks

def storage(db, model):
    names = ["orders"] + (["order_items"] if model != "embedded" else [])
    values = {name: db.command("collStats", name, scale=1) for name in names}
    return {"collections": {name: {k: v.get(k) for k in
             ("count", "size", "storageSize", "totalIndexSize", "indexSizes")} for name, v in values.items()},
            "logical_data_bytes": sum(v["size"] for v in values.values()),
            "allocated_collection_bytes": sum(v["storageSize"] for v in values.values()),
            "index_bytes": sum(v["totalIndexSize"] for v in values.values())}


def plans(db, model, source):
    commands = {"get_order_header": {"find": "orders", "filter": {"_id": source["_id"]}, "limit": 1},
                "history_headers": {"find": "orders", "filter": {"customerId": source["customerId"]},
                                     "sort": {"createdAt": -1, "_id": -1}, "limit": 10}}
    if model != "embedded":
        ids = [x["_id"] for x in db.orders.find({"customerId": source["customerId"]}).sort(
            [("createdAt", -1), ("_id", -1)]).limit(10)]
        commands["get_order_items"] = {"find": "order_items", "filter": {"orderId": source["_id"]}, "sort": {"lineNo": 1}}
        commands["history_items_batched"] = {"find": "order_items", "filter": {"orderId": {"$in": ids}}}
    return {name: db.command("explain", command, verbosity="executionStats") for name, command in commands.items()}


def action_inputs(orders, count, seed, start_id, distribution, update_sampling):
    rng = random.Random(seed)
    customers = max(x["customerId"] for x in orders)
    new_orders = make_orders(count, seed + 12001, start_id, customers=customers, distribution=distribution)
    updates = rng.choices(orders, weights=[len(x["items"]) for x in orders] if update_sampling == "items" else None, k=count)
    customer_ids = sorted({x["customerId"] for x in orders})
    inputs = []
    for update, new in zip(updates, new_orders):
        read = rng.choice(orders)
        inputs.append(({"read_id": read["_id"], "read_item_count": len(read["items"]),
                        "customer_id": rng.choice(customer_ids), "update_id": update["_id"],
                        "update_item_count": len(update["items"]),
                        "line_no": rng.randint(1, len(update["items"]))}, new))
    return inputs


def execute(db, model, op, source, new):
    if op == "get_order":
        return get_order(db, model, source["read_id"])
    if op == "history10":
        return history10(db, model, source["customer_id"])
    if op == "create_order":
        return create_order(db, model, new)
    if op == "update_item":
        return update_item(db, model, source["update_id"], source["line_no"])
    raise ValueError(op)


def run_case(db, model, orders, workload, run, args, raw_writer):
    n = len(orders)
    reset_and_load(db, model, orders)
    seed = args.seed + run * 1009 + n
    if workload in PROFILES:
        warm_schedule = profile_schedule(PROFILES[workload], args.warmup, seed + 10)
        schedule = profile_schedule(PROFILES[workload], args.samples, seed + 20)
    else:
        warm_schedule = [workload] * args.warmup
        schedule = [workload] * args.samples
    warm_inputs = action_inputs(orders, args.warmup, seed + 30, n + 1, args.distribution, args.update_sampling)
    test_inputs = action_inputs(orders, args.samples, seed + 40, n + args.warmup + 1, args.distribution, args.update_sampling)
    for op, (source, new) in zip(warm_schedule, warm_inputs):
        execute(db, model, op, source, new)
    values, records = [], []
    operation_values = {name: [] for name in PROFILES["balanced"]}
    wall_start = perf_counter_ns()
    for i, (op, (source, new)) in enumerate(zip(schedule, test_inputs)):
        start = perf_counter_ns()
        execute(db, model, op, source, new)
        elapsed_ms = (perf_counter_ns() - start) / 1_000_000
        values.append(elapsed_ms)
        operation_values[op].append(elapsed_ms)
        item_count = len(new["items"]) if op == "create_order" else source["read_item_count"] if op == "get_order" else source["update_item_count"] if op == "update_item" else None
        records.append({"phase": args.phase, "dataset_orders": n, "seed": args.seed,
             "run": run, "model": model, "workload": workload, "sample": i,
             "operation": op, "latency_ms": elapsed_ms, "order_item_count": item_count,
             "order_size_class": size_class(item_count) if item_count is not None else "not_applicable"})
    wall_ms = (perf_counter_ns() - wall_start) / 1_000_000
    raw_writer.writerows(records)
    stratified = {}
    for record in records:
        key = (record["operation"], record["order_size_class"])
        stratified.setdefault(key, []).append(record["latency_ms"])
    return {"phase": args.phase, "dataset_orders": n, "seed": args.seed, "run": run,
            "model": model, "workload": workload, **summarise(values),
            "serial_client_ops_s": len(values) * 1000 / wall_ms,
            "warmup_created_orders": warm_schedule.count("create_order"),
            "timed_created_orders": schedule.count("create_order"),
            "operation_counts": dict(Counter(schedule)),
            "per_operation": {op: summarise(x) for op, x in operation_values.items() if x},
            "size_strata": [{"operation": key[0], "size_class": key[1], **summarise(x),
                              "tail_sample_warning": len(x) < 100} for key, x in stratified.items()]}


def run(args):
    if args.phase == "calibration" and args.seed == 9203:
        raise RuntimeError("Use distinct calibration and evaluation seeds; 9203 is the default evaluation seed")
    out = BASE / "results" / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ") + "_" + args.phase)
    out.mkdir(parents=True)
    metadata = {"status": "started", "created_utc": datetime.now(timezone.utc).isoformat(),
        "phase": args.phase, "seed": args.seed, "dataset_sizes": args.sizes,
        "runs": args.runs, "samples_per_case": args.samples, "warmup_operations": args.warmup,
        "item_distribution": args.distribution,
        "distribution_construction": "exact stratified counts with deterministic largest-remainder rounding, shuffled order; within-class uniform lengths",
        "distribution_spec": {"small": {"range": [1,8], "share": .95 if args.distribution == "standard" else .90},
                              "medium": {"range": [50,200], "share": .04 if args.distribution == "standard" else .05},
                              "large": {"range": [500,1000], "share": .01 if args.distribution == "standard" else .05}},
        "sampling": {"get_order": "uniform original orders", "history10": "uniform observed customers",
                     "update_item": "uniform original line items" if args.update_sampling == "items" else "uniform original orders then uniform line"},
        "update_sampling": args.update_sampling,
        "profiles": PROFILES if args.mixed else {}, "client_concurrency": 1,
        "python": sys.version, "pymongo": pymongo.version,
        "client_os": platform.platform(), "client_cpu_reported": platform.processor() or "unknown",
        "ram_gb": "record manually", "storage_model": "record manually",
        "database_host": "localhost:27018", "hardware_relation": "client and database on same local PC",
        "write_concern": {"w": "majority", "j": True, "wtimeout_ms": 10000},
        "reference_create": "transaction with snapshot read concern, majority journaled commit",
        "read_operations": "primary; fully materialized; no concurrent writers",
        "cache": "warm-up only; no forced cold-cache or OS cache eviction",
        "dataset_growth": "warmup and timed creates grow the case; each case starts from a rebuilt dataset",
        "source_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in BASE.glob("*.py")}}
    save_json(out / "metadata.json", metadata)
    with client_for() as client:
        info = client.admin.command("hello")
        if not info.get("setName") or not info.get("isWritablePrimary"):
            raise RuntimeError("Replica-set primary required. Refusing unequal standalone write comparison.")
        metadata["mongodb"] = client.server_info()["version"]
        metadata["replica_set"] = info["setName"]
        metadata["topology"] = {"members": info.get("hosts", []), "single_node_lab": len(info.get("hosts", [])) == 1}
        save_json(out / "metadata.json", metadata)
        raw_fields = ["phase", "dataset_orders", "seed", "run", "model", "workload", "sample", "operation", "latency_ms", "order_item_count", "order_size_class"]
        summaries, storage_rows = [], []
        with (out / "samples.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=raw_fields)
            writer.writeheader()
            for size in args.sizes:
                orders = make_orders(size, args.seed, distribution=args.distribution)
                allocation = {"orders": size, "total_items": sum(len(x["items"]) for x in orders),
                    "size_class_counts": dict(Counter(size_class(len(x["items"])) for x in orders)),
                    "maximum_logical_order_bson_bytes": max(len(BSON.encode(x)) for x in orders),
                    "models": {model: dict(Counter("embedded" if is_embedded(model,x) else "referenced" for x in orders)) for model in DATABASES}}
                assert allocation["maximum_logical_order_bson_bytes"] < 16 * 1024 * 1024
                save_json(out / f"allocation_{size}.json", allocation)
                for model in DATABASES:
                    reset_and_load(database(client, model), model, orders)
                save_json(out / f"validation_{size}.json", validate(client, orders))
                print(f"Correctness, integrity and permissions passed for {size:,} orders.")
                workloads = ["get_order", "history10", "create_order", "update_item"]
                if args.mixed:
                    workloads += list(PROFILES)
                for repeat in range(1, args.runs + 1):
                    model_order = list(DATABASES)
                    random.Random(args.seed + repeat * 11).shuffle(model_order)
                    for model in model_order:
                        db = database(client, model)
                        reset_and_load(db, model, orders)
                        storage_rows.append({"dataset_orders": size, "run": repeat, "model": model, **storage(db, model)})
                        if repeat == 1:
                            save_json(out / f"plans_{size}_{model}.json", plans(db, model, orders[0]))
                        ordered_cases = workloads[:]
                        random.Random(args.seed + repeat).shuffle(ordered_cases)
                        for workload in ordered_cases:
                            row = run_case(db, model, orders, workload, repeat, args, writer)
                            summaries.append(row)
                            handle.flush()
                            save_json(out / "summary.json", summaries)
                            print(f"{size:,} orders | run {repeat} | {model} | {workload}: mean {row['mean_ms']:.3f} ms")
        save_json(out / "storage.json", storage_rows)
        fields = [k for k in summaries[0] if k not in {"operation_counts", "per_operation", "size_strata"}]
        with (out / "summary.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(summaries)
        grouped = {}
        for row in summaries:
            key = (row["dataset_orders"], row["model"], row["workload"])
            grouped.setdefault(key, []).append(row)
        variability = [{"dataset_orders": key[0], "model": key[1], "workload": key[2],
            "runs": len(rows), "mean_of_run_means_ms": statistics.mean(x["mean_ms"] for x in rows),
            "sd_of_run_means_ms": statistics.stdev(x["mean_ms"] for x in rows) if len(rows) > 1 else None,
            "run_p95_ms": [x["p95_ms"] for x in rows]} for key, rows in grouped.items()]
        save_json(out / "run_variability.json", variability)
    metadata["status"] = "complete"
    metadata["completed_utc"] = datetime.now(timezone.utc).isoformat()
    save_json(out / "metadata.json", metadata)
    print(f"Finished. Evidence directory: {out}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("pilot", "run"):
        p = sub.add_parser(name)
        p.add_argument("--phase", choices=["pilot", "calibration", "evaluation"], default="pilot" if name == "pilot" else "calibration")
        p.add_argument("--seed", type=int, default=7101)
        p.add_argument("--sizes", type=lambda x: [int(v) for v in x.split(",")], default=[100] if name == "pilot" else [1000, 10000, 100000])
        p.add_argument("--runs", type=int, default=2 if name == "pilot" else 5)
        p.add_argument("--samples", type=int, default=30 if name == "pilot" else 2000)
        p.add_argument("--warmup", type=int, default=10 if name == "pilot" else 100)
        p.add_argument("--distribution", choices=["standard", "drift"], default="standard")
        p.add_argument("--update-sampling", choices=["items", "orders"], default="items")
        p.add_argument("--mixed", action="store_true", help="also measure the three actual mixed schedules")
    args = parser.parse_args()
    if min(args.sizes + [args.runs, args.samples, args.warmup]) < 1:
        parser.error("all counts must be positive")
    try:
        run(args)
    except (PyMongoError, RuntimeError, AssertionError) as exc:
        raise SystemExit(f"Study stopped; incomplete output must not be reported as final results: {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()

"""Deterministic logical data and statistics; no database dependency."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math
import random
import statistics


def make_orders(count: int, seed: int, start_id: int = 1,
                customers: int | None = None, distribution: str = "standard") -> list[dict]:
    if count < 1:
        raise ValueError("count must be positive")
    customers = customers or max(10, count // 10)
    rng = random.Random(seed)
    weights = {"small": .95, "medium": .04, "large": .01} if distribution == "standard" else {
        "small": .90, "medium": .05, "large": .05}
    if distribution not in {"standard", "drift"}:
        raise ValueError("distribution must be standard or drift")
    groups = profile_schedule(weights, count, seed + 8501)
    ranges = {"small": (1, 8), "medium": (50, 200), "large": (500, 1000)}
    epoch = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = []
    for offset in range(count):
        oid = start_id + offset
        items = [{"lineNo": line, "productId": f"P{rng.randint(1, 1000):04}",
                  "quantity": rng.randint(1, 5),
                  "unitPriceCents": rng.randint(100, 50000),
                  "fulfilmentStatus": "pending", "revision": 0}
                 for line in range(1, rng.randint(*ranges[groups[offset]]) + 1)]
        rows.append({"_id": oid, "customerId": rng.randint(1, customers),
                     "createdAt": epoch + timedelta(seconds=oid),
                     "status": "created", "items": items})
    return rows


def exact_order(item_count: int, seed: int, oid: int) -> dict:
    """Integrity-test fixture; not the performance dataset distribution."""
    order = make_orders(1, seed, oid)[0]
    item = order["items"][0]
    order["items"] = [{**item, "lineNo": i} for i in range(1, item_count + 1)]
    return order


def threshold(model: str) -> int | None:
    return int(model.split("_")[1]) if model.startswith("hybrid_") else None


def is_embedded(model: str, order: dict) -> bool:
    k = threshold(model)
    return model == "embedded" or (k is not None and len(order["items"]) <= k)


def physical_order(model: str, order: dict) -> tuple[dict, list[dict]]:
    embedded = is_embedded(model, order)
    header, lines = (dict(order), []) if embedded else split_order(order)
    if threshold(model) is not None:
        header["storageMode"] = "embedded" if embedded else "referenced"
    return header, lines


def header_is_embedded(model: str, header: dict) -> bool:
    return model == "embedded" or header.get("storageMode") == "embedded"


def logical_header(header: dict) -> dict:
    return {k: v for k, v in header.items() if k != "storageMode"}


def size_class(item_count: int) -> str:
    return "small" if item_count <= 8 else "medium" if item_count <= 200 else "large"


def select_candidate(estimates: dict, tail_guard: bool = True, tolerance: float = .10):
    reference = estimates["hybrid_20"]
    limits = {op: reference[op] * (1 + tolerance) for op in ("get_order_p95_ms", "history10_p95_ms")}
    eligible = [model for model, row in estimates.items()
                if not tail_guard or all(row[op] <= limit for op, limit in limits.items())]
    if not eligible:
        raise ValueError("No feasible candidate; check complete baseline measurements")
    return min(sorted(eligible), key=lambda model: estimates[model]["mean_ms"]), eligible, limits


def split_order(order: dict) -> tuple[dict, list[dict]]:
    header = {k: v for k, v in order.items() if k != "items"}
    lines = [{"_id": f"{order['_id']}:{item['lineNo']}",
              "orderId": order["_id"], **item} for item in order["items"]]
    return header, lines


def join_order(header: dict | None, lines: list[dict]) -> dict | None:
    if header is None:
        return None
    items = [{k: v for k, v in x.items() if k not in {"_id", "orderId"}}
             for x in lines]
    return {**header, "items": sorted(items, key=lambda x: x["lineNo"])}


def percentile(values: list[float], q: float) -> float:
    """Linear interpolation, equivalent to NumPy's default linear method."""
    if not values or not 0 <= q <= 1:
        raise ValueError("nonempty values and q in [0,1] required")
    x = sorted(values)
    at = (len(x) - 1) * q
    lo, hi = math.floor(at), math.ceil(at)
    return x[lo] + (x[hi] - x[lo]) * (at - lo)


def summarise(values: list[float]) -> dict:
    return {"n": len(values), "mean_ms": statistics.mean(values),
            "median_ms": statistics.median(values),
            "p95_ms": percentile(values, .95),
            "sample_sd_ms": statistics.stdev(values) if len(values) > 1 else 0.0,
            "min_ms": min(values), "max_ms": max(values)}


def profile_schedule(weights: dict[str, float], count: int, seed: int) -> list[str]:
    """Approximately specified proportions, deterministic exact sample count."""
    if count < 1 or any(w < 0 for w in weights.values()) or sum(weights.values()) <= 0:
        raise ValueError("invalid weights or count")
    total = sum(weights.values())
    exact = {k: count * w / total for k, w in weights.items()}
    counts = {k: math.floor(v) for k, v in exact.items()}
    for k in sorted(weights, key=lambda x: exact[x] - counts[x], reverse=True)[:count - sum(counts.values())]:
        counts[k] += 1
    schedule = [k for k in weights for _ in range(counts[k])]
    random.Random(seed).shuffle(schedule)
    return schedule



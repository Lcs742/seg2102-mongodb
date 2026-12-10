"""Check how the project's unchanged model stores its calibration data in memory."""
import csv
import sys
from collections import Counter
from pathlib import Path

evidence = Path(__file__).resolve().parent
sys.path.insert(0, str(evidence.parent))
from model import header_is_embedded, join_order, logical_header, make_orders, physical_order, size_class

def main():
    with (evidence / "layout_checks.csv").open("w", newline="") as output:
        fields = ["seed", "orders", "items", "small", "medium", "large", "layout",
                  "orders_embedded", "orders_referenced", "items_referenced", "orders_restored"]
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        for count in (100, 1000, 10000):
            orders = make_orders(count, 7101)
            sizes = Counter(size_class(len(o["items"])) for o in orders)
            items = sum(len(o["items"]) for o in orders)
            for layout in ("embedded", "referenced", "hybrid_5", "hybrid_20", "hybrid_100"):
                embedded = referenced_items = restored = 0
                for order in orders:
                    header, lines = physical_order(layout, order)
                    if header_is_embedded(layout, header):
                        rebuilt = logical_header(header)
                        embedded += 1
                    else:
                        rebuilt = join_order(logical_header(header), lines)
                        referenced_items += len(lines)
                    if rebuilt != order:
                        raise RuntimeError(f"Data mismatch in {layout} at order {order['_id']}")
                    restored += 1
                writer.writerow(dict(seed=7101, orders=count, items=items, **sizes, layout=layout,
                    orders_embedded=embedded, orders_referenced=count-embedded,
                    items_referenced=referenced_items, orders_restored=restored))
    print("All source orders matched after each layout was rebuilt in Python.")

if __name__ == "__main__":
    main()

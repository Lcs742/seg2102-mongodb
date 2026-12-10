import unittest
from model import (make_orders, split_order, join_order, percentile, profile_schedule,
                   physical_order, logical_header, exact_order, select_candidate, size_class)


class ModelTests(unittest.TestCase):
    def test_generator_reproducible_and_two_layouts_lossless(self):
        orders = make_orders(100, 7101)
        self.assertEqual(orders, make_orders(100, 7101))
        self.assertNotEqual(orders, make_orders(100, 9203))
        self.assertEqual(len({x["_id"] for x in orders}), 100)
        for order in orders:
            header, items = split_order(order)
            self.assertEqual(join_order(header, list(reversed(items))), order)
            self.assertTrue(all(i["quantity"] >= 1 and i["unitPriceCents"] >= 0 for i in order["items"]))

    def test_percentile_uses_defined_interpolation(self):
        self.assertAlmostEqual(percentile([1, 2, 3, 4, 5], .95), 4.8)

    def test_actual_profile_schedule_is_reproducible(self):
        weights = {"get_order": .45, "history10": .45, "create_order": .05, "update_item": .05}
        plan = profile_schedule(weights, 200, 11)
        self.assertEqual(plan, profile_schedule(weights, 200, 11))
        self.assertEqual({k: plan.count(k) for k in weights},
                         {"get_order": 90, "history10": 90, "create_order": 10, "update_item": 10})

    def test_threshold_boundary_whole_order_routing_is_lossless(self):
        for k in (5, 20, 100):
            for count in (k, k + 1):
                order = exact_order(count, 71, 1)
                header, lines = physical_order(f"hybrid_{k}", order)
                self.assertEqual(header["storageMode"], "embedded" if count <= k else "referenced")
                restored = logical_header(header) if not lines else join_order(logical_header(header), lines)
                self.assertEqual(restored, order)

    def test_standard_and_drift_strata_have_declared_counts(self):
        for distribution, expected in (("standard", {"small":95,"medium":4,"large":1}),
                                       ("drift", {"small":90,"medium":5,"large":5})):
            rows = make_orders(100, 7101, distribution=distribution)
            self.assertEqual({name: sum(size_class(len(x["items"])) == name for x in rows) for name in expected}, expected)

    def test_tail_guard_can_change_choice(self):
        # Synthetic unit-test numbers only; these are not experimental findings.
        estimates = {"embedded": {"mean_ms":1, "get_order_p95_ms":20, "history10_p95_ms":20},
                     "hybrid_20": {"mean_ms":2, "get_order_p95_ms":10, "history10_p95_ms":10}}
        self.assertEqual(select_candidate(estimates, True)[0], "hybrid_20")
        self.assertEqual(select_candidate(estimates, False)[0], "embedded")


if __name__ == "__main__":
    unittest.main()

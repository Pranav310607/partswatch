"""Run with python -m unittest -v. No socket or third-party test runner required."""
import csv
import io
import itertools
import json
import random
import unittest
from unittest.mock import patch

from app import Dashboard
from engine import ROOT, MODEL, MAX_BYTES, COLUMNS, analyze, probability, score
from planner import choose, plan

RAW = (ROOT/"sample.csv").read_bytes()
ORDERS = list(csv.DictReader(io.StringIO(RAW.decode())))
ORDER = dict(order_id="SO-1", part="Drive belt", site="Pune", units=34, stock=11,
             lead_days=9, due_days=6, supplier_late_pct=39)


def request(path="/", data=None):
    """Exercise the HTTP handler against an in-memory request and collect the real response."""
    action = "GET" if data is None else "POST"
    body = data or b""
    headers = f"{action} {path} HTTP/1.0\r\nHost: localhost\r\nContent-Length: {len(body)}\r\n\r\n"
    handler = Dashboard.__new__(Dashboard)
    handler.rfile = io.BytesIO(headers.encode()+body)
    handler.wfile = io.BytesIO()
    handler.client_address = ("localhost", 0)
    with patch.object(handler, "log_message"):
        handler.handle()
    head, buf = handler.wfile.getvalue().split(b"\r\n\r\n", 1)
    return int(head.split()[1]), buf


class DataTests(unittest.TestCase):
    def test_order(self):
        self.assertEqual(score(ORDER)["missing"], 23)
        self.assertEqual(score(ORDER)["buffer"], -3)

    def test_sorting(self):
        risks = [o["risk"] for o in analyze(RAW)["orders"]]
        self.assertEqual(len(risks), 48)
        self.assertEqual(risks, sorted(risks, reverse=True))

    def test_normalization(self):
        self.assertEqual(score(dict(ORDER, order_id=" ab-5 "))["order_id"], "AB-5")

    def test_duplicate_and_rejected(self):
        duplicate = RAW.splitlines()[1].lower()
        result = analyze(RAW + duplicate + b"\ninvalid,row\n")
        self.assertEqual(len(result["errors"]), 2)
        self.assertEqual(len(result["orders"]), 48)

    def test_bom(self):
        self.assertEqual(analyze(b"\xef\xbb\xbf"+RAW), analyze(RAW))

    def test_missing_column(self):
        with self.assertRaises(ValueError):
            analyze(RAW.replace(b"stock", b"units", 1))

    def test_invalid_values(self):
        for key, value in (("stock", -1), ("units", 0), ("site", "=1+2"), ("due_days", True),
                           ("supplier_late_pct", 101), ("lead_days", 1.5), ("part", "")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                score({**ORDER, key:value})

    def test_empty(self):
        with self.assertRaises(ValueError):
            analyze((",".join(COLUMNS)+"\n").encode())

    def test_exported_model(self):
        self.assertAlmostEqual(probability(MODEL["test_vector"]), MODEL["test_probability"], 12)

    def test_scenario(self):
        self.assertLess(score(dict(ORDER, stock=34))["risk"], score(ORDER)["risk"])


class PlannerTests(unittest.TestCase):
    def test_beats_greedy(self):
        self.assertEqual(choose([3, 2, 2], [9, 6, 6], 4), [1, 2])

    def test_matches_exhaustive_search(self):
        rng = random.Random(52)
        for _ in range(60):
            costs = [rng.randint(1, 8) for _ in range(7)]
            gains = [rng.randint(1, 20) for _ in range(7)]
            cap = rng.randint(0, 25)
            selected = choose(costs, gains, cap)
            self.assertEqual(len(set(selected)), len(selected))
            self.assertLessEqual(sum(costs[i] for i in selected), cap)
            all_sets = itertools.chain.from_iterable(itertools.combinations(range(7), k) for k in range(8))
            optimal = max((sum(gains[i] for i in s), -sum(costs[i] for i in s))
                          for s in all_sets if sum(costs[i] for i in s) <= cap)
            self.assertEqual((sum(gains[i] for i in selected),-sum(costs[i] for i in selected)), optimal)

    def test_spend_limit(self):
        out = plan(dict(orders=ORDERS, budget=999))
        self.assertLessEqual(out["spend"], 999)
        self.assertLess(out["after"], out["before"])

    def test_non_candidates(self):
        for row in (dict(ORDER, stock=100), dict(ORDER, lead_days=1)):
            self.assertEqual(plan(dict(orders=[row], budget=999))["upgrades"], [])

    def test_duplicate_orders(self):
        with self.assertRaises(ValueError):
            plan(dict(orders=[ORDER, ORDER], budget=100))

    def test_zero_budget(self):
        output = plan(dict(orders=ORDERS, budget=0))
        self.assertEqual(output["before"], output["after"])
        self.assertEqual(output["spend"], 0)


class ApiTests(unittest.TestCase):
    def test_static_allowlist(self):
        self.assertEqual(request("/")[0], 200)
        self.assertEqual(request("/train.py")[0], 404)

    def test_sample_round_trip(self):
        self.assertEqual(request("/api/sample"), request("/api/analyze", RAW))

    def test_too_big(self):
        self.assertEqual(request("/api/analyze", b"x"*(MAX_BYTES+1))[0], 413)

    def test_invalid_json(self):
        self.assertEqual(request("/api/plan", b"{")[0], 400)

    def test_scenario_endpoint(self):
        status, body = request("/api/scenario", json.dumps(ORDER).encode())
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), score(ORDER))

    def test_planner_endpoint(self):
        status, body = request("/api/plan", json.dumps(dict(orders=ORDERS, budget=1000)).encode())
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(body)["upgrades"]), 6)


class PolicyTests(unittest.TestCase):
    def test_comparison_uses_the_same_inputs(self):
        p = plan({"orders": ORDERS, "budget": 1000})
        greedy = p["risk_first"]
        self.assertEqual(p["before"], greedy["before"])
        self.assertEqual((p["spend"], greedy["spend"]), (1000, 900))
        self.assertAlmostEqual(greedy["after"] - p["after"], 0.682)

    def test_row_order_does_not_change_plan(self):
        sample = {"orders": ORDERS, "budget": 765}
        self.assertEqual(plan(sample), plan({**sample, "orders": ORDERS[::-1]}))

    def test_frontier_matches_individual_runs(self):
        payload = {"orders": ORDERS, "budget": 1000}
        output = plan(payload)
        previous = -1
        for point in output["frontier"]:
            self.assertGreater(point["reduction"], previous)
            previous = point["reduction"]
            smaller = plan(dict(payload, budget=point["budget"]))
            self.assertEqual(smaller["reduction"], previous)

    def test_budget_sweep(self):
        for limit in range(0, 10001, 50):
            output = plan({"orders": ORDERS, "budget": limit})
            baseline = output["risk_first"]
            self.assertLessEqual(output["after"], baseline["after"])
            for result in (output, baseline):
                self.assertLessEqual(result["spend"], limit)
                self.assertEqual(result["spend"], sum(u["cost"] for u in result["upgrades"]))

    def test_tie_breaks_by_lower_spend(self):
        self.assertEqual(choose([5, 2], [3, 3], 5), [1])

    def test_budget_validation(self):
        for limit in (-1, 10001, True, 1.5):
            with self.assertRaises(ValueError):
                plan({"orders": ORDERS, "budget": limit})

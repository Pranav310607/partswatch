"""Reproduce the budget comparison printed in the README."""
import csv
from collections import Counter
from engine import ROOT
from planner import MAX_BUDGET, STEP, plan


def main():
    with (ROOT / "sample.csv").open(encoding="utf-8", newline="") as f:
        orders = list(csv.DictReader(f))
    outcomes = Counter()
    for budget in range(0, MAX_BUDGET + 1, STEP):
        result = plan({"orders": orders, "budget": budget})
        baseline = result["risk_first"]
        difference = baseline["after"] - result["after"]
        if difference < 0:
            raise AssertionError(f"A feasible plan beat the optimizer at INR {budget}")
        outcomes["tie" if difference == 0 else "lower"] += 1
        if budget == 1000:
            print(f"INR {budget} limit, {len(orders)} sample orders")
            print(f"Expected late orders without express shipping: {result['before']:.3f}")
            for label, row in [("Risk first", baseline), ("Optimized", result)]:
                print(f"{label}: {len(row['upgrades'])} upgrades, INR {row['spend']} spent, "
                      f"{row['after']:.3f} expected late orders")
    print(f"Budget levels tested: {sum(outcomes.values())}")
    print(f"Lower expected count: {outcomes['lower']}. Equal: {outcomes['tie']}.")


if __name__ == "__main__":
    main()

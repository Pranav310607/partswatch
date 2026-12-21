"""Compare two ways of allocating the same express freight budget."""
from dataclasses import asdict, dataclass

from engine import COLUMNS, MAX_ROWS, score

STEP = 50  # INR. All prices are multiples of this amount.
MAX_BUDGET = 10_000


@dataclass(frozen=True)
class Upgrade:
    order_id: str
    part: str
    site: str
    cost: int
    lead_before: int
    lead_after: int
    risk_before: float
    risk_after: float

    @property
    def gain(self):
        # Risk is displayed to 0.1 percentage points. Optimize in those same
        # units so binary floating point noise cannot break a tie.
        return round(self.risk_before * 10) - round(self.risk_after * 10)


def quote(row):
    if not row["missing"] or row["lead_days"] == 1:
        return None
    boxes = (row["missing"] + 9) // 10
    express = {key: row[key] for key in COLUMNS}
    express["lead_days"] = max(1, row["lead_days"] - 3)
    alternative = score(express)
    return Upgrade(row["order_id"], row["part"], row["site"],
                   100 + STEP * boxes, row["lead_days"], express["lead_days"],
                   row["risk"], alternative["risk"])


def knapsack(costs, gains, capacity):
    """Return selected indices and the best achievable gain at every budget."""
    best = [0] * (capacity + 1)
    decisions = []
    for cost, gain in zip(costs, gains, strict=True):
        picked = bytearray(capacity + 1)
        # Descending order prevents spending on the same shipment twice.
        for cap in range(capacity, cost - 1, -1):
            candidate = best[cap - cost] + gain
            if candidate > best[cap]:
                best[cap] = candidate
                picked[cap] = 1
        decisions.append(picked)

    cap = best.index(best[-1])  # First matching capacity is the cheapest tie.
    answer = []
    for i in reversed(range(len(decisions))):
        if decisions[i][cap]:
            answer.append(i)
            cap -= costs[i]
    return answer[::-1], best


def choose(costs, gains, capacity):
    return knapsack(costs, gains, capacity)[0]


def risk_first(options, budget):
    """Review from highest initial risk down, skipping unaffordable quotes."""
    selected = []
    for option in sorted(options, key=lambda u: (-u.risk_before, u.order_id)):
        if option.cost <= budget:
            budget -= option.cost
            selected.append(option)
    return selected


def summarize(selected, original):
    gain = sum(u.gain for u in selected)
    return {
        "spend": sum(u.cost for u in selected),
        "before": original / 1000,
        "after": (original - gain) / 1000,
        "reduction": gain / 1000,
        "upgrades": [asdict(u) for u in selected],
    }


def plan(payload):
    if not isinstance(payload, dict) or set(payload) != {"orders", "budget"}:
        raise ValueError("Send orders and a budget")
    budget, orders = payload["budget"], payload["orders"]
    if type(budget) is not int or not 0 <= budget <= MAX_BUDGET:
        raise ValueError("Use a whole-rupee budget between 0 and 10,000")
    if not isinstance(orders, list) or not 1 <= len(orders) <= MAX_ROWS:
        raise ValueError("Select 1 to 5,000 orders")

    rows = [score(item) for item in orders]
    if len({row["order_id"] for row in rows}) != len(rows):
        raise ValueError("Duplicate order ID")
    original = sum(round(row["risk"] * 10) for row in rows)
    # Stable order makes the result reproducible when the CSV is shuffled.
    rows.sort(key=lambda row: row["order_id"])
    options = []
    for row in rows:
        offer = quote(row)
        if offer and offer.gain > 0 and offer.cost <= MAX_BUDGET:
            options.append(offer)

    # One pass supplies the chosen plan and the cheaper alternatives.
    costs = [u.cost // STEP for u in options]
    gains = [u.gain for u in options]
    cap = budget // STEP
    selected, curve = knapsack(costs, gains, cap)
    best = sorted((options[i] for i in selected), key=lambda u: -u.gain)
    baseline = risk_first(options, budget)
    return {
        "budget": budget,
        "orders": len(rows),
        **summarize(best, original),
        "risk_first": summarize(baseline, original),
        "frontier": [{"budget": i * STEP, "reduction": value / 1000}
                     for i, value in enumerate(curve) if not i or value > curve[i-1]],
    }

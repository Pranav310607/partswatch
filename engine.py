"""Validation and scoring shared by the batch API and the scenario tool."""
import csv
import io
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODEL = json.loads((ROOT / "model.json").read_text(encoding="utf-8"))
COLUMNS = ("order_id", "part", "site", "units", "stock", "lead_days", "due_days", "supplier_late_pct")
BOUNDS = {"units": (1, 1000000), "stock": (0, 1000000), "lead_days": (1, 365),
          "due_days": (0, 365), "supplier_late_pct": (0, 100)}
MAX_ROWS = 5000
MAX_BYTES = 1024*1024


def validate(row):
    if not isinstance(row, dict) or set(row) != set(COLUMNS):
        raise ValueError("Expected exactly these columns: " + ", ".join(COLUMNS))
    clean = {}
    for key in COLUMNS:
        raw = row[key]
        if type(raw) not in (str, int):
            raise ValueError("Missing or invalid " + key)
        value = str(raw).strip()
        if key in BOUNDS:
            lo, hi = BOUNDS[key]
            if not re.fullmatch(r"[0-9]{1,9}", value) or not lo <= int(value) <= hi:
                raise ValueError(f"{key} must be an integer from {lo} to {hi}")
            clean[key] = int(value)
        else:
            if not value or not value[0].isalnum() or len(value) > 64 or not value.isprintable():
                raise ValueError(f"{key} must start with a letter or digit and fit in 64 characters")
            clean[key] = " ".join(value.split())
    clean["order_id"] = clean["order_id"].upper()
    return clean


def probability(values):
    z = MODEL["bias"] + sum(x*w for x, w in zip(values, MODEL["weights"], strict=True))
    return 1 / (1 + math.exp(-max(-60, min(60, z))))


def score(row):
    data = validate(row)
    missing = max(0, data["units"] - data["stock"])
    # Orders fully covered by inventory need one day for picking and dispatch.
    days_short = (data["lead_days"] if missing else 1) - data["due_days"]
    p = probability([days_short, missing/data["units"], data["supplier_late_pct"]/100])
    risk = round(100*p, 1)
    band = "High" if risk >= 70 else "Watch" if risk >= 35 else "Low"
    if not missing:
        action = "Check dispatch timing" if days_short > 0 else "Reserve available stock"
    elif days_short > 0:
        action = "Check alternate stock"
    elif data["supplier_late_pct"] >= 25:
        action = "Confirm supplier date"
    else:
        action = "Track inbound shipment"
    return dict(**data, missing=missing, buffer=-days_short, risk=risk, band=band, action=action)


def analyze(raw):
    if len(raw) > MAX_BYTES:
        raise ValueError("File exceeds 1 MiB")
    stream = io.StringIO(raw.decode("utf-8-sig"), newline="")
    reader = csv.reader(stream, strict=True)
    headers = [h.strip().lower() for h in next(reader, [])]
    if sorted(headers) != sorted(COLUMNS):
        raise ValueError("Expected exactly these columns: " + ", ".join(COLUMNS))
    seen, rows, errors = set(), [], []
    for index, fields in enumerate(reader, 1):
        if index > MAX_ROWS:
            raise ValueError("The limit is 5,000 data rows per file")
        if not fields:
            continue
        try:
            if len(fields) != len(headers):
                raise ValueError("Unexpected column count")
            result = score(dict(zip(headers, fields)))
            if result["order_id"] in seen:
                raise ValueError("Duplicate order ID")
            seen.add(result["order_id"])
            rows.append(result)
        except ValueError as exc:
            errors.append({"line": reader.line_num, "reason": str(exc)})
    if not rows:
        reason = errors[0]["reason"] if errors else "No data rows"
        raise ValueError("No usable orders. " + reason)
    rows.sort(key=lambda row: (-row["risk"], row["order_id"]))
    return {"orders": rows, "errors": errors}

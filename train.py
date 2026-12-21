"""Rebuild the demonstration model, sample orders and evaluation from a fixed seed."""
import csv
import json
from pathlib import Path

import numpy as np
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, average_precision_score, brier_score_loss
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parent
SEED = 913


def build():
    rng = np.random.default_rng(SEED)
    n = 5000
    units = rng.integers(1, 81, n)
    stock = (units * rng.uniform(0, 1.7, n)).astype(int)
    lead = rng.integers(2, 17, n)
    due = np.maximum(1, lead + rng.integers(-5, 10, n))
    late = rng.integers(2, 41, n)
    gap = np.maximum(0, units - stock) / units
    deficit = np.where(gap > 0, lead - due, 1 - due)
    x = np.column_stack([deficit, gap, late / 100])
    # Simulation only. Hidden variation and Bernoulli draws prevent deterministic labels.
    z = -1.95 + 0.42*deficit + 1.7*gap + 3.9*late/100 + rng.normal(0, 0.65, n)
    y = rng.binomial(1, 1 / (1 + np.exp(-z)))
    x_train, x_test, y_train, y_test = train_test_split(
        x, y, test_size=0.20, stratify=y, random_state=SEED)
    pipeline = make_pipeline(StandardScaler(), LogisticRegression(max_iter=500))
    pipeline.fit(x_train, y_train)
    probs = pipeline.predict_proba(x_test)[:, 1]
    scale, classifier = pipeline.steps[0][1], pipeline.steps[1][1]
    # Fold the fitted scaler into the coefficients for dependency-free inference.
    weights = classifier.coef_[0] / scale.scale_
    bias = float(classifier.intercept_[0] - weights @ scale.mean_)
    np.testing.assert_allclose(probs, 1/(1 + np.exp(-(x_test @ weights + bias))), atol=1e-12)
    model = dict(seed=SEED, synthetic=True, sklearn=sklearn.__version__,
                 features=["days_short", "shortfall_fraction", "supplier_late_fraction"],
                 weights=weights.tolist(), bias=bias, train_rows=len(y_train), test_rows=len(y_test),
                 roc_auc=float(roc_auc_score(y_test, probs)),
                 average_precision=float(average_precision_score(y_test, probs)),
                 prevalence=float(y_test.mean()), brier=float(brier_score_loss(y_test, probs)),
                 test_vector=x_test[0].tolist(), test_probability=float(probs[0]))
    (ROOT / "model.json").write_text(json.dumps(model, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(model, indent=2))

    parts = ["Seal kit", "Rotor bearing", "Intake filter", "Drive belt", "Oil pump",
             "Coupling", "Valve seat", "Coolant hose", "Fan module", "Pressure gauge"]
    sites = ["Chennai", "Pune", "Kochi", "Vadodara"]
    with (ROOT / "sample.csv").open("w", newline="", encoding="utf-8") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["order_id", "part", "site", "units", "stock", "lead_days",
                         "due_days", "supplier_late_pct"])
        for i in range(48):
            qty = int(rng.integers(4, 55))
            days = int(rng.integers(3, 15))
            writer.writerow([f"SO-{7021+i}", rng.choice(parts), sites[i%4], qty,
                             int(qty*rng.uniform(0.02, 1.42)), days,
                             max(1, days + int(rng.integers(-4, 9))), int(rng.integers(3, 40))])


if __name__ == "__main__":
    build()

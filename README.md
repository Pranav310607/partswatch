# PartsWatch

Which orders should get express shipping if the team only has ₹1,000 left?

The order most likely to arrive late may be expensive to expedite, or it may still be late even with faster shipping. PartsWatch estimates what an upgrade changes for each order, then compares two ways of spending the same budget.

![Delivery overview with site filters, delay estimates and an express shipping budget](dashboard.png)

## Run it

The web app runs on Python 3.10 or newer without installing additional packages. From the extracted project folder, run

```sh
python app.py
```

Open [127.0.0.1:8765](http://127.0.0.1:8765/). Use Ctrl+C to stop the server. If the port is busy, set the `PORT` environment variable before running the command. Opening the HTML file directly skips the Python API.

## A quick example

1. Choose **Pune** in the site chart, then **High risk**. Four of the 12 Pune orders remain in the queue.
2. Open **SO-7046**. The order needs 34 drive belts. The site has 11, and the next shipment is due three days after the deadline. Try 34 in the stock field. The risk estimate drops from 86.5% to 9.1%. This changes only the preview.
3. Close the dialog and clear the filters. Open **Compare plans** to see what fits into ₹1,000 across all 48 orders. Select a plan to inspect the orders it covers or export them to CSV.
4. Try a lower spending limit. PartsWatch offers budgets where the best achievable outcome changes.

The example uses generated orders and simulated delivery outcomes. There are no real shipments, customers or carrier prices.

## What changes when the budget is tight?

| Method | Upgrades | Spend | Expected late orders |
| --- | ---: | ---: | ---: |
| No upgrades | 0 | ₹0 | 14.795 |
| Highest risk first | 4 | ₹900 | 13.892 |
| Budget optimization | 6 | ₹1,000 | 13.210 |

Expected late orders is the sum of the estimated probabilities. The decimals describe an average across possible outcomes, not a count of observed deliveries.

The highest-risk order, SO-7046, costs ₹250 to expedite. It has an estimated 86.5% chance of arriving late even before considering an upgrade. Express shipping brings that down to 67.2%, a drop of 19.3 percentage points. SO-7032 starts at a lower risk, but a ₹150 upgrade takes it from 62.4% to 34.7%. The second order costs less to upgrade and has a larger estimated improvement.

![Side-by-side comparison of the two shipping plans](comparison.png)

The tests repeat the comparison on one fixed sample at 201 budgets, from ₹0 to ₹10,000 in ₹50 steps. The optimizer projects fewer late orders at 107 budgets and ties at 94. It explicitly optimizes that same measure, so a useful check is whether it ever loses to a feasible plan. A separate test compares it with every possible subset on 60 small, seeded examples.

## How the calculation works

- **Risk model.** A logistic regression uses the fraction of units missing, the number of days short of the deadline, and the supplier's historical late rate. A fully stocked order needs one day to dispatch. The interface groups risks below 35%, from 35% to under 70%, and 70% or higher.
- **Shipping quote.** Express service shortens lead time by up to three days, with a one-day minimum. The demo tariff is ₹100 plus ₹50 for each started box of ten missing units. Change `quote()` in `planner.py` to try other assumptions.
- **Baseline.** Process orders in descending risk order. Skip a quote if the remaining budget cannot cover it.
- **Optimizer.** A 0/1 knapsack solver maximizes the sum of estimated improvements. It visits capacities in descending order so each quote is used at most once. Ties go to the cheaper plan. For N quotes and B budget steps the solver uses O(NB) time, O(B) score storage, and O(NB) bytes for the decisions needed to recover the chosen orders.

## Bring a CSV

Start with [sample.csv](sample.csv). Export a UTF-8 file under 1 MiB with up to 5,000 records. Headers can appear in any order. The importer trims whitespace, normalizes order IDs and keeps the first valid row for each ID. Rejected rows show a line number and a reason. If no rows are usable, the previous queue stays on screen.

| Column | Accepted values |
| --- | --- |
| order_id | Unique after trimming and conversion to uppercase |
| part, site | Text. All three text fields must start with a letter or digit and fit in 64 printable characters. |
| units, stock | Whole numbers up to 1,000,000. Units must be positive. Stock may be zero. |
| lead_days, due_days | Whole days up to 365. Lead time starts at one and due time may be zero. |
| supplier_late_pct | Integer from 0 to 100 |

The risk chart reflects the selected site. Search and risk filters narrow the queue, shipping preview and exports. Sorting changes the display order but never the set of orders being planned.

## Reproduce the results

```sh
python -m unittest -v
python benchmark.py
```

The 28 tests cover the CSV importer, scoring, scenarios, HTTP handlers, spending limits, input order, budget comparisons and the optimizer. The comparison script reads the same sample file as the dashboard.

To regenerate the model and sample in a separate Python environment, run

```sh
python -m pip install -r requirements.txt
python train.py
python -m unittest -v
```

Training generates 5,000 records with a fixed seed. A stratified split reserves 1,000 before the scaler and logistic regression are fitted. The training script checks that the exported coefficients reproduce the pipeline's probabilities. The dashboard loads those coefficients from `model.json`. Its 48 examples are generated separately.

| Held-out simulation metric | Result |
| --- | ---: |
| ROC AUC | 0.927 |
| Average precision | 0.787 |
| Positive class fraction | 0.216 |
| Brier score | 0.087 |

The generator and classifier share assumptions about what causes delays. These scores only describe the simulation. A real pilot would need historical orders, time-based validation, negotiated shipping rates and a way to account for shared inventory. Changing a model input does not prove that an intervention will deliver the predicted benefit.

## Implementation

`app.py` serves the local UI and four routes. `GET /api/sample` scores the demo, `POST /api/analyze` accepts CSV bytes, `POST /api/scenario` scores one JSON order and `POST /api/plan` accepts an orders array and an integer budget. The server listens on the local computer and does not store uploads.

`engine.py` contains validation and scoring. `planner.py` contains the tariff and both planning methods. The interface uses HTML, CSS and JavaScript without a build step. The project was developed with AI assistance.

# Zippto Night Owl: should midnight delivery stay?

**Answer:** End free night delivery now. Stop nights in Gurugram and Hyderabad. Run Bengaluru and Mumbai for four more weeks with the ₹25 fee, and keep a city only if it reaches 38 orders per store-night and stays positive after refunds.

| | |
|---|---|
| **Live dashboard** | ADD_STREAMLIT_LINK_HERE |
| **Report (PDF)** | [report/Zippto_Night_Owl_Report.pdf](report/Zippto_Night_Owl_Report.pdf) |
| **CFO memo (1 page)** | [report/CFO_Memo.pdf](report/CFO_Memo.pdf) |
| **Answer table with queries** | [answers/answer_table.md](answers/answer_table.md) |
| **Notebook** | [notebooks/zippto_night_owl.ipynb](notebooks/zippto_night_owl.ipynb) |

## Why

![Weekly lift from free delivery](report/chart_novelty.png)

- A night order loses ₹21.52 after rider, packaging and store cost. A day order earns ₹97.17.
- Free delivery lifted night orders per user by 14.9% (95% CI 10.0% to 19.7%), but the lift fell from 37% in week 1 to zero in week 8. It needs 66% to pay for itself.
- If everyone pays, Bengaluru earns ₹7.90 per night order and Mumbai roughly breaks even. Gurugram and Hyderabad still lose more than ₹40.
- **Main risk:** the cost sheet leaves refunds out. If Zippto bears them in full, all four cities lose money at night.

## Reproduce

1. `pip install -r requirements.txt`
2. Download the [dataset zip](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip) into `data/raw/`.
3. `python src/run_all.py` rebuilds every table and number, and stops if a data check fails.
4. `python src/verify.py` recalculates the 12 answers in separate pandas code and compares them.
5. `streamlit run app.py` opens the dashboard.

`python src/report.py` rebuilds the PDFs (needs `requirements-dev.txt` and `playwright install chromium`).

## Where things are

| Path | Contents |
|---|---|
| `sql/01_clean.sql` | Raw rows to clean orders |
| `sql/02_margin.sql` | Contribution margin and the store-night calendar |
| `sql/questions/` | One query per business question |
| `src/analysis.py` | Experiment, cohorts, paid-fee scenario, forecast |
| `src/ask.py` | "Ask the data": question to SQL with fixed rules |
| `app.py` | Streamlit dashboard |
| `outputs/` | Result tables behind the report and dashboard |

## Definitions

- **Night:** 00:00 to 04:00 IST. **Since launch:** from 28 September 2026, 00:00 IST.
- **Margin:** 22% × (GMV − discount) + delivery fee − rider − packaging − night store cost.
- **Refunds:** counted against the original order's time, not the refund's timestamp.
- **Experiment metrics:** averaged over every assigned customer, including those who never ordered.

Built with help from Claude, an AI assistant. The report's AI judgment section covers what it did, how it was checked and where it was wrong.

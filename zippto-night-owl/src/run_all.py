"""One command rebuilds everything:  python src/run_all.py   (run from the repo root)"""
import glob, os, re, sys, zipfile
import duckdb, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import analysis

if not os.path.exists("data/raw/orders.csv"):
    zips = glob.glob("data/raw/*.zip")
    if not zips: sys.exit("Put the dataset zip in data/raw/ first (link in the README).")
    zipfile.ZipFile(zips[0]).extractall("data/raw")
for d in ("data/clean", "outputs", "answers"): os.makedirs(d, exist_ok=True)

con = duckdb.connect()
for f in ("sql/01_clean.sql", "sql/02_margin.sql"): con.execute(open(f).read())
one = lambda s: con.execute(s).fetchone()[0]

# ---------- checks: stop rather than publish a wrong number
checks = {
 "every city spelling recognised": one("SELECT count(*) FROM std_orders WHERE city IS NULL") == 0,
 "order city always equals its store's city": one("SELECT count(*) FROM dedup_orders o JOIN stores s USING (store_id) WHERE o.city <> s.city") == 0,
 "copies of an order agree once standardised": one("""SELECT count(*) FROM (SELECT order_id FROM std_orders GROUP BY 1
     HAVING count(DISTINCT (customer_id, store_id, rider_id, city, ts_ist, status, gmv, discount, delivery_fee, promo_code, promised_minutes, delivered_minutes, is_test)) > 1)""") == 0,
 "UTC stamp if and only if legacy_pos": one("SELECT count(*) FROM raw_orders WHERE (created_at LIKE '%Z') <> (source_system = 'legacy_pos')") == 0,
 "every refund links to a delivered order": one("SELECT count(*) FROM refunds r LEFT JOIN orders o USING (order_id) WHERE o.order_id IS NULL") == 0,
 "no refund exceeds its order": one("SELECT count(*) FROM orders WHERE refund_gmv > gmv + 0.01") == 0,
 "no night orders before launch": one("SELECT count(*) FROM orders WHERE is_night AND NOT since_launch") == 0,
 "night orders only at night-enabled stores": one("SELECT count(*) FROM orders o JOIN stores s USING (store_id) WHERE is_night AND NOT night_enabled") == 0,
 "allocated store cost equals the full bill": abs(one("SELECT sum(store_cost) FROM order_margin") - one("SELECT sum(store_cost) FROM store_nights WHERE night_orders > 0")) < 0.01,
 "margin join kept every order": one("SELECT count(*) FROM order_margin") == one("SELECT count(*) FROM orders"),
}
for k, v in checks.items(): print("PASS" if v else "FAIL", k)
if not all(checks.values()): sys.exit("Data checks failed.")

# ---------- M1 data-quality log
dq = pd.DataFrame([
 ("City names: 13 spellings for 4 cities (incl. trailing spaces)", one("SELECT count(*) FROM std_orders WHERE raw_city <> city"), "Trim, lower-case and map to 4 names; every result checked against the store's city"),
 ("UTC timestamps mixed with IST (all legacy_pos rows)", one("SELECT count(*) FROM raw_orders WHERE created_at LIKE '%Z'"), "Add 5 h 30 min before deriving date, hour, night and launch flags"),
 ("Duplicate rows", one("SELECT count(*) - count(DISTINCT order_id) FROM raw_orders"), "Keep one row per order_id, after standardising"),
 ("Refunds stored as negative rows", one("SELECT count(*) FROM dedup_orders WHERE status='REFUNDED' AND NOT is_test"), "Move to a refund column on the original order; band by the original order's time"),
 ("Test orders (is_test, customer C_TEST_QA)", one("SELECT count(*) FROM dedup_orders WHERE is_test"), "Remove"),
 ("Cancelled orders", one("SELECT count(*) FROM dedup_orders WHERE status='CANCELLED' AND NOT is_test"), "Exclude: the brief asks for delivered orders"),
], columns=["issue", "rows_affected", "fix"]); dq.to_csv("outputs/data_quality.csv", index=False)
raw, dd = one("SELECT count(*) FROM raw_orders"), one("SELECT count(*) FROM dedup_orders")
fl, n = [("Raw rows", raw)], raw
for lab, k in [("minus duplicate rows", raw - dd), ("minus test orders", dq.rows_affected[4]), ("minus refund rows (kept as a column)", dq.rows_affected[3]), ("minus cancelled orders", dq.rows_affected[5])]:
    n -= k; fl.append((lab, -int(k)))
assert n == one("SELECT count(*) FROM orders"); fl.append(("Clean delivered orders", n))
pd.DataFrame(fl, columns=["step", "rows"]).to_csv("outputs/cleaning_funnel.csv", index=False)
con.execute("SELECT raw_city, city, count(*) AS n FROM std_orders GROUP BY ALL ORDER BY 2, 3 DESC").df().to_csv("outputs/city_mapping.csv", index=False)

# what each cleaning mistake would have done
traps = pd.DataFrame([
 ("Skip UTC to IST conversion", "Night orders since launch", one("SELECT count(*) FROM orders WHERE is_night"),
  one("SELECT count(*) FROM (SELECT DISTINCT ON (order_id) * FROM std_orders WHERE status='DELIVERED' AND NOT is_test) WHERE hour(replace(replace(raw_created_at,'T',' '),'Z','')::TIMESTAMP) < 4 AND replace(replace(raw_created_at,'T',' '),'Z','')::TIMESTAMP >= '2026-09-28'")),
 ("Band refunds by their own timestamp", "Night refund rate %", one("SELECT round(100*sum(refund_gmv)/sum(gmv),2) FROM orders WHERE is_night"),
  one("SELECT round(100*(SELECT sum(refund_gmv) FROM refunds WHERE refund_ts_ist >= '2026-09-28' AND hour(refund_ts_ist)<4)/(SELECT sum(gmv) FROM orders WHERE is_night),2)")),
 ("Count only exact-copy rows as duplicates", "Duplicate rows", raw - dd, raw - one("SELECT count(*) FROM (SELECT DISTINCT * EXCLUDE raw_row FROM raw_orders)")),
 ("Ignore night store cost", "Margin per night order (Rs)", one("SELECT round(avg(contribution_margin),2) FROM order_margin WHERE is_night"), one("SELECT round(avg(variable_margin),2) FROM order_margin WHERE is_night")),
], columns=["mistake", "metric", "correct", "wrong"]); traps.to_csv("outputs/cleaning_impact.csv", index=False)

# ---------- M2
con.execute("""SELECT hour_band, city, count(*) orders, avg(gmv) gmv, avg(net_revenue) net_revenue, avg(rider_cost) rider, avg(packaging_cost) packaging,
  avg(store_cost) store, avg(contribution_margin) margin FROM order_margin WHERE since_launch GROUP BY 1,2 ORDER BY 1,2""").df().to_csv("outputs/margin_by_band_city.csv", index=False)

# ---------- M3 answer table with queries
md, rows = ["# Answer table: the 12 business questions\n", "Generated by `python src/run_all.py`. The queries run on the tables built by `sql/01_clean.sql` and `sql/02_margin.sql`.\n"], []
for f in sorted(glob.glob("sql/questions/q*.sql")):
    sql = open(f).read().strip(); df = con.execute(sql).df(); no = int(re.search(r"q(\d+)", f)[1])
    title = re.match(r"-- Q\d+\. (.*)", sql)[1]
    hdr = "| " + " | ".join(df.columns) + " |\n|" + "---|" * len(df.columns)
    fmt = lambda v: f"{v:,.4f}".rstrip("0").rstrip(".") if isinstance(v, float) else (f"{v:,}" if not isinstance(v, str) else v)
    body = "\n".join("| " + " | ".join(fmt(v) for v in r) + " |" for r in df.itertuples(index=False))
    md.append(f"## Q{no}. {title}\n\n{hdr}\n{body}\n\n```sql\n{sql}\n```\n")
    rows.append(dict(question=no, title=title, answer="; ".join(", ".join(f"{k}={fmt(v)}" for k, v in zip(df.columns, r)) for r in df.itertuples(index=False)), query=sql))
open("answers/answer_table.md", "w").write("\n".join(md)); pd.DataFrame(rows).to_csv("answers/answer_table.csv", index=False)

res = analysis.run(con)

# ---------- compact files the dashboard reads
con.execute("""COPY (SELECT order_id, customer_id, store_id, city, ts_ist, order_date, order_hour::TINYINT order_hour, hour_band, is_night, since_launch, week_no::TINYINT week_no, experiment_group,
  gmv, discount, delivery_fee, refund_gmv, on_time, promo_code, net_revenue, rider_cost, packaging_cost, store_cost, variable_margin, contribution_margin
  FROM order_margin ORDER BY city, ts_ist) TO 'data/clean/orders.parquet' (FORMAT parquet, COMPRESSION zstd)""")
con.execute("COPY store_nights TO 'data/clean/store_nights.parquet' (FORMAT parquet)")
con.execute("COPY (SELECT e.customer_id, e.experiment_group, c.city FROM experiment e JOIN customers c USING (customer_id)) TO 'data/clean/assigned.parquet' (FORMAT parquet)")
print("Done.")

"""Second, independent calculation of the 12 answers in plain pandas, straight from the raw CSV.
It shares no code with the SQL. Run after run_all.py:  python src/verify.py"""
import json, sys
import pandas as pd
R = "data/raw/"
o = pd.read_csv(R + "orders.csv"); st = pd.read_csv(R + "stores.csv"); ex = pd.read_csv(R + "experiment_assignment.csv")
cost = json.load(open(R + "cost_sheet.json")); rider = pd.read_csv(R + "cost_rider_by_hour.csv").set_index("hour").rider_cost_per_order
A = {}
A["Q10"] = int(o.duplicated("order_id").sum()); A["Q11"] = int((o.source_system == "legacy_pos").sum())
o = o.drop_duplicates("order_id")
utc = o.source_system == "legacy_pos"
t = pd.to_datetime(o.created_at.str.replace("T", " ").str.rstrip("Z")); o["ts"] = t.where(~utc, t + pd.Timedelta(minutes=330))
o["city"] = o.store_id.map(st.set_index("store_id").city)          # city from the store, not from the messy text
o = o[~o.is_test]
rf = o[o.status == "REFUNDED"].assign(order_id=lambda d: d.order_id.str[:-2]).set_index("order_id").gmv.abs()
d = o[o.status == "DELIVERED"].copy(); A["Q1"] = len(d)
d["ref"] = d.order_id.map(rf).fillna(0); d["night"] = d.ts.dt.hour < 4; d = d[d.ts >= "2026-09-28"]
n, y = d[d.night], d[~d.night]
for c, v in d.groupby("city").apply(lambda g: g.gmv.sum() - g.ref.sum(), include_groups=False).items(): A["Q2 " + c] = v
A["Q3"] = 100 * len(n) / len(d)
sn = int(st.night_enabled.sum()) * ((d.ts.max().normalize() - pd.Timestamp("2026-09-28")).days + 1)
def vm(g): return (0.22 * (g.gmv - g.discount) + g.delivery_fee - g.ts.dt.hour.map(rider) - 7).sum()
for lab, g, s in (("night", n, sn * 2300), ("day", y, 0)):
    A["Q4 " + lab] = g.gmv.mean(); A["Q5 " + lab] = 100 * (g.delivered_minutes <= g.promised_minutes).mean()
    A["Q6 " + lab] = (vm(g) - s) / len(g); A["Q9 " + lab] = 100 * g.ref.sum() / g.gmv.sum()
for c, g in n.groupby("city"): A["Q7 " + c] = (vm(g) - st[(st.city == c) & st.night_enabled].shape[0] * sn / st.night_enabled.sum() * 2300) / len(g)
k = n.customer_id.value_counts(); A["Q8"] = 100 * (k >= 2).mean()
g = ex.assign(k=ex.customer_id.map(k).fillna(0)).groupby("experiment_group").k.mean()
A["Q12 free"], A["Q12 control"], A["Q12 lift"] = g.free_delivery, g.control, 100 * (g.free_delivery / g.control - 1)
text = pd.read_csv("answers/answer_table.csv").set_index("question").answer.str.replace(",", "")
bad = 0
for q, v in A.items():
    num = int(q.split()[0][1:]); shown = [float(x.split("=")[1].split()[0]) for x in text[num].replace(";", " ").split() if "=" in x and x.split("=")[1].replace(".", "").replace("-", "").isdigit()]
    ok = any(abs(x - v) < 0.0051 for x in shown); bad += not ok; print("MATCH " if ok else "DIFFER", q, round(v, 4))
sys.exit(1 if bad else 0)

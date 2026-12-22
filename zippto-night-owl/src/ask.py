"""'Ask the data': turns a plain-English question into SQL with fixed rules.
No language model, no API key: the same question always gives the same SQL, and the SQL is shown."""
import re

METRICS = [  # (words, label, SQL)
    (r"margin before|before store", "margin_before_store_cost", "avg(variable_margin)"),
    (r"total (margin|profit|loss)", "total_margin", "sum(contribution_margin)"),
    (r"margin|profit|loss|unit economics", "margin_per_order", "avg(contribution_margin)"),
    (r"refund rate|refund", "refund_rate_pct", "100.0*sum(refund_gmv)/sum(gmv)"),
    (r"on[- ]?time|late|punctual", "on_time_pct", "100.0*avg(on_time::INT)"),
    (r"net gmv", "net_gmv", "sum(gmv - refund_gmv)"),
    (r"aov|average order|basket|order value", "aov", "avg(gmv)"),
    (r"gmv|sales|revenue", "gmv", "sum(gmv)"),
    (r"discount|promo", "discount_per_order", "avg(discount)"),
    (r"repeat", "repeat_rate_pct", None),
    (r"customers|users|people", "customers", "count(DISTINCT customer_id)"),
    (r"orders?|demand|volume|how many", "orders", "count(*)"),
]
DIMS = [(r"(by|per|each|every|which|across|top|best|worst) (the )?(cit(y|ies))", "city"), (r"(by|per|each|every|which|across|top|best|worst) (the )?(stores?)", "store_id"),
        (r"(by|per|each|every|which) (the )?(hour band|band|time of day)", "hour_band"), (r"(by|per|each|every|which) (the )?hours?\b(?! band)", "order_hour"),
        (r"(by|per|each|every|which) (the )?week|weekly|trend|over time", "week_no"), (r"(by|per|each|every|which) (the )?(da(y|te)s?)\b|daily", "order_date"),
        (r"(by|per|each|every|which) (the )?(experiment|group)|free (delivery )?(vs|versus|and|or) control|control (vs|versus|and|or) free", "experiment_group"),
        (r"night (vs|versus|and|or) day|day (vs|versus|and|or) night|compare night", "if(is_night,'night','day')")]
CITIES = {"bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru", "mumbai": "Mumbai", "bombay": "Mumbai",
          "gurugram": "Gurugram", "gurgaon": "Gurugram", "hyderabad": "Hyderabad", "hyd": "Hyderabad"}


def to_sql(text):
    """Returns (sql, metric, dimension label, plain-English reading) or None if the question is not understood."""
    s = text.lower().strip()
    m = next((x for x in METRICS if re.search(x[0], s)), None)
    if not m: return None
    dims = [d for p, d in DIMS if re.search(p, s)][:2]
    where, read = [], []
    c = sorted({v for k, v in CITIES.items() if re.search(rf"\b{k}\b", s)})
    if c:
        where.append("city IN (" + ", ".join(f"'{x}'" for x in c) + ")"); read.append(" and ".join(c))
        if len(c) > 1 and "city" not in dims: dims = (["city"] + dims)[:2]
    nd = "if(is_night,'night','day')"
    if nd not in dims:
        if re.search(r"\bnights?\b|midnight", s): where.append("is_night"); read.append("night orders")
        elif re.search(r"\bday(time)? orders?\b|during the day|\bin the day\b", s): where.append("NOT is_night"); read.append("day orders")
    if "experiment_group" not in dims:
        if re.search(r"free[- ]delivery|free group", s): where.append("experiment_group = 'free_delivery'"); read.append("free-delivery group")
        elif "control" in s: where.append("experiment_group = 'control'"); read.append("control group")
    w = re.search(r"\bweek (\d{1,2})\b", s)
    if w: where.append(f"week_no = {int(w[1])}"); read.append(f"dataset week {int(w[1])}")
    elif re.search(r"before launch|pre[- ]launch", s): where.append("NOT since_launch"); read.append("before launch")
    elif re.search(r"all (16 )?weeks|all time|overall period", s): read.append("all 16 weeks")
    else: where.append("since_launch"); read.append("since launch")
    wh = "WHERE " + " AND ".join(where) if where else ""
    sel = [f"{d} AS {'period' if d == nd else d}" for d in dims]; names = ["period" if d == nd else d for d in dims]
    if m[1] == "repeat_rate_pct":
        inner = ", ".join(sel + ["customer_id", "count(*) AS k"])
        sql = f"SELECT {', '.join(names + ['round(100.0*avg((k >= 2)::INT), 2) AS repeat_rate_pct', 'count(*) AS customers'])}\nFROM (SELECT {inner} FROM orders {wh} GROUP BY ALL)"
        if names: sql += "\nGROUP BY ALL"
    else:
        sql = f"SELECT {', '.join(sel + [f'round({m[2]}, 2) AS {m[1]}'] + ([] if m[1] == 'orders' else ['count(*) AS orders']))}\nFROM orders {wh}"
        if dims: sql += "\nGROUP BY ALL"
    if dims:
        low = re.search(r"worst|lowest|least|most negative|bottom", s); high = re.search(r"best|highest|most|top|which", s)
        sql += f"\nORDER BY {m[1]} ASC" if low else (f"\nORDER BY {m[1]} DESC" if high else f"\nORDER BY {', '.join(names)}")
        sql += "\nLIMIT 200"
    return sql, m[1], names, f"{m[1].replace('_', ' ')}{' by ' + ' and '.join(names).replace('_', ' ') if names else ''}, {', '.join(read)}"

"""M4 experiment readout + bonus analyses. Reads the DuckDB tables built by run_all.py.

The unit of randomisation is the customer, so the unit of analysis is the customer:
every test uses one number per ASSIGNED customer (zero if they never ordered).
"""
import json
import numpy as np, pandas as pd
from scipy import stats

Z = 1.959964


def diff(t, c):
    """Difference in means with Welch 95% CI and p-value; lift CI by the delta method."""
    t, c = np.asarray(t, float), np.asarray(c, float)
    mt, mc = t.mean(), c.mean()
    vt, vc = t.var(ddof=1) / len(t), c.var(ddof=1) / len(c)
    d, se = mt - mc, np.sqrt(vt + vc)
    out = dict(free=mt, control=mc, diff=d, lo=d - Z * se, hi=d + Z * se, p=2 * stats.norm.sf(abs(d / se)))
    if mc > 0:
        r = mt / mc
        se_r = np.sqrt(vt / mc**2 + r**2 * vc / mc**2)
        out.update(lift=100 * (r - 1), lift_lo=100 * (r - 1 - Z * se_r), lift_hi=100 * (r - 1 + Z * se_r))
    return out


def ratio(nt, dt, nc, dc):
    """Per-order metric (AOV, margin per order) with customer-clustered delta-method errors."""
    def one(n, d):
        r = n.sum() / d.sum()
        return r, np.sum((n - r * d) ** 2) / d.sum() ** 2
    (rt, vt), (rc, vc) = one(nt, dt), one(nc, dc)
    d, se = rt - rc, np.sqrt(vt + vc)
    return dict(free=rt, control=rc, diff=d, lo=d - Z * se, hi=d + Z * se, p=2 * stats.norm.sf(abs(d / se)),
                lift=100 * d / rc, lift_lo=100 * (d - Z * se) / rc, lift_hi=100 * (d + Z * se) / rc)


def run(con, out="outputs"):
    q = lambda s: con.execute(s).df()
    res = {}
    u = q("""
      SELECT e.customer_id, e.experiment_group AS g, c.city,
        count(o.order_id) FILTER (is_night) AS night, count(o.order_id) FILTER (since_launch AND NOT is_night) AS day_post,
        count(o.order_id) FILTER (NOT since_launch) AS day_pre,
        coalesce(sum(o.gmv) FILTER (is_night), 0) AS night_gmv,
        coalesce(sum(o.variable_margin) FILTER (is_night), 0) AS night_vm,
        coalesce(sum(o.variable_margin) FILTER (since_launch), 0) AS all_vm,
        coalesce(sum(o.gmv) FILTER (NOT since_launch), 0) AS pre_gmv
      FROM experiment e JOIN customers c USING (customer_id) LEFT JOIN order_margin o USING (customer_id)
      GROUP BY ALL ORDER BY e.customer_id""")
    T, C = u[u.g == "free_delivery"], u[u.g == "control"]

    # ---- 1. randomisation checks
    res["n_free"], res["n_control"] = len(T), len(C)
    res["srm_p"] = float(stats.chisquare([len(T), len(C)]).pvalue)
    res["city_balance_p"] = float(stats.chi2_contingency(pd.crosstab(u.city, u.g))[1])
    res["pre_orders"] = diff(T.day_pre, C.day_pre)
    res["pre_gmv"] = diff(T.pre_gmv, C.pre_gmv)
    fee = q("SELECT experiment_group g, delivery_fee, count(*) n FROM orders WHERE is_night GROUP BY ALL ORDER BY ALL")
    res["fee_by_group"] = fee.to_dict("records")

    # ---- 2. effects
    rows = []
    add = lambda name, r: rows.append(dict(metric=name, **r))
    add("Conversion: any night order", diff(T.night > 0, C.night > 0))
    add("Night orders per assigned user", diff(T.night, C.night))
    tb, cb = T[T.night > 0], C[C.night > 0]
    add("Night orders per night customer", diff(tb.night, cb.night))
    add("Night AOV (Rs)", ratio(T.night_gmv.values, T.night.values, C.night_gmv.values, C.night.values))
    add("Margin per night order before store cost (Rs)", ratio(T.night_vm.values, T.night.values, C.night_vm.values, C.night.values))
    add("Night margin per assigned user before store cost (Rs)", diff(T.night_vm, C.night_vm))
    add("Day orders per assigned user", diff(T.day_post, C.day_post))
    add("Total margin per assigned user, day + night (Rs)", diff(T.all_vm, C.all_vm))
    eff = pd.DataFrame(rows)
    eff.to_csv(f"{out}/experiment_effects.csv", index=False)

    # robustness: regression adjustment (pre-period orders + city), and a permutation test
    X = np.column_stack([np.ones(len(u)), u.g == "free_delivery", u.day_pre, pd.get_dummies(u.city, drop_first=True)]).astype(float)
    y = u.night.values.astype(float)
    XtXi = np.linalg.inv(X.T @ X); b = XtXi @ X.T @ y; e = y - X @ b
    se = np.sqrt((XtXi @ (X.T * e**2) @ X @ XtXi)[1, 1])
    res["adjusted"] = dict(diff=b[1], lo=b[1] - Z * se, hi=b[1] + Z * se)
    rng = np.random.default_rng(7); obs = T.night.mean() - C.night.mean(); nt = len(T); tot = y.sum()
    perm = np.array([(s := rng.permutation(y)[:nt].sum()) / nt - (tot - s) / (len(y) - nt) for _ in range(5000)])
    res["perm_p"] = float((np.sum(np.abs(perm) >= abs(obs)) + 1) / 5001)

    # ---- 3. novelty: weekly effect + a customer-level trend test
    w = q("""SELECT e.customer_id, w.w, count(o.order_id) n FROM experiment e CROSS JOIN (SELECT unnest(range(9, 17)) w) w
             LEFT JOIN orders o ON o.customer_id = e.customer_id AND o.week_no = w.w AND o.is_night
             GROUP BY ALL""").pivot(index="customer_id", columns="w", values="n").loc[u.customer_id]
    M, isT = w.values.astype(float), (u.g == "free_delivery").values
    wk = pd.DataFrame([dict(launch_week=i + 1, **diff(M[isT, i], M[~isT, i])) for i in range(8)])
    wk.to_csv(f"{out}/experiment_weekly.csv", index=False)
    k = np.arange(8) - 3.5
    res["trend"] = diff(M[isT] @ k / (k @ k), M[~isT] @ k / (k @ k))
    res["free_trend_only"], res["control_trend_only"] = float((M[isT] @ k / (k @ k)).mean()), float((M[~isT] @ k / (k @ k)).mean())
    res["first4"], res["last4"] = diff(M[isT, :4].sum(1), M[~isT, :4].sum(1)), diff(M[isT, 4:].sum(1), M[~isT, 4:].sum(1))
    res["last2"] = diff(M[isT, 6:].sum(1), M[~isT, 6:].sum(1))

    # ---- 4. cost of an incremental order
    d = eff.set_index("metric").loc["Night orders per assigned user", "diff"]
    inc = d * len(T)
    fee_cost = 25 * T.night.sum()
    res["incremental_orders"], res["fee_waived"] = float(inc), float(fee_cost)
    res["fee_per_incremental"] = float(fee_cost / inc)
    vm = eff.set_index("metric").loc["Night margin per assigned user before store cost (Rs)"]
    res["experiment_margin_loss"] = {k2: float(vm[k2] * len(T)) for k2 in ("diff", "lo", "hi")}

    # ---- 5. habit: does the free group keep coming back?  first-night-order cohorts
    coh = q("""WITH f AS (SELECT customer_id, min(week_no) fw FROM orders WHERE is_night GROUP BY 1)
               SELECT fw - 8 AS first_week, experiment_group g, o.week_no - fw AS weeks_later, count(DISTINCT o.customer_id) AS active
               FROM f JOIN orders o USING (customer_id) WHERE is_night GROUP BY ALL ORDER BY ALL""")
    size = coh[coh.weeks_later == 0].set_index(["first_week", "g"]).active
    coh["cohort_size"] = [size[(a, b)] for a, b in zip(coh.first_week, coh.g)]
    coh["retained_pct"] = 100 * coh.active / coh.cohort_size
    coh.to_csv(f"{out}/night_cohorts.csv", index=False)
    rep = lambda D: (D.night >= 2).sum() / (D.night > 0).sum()
    res["repeat_free"], res["repeat_control"] = float(rep(T)), float(rep(C))

    # ---- 6. "what if everyone pays Rs 25": control-group behaviour scaled to every customer
    sn = q("SELECT city, sum(store_cost) cost, count(*) sn FROM store_nights GROUP BY 1 ORDER BY 1").set_index("city")
    rows = []
    for name, sub in [(c, u[u.city == c]) for c in sn.index] + [("All 4 cities", u)]:
        cost, nsn = (sn.cost.sum(), sn.sn.sum()) if name.startswith("All") else (sn.cost[name], sn.sn[name])
        cc = sub[sub.g == "control"]; N = len(sub)
        a, bb = cc.night_vm.mean() * N, np.sqrt(cc.night_vm.var(ddof=1) / len(cc)) * N
        paid_orders = cc.night.mean() * N
        # the bootstrap-free CI for profit per order also uses the delta method
        r = (cc.night_vm.sum() - cost / N * len(cc)) / cc.night.sum()
        z = cc.night_vm - cost / N - r * cc.night
        se_r = np.sqrt(len(cc) * z.var(ddof=1)) / cc.night.sum()
        now = sub.night_vm.sum() - cost
        rows.append(dict(city=name, store_nights=nsn, orders_per_store_night_now=sub.night.sum() / nsn,
            margin_total_now=now, margin_per_order_now=now / sub.night.sum(),
            orders_per_store_night_paid=paid_orders / nsn, margin_before_store_paid=cc.night_vm.sum() / cc.night.sum(),
            breakeven_orders_paid=2300 / (cc.night_vm.sum() / cc.night.sum()),
            margin_total_paid=a - cost, margin_total_paid_lo=a - cost - Z * bb, margin_total_paid_hi=a - cost + Z * bb,
            margin_per_order_paid=r, mpo_paid_lo=r - Z * se_r, mpo_paid_hi=r + Z * se_r))
    sc = pd.DataFrame(rows); sc.to_csv(f"{out}/paid_fee_scenario.csv", index=False)

    # refund sensitivity: the cost sheet ignores refunds
    rf = q("""SELECT if(is_night,'night','day') period, avg(contribution_margin) base, avg(refund_gmv) refund_per_order,
              avg(contribution_margin) - 0.22*avg(refund_gmv) AS lose_margin_only, avg(contribution_margin)-avg(refund_gmv) AS lose_full_refund
              FROM order_margin WHERE since_launch GROUP BY 1 ORDER BY 1 DESC""")
    rf.to_csv(f"{out}/refund_sensitivity.csv", index=False)
    rc = q("""SELECT city, avg(refund_gmv) r FROM orders WHERE is_night AND experiment_group='control' GROUP BY 1""").set_index("city").r
    res["paid_after_full_refund"] = {c: float(sc.set_index("city").margin_per_order_paid[c] - rc[c]) for c in rc.index}

    # ---- 7. bonus: do night users order more in the day?
    u["night_user"] = u.night > 0
    b7 = u.groupby("night_user").agg(users=("night", "size"), day_pre=("day_pre", "mean"), day_post=("day_post", "mean")).reset_index()
    b7.to_csv(f"{out}/night_users_day_orders.csv", index=False)
    N1, N0 = u[u.night_user], u[~u.night_user]
    res["day_raw_gap"] = diff(N1.day_post, N0.day_post)
    res["day_did"] = diff(N1.day_post - N1.day_pre, N0.day_post - N0.day_pre)
    res["day_itt"] = diff(T.day_post, C.day_post)
    res["day_itt_did"] = diff(T.day_post - T.day_pre, C.day_post - C.day_pre)

    # ---- 8. bonus: 4-week forecast, method chosen by rolling-origin backtest
    s = q("SELECT order_date d, count(*) n FROM orders WHERE is_night GROUP BY 1 ORDER BY 1"); y = s.n.values.astype(float); D = len(y)
    dow = pd.to_datetime(s.d).dt.dayofweek.values
    def m_mean(y, dw, h, k): return np.repeat(y[-k:].mean(), h)
    def m_dow(y, dw, h, k):
        fut = (dw[-1] + 1 + np.arange(h)) % 7
        return np.array([y[-k:][dw[-k:] == f].mean() for f in fut])
    def m_trend(y, dw, h, k):
        x = np.log(np.arange(1, len(y) + 1)); A = np.column_stack([np.ones(len(y)), x]); bb = np.linalg.lstsq(A, y, rcond=None)[0]
        return bb[0] + bb[1] * np.log(len(y) + 1 + np.arange(h))
    models = {"Seasonal naive (last week)": (m_dow, 7), "Mean of last 14 days": (m_mean, 14), "Mean of last 28 days": (m_mean, 28),
              "Weekday mean, last 28 days": (m_dow, 28), "Log-decay trend": (m_trend, 0)}
    bt = []
    for nm, (f, kk) in models.items():
        errs = [np.abs(f(y[:o], dow[:o], 14, kk) - y[o:o + 14]) / y[o:o + 14] for o in (28, 35, 42)]
        bt.append(dict(model=nm, mape_pct=100 * np.mean(errs)))
    bt = pd.DataFrame(bt).sort_values("mape_pct"); bt.to_csv(f"{out}/forecast_backtest.csv", index=False)
    best = bt.model.iloc[0]; f, kk = models[best]
    fc = f(y, dow, 28, kk)
    resid = np.concatenate([y[o:o + 14] - f(y[:o], dow[:o], 14, kk) for o in (28, 35, 42)])
    sd = np.sqrt(np.mean(resid**2)); lvl = sd / np.sqrt(3)  # conservative level uncertainty for weekly totals
    F = pd.DataFrame(dict(date=pd.date_range(pd.to_datetime(s.d.iloc[-1]) + pd.Timedelta(days=1), periods=28), forecast=fc, lo=fc - Z * sd, hi=fc + Z * sd))
    F["week"] = np.arange(28) // 7 + 1; F.to_csv(f"{out}/forecast_daily.csv", index=False)
    s.rename(columns={"d": "date", "n": "orders"}).to_csv(f"{out}/night_daily_actual.csv", index=False)
    W = F.groupby("week").agg(start=("date", "min"), forecast=("forecast", "sum")).reset_index()
    wsd = np.sqrt(7 * sd**2 + (7 * lvl) ** 2); W["lo"], W["hi"] = W.forecast - Z * wsd, W.forecast + Z * wsd
    W.to_csv(f"{out}/forecast_weekly.csv", index=False)
    res["forecast_model"], res["forecast_mape"] = best, float(bt.mape_pct.iloc[0])

    # ---- 9. decision support
    v_free, v_ctrl = T.night_vm.sum() / T.night.sum(), C.night_vm.sum() / C.night.sum()
    res["breakeven_lift_pct"] = float(100 * (v_ctrl / v_free - 1))
    wk_t, wk_c = M[isT], M[~isT]
    res["on_time_night_at_10min"] = float(q("SELECT 100*avg((delivered_minutes <= 10)::INT) x FROM orders WHERE is_night").x[0])
    res["avg_minutes"] = q("SELECT if(is_night,'night','day') p, avg(delivered_minutes) m FROM orders WHERE since_launch GROUP BY 1").set_index("p").m.to_dict()
    # closing two cities is only wrong if enough of their night users' DAY orders leave too
    sc_i = sc.set_index("city"); saved = -(sc_i.margin_total_paid["Gurugram"] + sc_i.margin_total_paid["Hyderabad"])
    dm = q("""SELECT sum(contribution_margin) x FROM order_margin WHERE since_launch AND NOT is_night AND city IN ('Gurugram','Hyderabad')
              AND customer_id IN (SELECT customer_id FROM orders WHERE is_night)""").x[0]
    res["close2_saving"], res["close2_day_margin_at_risk"], res["close2_breakeven_day_loss_pct"] = float(saved), float(dm), float(100 * saved / dm)
    # demand if everyone pays: control rate over the last 28 nights, scaled to all customers
    pf = q("""WITH n AS (SELECT o.city, count(*) k FROM orders o WHERE is_night AND experiment_group='control' AND order_date > (SELECT max(order_date) - 28 FROM orders) GROUP BY 1),
              u AS (SELECT c.city, count(*) tot, count(*) FILTER (experiment_group='control') ctl FROM experiment JOIN customers c USING (customer_id) GROUP BY 1)
              SELECT city, k * tot / ctl / 4 AS orders_per_week, k * tot / ctl / 28 / 4 AS orders_per_store_night FROM n JOIN u USING (city) ORDER BY 2 DESC""")
    pf.to_csv(f"{out}/forecast_paid_by_city.csv", index=False)
    json.dump(res, open(f"{out}/results.json", "w"), indent=1, default=float)
    return res

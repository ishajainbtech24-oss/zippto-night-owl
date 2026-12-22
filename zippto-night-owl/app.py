import json, os, sys
import duckdb, pandas as pd, plotly.graph_objects as go, streamlit as st

ROOT = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(ROOT, "src"))
from ask import to_sql

st.set_page_config(page_title="Zippto Night Owl", page_icon="🌙", layout="wide")
BLUE, ORANGE, AQUA, RED, GREY, INK, MUTE = "#257de0", "#f47230", "#00b894", "#ec4647", "#b9bec7", "#191919", "#666666"
st.markdown("<style>.block-container{padding-top:2.6rem;max-width:1280px} [data-testid=stMetric]{background:#f5f6f8;border-radius:10px;padding:12px 14px} [data-testid=stMetricValue]{font-size:1.55rem}</style>", unsafe_allow_html=True)


@st.cache_resource
def db():
    c = duckdb.connect()
    for t, f in (("orders", "orders"), ("store_nights", "store_nights"), ("assigned", "assigned")):
        c.execute(f"CREATE TABLE {t} AS FROM '{ROOT}/data/clean/{f}.parquet'")
    c.execute("SET enable_external_access = false")
    return c


def q(sql, params=None): return db().cursor().execute(sql, params or []).df()
@st.cache_data
def out(name): return pd.read_csv(f"{ROOT}/outputs/{name}.csv")
R = json.load(open(f"{ROOT}/outputs/results.json"))


def rs(v, d=2): return "–" if pd.isna(v) else f"{'−' if v < 0 else ''}₹{abs(v):,.{d}f}"
def cr(v): return "–" if pd.isna(v) else (f"₹{v/1e7:,.2f} Cr" if abs(v) >= 1e7 else f"₹{v/1e5:,.2f} L")
def style(f, h=320, legend=True, ytitle=None, zero=False):
    f.update_layout(height=h, margin=dict(l=8, r=8, t=28, b=8), paper_bgcolor="white", plot_bgcolor="white", font=dict(color=INK, size=13),
                    showlegend=legend, legend=dict(orientation="h", y=1.12, x=0), hoverlabel=dict(bgcolor="white"), bargap=.35)
    f.update_xaxes(showgrid=False, linecolor="#d9dce1"); f.update_yaxes(gridcolor="#eceef1", zeroline=zero, zerolinecolor="#8d939c", title=ytitle)
    return f
def show(f, key): st.plotly_chart(f, width="stretch", key=key, config={"displayModeBar": False})


# ------------------------------------------------------------------ filters
st.title("Zippto Night Owl")
st.caption("Midnight–4 AM delivery: orders, unit economics and the free-delivery experiment. Cleaned, delivered orders; all times IST. Launch = 28 Sep 2026 (dataset week 9).")
f1, f2, f3, f4 = st.columns([1.2, 1.5, 1.6, 1.1])
cities = f1.multiselect("City", ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"], placeholder="All cities")
bands = f2.multiselect("Hour band", ["1. Night 00-04", "2. Morning 06-10", "3. Midday 10-16", "4. Evening 16-22", "5. Late 22-24"], placeholder="All hours", format_func=lambda s: s[3:])
weeks = f3.slider("Dataset week (launch = week 9)", 1, 16, (9, 16))
group = f4.selectbox("Experiment group", ["All", "free_delivery", "control"], format_func=lambda s: {"All": "All", "free_delivery": "Free delivery", "control": "Control"}[s])
W, P = ["week_no BETWEEN ? AND ?"], [*weeks]
if cities: W.append(f"city IN ({','.join('?' * len(cities))})"); P += cities
if bands: W.append(f"hour_band IN ({','.join('?' * len(bands))})"); P += bands
if group != "All": W.append("experiment_group = ?"); P.append(group)
W = " AND ".join(W)
AGG = """count(*) orders, sum(gmv) gmv, avg(gmv) aov, avg(contribution_margin) margin, 100*avg(on_time::INT) on_time, 100*sum(refund_gmv)/sum(gmv) refund_rate"""

t1, t2, t3, t4, t5, t6, t7 = st.tabs(["Overview", "Drill-down", "Unit economics", "Experiment", "Forecast", "Ask the data", "Data quality"])

with t1:
    k = q(f"SELECT {AGG} FROM orders WHERE {W}", P).iloc[0]
    if not k.orders:
        st.warning("No orders match these filters. Night orders exist only from week 9.")
    else:
        rep = q(f"SELECT 100*avg((k>=2)::INT) r FROM (SELECT count(*) k FROM orders WHERE {W} GROUP BY customer_id)", P).r[0]
        for c, (l, v, h) in zip(st.columns(6), [
            ("Orders", f"{int(k.orders):,}", None), ("GMV", cr(k.gmv), "Before refunds"), ("AOV", rs(k.aov), "GMV per order"),
            ("Margin per order", rs(k.margin), "22% × (GMV − discount) + delivery fee − rider − packaging − night store cost"),
            ("Repeat rate", f"{rep:.1f}%", "Customers in this selection with 2+ orders in it"), ("On-time", f"{k.on_time:.1f}%", "Delivered within the promised minutes: 15 at night, 10 in the day")]):
            c.metric(l, v, help=h)
        wk = q(f"SELECT week_no, if(is_night,'Night','Day') p, {AGG} FROM orders WHERE {W} GROUP BY 1,2 ORDER BY 1", P)
        a, b = st.columns(2)
        for col, y, title, ht in ((a, "orders", "Orders per week", "%{y:,}"), (b, "margin", "Margin per order (₹)", "₹%{y:.2f}")):
            fig = go.Figure()
            for p, clr in (("Night", BLUE), ("Day", ORANGE)):
                d = wk[wk.p == p]
                if len(d): fig.add_scatter(x=d.week_no, y=d[y], name=p, mode="lines+markers", line=dict(color=clr, width=2), marker=dict(size=8), hovertemplate=ht)
            style(fig, zero=(y == "margin")).update_layout(hovermode="x unified"); fig.update_xaxes(title="Dataset week", dtick=1); fig.update_yaxes(rangemode="tozero")
            with col: st.markdown(f"**{title}**"); show(fig, y)
        hr = q(f"SELECT order_hour, {AGG} FROM orders WHERE {W} GROUP BY 1 ORDER BY 1", P)
        a, b = st.columns(2)
        with a:
            st.markdown("**Orders by hour (IST)**"); show(style(go.Figure(go.Bar(x=hr.order_hour, y=hr.orders, marker_color=BLUE, hovertemplate="%{x}:00 · %{y:,} orders<extra></extra>")), legend=False), "hr")
        with b:
            st.markdown("**Margin per order by hour (₹)**"); show(style(go.Figure(go.Bar(x=hr.order_hour, y=hr.margin, marker_color=[RED if v < 0 else BLUE for v in hr.margin], hovertemplate="%{x}:00 · ₹%{y:.2f}<extra></extra>")), legend=False, zero=True), "hm")
        with st.expander("Table view"): st.dataframe(wk.rename(columns={"p": "period"}).round(2), hide_index=True, width="stretch")

FMT = {"orders": st.column_config.NumberColumn("Orders", format="localized"), "gmv": st.column_config.NumberColumn("GMV (₹)", format="localized"),
       "aov": st.column_config.NumberColumn("AOV (₹)", format="%.2f"), "margin": st.column_config.NumberColumn("Margin / order (₹)", format="%.2f"),
       "on_time": st.column_config.NumberColumn("On-time %", format="%.1f"), "refund_rate": st.column_config.NumberColumn("Refund rate %", format="%.2f")}
with t2:
    st.caption("Click a row's checkbox to go down a level: city → store → date → individual orders. The filters above still apply.")
    def level(dim, extra, params, key, title):
        d = q(f"SELECT {dim}, {AGG} FROM orders WHERE {W}{extra} GROUP BY 1 ORDER BY 1", P + params)
        if dim == "order_date": d[dim] = d[dim].astype(str).str[:10]
        d["gmv"] = d.gmv.round(0)
        st.markdown(f"**{title}**")
        e = st.dataframe(d, hide_index=True, width="stretch", column_config=FMT, on_select="rerun", selection_mode="single-row", key=key, height=min(38 + 35 * max(len(d), 1), 330))
        r = e.selection.rows
        return d[dim].iloc[r[0]] if r and r[0] < len(d) else None
    c = level("city", "", [], "l1", "Cities")
    if c:
        s = level("store_id", " AND city = ?", [c], f"l2{c}", f"Stores in {c}")
        if s:
            dt = level("order_date", " AND store_id = ?", [s], f"l3{s}", f"Dates at {s}")
            if dt:
                st.markdown(f"**Orders at {s} on {dt}**")
                st.dataframe(q(f"""SELECT order_id, strftime(ts_ist,'%H:%M') AS time_ist, experiment_group, gmv, discount, delivery_fee, refund_gmv, on_time, round(net_revenue,2) net_revenue,
                    rider_cost, packaging_cost, round(store_cost,2) store_cost, round(contribution_margin,2) contribution_margin FROM orders WHERE {W} AND store_id=? AND order_date=?::DATE ORDER BY ts_ist""", P + [s, dt]), hide_index=True, width="stretch")

with t3:
    u = q(f"""SELECT hour_band, city, count(*) orders, avg(net_revenue) nr, avg(rider_cost) rider, avg(packaging_cost) pack, avg(store_cost) store, avg(contribution_margin) margin
              FROM orders WHERE {W} GROUP BY 1,2 ORDER BY 1,2""", P)
    if len(u):
        st.markdown("**Contribution margin per order by hour band and city (₹)**")
        pv = u.pivot(index="hour_band", columns="city", values="margin"); m = max(abs(pv.min().min()), abs(pv.max().max()))
        fig = go.Figure(go.Heatmap(z=pv.values, x=pv.columns, y=[i[3:] for i in pv.index], zmid=0, zmin=-m, zmax=m, colorscale=[[0, RED], [.5, "#f0f0f0"], [1, BLUE]], xgap=2, ygap=2,
                                   text=[[rs(v) for v in r] for r in pv.values], texttemplate="%{text}", hovertemplate="%{y}, %{x}: %{text}<extra></extra>", showscale=False))
        style(fig, 300, False).update_yaxes(autorange="reversed"); show(fig, "heat")
        st.markdown("**The build-up, per order (₹)**")
        st.dataframe(u.assign(hour_band=u.hour_band.str[3:]).round(2).rename(columns=dict(hour_band="Hour band", city="City", orders="Orders", nr="Net revenue", rider="− Rider", pack="− Packaging", store="− Night store", margin="= Margin")), hide_index=True, width="stretch")
        st.caption("Night store cost is ₹2,300 per night-enabled store per night, split across that store-night's orders. With one experiment group selected, only that group's share is counted.")
    st.markdown("**What if every night customer paid the ₹25 fee?** (since launch, all weeks; does not follow the filters)")
    s = out("paid_fee_scenario")
    st.dataframe(s[["city", "orders_per_store_night_now", "margin_per_order_now", "orders_per_store_night_paid", "breakeven_orders_paid", "margin_per_order_paid", "mpo_paid_lo", "mpo_paid_hi", "margin_total_paid"]].round(2).rename(columns=dict(
        city="City", orders_per_store_night_now="Orders / store-night now", margin_per_order_now="Margin / order now", orders_per_store_night_paid="Orders / store-night if all pay", breakeven_orders_paid="Break-even orders",
        margin_per_order_paid="Margin / order if all pay", mpo_paid_lo="95% low", mpo_paid_hi="95% high", margin_total_paid="8-week margin if all pay")), hide_index=True, width="stretch")

with t4:
    st.caption("All assigned customers, since launch. The experiment tab does not follow the filters: slicing a randomised test after the fact invites false findings.")
    e = out("experiment_effects").set_index("metric"); w = out("experiment_weekly"); L = e.loc["Night orders per assigned user"]
    for c, (a, b, h) in zip(st.columns(4), [
        ("Lift in night orders / user", f"+{L.lift:.1f}%", f"95% CI {L.lift_lo:.1f}% to {L.lift_hi:.1f}%"), ("Lift in week 1 → week 8", f"{w.lift[0]:.0f}% → {abs(round(w.lift[7])):.0f}%", "Novelty effect"),
        ("Lift needed to pay for itself", f"+{R['breakeven_lift_pct']:.0f}%", "Before store cost"), ("Fee waived per extra order", f"₹{R['fee_per_incremental']:.0f}", "₹25 × all free orders ÷ extra orders")]): c.metric(a, b, help=h)
    st.markdown("**The lift fades to zero by week 8** (weekly lift in night orders per assigned user, 95% CI)")
    fig = go.Figure(go.Scatter(x=w.launch_week, y=w.lift, mode="lines+markers", line=dict(color=BLUE, width=2), marker=dict(size=9), error_y=dict(type="data", symmetric=False, array=w.lift_hi - w.lift, arrayminus=w.lift - w.lift_lo, color=BLUE, thickness=1.5, width=5), hovertemplate="Week %{x}: %{y:.1f}%<extra></extra>"))
    fig.add_hline(y=R["breakeven_lift_pct"], line=dict(color=RED, dash="dash", width=1.5), annotation_text=f"needed to pay for itself: +{R['breakeven_lift_pct']:.0f}%", annotation_position="top right")
    style(fig, 340, False, "Lift %", True); fig.update_xaxes(title="Week since launch", dtick=1); show(fig, "nov")
    st.markdown("**Effects**"); x = e.reset_index()[["metric", "free", "control", "diff", "lo", "hi", "lift", "p"]]
    x["p"] = x.p.map(lambda v: "<0.0001" if v < 1e-4 else f"{v:.4f}")
    st.dataframe(x.round(3).rename(columns=dict(metric="Metric", free="Free delivery", control="Control", diff="Difference", lo="95% low", hi="95% high", lift="Lift %", p="p-value")), hide_index=True, width="stretch")
    st.markdown(f"**Is the split fair?** {R['n_free']:,} free vs {R['n_control']:,} control (sample-ratio p = {R['srm_p']:.2f}); city mix p = {R['city_balance_p']:.2f}; pre-launch orders per user {R['pre_orders']['free']:.3f} vs {R['pre_orders']['control']:.3f} (p = {R['pre_orders']['p']:.2f}). No sign of a problem.")

with t5:
    a, f, wf = out("night_daily_actual"), out("forecast_daily"), out("forecast_weekly")
    st.markdown("**Night orders per day: actual and 4-week forecast** (current set-up: 4 cities, half of users free)")
    fig = go.Figure()
    fig.add_scatter(x=f.date, y=f.hi, line=dict(width=0), hoverinfo="skip", showlegend=False); fig.add_scatter(x=f.date, y=f.lo, fill="tonexty", fillcolor="rgba(244,114,48,.18)", line=dict(width=0), name="95% range", hoverinfo="skip")
    fig.add_scatter(x=a.date, y=a.orders, name="Actual", line=dict(color=BLUE, width=2), hovertemplate="%{y:,}"); fig.add_scatter(x=f.date, y=f.forecast, name="Forecast", line=dict(color=ORANGE, width=2), hovertemplate="%{y:,.0f}")
    style(fig, 360).update_layout(hovermode="x unified"); fig.update_yaxes(rangemode="tozero"); show(fig, "fc")
    x, y = st.columns(2)
    x.dataframe(wf.round(0).rename(columns=dict(week="Week", start="Starts", forecast="Night orders", lo="95% low", hi="95% high")), hide_index=True, width="stretch")
    y.dataframe(out("forecast_backtest").round(2).rename(columns=dict(model="Method tested", mape_pct="Error % (3 backtests, 14 days ahead)")), hide_index=True, width="stretch")
    st.markdown("**Expected weekly night orders if everyone pays ₹25** (control group's last 28 nights, scaled up)")
    st.dataframe(out("forecast_paid_by_city").round(1).rename(columns=dict(city="City", orders_per_week="Orders per week", orders_per_store_night="Orders per store-night")), hide_index=True, width="stretch")

with t6:
    st.caption("Ask in plain English. Fixed rules, not a language model, turn the question into SQL, so answers are repeatable and you can check the query. Defaults to since launch.")
    ex = ["Which city has the worst night margin?", "Night orders by week for free vs control", "On-time % night vs day", "Refund rate at night by city", "Night repeat rate in Mumbai and Bengaluru"]
    st.session_state.setdefault("log", [])
    ask = None
    for c, e_ in zip(st.columns(len(ex)), ex):
        if c.button(e_, width="stretch"): ask = e_
    ask = st.chat_input("e.g. AOV by hour band in Hyderabad") or ask
    if ask: st.session_state.log.insert(0, ask)
    for i, text in enumerate(st.session_state.log[:6]):
        st.chat_message("user").write(text)
        with st.chat_message("assistant"):
            r = to_sql(text)
            if not r:
                st.write("I couldn't match that to a metric. Try orders, GMV, AOV, margin, on-time, refund rate, discount, customers or repeat rate, split by city, store, hour, week or experiment group.")
                continue
            sql, m, dims, read = r; d = q(sql)
            st.write(f"I read this as: **{read}**.")
            if d.empty: st.write("No orders match.")
            elif not dims: st.metric(m.replace("_", " "), f"{d[m][0]:,.2f}" if m not in ("orders", "customers") else f"{int(d[m][0]):,}")
            else: st.dataframe(d, hide_index=True, width="stretch")
            with st.expander("SQL"): st.code(sql, language="sql")

with t7:
    a, b = st.columns([1.7, 1])
    a.markdown("**Issues found and fixed**"); a.dataframe(out("data_quality").rename(columns=dict(issue="Issue", rows_affected="Rows affected", fix="Fix")), hide_index=True, width="stretch")
    b.markdown("**From raw to clean**"); b.dataframe(out("cleaning_funnel").rename(columns=dict(step="Step", rows="Rows")), hide_index=True, width="stretch")
    st.markdown("**What each mistake would have done to the numbers**"); st.dataframe(out("cleaning_impact").rename(columns=dict(mistake="Mistake", metric="Metric", correct="Correct", wrong="With the mistake")), hide_index=True, width="stretch")
    st.caption("Issue counts are in raw rows for city names and UTC, and after de-duplication for the rest, so the funnel adds up exactly.")

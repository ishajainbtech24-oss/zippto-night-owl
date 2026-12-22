"""Builds the charts and both PDFs from outputs/.  python src/report.py   (needs matplotlib + playwright)"""
import base64, json, re
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, pandas as pd
O = lambda n: pd.read_csv(f"outputs/{n}.csv")
R = json.load(open("outputs/results.json"))
E, W, S, U = O("experiment_effects").set_index("metric"), O("experiment_weekly"), O("paid_fee_scenario").set_index("city"), O("margin_by_band_city")
DQ, FU, IMP, RS = O("data_quality"), O("cleaning_funnel"), O("cleaning_impact"), O("refund_sensitivity").set_index("period")
FW, BT, FP, FD, AC = O("forecast_weekly"), O("forecast_backtest"), O("forecast_paid_by_city"), O("forecast_daily"), O("night_daily_actual")
NU = O("night_users_day_orders").set_index("night_user"); AN = pd.read_csv("answers/answer_table.csv").set_index("question")
BLUE, ORANGE, RED, INK, MUTE, GRID = "#257de0", "#f47230", "#ec4647", "#191919", "#666666", "#e6e8ec"
plt.rcParams.update({"font.family": "Inter", "font.size": 9.5, "axes.edgecolor": "#c9cdd4", "text.color": INK, "axes.labelcolor": MUTE, "xtick.color": MUTE, "ytick.color": MUTE,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False, "ytick.major.size": 0, "xtick.major.size": 0, "svg.fonttype": "path"})
rs = lambda v, d=2: f"{'−' if v < 0 else ''}₹{abs(v):,.{d}f}"
lakh = lambda v: f"{'−' if v < 0 else ''}₹{abs(v)/1e5:.2f} lakh"
def save(f, n):
    f.savefig(f"report/{n}.svg", bbox_inches="tight"); f.savefig(f"report/{n}.png", dpi=170, bbox_inches="tight"); plt.close(f)
    return f'<img src="data:image/svg+xml;base64,{base64.b64encode(open(f"report/{n}.svg","rb").read()).decode()}">'

# --- chart 1: night margin build-up
n = U[U.hour_band.str.startswith("1")]; wavg = lambda c: (n[c] * n.orders).sum() / n.orders.sum()
nr, rd, pk, sc = map(wavg, ("net_revenue", "rider", "packaging", "store")); mg = nr - rd - pk - sc
f, a = plt.subplots(figsize=(6.6, 2.5)); a.grid(axis="y", color=GRID, lw=.8); a.set_axisbelow(True)
b = [(nr, 0, BLUE), (rd, nr - rd, "#b9bec7"), (pk, nr - rd - pk, "#b9bec7"), (sc, mg, "#b9bec7"), (mg, 0, RED)]
for i, (h, bt, c) in enumerate(b): a.bar(i, h, bottom=bt, color=c, width=.55)
for i, (y, t) in enumerate([(nr, rs(nr)), (nr, "−" + rs(rd)), (nr - rd, "−" + rs(pk)), (nr - rd - pk, "−" + rs(sc)), (0, rs(mg))]): a.text(i, y + 3, t, ha="center", fontweight="bold", fontsize=9.5)
a.axhline(0, color="#8d939c", lw=1); a.set_xticks(range(5), ["Net revenue", "Rider", "Packaging", "Night store", "Margin"]); a.set_ylim(-28, 132); a.set_ylabel("₹ per night order"); C1 = save(f, "chart_margin")
# --- chart 2: weekly lift
f, a = plt.subplots(figsize=(6.6, 2.7)); a.grid(axis="y", color=GRID, lw=.8); a.axhline(0, color="#8d939c", lw=1)
a.errorbar(W.launch_week, W.lift, yerr=[W.lift - W.lift_lo, W.lift_hi - W.lift], color=BLUE, lw=2, marker="o", ms=7, elinewidth=1.4, capsize=3)
for i in (0, 7): a.annotate(f"{abs(round(W.lift[i])) if abs(W.lift[i])<.5 else round(W.lift[i])}%", (W.launch_week[i], W.lift[i]), xytext=(9, 6), textcoords="offset points", fontweight="bold")
a.axhline(R["breakeven_lift_pct"], color=RED, ls="--", lw=1.4); a.text(8.3, R["breakeven_lift_pct"] + 2, f"Lift needed to pay for itself: +{R['breakeven_lift_pct']:.0f}%", ha="right", color=INK)
a.set_ylim(-12, 80); a.set_xlim(.7, 8.4); a.set_xticks(range(1, 9)); a.set_xlabel("Week since launch"); a.set_ylabel("Lift in night orders per user, %"); C2 = save(f, "chart_novelty")
# --- chart 3: city margin if everyone pays
order = ["Bengaluru", "Mumbai", "Hyderabad", "Gurugram"]; f, a = plt.subplots(figsize=(6.6, 2.3)); a.grid(axis="x", color=GRID, lw=.8); a.axvline(0, color="#8d939c", lw=1)
for i, c in enumerate(order[::-1]):
    r = S.loc[c]; a.plot([r.mpo_paid_lo, r.mpo_paid_hi], [i, i], color=BLUE, lw=2); a.plot(r.margin_per_order_paid, i, "o", color=BLUE, ms=8, label="If everyone pays ₹25 (95% CI)" if i == 0 else None)
    a.plot(r.margin_per_order_now, i, "D", color=ORANGE, ms=6.5, label="Today" if i == 0 else None); a.text(17, i, f"{r.orders_per_store_night_paid:.0f} orders", va="center", fontsize=9)
a.text(17, 3.6, "Per store-night,\nif all pay", fontsize=8, color=MUTE, va="bottom"); a.set_yticks(range(4), order[::-1], color=INK); a.set_ylim(-.5, 3.6); a.set_xlim(-60, 30); a.set_xlabel("Contribution margin per night order, ₹")
a.legend(frameon=False, loc="lower center", bbox_to_anchor=(.4, 1), ncol=2); C3 = save(f, "chart_city")
# --- chart 4: forecast
f, a = plt.subplots(figsize=(6.6, 2.3)); a.grid(axis="y", color=GRID, lw=.8); d, e = pd.to_datetime(AC.date), pd.to_datetime(FD.date)
a.plot(d, AC.orders, color=BLUE, lw=1.8, label="Actual"); a.fill_between(e, FD.lo, FD.hi, color=ORANGE, alpha=.18, lw=0, label="95% range"); a.plot(e, FD.forecast, color=ORANGE, lw=2, label="Forecast")
a.set_ylim(0, 680); a.set_ylabel("Night orders per day"); a.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%d %b")); a.legend(frameon=False, ncol=3, loc="lower left"); C4 = save(f, "chart_forecast")

def table(df, cls="", num=()):
    al = lambda c: ' class="n"' if c in num else ""
    return f'<table class="{cls}"><thead><tr>' + "".join(f"<th{al(c)}>{c}</th>" for c in df.columns) + "</tr></thead><tbody>" + "".join("<tr>" + "".join(f"<td{al(c)}>{v}</td>" for c, v in zip(df.columns, r)) + "</tr>" for r in df.itertuples(index=False)) + "</tbody></table>"

L = E.loc["Night orders per assigned user"]; CV = E.loc["Conversion: any night order"]; X = R["experiment_margin_loss"]; TM = E.loc["Total margin per assigned user, day + night (Rs)"]
now = S.loc["All 4 cities"]; B, M, G, H = (S.loc[c] for c in ("Bengaluru", "Mumbai", "Gurugram", "Hyderabad"))
rec = B.margin_total_paid + M.margin_total_paid; hw = ((B.margin_total_paid_hi - B.margin_total_paid) ** 2 + (M.margin_total_paid_hi - M.margin_total_paid) ** 2) ** .5
rfull = sum(R["paid_after_full_refund"][c] * S.loc[c].orders_per_store_night_paid * S.loc[c].store_nights for c in ("Bengaluru", "Mumbai"))
share2 = 100 * (G.margin_total_now + H.margin_total_now) / now.margin_total_now
json.dump(dict(rec=rec, rec_lo=rec - hw, rec_hi=rec + hw, rec_full_refund=rfull, share2=share2), open("outputs/recommendation.json", "w"), indent=1)

memo = f"""<section class="memo"><div class="kick">CFO memo · Zippto Night Owl · data to 22 November 2026</div>
<h1>End free night delivery now, and run nights only where paid orders cover the store</h1>
<p><b>Decision.</b> Nights lose {rs(-mg)} on every order, {lakh(-now.margin_total_now)} in eight weeks. The CFO is right about the cash. Growth is right that night demand is steady, but free delivery is not what sustains it. I recommend three steps:</p>
<ol><li><b>Charge every customer the ₹25 night fee</b> from this week.</li><li><b>Stop nights in Gurugram and Hyderabad.</b></li><li><b>Keep Bengaluru and Mumbai for four more weeks, paid.</b> Continue in a city only if it averages at least 38 orders per store-night and stays positive after refunds.</li></ol>
<p>On the last eight weeks' demand, this turns a {lakh(-now.margin_total_now)} loss into about {lakh(rec)} of margin (95% range {lakh(rec-hw)} to {lakh(rec+hw)}), before refund costs.</p>
<h3>Three pieces of evidence</h3>
<p><b>1. The loss is a density problem in two cities.</b> A night order earns {rs(mg+sc)} before the store is paid for. The store costs ₹2,300 a night, so it needs about 37 paid orders to break even. Gurugram and Hyderabad would get about 21, and they cause {share2:.0f}% of today's loss. Bengaluru would get {B.orders_per_store_night_paid:.0f} and Mumbai {M.orders_per_store_night_paid:.0f}.</p>
<p><b>2. Free delivery gave a short burst, not a habit.</b> The randomised test shows {L.lift:.0f}% more night orders per user overall, but the lift fell from {W.lift[0]:.0f}% in week 1 to zero in week 8. It did not bring in a detectably larger share of customers ({100*CV.free:.1f}% against {100*CV.control:.1f}%).</p>
<p><b>3. It cannot pay for itself.</b> Waiving ₹25 needs {R['breakeven_lift_pct']:.0f}% more orders to match the margin from charging it. The best week reached {W.lift[0]:.0f}%. The offer cost {lakh(-X['diff'])} of margin in eight weeks (95% range {lakh(-X['hi'])} to {lakh(-X['lo'])}).</p>
<h3>Risks</h3>
<ul><li><b>Refunds are not in the cost sheet.</b> If Zippto bears them in full, even Bengaluru and Mumbai together would lose {lakh(-rfull)} over eight weeks. Finance should confirm this first. The plan still beats today's set-up either way.</li>
<li><b>Closing two cities could cost day orders.</b> The saving disappears if their night customers cut day orders by more than {R['close2_breakeven_day_loss_pct']:.0f}%. Track this weekly.</li>
<li><b>The saving assumes the ₹2,300 store cost stops when nights stop.</b> Check notice periods on staff and leases.</li>
<li><b>Mumbai is a coin toss.</b> Its margin with everyone paying is {rs(M.margin_per_order_paid)} per order, and the range includes zero.</li></ul></section>"""

eff = E.reset_index(); 
def fm(r):
    m = r.metric; k = 100 if m.startswith("Conv") else 1; u = "%" if k == 100 else ""; d = 1 if k == 100 else (3 if "orders per" in m and "Margin" not in m and "margin" not in m else 2)
    return [m.replace("(Rs)", "(₹)"), f"{k*r.free:,.{d}f}{u}", f"{k*r.control:,.{d}f}{u}", f"{k*r['diff']:+,.{d}f}".replace("-", "−"), f"{k*r.lo:,.{d}f} to {k*r.hi:,.{d}f}".replace("-", "−"), f"{r.lift:+.1f}%".replace("-", "−"), "<0.0001" if r.p < 1e-4 else f"{r.p:.3f}"]
EFF = pd.DataFrame([fm(r) for _, r in eff.iterrows()], columns=["Metric", "Free", "Control", "Difference", "95% CI", "Lift", "p"])
pv = U.pivot(index="hour_band", columns="city", values="margin")[["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]]
PV = pd.DataFrame([[i[3:]] + [f'<span class="{"neg" if v<0 else ""}">{rs(v)}</span>' for v in r] for i, r in zip(pv.index, pv.values)], columns=["Hour band (IST)"] + list(pv.columns))
bd = U.assign(p=U.hour_band.str.startswith("1").map({True: "Night", False: "Day"})).groupby("p").apply(lambda g: pd.Series({c: (g[c] * g.orders).sum() / g.orders.sum() for c in ["net_revenue", "rider", "packaging", "store", "margin"]}), include_groups=False).loc[["Night", "Day"]].reset_index()
BD = pd.DataFrame([[r.p] + [rs(v) for v in (r.net_revenue, r.rider, r.packaging, r.store, r.margin)] for r in bd.itertuples()], columns=["", "Net revenue", "Rider", "Packaging", "Night store", "Margin per order"])
g = lambda q, k: [x.split("=")[1] for x in re.split(r"; |, (?=[a-z_]+=)", AN.answer[q]) if x.startswith(k + "=")]
Q = [("Delivered orders after cleaning", g(1, "delivered_orders")[0]), ("Net GMV by city since launch", "<br>".join(f"{i+1}. {c}: ₹{float(v.replace(',','')):,.2f}" for i, (c, v) in enumerate(zip(g(2, "city"), g(2, "net_gmv"))))),
 ("Night share of orders", g(3, "night_share_pct")[0] + "%"), ("Average order value", "Night ₹{:.2f}, day ₹{:.2f}".format(*map(float, g(4, "aov")))), ("On-time", "Night {}%, day {}%".format(*g(5, "on_time_pct"))),
 ("Contribution margin per order", "Night −₹{}, day ₹{}".format(*[x.strip("-") for x in g(6, "margin_per_order")])), ("Most negative city per night order", f"{g(7,'city')[0]}, −₹{g(7,'margin_per_night_order')[0].strip('-')}"),
 ("Night repeat rate", g(8, "repeat_rate_pct")[0] + "%"), ("Refund rate", "Night {}%, day {}%".format(*g(9, "refund_rate_pct"))), ("Duplicate rows removed", g(10, "duplicate_rows_removed")[0]), ("Raw rows stamped in UTC", g(11, "utc_rows")[0]),
 ("Night orders per assigned user", f"Free {g(12,'free_per_user')[0]}, control {g(12,'control_per_user')[0]}, lift {g(12,'lift_pct')[0]}%")]
QT = pd.DataFrame([[i + 1, a, b] for i, (a, b) in enumerate(Q)], columns=["#", "Question", "Answer"])
num = lambda v: f"{v:,.0f}".replace("-", "−")
IM = pd.DataFrame([[r.mistake, r.metric.replace('(Rs)', '(₹)'), f"{r.correct:,.2f}".replace(".00", "").replace("-", "−"), f"{r.wrong:,.2f}".replace(".00", "").replace("-", "−")] for r in IMP.itertuples()], columns=["If we had…", "Metric", "Correct", "Wrong"])

body = memo + f"""
<section><h2>1. Data quality</h2>
<p>The raw file has {FU.rows.iloc[0]:,} rows. After cleaning, {FU.rows.iloc[-1]:,} real delivered orders remain.</p>
{table(pd.DataFrame([[r.issue, num(r.rows_affected), r.fix] for r in DQ.itertuples()], columns=["Issue", "Rows", "Fix"]), num=("Rows",))}
<p class="note">City and UTC counts are raw rows. The rest are counted after removing duplicates, so the steps below add up.</p>
{table(pd.DataFrame([[r.step, num(r.rows)] for r in FU.itertuples()], columns=["Step", "Rows"]), "narrow", ("Rows",))}
<h3>Three cleaning choices that change the answers</h3>
<ul><li><b>Time zones first.</b> Midnight to 4 AM IST is 18:30 to 22:30 UTC the day before. All legacy_pos rows are UTC, so they were converted before anything was labelled night or since-launch.</li>
<li><b>Standardise, then de-duplicate.</b> Copies of the same order often differ in city spelling or time format. Matching whole rows finds only 1,133 of the 3,702 duplicates.</li>
<li><b>Refunds follow their order.</b> Every refund is stamped exactly six hours after its order, so a 1 AM order is refunded at 7 AM. I count it against the original order's time.</li></ul>
{table(IM, num=("Correct", "Wrong"))}
<p>I also checked for things that turned out to be clean: every order's city matches its store, every refund links to a delivered order and none exceeds it, there are no night orders before launch, and none at stores that are not night-enabled.</p></section>

<section><h2>2. Unit economics: nights are not margin-positive</h2>
<p>I used the cost sheet's definition: 22% of (GMV − discount) plus the delivery fee, minus rider, packaging and night store cost. The store cost is ₹2,300 for each of the 16 night-enabled stores on each of 56 nights, or ₹20.61 lakh in total. All 896 store-nights had orders, so there were no empty nights to add.</p>
{C1}{table(BD, num=tuple(BD.columns[1:]))}
<h3>Margin per order by hour band and city, since launch</h3>{table(PV, num=tuple(PV.columns[1:]))}
<p>Every day band is positive in every city. Night is negative in all four, but by very different amounts. Before store cost, the cities earn nearly the same per order. The gap comes from how many orders share each store's ₹2,300.</p>
<h3>What if everyone paid the ₹25 fee?</h3>
<p>Control customers already pay it, so their behaviour shows what a fully paid service would look like. I scaled the control group to all customers in each city.</p>
{C3}<p>Bengaluru turns positive at {rs(B.margin_per_order_paid)} per order. Mumbai is at break-even within the margin of error. Gurugram and Hyderabad stay deep in the red, so a fee alone cannot fix them.</p>
<p><b>Refund sensitivity.</b> The cost sheet leaves refunds out. Refunds average {rs(RS.refund_per_order['night'])} per night order. If only the lost margin counts, night margin becomes {rs(RS.lose_margin_only['night'])}. If Zippto bears the full refund, it is {rs(RS.lose_full_refund['night'])}.</p></section>

<section><h2>3. The 12 questions</h2>{table(QT, "q")}
<p>Each query is in <code>answers/answer_table.md</code> and <code>sql/questions/</code>. A second calculation in plain pandas, written separately from the SQL, gives the same 12 answers (<code>src/verify.py</code>).</p>
<p><b>Read the on-time figure with care.</b> Night looks better only because the promise is 15 minutes, against 10 in the day. Night deliveries take {R['avg_minutes']['night']:.1f} minutes on average against {R['avg_minutes']['day']:.1f}, and only {R['on_time_night_at_10min']:.0f}% arrive within 10.</p></section>

<section><h2>4. Experiment: free delivery against control</h2>
<h3>Is the split fair? Yes</h3>
<ul><li>{R['n_free']:,} free and {R['n_control']:,} control customers. A 50/50 split would produce a gap this size often (p = {R['srm_p']:.2f}).</li><li>City mix is balanced (p = {R['city_balance_p']:.2f}).</li><li>Before launch, both groups ordered the same: {R['pre_orders']['free']:.2f} and {R['pre_orders']['control']:.2f} orders per customer (p = {R['pre_orders']['p']:.2f}).</li><li>The fee was applied correctly on all night orders: ₹0 for free, ₹25 for control.</li></ul>
<h3>Effects over eight weeks</h3>{table(EFF, "small", ("Free", "Control", "Difference", "95% CI", "Lift", "p"))}
<p class="note">Every assigned customer counts, including those who never ordered. Tests use one value per customer because customers, not orders, were randomised. "Per night customer" and per-order rows compare people who chose to order, so treat them as descriptive. p-values are not adjusted for testing eight metrics; the main effects would survive it, but total margin (p = {TM.p:.2f}) would not.</p>
<p>Free delivery raised order frequency, not the share of customers who try nights and not basket size. It also lowered margin: {rs(-E.loc['Night margin per assigned user before store cost (Rs)','diff'])} less per assigned user. Each extra order cost {rs(R['fee_per_incremental'],0)} in waived fees. The result holds after adjusting for city and past orders (difference {R['adjusted']['diff']:.3f}, 95% CI {R['adjusted']['lo']:.3f} to {R['adjusted']['hi']:.3f}) and in a permutation test (p &lt; 0.001).</p>
<h3>The lift is a novelty effect</h3>{C2}
<p>The lift averaged {R['first4']['lift']:.0f}% in weeks 1 to 4 and {R['last4']['lift']:.0f}% in weeks 5 to 8. A customer-level test confirms the decline (p &lt; 0.0001). Control demand stayed level, so the fall comes from the free group.</p>
<h3>Could this result be wrong?</h3>
<ul><li><b>Week 8 is one week.</b> Its 95% range is {W.lift_lo[7]:.0f}% to +{W.lift_hi[7]:.0f}%, so a small lasting lift is possible. Even the top of that range is far below the {R['breakeven_lift_pct']:.0f}% needed.</li><li><b>Groups share stores and riders.</b> Extra free orders could slow control deliveries and exaggerate the lift.</li><li><b>Households may have accounts in both groups,</b> which would blur the difference.</li><li><b>Everyone saw nights launch at once.</b> A new customer base might respond differently from these existing customers.</li></ul></section>

<section><h2>5. Bonus analysis</h2>
<h3>Do night users order more in the day? No</h3>
<p>Since launch, night users placed {NU.day_post[True]:.2f} day orders each and other customers {NU.day_post[False]:.2f}. Compared with their own pre-launch ordering, the change is {R['day_did']['diff']:+.2f} orders relative to other customers (p = {R['day_did']['p']:.2f}). The experiment gives the cleaner test: free delivery increased night orders but did not measurably change day orders (p = {R['day_itt']['p']:.2f}). So nights neither feed nor clearly eat into the day business.</p>
<h3>Four-week forecast</h3>{C4}
{table(pd.DataFrame([[r.week, pd.to_datetime(r.start).strftime('%d %b'), num(r.forecast), f"{num(r.lo)} to {num(r.hi)}"] for r in FW.itertuples()], columns=["Week", "Starts", "Night orders", "95% range"]), "narrow", ("Night orders", "95% range"))}
<p>This assumes today's set-up continues. I tested five methods on three past cut-offs, 14 days ahead. The slow-decay trend won with {BT.mape_pct.iloc[0]:.1f}% average error, just ahead of a 14-day average at {BT.mape_pct.iloc[1]:.1f}%. Weeks 3 and 4 go further than the tests did, so they are less certain, and eight weeks of history cannot show seasonality.</p>
<p><b>Under the recommendation</b> (everyone pays, two cities), expect about {num(FP.set_index('city').orders_per_week[['Bengaluru','Mumbai']].sum())} night orders a week: {num(FP.set_index('city').orders_per_week['Bengaluru'])} in Bengaluru and {num(FP.set_index('city').orders_per_week['Mumbai'])} in Mumbai.</p>
<h3>Ask the data</h3><p>The dashboard has a question box that turns plain English into SQL and shows the query. It uses fixed rules, not a language model, so the same question always gets the same answer.</p></section>

<section><h2>6. AI judgment</h2>
<p><b>Where AI helped.</b> Claude, an AI assistant, wrote most of the SQL, Python and dashboard code, suggested the statistical tests, and drafted this report.</p>
<p><b>How the work was checked.</b></p><ul><li>Ten automatic checks stop the pipeline if, for example, a city name is unknown or a refund has no order.</li><li>All 12 answers were recalculated from the raw file in separate code and matched.</li><li>The main experiment result was tested three ways: a customer-level test, a regression and a permutation test.</li></ul>
<p>The second calculation shares the same reading of the questions, so it catches coding errors, not wrong definitions. Those were checked against the wording in questions.md.</p>
<p><b>Where AI was wrong.</b> The first version of the city clean-up sent any name it did not recognise to Hyderabad. The raw file has "bengaluru " with a hidden space at the end, so 11,469 Bengaluru rows were labelled Hyderabad. Nothing crashed and the totals looked plausible. Comparing each order's city with its store's city exposed it. The fix trims spaces, leaves unknown names blank, and stops the pipeline if any remain.</p>
<p><b>A smaller one.</b> The question box first read "by hour band" as both hour band and hour, and split the answer twice. A test question caught it.</p></section>"""
css = """@page{size:A4;margin:17mm 18mm 16mm} *{box-sizing:border-box} body{font:11pt/1.45 Inter,Arial,sans-serif;color:#191919;margin:0} h1{font-size:19pt;line-height:1.2;margin:3px 0 9px;letter-spacing:-.01em}
h2{font-size:16pt;margin:0 0 8px;letter-spacing:-.01em} h3{font-size:11.5pt;margin:14px 0 4px} p{margin:0 0 8px} ul,ol{margin:0 0 8px;padding-left:19px} li{margin-bottom:3px} .memo{break-after:page} section+section{margin-top:26px} .memo+section{margin-top:0}
.kick{font-size:9pt;color:#666} .note{font-size:9.5pt;color:#555} img{break-inside:avoid;width:100%;max-width:600px;display:block;margin:6px 0 10px} table{border-collapse:collapse;width:100%;font-size:9.5pt;margin:6px 0 11px;break-inside:avoid} th{text-align:left;font-weight:600;border-bottom:1.5px solid #191919;padding:4px 7px 4px 0;vertical-align:bottom}
td{border-bottom:1px solid #e3e5e9;padding:4px 7px 4px 0;vertical-align:top} .n{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums} th.n{white-space:normal} .narrow{width:66%} .small{font-size:8.7pt} .q td:first-child{width:26px} .q td:nth-child(2){width:42%} .neg{color:#c22f30;font-weight:600} code{font:9.5pt 'DejaVu Sans Mono',monospace} h3{break-after:avoid} h2{break-after:avoid}
.memo{font-size:11pt;line-height:1.36} .memo p,.memo li{margin-bottom:5px} .memo h3{margin-top:8px}"""
page = lambda b: f"<!doctype html><html lang=en><meta charset=utf-8><title>Zippto Night Owl</title><style>{css}</style><body>{b}</body></html>"
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    br = p.chromium.launch(); pg = br.new_page()
    for name, b in (("Zippto_Night_Owl_Report", body), ("CFO_Memo", memo)):
        pg.set_content(page(b)); pg.wait_for_timeout(300)
        pg.pdf(path=f"report/{name}.pdf", prefer_css_page_size=True, print_background=True, display_header_footer=True, header_template="<span></span>", footer_template='<div style="font:8px Arial;color:#777;width:100%;text-align:center"><span class="pageNumber"></span></div>')
    br.close()

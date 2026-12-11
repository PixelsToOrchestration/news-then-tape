"""Analysis only (Dec 9, 2026): does a 1-per-sector cap help the intraday first_bar_momentum sleeve?
Same data/execution model as intraday_s6_selection.py (SIP 5-min bars 2018-01 .. 2026-12-04; entry at the 9:35 bar open,
stop = first bar's low, exit 15:55; 5 bps per side). Position size = min($2,000, $50 / stop distance) as in intraday.py.
Does NOT change intraday.py."""
import numpy as np, pandas as pd
import intraday_research as R

SECTOR = {"NVDA": "semis", "AVGO": "semis",
          "MSFT": "software/cloud",
          "AAPL": "devices/hardware",
          "AMZN": "consumer internet", "GOOGL": "consumer internet", "META": "consumer internet",
          "TSLA": "EV/auto",
          "JPM": "financials"}
NOTIONAL, RISK = 2000.0, 50.0
COST = 0.0005

rows = []
for s in R.STOCKS:
    df, daily = R.load(s)
    for d, g in df.groupby("date"):
        o, h, l, c = g.o.to_numpy(), g.h.to_numpy(), g.l.to_numpy(), g.c.to_numpy()
        if c[0] <= o[0]:
            continue
        r = R.sim(o, h, l, c, 1, l[0], None, None, 0.0)
        if r:
            rows.append((s, d, r[0], c[0] / o[0] - 1, o[1] / l[0] - 1))
t = pd.DataFrame(rows, columns=["sym", "date", "gross", "fbret", "stopdist"])
t["size"] = np.minimum(NOTIONAL, RISK / t.stopdist.clip(lower=1e-4))
t["pnl"] = t["size"] * (t.gross - 2 * COST)
t["sector"] = t.sym.map(SECTOR)
t["period"] = np.where(t.date >= R.OOS_START, "OOS", "IS")


def pick(day, cap):
    day = day.sort_values("fbret", ascending=False)
    out, used = [], set()
    for _, r in day.iterrows():
        if len(out) == 2:
            break
        if cap and r.sector in used:
            continue
        out.append(r); used.add(r.sector)
    return pd.DataFrame(out)


def summarize(sel, label, per):
    g = sel[sel.period == per]
    daily = g.groupby("date").pnl.sum().sort_index()
    cum = daily.cumsum()
    mdd = (cum - cum.cummax()).min()
    p = g.pnl
    pf = p[p > 0].sum() / -p[p < 0].sum()
    return (f"| {label} | {per} | {len(g)} | {(p > 0).mean():.0%} | {p.sum():+,.0f} | {p.mean():+.2f} | {daily.min():+,.0f} | {mdd:+,.0f} | {pf:.2f} |")


base = pd.concat([pick(g, False) for _, g in t.groupby("date")])
capd = pd.concat([pick(g, True) for _, g in t.groupby("date")])
L = ["| rule | period | trades | win | net $ | avg $/trade | worst day $ | max DD $ | PF |", "|---|---|---|---|---|---|---|---|---|"]
for lab, sel in (("current: top-2 by first-bar return, any sector", base), ("1-per-sector cap (top-2)", capd)):
    for per in ("IS", "OOS"):
        L.append(summarize(sel, lab, per))
days_changed = 0; days_two = 0
for d, g in t.groupby("date"):
    a = set(pick(g, False).sym); b = set(pick(g, True).sym)
    if len(a) == 2: days_two += 1
    if a != b: days_changed += 1
L.append("")
L.append(f"Days with 2 positions under the current rule: {days_two}; days where the sector cap changed the picks: {days_changed} ({days_changed / days_two:.0%}).")
piv = t.pivot_table(index="date", columns="sym", values="gross")
pairs = []
syms = list(SECTOR)
for i, a in enumerate(syms):
    for b in syms[i + 1:]:
        c = piv[[a, b]].dropna().corr().iloc[0, 1]
        pairs.append((a, b, SECTOR[a] == SECTOR[b], c))
same = [c for *_, s_, c in pairs if s_]; diff = [c for *_, s_, c in pairs if not s_]
L.append(f"Correlation of same-day trade returns: same-sector pairs avg {np.mean(same):.2f} ({', '.join(f'{a}-{b} {c:.2f}' for a, b, s_, c in pairs if s_)}); other pairs avg {np.mean(diff):.2f}.")
print("\n".join(L))
open("research_data/intraday_sector_cap.md", "w").write("\n".join(L) + "\n")

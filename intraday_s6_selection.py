"""S6 follow-up: when several megacaps qualify (first 5-min bar green), which 2 to take?
Pre-registered options (no tuning): all, top-2 by first-bar relative volume (vs own 14-day average first bar),
top-2 by first-bar return, and cost sensitivity at 2 / 5 bps per side. Same execution model as intraday_research.py."""
import numpy as np, pandas as pd
import intraday_research as R
rows = []
for s in R.STOCKS:
    df, daily = R.load(s)
    fb = df[df.k == 0].set_index("date")
    fb["rv"] = fb.v / fb.v.rolling(14).mean().shift()
    for d, g in df.groupby("date"):
        o, h, l, c = g.o.to_numpy(), g.h.to_numpy(), g.l.to_numpy(), g.c.to_numpy()
        if c[0] <= o[0]:
            continue
        r = R.sim(o, h, l, c, 1, l[0], None, None, 0.0)
        if r:
            rows.append((s, d, r[0], fb.loc[d, "rv"], c[0] / o[0] - 1, o[1] / l[0] - 1))
t = pd.DataFrame(rows, columns=["sym", "date", "gross", "rv", "fbret", "stopdist"])
t["period"] = np.where(t.date >= R.OOS_START, "OOS", "IS")
out = ["| selection | cost/side | period | trades | avg net | win | PF | day-t |", "|---|---|---|---|---|---|---|---|"]
for name, sel in [("all qualifying", t), ("top-2 by first-bar rel. volume", t.dropna(subset=["rv"]).sort_values("rv", ascending=False).groupby("date").head(2)),
                  ("top-2 by first-bar return", t.sort_values("fbret", ascending=False).groupby("date").head(2))]:
    for cost in [0.0002, 0.0005]:
        for per in ["IS", "OOS"]:
            g = sel[sel.period == per]; r = g.gross - 2 * cost
            dly = r.groupby(g.date).mean()
            pf = r[r > 0].sum() / -r[r < 0].sum()
            out.append(f"| {name} | {cost*1e4:.0f} bps | {per} | {len(r)} | {r.mean():+.3%} | {(r>0).mean():.0%} | {pf:.2f} | {dly.mean()/dly.std()*np.sqrt(len(dly)):+.1f} |")
print("\n".join(out))
open("research_data/s6_selection.md", "w").write("\n".join(out) + "\n")

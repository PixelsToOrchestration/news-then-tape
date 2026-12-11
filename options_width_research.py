"""Width / delta study for the weekly iron condor (Dec 8, 2026, after the paper bankroll went to $10,000).
Uses options_research.run_spread (Black-Scholes + calibrated skew + measured bid-ask, 2006-2026, holdout from
2025-12-01). Output: research_data/options_width_tables.md"""
import sys
import numpy as np, pandas as pd
import options_research as R

CFG = {}
for w in (1, 3, 5, 10):
    CFG[f"IC 7DTE 16d ${w} wings (VIX<25)"] = dict(kind="credit", build=R.ic(0.16, w), dte=7, filter=lambda r: r.vix < 25, tp=0.5, sl=2.0, exit_dte=1)
for d in (0.10, 0.20, 0.25):
    CFG[f"IC 7DTE {int(d*100)}d $5 wings (VIX<25)"] = dict(kind="credit", build=R.ic(d, 5), dte=7, filter=lambda r: r.vix < 25, tp=0.5, sl=2.0, exit_dte=1)
CFG["IC 7DTE 16d $5 wings, no stop (VIX<25)"] = dict(kind="credit", build=R.ic(0.16, 5), dte=7, filter=lambda r: r.vix < 25, tp=0.5, sl=None, exit_dte=1)
CFG["IC 7DTE 16d $5 wings, no filter"] = dict(kind="credit", build=R.ic(0.16, 5), dte=7, filter=lambda r: True, tp=0.5, sl=2.0, exit_dte=1)


def main():
    data = R.load(); allt = []
    for stress in (False, True, "mid"):
        for name, cfg in CFG.items():
            for u in R.U:
                for tr in R.run_spread(data[u], u, name, cfg, stress):
                    tr["stress"] = stress; allt.append(tr)
            print("done", name, stress, file=sys.stderr, flush=True)
    t = pd.DataFrame(allt); t["stress"] = t.stress.astype(str); t["period"] = np.where(t.entry >= R.OOS, "OOS", "IS")
    t.to_pickle(R.D / "options_width_trades.pkl")
    base, strs, mid = t[t.stress == "False"], t[t.stress == "True"], t[t.stress == "mid"]
    L = ["| config | underlying | period | trades | win | avg $/trade | avg credit | avg max loss $ | PF | worst trade $ | worst week $ | max DD $ | avg $ stress costs | avg $ at mid fills |", "|" + "---|" * 14]
    for name in CFG:
        for u in R.U + ["ALL"]:
            for per in ("IS", "OOS"):
                f = lambda d: d[(d.strategy == name) & (d.period == per) & ((d.u == u) if u != "ALL" else True)]
                s = R.stats(f(base))
                if not s: continue
                L.append(f"| {name} | {u} | {per} | {s['n']} | {s['win']:.0%} | {s['avg']:+.2f} | {f(base).credit_or_debit.mean():.2f} | {s['maxloss']:.0f} | {s['pf']:.2f} | {s['worst']:.0f} | {s['worst_wk']:.0f} | {s['mdd']:.0f} | {f(strs).pnl.mean():+.2f} | {f(mid).pnl.mean():+.2f} |")
    (R.D / "options_width_tables.md").write_text("\n".join(L) + "\n"); print("\n".join(L))


if __name__ == "__main__":
    main()

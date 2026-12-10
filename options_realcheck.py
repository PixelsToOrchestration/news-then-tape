"""Real-price check of the model: SPY spreads priced from Alpaca historical OPTION bars (daily, trade-based,
available from Feb 2024). Strikes chosen by model delta at the entry day's close (same rule as the model
backtest), legs priced at each day's closing trade. Costs as in the model (0.25 x modeled width per leg per
fill, 0.5 x on stops, $0.05/contract/leg). Stops/targets checked at daily closes only (optimistic about stop
slippage). Holdout = entries from 2025-12-01.
"""
from __future__ import annotations
import time, sys
import numpy as np, pandas as pd
import options_model as M
import options_research as R
from alpaca_client import AlpacaClient, DATA_BASE

C = AlpacaClient("paper")


def occ(u, exp, kind, K):
    return f"{u}{exp:%y%m%d}{kind}{int(round(K * 1000)):08d}"


def bars(symbols, start, end):
    out = {}
    p = {"symbols": ",".join(symbols), "timeframe": "1Day", "start": start, "end": end, "limit": 10000}
    while True:
        d = C._req("GET", f"{DATA_BASE}/v1beta1/options/bars", params=p)
        for k, v in (d.get("bars") or {}).items():
            out.setdefault(k, []).extend(v)
        if not d.get("next_page_token"):
            break
        p["page_token"] = d["next_page_token"]
    return {k: pd.Series({pd.Timestamp(b["t"][:10]): b["c"] for b in v}) for k, v in out.items()}


def run(name, kind_, dte, target, filt, tp, sl, ic=False, u="SPY", exit_dte=None, friday=False, wd=1.0):
    df = R.load()[u]
    df = df[df.index >= "2024-02-05"]
    trades, wk_prev = [], None
    for d, r in df.iterrows():
        wk = d.isocalendar()[:2]
        if wk == wk_prev or not filt(r):
            continue
        wk_prev = wk
        exp = d + pd.Timedelta(days=dte)
        if friday:
            exp += pd.Timedelta(days=(4 - exp.weekday() + 7) % 7 if exp.weekday() <= 4 else 4 - exp.weekday() + 7)
            if (exp - d).days - dte > 3:
                exp -= pd.Timedelta(days=7)
        while exp.weekday() >= 5:
            exp += pd.Timedelta(days=1)
        S, atm, T = r.c, r.atm, dte / 365
        legs = []
        if kind_ in ("P", "IC"):
            k = M.strike_for_delta(S, T, atm, "P", target); legs += [("P", k, -1), ("P", k - wd, +1)]
        if kind_ in ("C", "IC"):
            k = M.strike_for_delta(S, T, atm, "C", target); legs += [("C", k, -1), ("C", k + wd, +1)]
        syms = [occ(u, exp, kd, K) for kd, K, _ in legs]
        try:
            b = bars(syms, d.strftime("%Y-%m-%d"), (exp - pd.Timedelta(days=1)).strftime("%Y-%m-%d"))
        except Exception as e:
            print("ERR", d, e, file=sys.stderr); continue
        if len(b) < len(syms):
            continue
        px = pd.DataFrame({s: b[s] for s in syms})
        px = px.dropna() if exit_dte is not None else px.ffill()   # 45DTE: only days on which every leg printed (stale-print fix)
        if d not in px.index or px.loc[d].isna().any():
            continue
        nw = 2 if ic else 1
        def val(row):   # value to close (long - short), clipped to the possible range
            v = sum(sg * row[s] for (kd, K, sg), s in zip(legs, syms))
            return min(0.0, max(-wd * (len(legs) // 2 if kind_ != "IC" else 1), v)) if exit_dte is not None else v
        def cost(row, frac):
            return sum(frac * M.leg_width(row[s], u) + R.FEE for s in syms)
        v0 = val(px.loc[d]); credit = -v0
        if credit <= 0.03:
            continue
        cin = cost(px.loc[d], 0.25)
        days = [x for x in px.index if d < x < exp and (exit_dte is None or (exp - x).days >= exit_dte)]
        if not days:
            continue
        why = None
        for x in days:
            v = val(px.loc[x])
            if sl and -v >= sl * credit:
                why, xv, xf = "stop", v, 0.5; break
            if -v <= (1 - tp) * credit:
                why, xv, xf = "target", v, 0.25; break
        if not why:
            x = days[-1]; why, xv, xf = "time", val(px.loc[x]), 0.25
        pnl = (xv - v0 - cin - cost(px.loc[x], xf)) * 100
        trades.append({"u": u, "strategy": name, "entry": d, "exit": x, "pnl": pnl, "credit": credit, "why": why,
                       "maxloss": (wd - credit) * 100, "wd": wd})
    return trades


def main():
    up = lambda r: r.c > r.sma200 and r.vix < 30
    allt = []
    allt += run("C1 bull put 7DTE 20d $1 (trend filter)", "P", 7, 0.20, up, 0.5, 2.0)
    allt += run("C4 bull put 14DTE 20d $1 no stop (trend filter)", "P", 14, 0.20, lambda r: r.c > r.sma200, 0.5, None)
    allt += run("C3 iron condor 7DTE 16d $1 (VIX<25)", "IC", 7, 0.16, lambda r: r.vix < 25, 0.5, 2.0)
    for u in ("SPY", "IWM"):
        allt += run("T1 put credit spread 45DTE 16d $1, 50%/21DTE", "P", 45, 0.16, lambda r: True, 0.5, None, u=u, exit_dte=21, friday=True)
        allt += run("T2 put credit spread 45DTE 25d $1, 50%/21DTE", "P", 45, 0.25, lambda r: True, 0.5, None, u=u, exit_dte=21, friday=True)
        allt += run("T3 iron condor 45DTE 16d $1, 50%/21DTE", "IC", 45, 0.16, lambda r: True, 0.5, None, u=u, exit_dte=21, friday=True)
    t = pd.DataFrame(allt)
    t["period"] = np.where(t.entry >= R.OOS, "OOS", "IS")
    t.to_pickle(R.D / "options_realcheck_trades.pkl")
    L = ["| strategy (SPY, real option prices) | period | trades | win | avg $/trade | PF | worst $ | avg credit |", "|---|---|---|---|---|---|---|---|"]
    t["u"] = t["u"].fillna("SPY")
    for (s, uu, per), g in t.groupby(["strategy", "u", "period"]):
        p = g.pnl
        pf = p[p > 0].sum() / -p[p < 0].sum() if (p < 0).any() else np.inf
        L.append(f"| {s} [{uu}] | {per} (entries {g.entry.min():%Y-%m}..{g.entry.max():%Y-%m}) | {len(g)} | {(p>0).mean():.0%} | {p.mean():+.2f} | {pf:.2f} | {p.min():.0f} | {g.credit.mean():.2f} |")
    print("\n".join(L))
    (R.D / "options_realcheck.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()

"""Options research: defined-risk spreads on SPY / QQQ / IWM. Model-based (Black-Scholes + calibrated
vol/skew/bid-ask, see options_model.py) over 2007-2026, with the last 12 months held out, plus a
real-price check on Alpaca historical option bars (2024+) in options_realcheck.py.

Every trade is scaled to TODAY's underlying price (so $1 strike widths, bid-ask ticks and $ results are in
today's dollars). One contract per trade. Costs: per leg 0.25 x bid-ask width on entries and on
profit-target/time exits (limit near mid), 0.5 x width on stop exits (urgent), plus $0.05/contract/leg fees.
Stress column: 0.5 x width on every fill.
"""
from __future__ import annotations
import math, sys
from pathlib import Path
import numpy as np, pandas as pd
import options_model as M

D = Path(__file__).resolve().parent / "research_data"
OOS = pd.Timestamp("2025-12-01")
FEE = 0.0005           # $0.05 per contract per leg, per share
U = ["SPY", "QQQ", "IWM"]


def load():
    rd = lambda k: pd.read_csv(D / f"options_daily_{k}.csv", index_col=0, parse_dates=True)
    c, h, l = rd("close"), rd("high"), rd("low")
    vix, v9, vxn = c["^VIX"].ffill(), c["^VIX9D"].ffill(), c["^VXN"].ffill()
    spy_atm = 0.88 * np.where(v9.notna(), v9, vix) / 100
    spy_atm = pd.Series(spy_atm, index=c.index)
    ratio = (v9 / vix).fillna(1.0)
    atm = {"SPY": spy_atm, "QQQ": 0.94 * vxn / 100 * ratio, "IWM": 1.31 * spy_atm}
    out = {}
    for u in U:
        df = pd.DataFrame({"c": c[u], "h": h[u], "l": l[u], "atm": atm[u], "vix": vix}).dropna()
        df["sma200"] = df.c.rolling(200).mean(); df["sma50"] = df.c.rolling(50).mean()
        out[u] = df
    return out


TODAY_PX = {"SPY": 724.57, "QQQ": 649.08, "IWM": 270.36}


def leg_cost(p, u, frac):
    return frac * M.leg_width(p, u) + FEE


def spread_val(S, T, atm, legs):
    """legs: list of (kind, K, sign) sign=+1 long, -1 short. Value of the position to CLOSE (long - short)."""
    return sum(sg * M.price(S, K, T, atm, kd) for kd, K, sg in legs)


def close_cost(S, T, atm, legs, u, frac):
    return sum(leg_cost(M.price(S, K, T, atm, kd), u, frac) for kd, K, sg in legs)


def run_spread(df, u, name, cfg, stress=False):
    """Generic weekly spread simulator. cfg: kind ('credit'|'debit'), build(S,T,atm)->legs, dte, filter(row),
    tp, sl, exit_dte (exit when calendar days to expiry <= exit_dte; credit: day before expiry)."""
    trades = []
    idx = df.index
    i = 200
    wk_prev = None
    while i < len(idx) - 2:
        d = idx[i]; wk = d.isocalendar()[:2]
        if wk == wk_prev or not cfg["filter"](df.iloc[i]):
            i += 1; continue
        wk_prev = wk
        r = df.iloc[i]; f = TODAY_PX[u] / r.c
        S0, atm0 = r.c * f, r.atm
        exp = d + pd.Timedelta(days=cfg["dte"])
        T0 = cfg["dte"] / 365
        legs = cfg["build"](S0, T0, atm0)
        if legs is None:
            i += 1; continue
        ef = {True: 0.5, False: 0.25, "mid": 0.0}[stress]
        v0 = spread_val(S0, T0, atm0, legs)          # credit spread: negative (we are short value)
        cost_in = close_cost(S0, T0, atm0, legs, u, ef)
        width = abs(legs[0][1] - legs[1][1]) if len(legs) == 2 else max(abs(legs[0][1] - legs[1][1]), abs(legs[2][1] - legs[3][1]))
        if cfg["kind"] == "credit":
            credit = -v0
            if credit <= 0.03:
                i += 1; continue
            maxloss = (width - credit) * 100
        else:
            debit = v0
            maxloss = debit * 100
        j = i + 1; exit_v, why = None, None
        while j < len(idx):
            dj = idx[j]; rj = df.iloc[j]
            T = max((exp - dj).days, 0) / 365
            last = (exp - dj).days <= cfg["exit_dte"] or j == len(idx) - 1
            atm = rj.atm
            # adverse extreme first (stop), checked like a 2-minute monitor would
            extremes = [rj.l * f, rj.h * f]
            if cfg.get("sl") is not None:
                for Sx in extremes:
                    vx = spread_val(Sx, T + 0.5 / 365, atm, legs)
                    if (cfg["kind"] == "credit" and -vx >= cfg["sl"] * credit) or (cfg["kind"] == "debit" and vx <= cfg["sl"] * debit):
                        exit_v, why, xf = vx, "stop", 0.5
                        break
                if why:
                    Sx_ = Sx; break
            vc = spread_val(rj.c * f, T, atm, legs)
            if cfg["kind"] == "credit" and -vc <= (1 - cfg["tp"]) * credit:
                exit_v, why, xf, Sx_ = vc, "target", ef, rj.c * f; break
            if cfg["kind"] == "debit" and vc >= cfg["tp"] * debit:
                exit_v, why, xf, Sx_ = vc, "target", ef, rj.c * f; break
            if last:
                exit_v, why, xf, Sx_ = vc, "time", ef, rj.c * f; break
            j += 1
        if exit_v is None:
            break
        xf = 0.5 if stress is True else (0.0 if stress == "mid" else xf)
        Tx = max((exp - idx[j]).days, 0) / 365
        cost_out = close_cost(Sx_, Tx, df.iloc[j].atm, legs, u, xf)
        pnl = (exit_v - v0 - cost_in - cost_out) * 100
        trades.append({"strategy": name, "u": u, "entry": d, "exit": idx[j], "pnl": pnl, "maxloss": maxloss,
                       "why": why, "credit_or_debit": (credit if cfg["kind"] == "credit" else debit)})
        i = j + 1 if cfg.get("one_at_a_time", True) else i + 1
    return trades


def pcs(target, width=1.0):
    def b(S, T, atm):
        k = M.strike_for_delta(S, T, atm, "P", target)
        return [("P", k, -1), ("P", k - width, +1)]
    return b


def ccs(target, width=1.0):
    def b(S, T, atm):
        k = M.strike_for_delta(S, T, atm, "C", target)
        return [("C", k, -1), ("C", k + width, +1)]
    return b


def ic(target, width=1.0):
    def b(S, T, atm):
        kp = M.strike_for_delta(S, T, atm, "P", target); kc = M.strike_for_delta(S, T, atm, "C", target)
        return [("P", kp, -1), ("P", kp - width, +1), ("C", kc, -1), ("C", kc + width, +1)]
    return b


def bull_call(width=2.0):
    def b(S, T, atm):
        k = round(S)
        return [("C", k, +1), ("C", k + width, -1)]
    return b


def bear_put(width=2.0):
    def b(S, T, atm):
        k = round(S)
        return [("P", k, +1), ("P", k - width, -1)]
    return b


up = lambda r: r.c > r.sma200 and r.vix < 30
STRATS = {
    "C1 bull put spread 7DTE 20d $1 (above 200d & VIX<30)": dict(kind="credit", build=pcs(0.20), dte=7, filter=up, tp=0.5, sl=2.0, exit_dte=1),
    "C1b same, no filter": dict(kind="credit", build=pcs(0.20), dte=7, filter=lambda r: True, tp=0.5, sl=2.0, exit_dte=1),
    "C2 bear call spread 7DTE 20d $1 (below 200d)": dict(kind="credit", build=ccs(0.20), dte=7, filter=lambda r: r.c < r.sma200, tp=0.5, sl=2.0, exit_dte=1),
    "C3 iron condor 7DTE 16d $1 wings (VIX<25)": dict(kind="credit", build=ic(0.16), dte=7, filter=lambda r: r.vix < 25, tp=0.5, sl=2.0, exit_dte=1),
    "C4 bull put spread 14DTE 20d $1, no stop (above 200d)": dict(kind="credit", build=pcs(0.20), dte=14, filter=up, tp=0.5, sl=None, exit_dte=1),
    "D1 bull call debit 21DTE ATM/+$2 (above 50d & 200d)": dict(kind="debit", build=bull_call(), dte=21, filter=lambda r: r.c > r.sma200 and r.c > r.sma50, tp=1.5, sl=0.5, exit_dte=7),
    "D2 bear put debit 21DTE ATM/-$2 (below 50d & 200d)": dict(kind="debit", build=bear_put(), dte=21, filter=lambda r: r.c < r.sma200 and r.c < r.sma50, tp=1.5, sl=0.5, exit_dte=7),
    # --- adopted from published research (see options_research_results.md, "Sources") ---
    "T1 put credit spread 45DTE 16d $1, exit 50% or 21DTE (tastytrade/spintwig)": dict(kind="credit", build=pcs(0.16), dte=45, filter=lambda r: True, tp=0.5, sl=None, exit_dte=21),
    "T2 put credit spread 45DTE 25d $1, exit 50% or 21DTE (Vesper/OptionAlpha-style)": dict(kind="credit", build=pcs(0.25), dte=45, filter=lambda r: True, tp=0.5, sl=None, exit_dte=21),
    "T3 iron condor 45DTE 16d $1 wings, exit 50% or 21DTE (spintwig best IC)": dict(kind="credit", build=ic(0.16), dte=45, filter=lambda r: True, tp=0.5, sl=None, exit_dte=21),
}


def zero_dte(stress=False):
    """Z1: SPY 0DTE iron condor, 10 delta shorts, $1 wings, enter 10:00, stop 2x credit (5-min checks), target 50%,
    exit 15:45. 5-min SPY bars 2023-2026 (daily SPY expiries exist since Nov 2022). IV = SPY ATM model from the
    previous close's VIX9D. Very model-dependent (0DTE IV and skew move intraday)."""
    bars = pd.read_pickle(D / "intraday" / "SPY.pkl")
    vol = load()["SPY"]["atm"]
    bars = bars[bars.index >= "2023-01-01"]
    trades = []
    for d, g in bars.groupby(bars.index.date):
        if len(g) != 78:
            continue
        prev = vol[vol.index < pd.Timestamp(d)]
        if prev.empty:
            continue
        atm = float(prev.iloc[-1]); f = TODAY_PX["SPY"] / g.c.iloc[6]
        S0 = g.c.iloc[6] * f
        mins = lambda k: (390 - 5 * (k + 1)) / 525600
        T0 = mins(6)
        legs = ic(0.10)(S0, T0, atm)
        ef = {True: 0.5, False: 0.25, "mid": 0.0}[stress]
        v0 = spread_val(S0, T0, atm, legs); credit = -v0
        if credit <= 0.03:
            continue
        cin = close_cost(S0, T0, atm, legs, "SPY", ef)
        why = None
        for k in range(7, 75):
            T = mins(k)
            for Sx in (g.l.iloc[k] * f, g.h.iloc[k] * f):
                vx = spread_val(Sx, T, atm, legs)
                if -vx >= 2 * credit:
                    why, xv, xS, xT, xf = "stop", vx, Sx, T, (0.0 if stress == "mid" else 0.5); break
            if why:
                break
            vc = spread_val(g.c.iloc[k] * f, T, atm, legs)
            if -vc <= 0.5 * credit:
                why, xv, xS, xT, xf = "target", vc, g.c.iloc[k] * f, T, ef; break
            if k == 74:
                why, xv, xS, xT, xf = "time", vc, g.c.iloc[k] * f, T, ef
        cout = close_cost(xS, xT, atm, legs, "SPY", 0.5 if stress is True else xf)
        pnl = (xv - v0 - cin - cout) * 100
        trades.append({"strategy": "Z1 SPY 0DTE iron condor 10d $1 wings", "u": "SPY", "entry": pd.Timestamp(d),
                       "exit": pd.Timestamp(d), "pnl": pnl, "maxloss": (1 - credit) * 100, "why": why, "credit_or_debit": credit})
    return trades


def stats(t):
    if len(t) < 10:
        return None
    p = t.pnl
    wk = t.groupby(t.exit.dt.to_period("W")).pnl.sum()
    cum = p.cumsum()
    return {"n": len(t), "win": (p > 0).mean(), "avg": p.mean(), "avg_risk": (p / t.maxloss).mean(),
            "pf": p[p > 0].sum() / -p[p < 0].sum() if (p < 0).any() else np.inf, "worst": p.min(),
            "worst_wk": wk.min(), "mdd": (cum - cum.cummax()).min(), "maxloss": t.maxloss.mean()}


def main():
    data = load()
    allt = []
    for stress in (False, True, "mid"):
        for name, cfg in STRATS.items():
            for u in U:
                for tr in run_spread(data[u], u, name, cfg, stress):
                    tr["stress"] = stress; allt.append(tr)
            print("done", name, stress, file=sys.stderr, flush=True)
        for tr in zero_dte(stress):
            tr["stress"] = stress; allt.append(tr)
    t = pd.DataFrame(allt); t["stress"] = t.stress.astype(str)
    t["period"] = np.where(t.entry >= OOS, "OOS", "IS")
    t.to_pickle(D / "options_trades.pkl")
    L = []; P = lambda x="": (print(x), L.append(x))
    P("## Model backtest (one contract per trade, today's prices; base costs)\n")
    P("| strategy | underlying | period | trades | win | avg $/trade | avg % of max loss | PF | worst trade $ | worst week $ | max DD $ | avg max loss $ | avg $ at stress costs | avg $ at mid fills (fees only) |")
    P("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    base, strs, mid = t[t.stress.astype(str) == "False"], t[t.stress.astype(str) == "True"], t[t.stress.astype(str) == "mid"]
    for name in list(STRATS) + ["Z1 SPY 0DTE iron condor 10d $1 wings"]:
        for u in U + ["ALL"]:
            for per in ["IS", "OOS"]:
                m = (base.strategy == name) & (base.period == per) & ((base.u == u) if u != "ALL" else True)
                mm = (mid.strategy == name) & (mid.period == per) & ((mid.u == u) if u != "ALL" else True)
                ms = (strs.strategy == name) & (strs.period == per) & ((strs.u == u) if u != "ALL" else True)
                s = stats(base[m])
                if not s:
                    continue
                P(f"| {name} | {u} | {per} | {s['n']} | {s['win']:.0%} | {s['avg']:+.2f} | {s['avg_risk']:+.1%} | {s['pf']:.2f} | "
                  f"{s['worst']:.0f} | {s['worst_wk']:.0f} | {s['mdd']:.0f} | {s['maxloss']:.0f} | {strs[ms].pnl.mean():+.2f} | {mid[mm].pnl.mean():+.2f} |")
    P("")
    P("## By year, all underlyings (avg $ per trade, base costs)\n")
    yr = base.assign(y=base.entry.dt.year).pivot_table(index="strategy", columns="y", values="pnl", aggfunc="mean")
    P("| strategy | " + " | ".join(str(c) for c in yr.columns) + " |"); P("|---|" + "---|" * len(yr.columns))
    for s, r in yr.iterrows():
        P(f"| {s} | " + " | ".join(f"{v:+.1f}" if pd.notna(v) else "" for v in r) + " |")
    (D / "options_model_tables.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()

"""Backtest of the trading desk strategy on free daily data (Yahoo Finance via yfinance).

Timing model (matches the live morning run):
  - indicators use closes through day t-1
  - the bot "runs" on the morning of day t: it marks the book at day-t OPEN prices, checks the
    floor, and trades at the day-t open with slippage.
  - equity is then marked at day-t close.
Costs: Alpaca is commission-free; we charge 5 bps slippage per trade side plus the tiny SEC/FINRA
sell fees (~0.3 bps). Dividends are included via adjusted prices.

Usage:  venv/bin/python backtest.py            (full report, writes backtest_results.md)
"""
from __future__ import annotations
import json, sys
import numpy as np
import pandas as pd
import yfinance as yf
import strategy as st

SLIPPAGE = 0.0005
SELL_FEE = 0.00003
START_CASH = 1000.0


def load(symbols, start="2005-01-01"):
    d = yf.download(sorted(set(symbols)), start=start, auto_adjust=True, progress=False)
    o, c = d["Open"].dropna(), d["Close"].dropna()
    idx = o.index.intersection(c.index)
    return o.loc[idx], c.loc[idx]


def run(opn, cls, params, start=None, end=None, use_floor=True, verbose=False):
    score, above = st.indicators(cls, params)
    warm = max(params["mom_lookbacks"] + [params["sma_days"]]) + 1
    dates = cls.index
    first = warm
    if start is not None:
        first = max(first, dates.searchsorted(pd.Timestamp(start)))
    last = len(dates) if end is None else dates.searchsorted(pd.Timestamp(end), side="right")
    cash, qty = START_CASH, {}
    halted = False
    eq_curve, trades, mode_days = [], 0, {"NORMAL": 0, "DEFENSIVE": 0, "HALT": 0}
    min_eq_intraday = START_CASH
    for i in range(first, last):
        d = dates[i]
        o, c = opn.iloc[i], cls.iloc[i]
        eq_open = cash + sum(q * o[s] for s, q in qty.items())
        mode = st.account_mode(eq_open, halted) if use_floor else "NORMAL"
        if mode == "HALT":
            halted = True
        mode_days[mode] += 1
        reb = st.is_rebalance_day(dates, i, params["rebalance"])
        held = [s for s, q in qty.items() if q > 0]
        if use_floor:
            w, _ = st.target_weights(held, score.iloc[i - 1], above.iloc[i - 1], reb, params, eq_open, mode)
        else:
            w, _ = target_no_floor(held, score.iloc[i - 1], above.iloc[i - 1], reb, params)
        tgt = {s: v * eq_open for s, v in w.items()}
        cur = {s: q * o[s] for s, q in qty.items() if q > 0}
        orders = st.plan_orders(tgt, cur, eq_open, mode, params, reb)
        for od in orders:
            s = od["symbol"]
            if od["side"] == "sell":
                sell_q = qty[s] if od["close_all"] else min(qty[s], od["notional"] / o[s])
                px = o[s] * (1 - SLIPPAGE)
                cash += sell_q * px * (1 - SELL_FEE)
                qty[s] -= sell_q
                if qty[s] <= 1e-9:
                    del qty[s]
            else:
                amt = min(od["notional"], cash)
                if amt < 1.0:
                    continue
                px = o[s] * (1 + SLIPPAGE)
                qty[s] = qty.get(s, 0) + amt / px
                cash -= amt
            trades += 1
        eq_close = cash + sum(q * c[s] for s, q in qty.items())
        min_eq_intraday = min(min_eq_intraday, eq_open, eq_close)
        eq_curve.append((d, eq_close))
    eq = pd.Series(dict(eq_curve))
    return eq, trades, mode_days, halted, min_eq_intraday


def target_no_floor(held, score_row, above_row, reb, params):
    """Same strategy with the floor risk budget removed (to show what the floor costs)."""
    if reb:
        picks = st.pick_assets(score_row, above_row, params)
    else:
        picks = [s for s in held if bool(above_row.get(s, False))]
    if not picks:
        return {}, []
    w = params["max_invested_frac"] / params["top_n"]
    return {s: w for s in picks}, []


def stats(eq: pd.Series, start_value=START_CASH):
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    cagr = (eq.iloc[-1] / start_value) ** (1 / yrs) - 1 if yrs > 0 else float("nan")
    full = pd.concat([pd.Series([start_value], index=[eq.index[0] - pd.Timedelta(days=1)]), eq])
    dd = (full / full.cummax() - 1).min()
    rets = full.pct_change().dropna()
    vol = rets.std() * np.sqrt(252)
    sharpe = (rets.mean() * 252) / vol if vol > 0 else float("nan")
    return {"start": str(eq.index[0].date()), "end": str(eq.index[-1].date()), "years": round(yrs, 1),
            "final": round(eq.iloc[-1], 2), "cagr": cagr, "max_dd": dd, "worst_day": rets.min(),
            "worst_day_date": str(rets.idxmin().date()), "vol": vol, "sharpe": sharpe,
            "min_equity": round(full.min(), 2)}


def bh(cls, sym, start_date, end_date):
    s = cls[sym].loc[start_date:end_date]
    return START_CASH * s / s.iloc[0] * (1 - SLIPPAGE)


def fmt(r):
    return (f"final ${r['final']:.2f} | CAGR {r['cagr']:.1%} | maxDD {r['max_dd']:.1%} | "
            f"worst day {r['worst_day']:.1%} ({r['worst_day_date']}) | vol {r['vol']:.1%} | "
            f"Sharpe~{r['sharpe']:.2f} | min equity ${r['min_equity']:.2f}")


def main():
    params = dict(st.DEFAULT_PARAMS)
    syms = params["universe"] + ["SPY"]
    opn, cls = load(syms)
    out = []
    P = lambda *a: (print(*a), out.append(" ".join(str(x) for x in a)))

    P("# Backtest results\n")
    P(f"Data: Yahoo Finance adjusted daily OHLC, {cls.index[0].date()} to {cls.index[-1].date()} "
      f"(trading starts after a 252-day warm-up). Start $1,000. Slippage 5 bps/side. No commissions.\n")
    P("Params:", json.dumps({k: params[k] for k in ['universe','top_n','sma_days','mom_lookbacks','rebalance']}), "\n")

    periods = [("Full period", None, None), ("2015 to now", "2015-01-01", None),
               ("2020 only", "2020-01-01", "2020-12-31"), ("2022 only", "2022-01-01", "2022-12-31"),
               ("2008 only", "2008-01-01", "2008-12-31")]
    P("## Strategy (with floor rules) vs buy-and-hold SPY\n")
    for name, a, b in periods:
        eq, n, md, halted, mn = run(opn, cls, params, a, b)
        r = stats(eq)
        spy = stats(bh(cls, "SPY", eq.index[0], eq.index[-1]))
        P(f"### {name} ({r['start']} to {r['end']})")
        P(f"- Desk: {fmt(r)} | trades {n} | days NORMAL/DEFENSIVE/HALT {md['NORMAL']}/{md['DEFENSIVE']}/{md['HALT']} "
          f"| lowest mark (open or close) ${mn:.2f} | below $750: {mn < 750} | below $700: {mn < 700} | halted: {halted}")
        P(f"- SPY buy&hold: {fmt(spy)} | below $750: {spy['min_equity'] < 750} | below $700: {spy['min_equity'] < 700}\n")

    P("## Calendar-year returns (desk restarted at $1,000 each Jan 1 vs SPY)\n")
    P("| Year | Desk | Desk maxDD | Desk w/o floor budget | SPY | SPY maxDD | SPY low (from $1,000) | Desk trades | Desk halted |")
    P("|---|---|---|---|---|---|---|---|---|")
    halts = 0; yrs = 0
    for y in range(2008, cls.index[-1].year + 1):
        eq, n, md, halted, mn = run(opn, cls, params, f"{y}-01-01", f"{y}-12-31")
        if len(eq) < 20: continue
        r = stats(eq); s = stats(bh(cls, "SPY", eq.index[0], eq.index[-1]))
        tot = eq.iloc[-1] / START_CASH - 1; stot = s["final"] / START_CASH - 1
        nf = run(opn, cls, params, f"{y}-01-01", f"{y}-12-31", use_floor=False)[0].iloc[-1] / START_CASH - 1
        halts += halted; yrs += 1
        P(f"| {y} | {tot:+.1%} | {r['max_dd']:.1%} | {nf:+.1%} | {stot:+.1%} | {s['max_dd']:.1%} | ${s['min_equity']:.2f} | {n} | {halted} |")
    P(f"\nYears where a fresh $1,000 start would have hit the $750 halt: {halts} of {yrs}\n")

    P("## What the floor costs: same strategy without the floor risk budget\n")
    eq, n, md, halted, mn = run(opn, cls, params, use_floor=False)
    P(f"- No-floor version, full period: {fmt(stats(eq))} | trades {n}\n")

    P("## Synthetic gap stress test of the floor risk budget\n")
    P("Fully deploy the plan at a given equity, then apply EVERY held asset's assumed worst gap at once.\n")
    P("| Equity before | Holdings (plan) | Exposure after budget | Equity after worst-case gap |")
    P("|---|---|---|---|")
    for e in [1000, 950, 900, 850, 800.1]:
        for combo in [("QQQ", "IWM"), ("SPY", "GLD"), ("TLT", "IEF")]:
            w = {x: params["max_invested_frac"] / params["top_n"] for x in combo}
            k = st.risk_budget_scale(w, e)
            exp_ = sum(v * k * e for v in w.values())
            after = e - sum(v * k * e * st.gap_of(x) for x, v in w.items())
            P(f"| ${e:.2f} | {'+'.join(combo)} | ${exp_:.2f} | ${after:.2f} |")
    P("")

    P("## Sensitivity (full period, with floor) - is the edge robust or a lucky parameter?\n")
    P("| top_n | sma | rebalance | CAGR | maxDD | min equity | trades |")
    P("|---|---|---|---|---|---|---|")
    for tn in [1, 2, 3]:
        for sma in [150, 200, 250]:
            for rb in ["weekly", "monthly"]:
                p2 = dict(params, top_n=tn, sma_days=sma, rebalance=rb)
                eq, n, md, halted, mn = run(opn, cls, p2)
                r = stats(eq)
                P(f"| {tn} | {sma} | {rb} | {r['cagr']:.1%} | {r['max_dd']:.1%} | ${r['min_equity']:.2f} | {n} |")

    open("backtest_results.md", "w").write("\n".join(out) + "\n")
    print("\nWrote backtest_results.md")


if __name__ == "__main__":
    main()

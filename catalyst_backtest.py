"""Sanity backtest of the catalyst sleeve's PRICE/VOLUME confirmation rules.

There is no X/news history to replay, so we test the mechanical proxy that news catalysts leave on
the tape: an opening GAP UP on HIGH RELATIVE VOLUME in a liquid large cap. Daily data, 2018 to now.

Two entry models:
  A "open"  : buy at the event day's open. Uses the full-day volume to qualify -> LOOK-AHEAD, optimistic.
  B "close" : buy at the event day's close (volume known by then; still holding the gap) -> no look-ahead.
The live bot buys around 10:00 ET, between the two.
Exits: stop-loss (fills at stop, or at the open if it gaps through), profit target (fills at target),
max hold N trading days (exit at close). If stop and target hit the same day, assume the stop (conservative).
Costs: 10 bps per side (single stocks, market orders).
Caveats: survivorship bias (today's S&P 100), no news filter, daily bars only.
"""
from __future__ import annotations
import itertools, json
import numpy as np, pandas as pd, yfinance as yf
from universe import CATALYST_UNIVERSE, yf_symbol

COST = 0.0010


def load(start="2017-06-01"):
    syms = [yf_symbol(s) for s in CATALYST_UNIVERSE] + ["SPY"]
    d = yf.download(syms, start=start, auto_adjust=True, progress=False, threads=True)
    return {k: d[k] for k in ["Open", "High", "Low", "Close", "Volume"]}


def events(D, gap_min, gap_max, rv_min, model, mkt_filter):
    O, H, L, C, V = D["Open"], D["High"], D["Low"], D["Close"], D["Volume"]
    pc = C.shift(1)
    gap = O / pc - 1
    rv = V / V.rolling(20).mean().shift(1)
    sma20 = C.rolling(20).mean().shift(1)
    dollar = (C * V).rolling(20).mean().shift(1)
    spy = C["SPY"]; spy_ok = (spy.shift(1) > spy.rolling(200).mean().shift(1))
    cond = (gap >= gap_min) & (gap <= gap_max) & (rv >= rv_min) & (pc > sma20) & (dollar > 1e8) & (pc >= 10)
    if model == "close":
        cond &= C >= O * 0.995            # held the gap into the close
    cond = cond.drop(columns=["SPY"], errors="ignore")
    if mkt_filter:
        cond = cond.mul(spy_ok, axis=0).astype(bool)
    cond = cond.loc["2018-01-01":]
    ev = [(d, s) for d, s in zip(*np.where(cond.values))]
    return [(cond.index[i], cond.columns[j]) for i, j in ev]


def simulate(D, evs, model, stop, target, hold, trail=None):
    O, H, L, C = D["Open"], D["High"], D["Low"], D["Close"]
    idx = C.index; pos = {d: i for i, d in enumerate(idx)}
    out = []
    for d, s in evs:
        i = pos[d]
        entry = O[s].iloc[i] if model == "open" else C[s].iloc[i]
        st_px = entry * (1 - stop); tg = entry * (1 + target) if target else None
        first = i if model == "open" else i + 1
        exit_px, days = None, 0
        peak = entry
        for k in range(first, min(first + hold, len(idx))):
            o, h, l, c = O[s].iloc[k], H[s].iloc[k], L[s].iloc[k], C[s].iloc[k]
            if np.isnan(o):
                break
            days = k - i
            if k > i and o <= st_px:
                exit_px = o; break
            if l <= st_px:
                exit_px = st_px; break
            if tg and h >= tg:
                exit_px = max(tg, o) if k > i else tg; break
            peak = max(peak, h)
            if trail and peak >= entry * (1 + trail[0]):
                st_px = max(st_px, peak * (1 - trail[1]))
        if exit_px is None:
            k = min(first + hold - 1, len(idx) - 1)
            exit_px = C[s].iloc[k]; days = k - i
        if np.isnan(exit_px):
            continue
        out.append({"date": d, "sym": s, "ret": exit_px / entry - 1 - 2 * COST, "days": days})
    return pd.DataFrame(out)


def summarize(t):
    if t.empty:
        return {"n": 0}
    r = t["ret"]
    yr = t.groupby(t["date"].dt.year)["ret"].mean()
    return {"n": len(t), "per_year": round(len(t) / (t["date"].max() - t["date"].min()).days * 365, 1),
            "win": r.gt(0).mean(), "avg": r.mean(), "median": r.median(), "avg_win": r[r > 0].mean(),
            "avg_loss": r[r <= 0].mean(), "worst": r.min(), "avg_days": t["days"].mean(),
            "pf": r[r > 0].sum() / -r[r <= 0].sum() if (r <= 0).any() else float("inf"),
            "by_year": {int(k): round(v * 100, 2) for k, v in yr.items()}}


def main():
    D = load()
    out = []
    P = lambda s="": (print(s), out.append(s))
    P("# Catalyst sleeve: sanity backtest of gap + relative-volume confirmation\n")
    P(f"Universe: {len(CATALYST_UNIVERSE)} S&P 100 stocks + sector ETFs (today's members: survivorship bias). "
      f"Daily data 2018-01 to {D['Close'].index[-1].date()}. Costs 10 bps/side. Stop assumed hit first on ambiguous days.\n")
    P("## 1. Baseline: what happens after a gap-up on high volume (no stop/target, fixed hold)\n")
    P("| model | gap | relvol | mkt filter | hold | n | trades/yr | win% | avg | median | worst |")
    P("|---|---|---|---|---|---|---|---|---|---|---|")
    for model in ["open", "close"]:
        for gmin, rv in [(0.02, 1.5), (0.03, 2.0), (0.05, 3.0)]:
            for mf in [False, True]:
                evs = events(D, gmin, 0.12, rv, model, mf)
                for hold in [1, 5]:
                    r = summarize(simulate(D, evs, model, 0.99, None, hold))
                    if r["n"]:
                        P(f"| {model} | {gmin:.0%} | {rv} | {mf} | {hold}d | {r['n']} | {r['per_year']} | {r['win']:.0%} | "
                          f"{r['avg']:+.2%} | {r['median']:+.2%} | {r['worst']:.1%} |")
    P("\n## 2. Exit grid on the no-look-ahead model (B: buy at event-day close), gap>=3%, relvol>=2\n")
    evs = events(D, 0.03, 0.12, 2.0, "close", False)
    rows = []
    for stop, tgt, hold, trail in itertools.product([0.04, 0.06, 0.08], [0.06, 0.10, None], [3, 5, 10],
                                                    [None, (0.04, 0.04)]):
        r = summarize(simulate(D, evs, "close", stop, tgt, hold, trail))
        rows.append((stop, tgt, hold, trail, r))
    rows.sort(key=lambda x: -x[4]["avg"])
    P("| stop | target | max hold | trail (after +4%, trail 4%) | n | win% | avg/trade | avg win | avg loss | profit factor | avg days |")
    P("|---|---|---|---|---|---|---|---|---|---|---|")
    for stop, tgt, hold, trail, r in rows:
        P(f"| {stop:.0%} | {('%d%%' % (tgt*100)) if tgt else 'none'} | {hold}d | {'yes' if trail else 'no'} | {r['n']} | {r['win']:.0%} | "
          f"{r['avg']:+.2%} | {r['avg_win']:+.2%} | {r['avg_loss']:+.2%} | {r['pf']:.2f} | {r['avg_days']:.1f} |")
    P("\n## 3. Trail variant (stop 6%, target 10%, max hold 5d, trail 4% after +4%) - the trail HURT, so live uses no trail\n")
    for model in ["open", "close"]:
        for mf in [False, True]:
            evs = events(D, 0.03, 0.12, 2.0, model, mf)
            r = summarize(simulate(D, evs, model, 0.06, 0.10, 5, (0.04, 0.04)))
            P(f"- model {model}, market filter {mf}: n={r['n']} ({r['per_year']}/yr), win {r['win']:.0%}, avg {r['avg']:+.2%}, "
              f"PF {r['pf']:.2f}, worst {r['worst']:.1%}, avg by year (%): {r['by_year']}")
    P("\n## 3b. Is it an edge or just being long large caps? Random-entry baseline\n")
    C = D["Close"]; pc = C.shift(1); sma20 = C.rolling(20).mean().shift(1)
    cond = (pc > sma20).drop(columns=["SPY"]).loc["2018-01-01":]
    ii, jj = np.where(cond.values); pick = np.random.default_rng(0).choice(len(ii), 3000, replace=False)
    rnd = [(cond.index[ii[k]], cond.columns[jj[k]]) for k in pick]
    for args, lab in [((0.99, None, 5, None), "hold 5d, no stop"), ((0.06, 0.10, 5, None), "stop 6% / target 10% / 5d")]:
        r = summarize(simulate(D, rnd, "close", *args))
        P(f"- Random days (same filters, 3000 samples), {lab}: win {r['win']:.0%}, avg {r['avg']:+.2%}, PF {r['pf']:.2f}")
    r = summarize(simulate(D, events(D, 0.03, 0.12, 2.0, "close", False), "close", 0.06, 0.10, 5, None))
    P(f"- Gap>=3% + relvol>=2 events, stop 6% / target 10% / 5d, no trail: n={r['n']}, win {r['win']:.0%}, avg {r['avg']:+.2%}, "
      f"PF {r['pf']:.2f}, worst {r['worst']:.1%}, by year (%): {r['by_year']}")

    P("\n## 4. What it means in dollars for a $25 position (illustrative; the desk's current cap is $250 per position, so multiply by 10)\n")
    evs = events(D, 0.03, 0.12, 2.0, "close", False)
    t = simulate(D, evs, "close", 0.06, 0.10, 5, None)
    r = summarize(t)
    P(f"- Average trade {r['avg']:+.2%} -> about ${25 * r['avg']:+.2f} per $25 trade; typical loss ${25 * r['avg_loss']:.2f}, "
      f"typical win ${25 * r['avg_win']:+.2f}. Worst single trade {r['worst']:.1%} (${25 * r['worst']:.2f}).")
    # simple portfolio sim: max 2 concurrent positions of $25, take events in symbol order
    P("- At most ~2 trades/week are taken live (max 2 open positions, needs an X catalyst too), so expect "
      "roughly 50-80 trades/yr if catalysts are plentiful.")
    open("catalyst_backtest_results.md", "w").write("\n".join(out) + "\n")
    print("\nWrote catalyst_backtest_results.md")


if __name__ == "__main__":
    main()

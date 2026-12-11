"""Intraday (5-min / 15-min) strategy research. Long-only, flat by 15:55 ET, no overnight.

Data: research_data/intraday/<SYM>.pkl (Alpaca SIP 5-min RTH bars, 2018-01 .. 2026-12-04).
Costs per side: ETFs 3 bps, stocks 5 bps (spread + slippage); sensitivity at 2x.
In-sample 2018-01-01 .. 2025-11-30; out-of-sample (held out) 2025-12-01 .. 2026-12-04.
Every variant tried is listed in the output (no hidden variants). Parameters are textbook defaults,
chosen before looking at results; nothing was tuned on the out-of-sample year.

Execution model: signal on a bar close -> fill at the next 5-min bar open (+cost). Stops fill at the
stop or the next bar open if it gapped through (stop is checked before target within a bar).
Time exit at the close of the 15:50 bar (= 15:55 ET).
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np, pandas as pd

D = Path(__file__).resolve().parent / "research_data" / "intraday"
ETFS = ["SPY", "QQQ", "IWM", "DIA", "XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB", "XLRE", "XLC", "SMH"]
STOCKS = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "AVGO", "JPM"]
OOS_START = pd.Timestamp("2025-12-01")
LAST = 76  # index of the 15:50 bar; exit at its close (15:55)


def cost_of(sym):
    return 0.0003 if sym in ETFS else 0.0005


def rsi2(c):
    d = np.diff(c, prepend=c[0])
    up = pd.Series(np.clip(d, 0, None)).ewm(alpha=0.5, adjust=False).mean().to_numpy()
    dn = pd.Series(np.clip(-d, 0, None)).ewm(alpha=0.5, adjust=False).mean().to_numpy()
    return 100 - 100 / (1 + up / np.maximum(dn, 1e-12))


def ema(x, n):
    return pd.Series(x).ewm(span=n, adjust=False).mean().to_numpy()


def load(sym):
    df = pd.read_pickle(D / f"{sym}.pkl")
    df["date"] = df.index.tz_localize(None).normalize()
    n = df.groupby("date")["c"].transform("size")
    df = df[n == 78].copy()                                     # full sessions only
    df["k"] = df.groupby("date").cumcount()
    tp = (df.h + df.l + df.c) / 3
    df["vwap"] = (tp * df.v).groupby(df.date).cumsum() / df.v.groupby(df.date).cumsum().replace(0, np.nan)
    tr = np.maximum(df.h - df.l, np.maximum((df.h - df.c.shift()).abs(), (df.l - df.c.shift()).abs()))
    df["atr"] = tr.rolling(14).mean()
    df["rsi5"] = rsi2(df.c.to_numpy())
    df["e9"], df["e21"] = ema(df.c.to_numpy(), 9), ema(df.c.to_numpy(), 21)
    # 15-min bars (built from 5-min), values known at the close of the 3rd 5-min bar of each 15-min block
    g = df.groupby([df.date, df.k // 3])
    m15 = pd.DataFrame({"c": g.c.last(), "h": g.h.max(), "l": g.l.min()})
    c15 = m15.c.to_numpy()
    tr15 = np.maximum(m15.h - m15.l, (m15.h - m15.c.shift()).abs()).to_numpy()
    f15 = pd.DataFrame({"e9_15": ema(c15, 9), "e21_15": ema(c15, 21), "rsi15": rsi2(c15),
                        "atr15": pd.Series(tr15).rolling(14).mean().to_numpy()}, index=m15.index)
    df = df.join(f15, on=[df.date, df.k // 3])
    end15 = (df.k % 3) == 2
    for col in ["e9_15", "e21_15", "rsi15", "atr15"]:
        df.loc[~end15, col] = np.nan                           # only usable at a 15-min close
    daily = df.groupby("date").agg(o=("o", "first"), c=("c", "last"))
    daily["sma50"] = daily.c.rolling(50).mean()
    daily["sma200"] = daily.c.rolling(200).mean()
    daily["prev_c"] = daily.c.shift()
    daily["up50"] = (daily.c > daily.sma50).shift()             # known before today's open
    daily["up200"] = (daily.c > daily.sma200).shift()
    return df, daily


def sim(o, h, l, c, k, stop, tgt, exit_sig, cost):
    """Enter at o[k]. exit_sig[j] True -> exit at o[j+1] (signal on bar j close). Returns (ret, exit_idx)."""
    e = o[k]
    if stop is not None and stop >= e:
        return None
    for j in range(k, LAST + 1):
        if stop is not None and l[j] <= stop:
            return min(stop, o[j]) / e - 1 - 2 * cost, j
        if tgt is not None and h[j] >= tgt:
            return max(tgt, o[j]) / e - 1 - 2 * cost, j
        if j == LAST:
            return c[j] / e - 1 - 2 * cost, j
        if exit_sig is not None and exit_sig[j]:
            return o[j + 1] / e - 1 - 2 * cost, j + 1
    return c[LAST] / e - 1 - 2 * cost, LAST


def run_symbol(sym):
    df, daily = load(sym)
    cost = cost_of(sym)
    out = []
    for d, g in df.groupby("date"):
        dy = daily.loc[d]
        if pd.isna(dy.prev_c):
            continue
        o, h, l, c = g.o.to_numpy(), g.h.to_numpy(), g.l.to_numpy(), g.c.to_numpy()
        vw, atr, r5 = g.vwap.to_numpy(), g.atr.to_numpy(), g.rsi5.to_numpy()
        e9, e21 = g.e9.to_numpy(), g.e21.to_numpy()
        e9q, e21q, r15, atr15 = g.e9_15.to_numpy(), g.e21_15.to_numpy(), g.rsi15.to_numpy(), g.atr15.to_numpy()
        up50, up200 = dy.up50 == True, dy.up200 == True
        gap = o[0] / dy.prev_c - 1

        def add(name, k, stop, tgt, ex):
            if k > LAST:
                return None
            r = sim(o, h, l, c, k, stop, tgt, ex, cost)
            if r is None:
                return None
            out.append((name, sym, d, r[0], k, r[1]))
            return r[1]

        # S1 VWAP pullback in an up-trending session (5m), 1/day
        for i in range(6, 66):
            if c[i] > o[0] and (c[i - 6:i] > vw[i - 6:i]).all() and l[i] <= vw[i] < c[i] and atr[i] > 0:
                stop = min(l[i], vw[i]) - 0.25 * atr[i]
                e = o[i + 1]
                add("S1 VWAP pullback 5m", i + 1, stop, e + 2 * (e - stop), None)
                break
        # S1b same but only when the daily trend is up (SMA50)
        if up50:
            for i in range(6, 66):
                if c[i] > o[0] and (c[i - 6:i] > vw[i - 6:i]).all() and l[i] <= vw[i] < c[i] and atr[i] > 0:
                    stop = min(l[i], vw[i]) - 0.25 * atr[i]
                    e = o[i + 1]
                    add("S1b VWAP pullback 5m +daily SMA50 up", i + 1, stop, e + 2 * (e - stop), None)
                    break
        # S2 EMA 9/21 cross on 15-min closes, 10:30-14:30 entries, above VWAP; exit cross-down / 1.5 ATR15 stop
        ex2 = np.nan_to_num(e9q < e21q, nan=0).astype(bool)
        i = 2; n2 = 0
        while i < 60 and n2 < 3:
            if i >= 11 and (i % 3 == 2) and e9q[i] > e21q[i] and not np.isnan(atr15[i]):
                # previous 15m close (i-3) had e9 <= e21 -> fresh cross
                if i - 3 >= 0 and not np.isnan(e9q[i - 3]) and e9q[i - 3] <= e21q[i - 3] and c[i] > vw[i]:
                    j = add("S2 EMA9/21 cross 15m", i + 1, o[i + 1] - 1.5 * atr15[i], None, ex2)
                    n2 += 1
                    if j is None:
                        i += 3; continue
                    i = max(i + 3, j + (2 - j % 3) if j % 3 != 2 else j + 3); continue
            i += 1
        # S2b same on 5-min bars (10:00-15:00), stop 1.5 ATR5
        ex2b = e9 < e21
        i = 6; n2 = 0
        while i < 66 and n2 < 3:
            if e9[i] > e21[i] and e9[i - 1] <= e21[i - 1] and c[i] > vw[i] and atr[i] > 0:
                j = add("S2b EMA9/21 cross 5m", i + 1, o[i + 1] - 1.5 * atr[i], None, ex2b)
                n2 += 1
                i = (j or i) + 1; continue
            i += 1
        # S3 ORB-30 breakout (ETFs), stop OR low, target 2R, entries until 12:00
        if sym in ETFS:
            orh, orl = h[:6].max(), l[:6].min()
            for k in range(6, 30):
                if h[k] > orh:
                    e = max(orh * 1.0001, o[k])
                    # stop-entry fill at e within bar k: emulate by shifting open
                    o2 = o.copy(); o2[k] = e
                    r = sim(o2, h, l, c, k, orl, e + 2 * (e - orl), None, cost)
                    if r:
                        out.append(("S3 ORB-30 ETFs (no filter)", sym, d, r[0], k, r[1]))
                        if up50 and abs(gap) < 0.01:
                            out.append(("S3b ORB-30 ETFs, SMA50 up & |gap|<1%", sym, d, r[0], k, r[1]))
                    break
        # S3c ORB-30 as it can be traded live by a bar-close process: a 5-min CLOSE above the OR high
        # (10:00-12:00) -> buy the next bar open; stop OR low; target 2R; all symbols
        orh, orl = h[:6].max(), l[:6].min()
        for k in range(6, 30):
            if c[k] > orh:
                e = o[k + 1]
                add("S3c ORB-30 on bar close (live-executable)", k + 1, orl, e + 2 * (e - orl), None)
                break
        # S6 5-min opening-range momentum (Zarattini-Barbon-Aziz style, long only): first 5-min bar green ->
        # buy 9:35 open, stop = first-bar low, hold to 15:55
        if c[0] > o[0]:
            add("S6 first 5-min bar green -> long to close", 1, l[0], None, None)
        # S4 RSI(2) mean reversion 5m in a daily uptrend (SMA200): buy RSI2<5, exit RSI2>70, stop 2 ATR
        if up200:
            i = 6; n4 = 0
            while i < 66 and n4 < 3:
                if r5[i] < 5 and atr[i] > 0:
                    j = add("S4 RSI2<5 5m (daily SMA200 up)", i + 1, o[i + 1] - 2 * atr[i], None, r5 > 70)
                    n4 += 1; i = (j or i) + 1; continue
                i += 1
            # S4b same on 15-min closes
            i = 5; n4 = 0
            while i < 66 and n4 < 3:
                if i % 3 == 2 and r15[i] < 5 and not np.isnan(atr15[i]):
                    j = add("S4b RSI2<5 15m (daily SMA200 up)", i + 1, o[i + 1] - 2 * atr15[i], None,
                            np.nan_to_num(r15 > 70, nan=0).astype(bool))
                    n4 += 1; i = (j or i) + 3; continue
                i += 1
        # S5 last-half-hour momentum (Gao-Han-Li-Zhou): first half hour (prev close -> 10:00) up -> buy 15:30, out 15:55
        r1 = c[5] / dy.prev_c - 1
        if r1 > 0:
            add("S5 last-half-hour momentum (r1>0)", 72, None, None, None)
            if c[71] / c[65] - 1 > 0:
                add("S5b last-half-hour, r1>0 & 15:00-15:30 up", 72, None, None, None)
    return out


def stats(t):
    if len(t) < 20:
        return None
    r = t.ret
    daily = t.groupby("date").ret.mean()
    eq = (1 + daily).cumprod()
    pos, neg = r[r > 0].sum(), -r[r < 0].sum()
    return {"n": len(r), "tpd": len(r) / NDAYS[t.period.iloc[0]] if t.period.nunique() == 1 else len(r) / NDAYS["all"],
            "win": (r > 0).mean(), "avg": r.mean(), "pf": pos / neg if neg > 0 else np.inf,
            "mdd": (eq / eq.cummax() - 1).min(), "dt": daily.mean() / daily.std() * np.sqrt(len(daily))}


NDAYS = {}


def main():
    syms = [s for s in ETFS + STOCKS if (D / f"{s}.pkl").exists()]
    rows = []
    for s in syms:
        rows += run_symbol(s)
        print("done", s, file=sys.stderr, flush=True)
    t = pd.DataFrame(rows, columns=["strat", "sym", "date", "ret", "k_in", "k_out"])
    t["period"] = np.where(t.date >= OOS_START, "OOS", "IS")
    t["kind"] = np.where(t.sym.isin(ETFS), "ETF", "stock")
    t.to_pickle(D.parent / "intraday_trades.pkl")
    alld = pd.read_pickle(D / "SPY.pkl").index.tz_localize(None).normalize().unique()
    NDAYS.update({"all": len(alld), "IS": (alld < OOS_START).sum(), "OOS": (alld >= OOS_START).sum()})
    L = []
    P = lambda x="": (print(x), L.append(x))
    P("# Intraday strategy research (5-min / 15-min bars, long-only, flat by 15:55 ET)\n")
    P(f"Data: Alpaca SIP 5-min regular-session bars, {len(syms)} symbols ({', '.join(syms)}), "
      f"{t.date.min().date()} to {t.date.max().date()}. In-sample 2018-01 to 2025-11 ({NDAYS['IS']} days); "
      f"**out-of-sample = last 12 months, 2025-12-01 to 2026-12-04 ({NDAYS['OOS']} days), not used for any choice**. "
      "Costs per side: ETFs 3 bps, stocks 5 bps (doubled in the stress column). Fill at the next bar open after "
      "a signal; stops fill at the stop or worse. Returns are per trade on the position's notional. "
      "MDD = max drawdown of a daily equal-weight portfolio of that day's trades (full allocation). "
      "day-t = t-stat of daily mean P&L (trades on the same day are not independent).\n")
    P(f"Variants tried: {t.strat.nunique()} (all listed; parameters are textbook defaults, none tuned).\n")
    H = "| strategy | period | trades | trades/day | win | avg net/trade | PF | MDD | day-t | avg at 2x costs | avg gross (0 cost) |\n|---|---|---|---|---|---|---|---|---|---|---|"
    P("## 1. All symbols\n"); P(H)
    summ = []
    for s, g in t.groupby("strat", sort=False):
        for per, gg in [("IS", g[g.period == "IS"]), ("OOS", g[g.period == "OOS"])]:
            st = stats(gg)
            if not st:
                P(f"| {s} | {per} | <20 | | | | | | | |"); continue
            c2 = (gg.ret - 2 * np.where(gg.kind == "ETF", 0.0003, 0.0005)).mean()
            g0 = (gg.ret + 2 * np.where(gg.kind == "ETF", 0.0003, 0.0005)).mean()
            P(f"| {s} | {per} | {st['n']} | {st['tpd']:.2f} | {st['win']:.0%} | {st['avg']:+.3%} | {st['pf']:.2f} | "
              f"{st['mdd']:.0%} | {st['dt']:+.1f} | {c2:+.3%} | {g0:+.3%} |")
            summ.append((s, per, st))
    P("")
    P("## 2. ETFs only vs megacap stocks only\n"); P(H)
    for kind in ["ETF", "stock"]:
        for s, g in t[t.kind == kind].groupby("strat", sort=False):
            for per in ["IS", "OOS"]:
                gg = g[g.period == per]; st = stats(gg)
                if st:
                    c2 = (gg.ret - 2 * np.where(gg.kind == "ETF", 0.0003, 0.0005)).mean()
                    g0 = (gg.ret + 2 * np.where(gg.kind == "ETF", 0.0003, 0.0005)).mean()
                    P(f"| {s} [{kind}] | {per} | {st['n']} | {st['tpd']:.2f} | {st['win']:.0%} | {st['avg']:+.3%} | "
                      f"{st['pf']:.2f} | {st['mdd']:.0%} | {st['dt']:+.1f} | {c2:+.3%} | {g0:+.3%} |")
    P("")
    P("## 3. By year (avg net per trade, all symbols)\n")
    yr = t.assign(y=t.date.dt.year).pivot_table(index="strat", columns="y", values="ret", aggfunc="mean")
    P("| strategy | " + " | ".join(str(c) for c in yr.columns) + " |")
    P("|---|" + "---|" * len(yr.columns))
    for s, r in yr.iterrows():
        P(f"| {s} | " + " | ".join(f"{v:+.2%}" if pd.notna(v) else "" for v in r) + " |")
    (D.parent.parent / "intraday_research_results.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()

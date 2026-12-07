"""Premarket gap research on Alpaca SIP 5-minute bars (built by premarket_data.py).

Questions: how do premarket moves (4:00-9:30 ET) relate to the open and the rest of the day?
Setups (long = implementable; SHORT = information only, the desk never shorts):
  A  gap-and-go       gap up >= g: buy 9:35 (after a green first 5-min bar), stop = first-bar low, exit 15:55
  A0 gap-up hold      gap up: buy at the 9:30 open, exit 15:55 (no stop)        [= minus the SHORT fade]
  B  ORB-up           gap up: buy a break of the 15/30-min opening-range high before 11:00, stop = range low,
                      exit 15:55 or +2R
  C  gap-fill         gap down <= -g: buy the open, target = previous close, stop -2%/-gap, exit 15:55
  D  ORB-down-reversal gap down: buy a break of the 30-min range high before 11:00, stop range low, exit 15:55
  P  premarket->open  buy the 9:25 premarket price, sell the 9:30 open (needs extended-hours limit orders)
Segments: gap size, premarket relative volume (vs own 20-day premarket average), market regime
(SPY above its 200-day average), stocks vs ETFs. In-sample 2023-2024, out-of-sample 2025-2026.
Costs: 5 bps per side (and a 10 bps sensitivity). Intrabar ambiguity resolved against us.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np, pandas as pd
from universe import SECTOR_ETFS

D = Path(__file__).resolve().parent / "research_data"
ETFS = set(SECTOR_ETFS) | {"SPY", "QQQ", "IWM", "DIA"}
COST = 0.0005


def load():
    f = pd.read_csv(D / "features.csv", parse_dates=["date"]).sort_values(["symbol", "date"])
    f["gap"] = f["open"] / f["prev_close"] - 1
    f["pre_gap"] = f["pre_last"] / f["prev_close"] - 1
    f["pre_rvol"] = f["pre_vol"] / f.groupby("symbol")["pre_vol"].transform(lambda s: s.rolling(20, min_periods=10).mean().shift(1))
    f["kind"] = np.where(f["symbol"].isin(ETFS), "ETF", "stock")
    spy = pd.read_csv(D / "spy_daily.csv", parse_dates=["t"])
    spy["date"] = pd.to_datetime(spy["t"].astype(str).str[:10])
    spy["bull"] = (spy["c"] > spy["c"].rolling(200).mean()).shift(1)
    f = f.merge(spy[["date", "bull"]], on="date", how="left")
    f["year"] = f["date"].dt.year
    return f


_rth = {}
def rth(sym):
    if sym not in _rth:
        p = D / f"rth_{sym.replace('.', '_')}.pkl"
        df = pd.read_pickle(p) if p.exists() else pd.DataFrame()   # nosec B301: local cache written by premarket_data.py, never downloaded
        _rth[sym] = {d: g[["o", "h", "l", "c"]].to_numpy() for d, g in df.groupby(df.index.date)} if len(df) else {}
    return _rth[sym]


def sim_row(r, setup, cost=COST):
    b = rth(r.symbol).get(r.date.date())
    if b is None or len(b) < 70:
        return np.nan
    o, h, l, c = b[:, 0], b[:, 1], b[:, 2], b[:, 3]
    end = c[-1]
    if setup == "A0":
        return end / o[0] - 1 - 2 * cost
    if setup == "A":
        if c[0] <= o[0]:
            return np.nan
        e, stop = c[0], l[0]
        for k in range(1, len(b)):
            if l[k] <= stop:
                return min(stop, o[k]) / e - 1 - 2 * cost
        return end / e - 1 - 2 * cost
    if setup in ("B15", "B30", "D"):
        n = 3 if setup == "B15" else 6
        orh, orl = h[:n].max(), l[:n].min()
        for k in range(n, 18):                 # until 11:00
            if h[k] > orh:
                e = max(orh + 0.01, o[k]); stop = orl; tgt = e + 2 * (e - stop)
                if l[k] <= stop:
                    return stop / e - 1 - 2 * cost
                for j in range(k + 1, len(b)):
                    if l[j] <= stop:
                        return min(stop, o[j]) / e - 1 - 2 * cost
                    if setup != "D" and h[j] >= tgt:
                        return max(tgt, o[j]) / e - 1 - 2 * cost
                return end / e - 1 - 2 * cost
        return np.nan
    if setup == "C":
        e = o[0]; tgt = r.prev_close; stop = e * (1 - max(0.02, abs(r.gap)))
        for k in range(len(b)):
            if l[k] <= stop:
                return min(stop, o[k]) / e - 1 - 2 * cost
            if h[k] >= tgt:
                return max(tgt, o[k]) / e - 1 - 2 * cost
        return end / e - 1 - 2 * cost
    if setup == "P":
        return r.open / r.pre_last - 1 - 2 * 0.0010    # extended-hours spreads are wider: 10 bps/side
    raise ValueError(setup)


def stats(t, col="ret"):
    r = t[col].dropna()
    if len(r) < 20:
        return None
    daily = t.dropna(subset=[col]).groupby("date")[col].mean()
    eq = (1 + daily).cumprod()
    mdd = (eq / eq.cummax() - 1).min()
    by_year = t.dropna(subset=[col]).groupby("year")[col].mean()
    return {"n": len(r), "win": r.gt(0).mean(), "avg": r.mean(), "t": r.mean() / r.std() * np.sqrt(len(r)),
            "mdd": mdd, "years_pos": int((by_year > 0).sum()), "years": len(by_year),
            "by_year": " ".join(f"{y % 100}:{v * 100:+.2f}" for y, v in by_year.items())}


def fmt(name, s):
    if not s:
        return f"| {name} | <20 trades | | | | | | |"
    return (f"| {name} | {s['n']} | {s['win']:.0%} | {s['avg']:+.2%} | {s['t']:+.1f} | {s['mdd']:.0%} | "
            f"{s['years_pos']}/{s['years']} | {s['by_year']} |")


def main():
    f = load()
    out = []
    P = lambda x="": (print(x), out.append(x))
    P("# Premarket gap research (Alpaca SIP 5-min bars incl. extended hours)\n")
    P(f"Data: {f['symbol'].nunique()} symbols (S&P 100 + sector ETFs + SPY/QQQ/IWM/DIA), {f['date'].min().date()} to "
      f"{f['date'].max().date()}, {len(f):,} symbol-days. Costs 5 bps/side (premarket entries 10 bps/side). "
      "Today's index members (survivorship bias). Per-trade returns; MDD is of an equal-weight daily portfolio of all "
      "signals that day. t = mean/sd*sqrt(n). In-sample 2023-24, out-of-sample 2025-26.\n")
    H = "| setup / segment | n | win | avg/trade | t | MDD | yrs>0 | avg by year (%) |\n|---|---|---|---|---|---|---|---|"

    up = f[f.gap >= 0.01]; dn = f[f.gap <= -0.01]
    # 1. what happens after the open, by gap size
    P("## 1. Open-to-close after a gap (A0 = buy the open, sell the close; a negative number = gaps FADE)\n")
    P(H)
    for lo, hi in [(0.01, 0.02), (0.02, 0.04), (0.04, 0.08), (0.08, 1)]:
        for side, sub in [("up", f[(f.gap >= lo) & (f.gap < hi)]), ("down", f[(f.gap <= -lo) & (f.gap > -hi)])]:
            sub = sub.copy(); sub["ret"] = [sim_row(r, "A0") for r in sub.itertuples()]
            P(fmt(f"gap {side} {lo:.0%}-{hi:.0%} (A0 long)", stats(sub)))
    P("")
    P("## 2. Premarket -> open drift (P: buy at the 9:25 premarket price, sell the 9:30 open)\n")
    P(H)
    for lo in [0.01, 0.02, 0.04]:
        for side, sub in [("up", f[f.pre_gap >= lo]), ("down", f[f.pre_gap <= -lo])]:
            sub = sub[sub.pre_bars >= 5].copy(); sub["ret"] = [sim_row(r, "P") for r in sub.itertuples()]
            P(fmt(f"premarket gap {side} >= {lo:.0%}", stats(sub)))
    P("")

    setups = {"A": up, "A0": up, "B15": up, "B30": up, "C": dn, "D": dn}
    names = {"A": "A gap-and-go (green 1st bar, stop 1st-bar low)", "A0": "A0 gap-up: buy open, hold to close",
             "B15": "B ORB-15 up after gap up (stop OR low, 2R)", "B30": "B ORB-30 up after gap up (stop OR low, 2R)",
             "C": "C gap-down fill (target prev close)", "D": "D gap-down ORB-30 reversal"}
    res = {}
    for k, sub in setups.items():
        sub = sub.copy()
        sub["ret"] = [sim_row(r, k) for r in sub.itertuples()]
        sub["ret10"] = sub["ret"] - 0.0010   # +5 bps/side more
        res[k] = sub
    P("## 3. Long setups, all gaps >= 1%\n")
    P(H)
    for k, sub in res.items():
        P(fmt(names[k], stats(sub)))
        P(fmt(f"   same, 10 bps/side", stats(sub, "ret10")))
    P("")
    P("## 4. Segments (5 bps/side): gap size, premarket relative volume, regime, stocks vs ETFs\n")
    P(H)
    for k, sub in res.items():
        segs = [("gap 1-2%", sub.gap.abs().between(0.01, 0.02)), ("gap 2-4%", sub.gap.abs().between(0.02, 0.04)),
                ("gap >=4%", sub.gap.abs() >= 0.04), ("pre-rvol <1.5", sub.pre_rvol < 1.5),
                ("pre-rvol 1.5-3", sub.pre_rvol.between(1.5, 3)), ("pre-rvol >=3 (news-like)", sub.pre_rvol >= 3),
                ("bull regime", sub.bull == True), ("bear regime", sub.bull == False),
                ("stocks", sub.kind == "stock"), ("ETFs", sub.kind == "ETF"),
                ("gap>=2% & pre-rvol>=3", (sub.gap.abs() >= 0.02) & (sub.pre_rvol >= 3))]
        for nm, m in segs:
            P(fmt(f"{k} {nm}", stats(sub[m])))
    P("")
    P("## 5. In-sample (2023-24) vs out-of-sample (2025-26) for every setup x segment with IS t >= 2\n")
    P("| candidate | IS n | IS avg | IS t | OOS n | OOS avg | OOS t | verdict |\n|---|---|---|---|---|---|---|---|")
    found = []
    for k, sub in res.items():
        segs = {"all": sub.index == sub.index, "gap>=2%": sub.gap.abs() >= 0.02, "gap>=4%": sub.gap.abs() >= 0.04,
                "pre-rvol>=3": sub.pre_rvol >= 3, "pre-rvol<1.5": sub.pre_rvol < 1.5,
                "gap>=2%&rvol>=3": (sub.gap.abs() >= 0.02) & (sub.pre_rvol >= 3), "bull": sub.bull == True,
                "bear": sub.bull == False, "stocks": sub.kind == "stock", "ETFs": sub.kind == "ETF"}
        for nm, m in segs.items():
            s = sub[m]
            i = stats(s[s.year <= 2024]); o = stats(s[s.year >= 2025])
            if i and i["t"] >= 2:
                ok = bool(o and o["t"] >= 2 and o["avg"] > 0.0005)
                found.append((k, nm, ok))
                P(f"| {k} {nm} | {i['n']} | {i['avg']:+.2%} | {i['t']:+.1f} | {o['n'] if o else 0} | "
                  f"{(o['avg'] if o else float('nan')):+.2%} | {(o['t'] if o else float('nan')):+.1f} | "
                  f"{'HOLDS out of sample' if ok else 'fails out of sample'} |")
    if not found:
        P("| (no setup/segment reached t >= 2 in-sample) | | | | | | | |")
    P("")
    open(D.parent / "premarket_research_results.md", "w").write("\n".join(out) + "\n")
    print("wrote premarket_research_results.md")


if __name__ == "__main__":
    main()

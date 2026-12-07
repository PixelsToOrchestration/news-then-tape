"""Download Alpaca SIP 5-minute bars (incl. extended hours) and build premarket research data.

For each symbol (S&P 100 + sector ETFs + SPY/QQQ/IWM/DIA), 2023-01-01 .. last Friday:
  research_data/features.csv   one row per symbol-day: prev_close, premarket last/high/low/volume,
                               open, RTH high/low/close, first-30-min stats, ...
  research_data/rth_<SYM>.pkl  regular-session 5-min bars for "gap days" (|premarket or open gap| >= 0.75%)
Resumable: symbols already processed are skipped. Rate limit ~200 req/min (free plan).
"""
from __future__ import annotations
import os, sys, time, json
from pathlib import Path
import pandas as pd, numpy as np, requests
from universe import CATALYST_UNIVERSE

OUT = Path(__file__).resolve().parent / "research_data"
START, END = "2023-01-01T00:00:00Z", "2026-12-05T01:00:00Z"
SYMS = CATALYST_UNIVERSE + ["SPY", "QQQ", "IWM", "DIA"]
H = {"APCA-API-KEY-ID": os.environ["ALPACA_PAPER_KEY_ID"], "APCA-API-SECRET-KEY": os.environ["ALPACA_PAPER_SECRET_KEY"]}
S = requests.Session(); S.headers.update(H)


def get(params):
    for i in range(6):
        try:
            r = S.get("https://data.alpaca.markets/v2/stocks/bars", params=params, timeout=30)
            if r.status_code == 429:
                time.sleep(5 * (i + 1)); continue
            r.raise_for_status()
            rem = int(r.headers.get("X-RateLimit-Remaining", 100))
            if rem < 10:
                time.sleep(3)
            return r.json()
        except requests.RequestException:
            time.sleep(3 * (i + 1))
    raise RuntimeError("download failed")


def bars(sym, tf="5Min", start=START, end=END):
    p = {"symbols": sym, "timeframe": tf, "start": start, "end": end, "feed": "sip", "limit": 10000,
         "adjustment": "all"}
    rows = []
    while True:
        d = get(p)
        rows += d.get("bars", {}).get(sym, [])
        tok = d.get("next_page_token")
        if not tok:
            break
        p["page_token"] = tok
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["t"] = pd.to_datetime(df["t"], utc=True).dt.tz_convert("America/New_York")
    return df.set_index("t")[["o", "h", "l", "c", "v"]]


def features(sym, df):
    df = df.copy()
    df["date"] = df.index.date
    tm = df.index.hour * 60 + df.index.minute
    df["sess"] = np.where(tm < 570, "pre", np.where(tm < 960, "rth", "post"))
    out, keep = [], []
    prev_close = None
    for d, g in df.groupby("date"):
        pre, rth = g[g.sess == "pre"], g[g.sess == "rth"]
        if len(rth) < 60:          # skip half days / bad data for features, but keep close
            if len(rth):
                prev_close = rth["c"].iloc[-1]
            continue
        if prev_close is not None:
            o = rth["o"].iloc[0]
            f30 = rth.iloc[:6]
            row = {"symbol": sym, "date": d, "prev_close": prev_close,
                   "pre_last": pre["c"].iloc[-1] if len(pre) else np.nan,
                   "pre_high": pre["h"].max() if len(pre) else np.nan,
                   "pre_low": pre["l"].min() if len(pre) else np.nan,
                   "pre_vol": pre["v"].sum(), "pre_bars": len(pre),
                   "open": o, "high": rth["h"].max(), "low": rth["l"].min(), "close": rth["c"].iloc[-1],
                   "rth_vol": rth["v"].sum(), "or30_high": f30["h"].max(), "or30_low": f30["l"].min(),
                   "c1000": f30["c"].iloc[-1]}
            out.append(row)
            gap = o / prev_close - 1
            pg = (row["pre_last"] / prev_close - 1) if row["pre_last"] == row["pre_last"] else 0
            if abs(gap) >= 0.0075 or abs(pg) >= 0.0075:
                keep.append(rth[["o", "h", "l", "c", "v"]])
        prev_close = rth["c"].iloc[-1]
    return pd.DataFrame(out), (pd.concat(keep) if keep else pd.DataFrame())


def main():
    done_f = OUT / "done.json"
    done = set(json.loads(done_f.read_text())) if done_f.exists() else set()
    feats = [pd.read_csv(OUT / "features.csv")] if (OUT / "features.csv").exists() else []
    t0 = time.time()
    for i, s in enumerate(SYMS):
        if s in done:
            continue
        df = bars(s)
        if df.empty:
            print(s, "no data", flush=True); done.add(s); continue
        f, rth = features(s, df)
        feats.append(f)
        rth.to_pickle(OUT / f"rth_{s.replace('.', '_')}.pkl")
        done.add(s)
        pd.concat(feats).to_csv(OUT / "features.csv", index=False)
        done_f.write_text(json.dumps(sorted(done)))
        print(f"{i + 1}/{len(SYMS)} {s}: {len(df)} bars, {len(f)} days, {len(rth) // 78} gap days, "
              f"{time.time() - t0:.0f}s", flush=True)
    spy = bars("SPY", "1Day", "2021-06-01T00:00:00Z", END)
    spy.to_csv(OUT / "spy_daily.csv")
    print("DONE", flush=True)


if __name__ == "__main__":
    main()

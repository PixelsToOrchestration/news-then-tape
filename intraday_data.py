"""Download Alpaca SIP 5-minute regular-session bars for the intraday research.

research_data/intraday/<SYM>.pkl : 5-min bars 09:30-15:55 ET (bar start times), split/div adjusted.
Resumable (skips files that exist). Uses the same paper keys as the desk (env vars).
"""
from __future__ import annotations
import sys, time
from pathlib import Path
import pandas as pd
import premarket_data as pdl

OUT = Path(__file__).resolve().parent / "research_data" / "intraday"
START, END = "2018-01-01T00:00:00Z", "2026-12-05T01:00:00Z"
ETFS = ["SPY", "QQQ", "IWM", "DIA", "XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB", "XLRE", "XLC", "SMH"]
STOCKS = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "AVGO", "JPM"]
SYMS = ETFS + STOCKS


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    for i, s in enumerate(SYMS, 1):
        p = OUT / f"{s}.pkl"
        if p.exists():
            continue
        df = pdl.bars(s, "5Min", START, END)
        if df.empty:
            print(f"{i}/{len(SYMS)} {s}: no data", flush=True); continue
        tm = df.index.hour * 60 + df.index.minute
        df = df[(tm >= 570) & (tm < 960)]
        df.to_pickle(p)
        print(f"{i}/{len(SYMS)} {s}: {len(df)} bars {df.index[0].date()}..{df.index[-1].date()} {time.time()-t0:.0f}s", flush=True)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()

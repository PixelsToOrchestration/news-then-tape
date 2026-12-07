"""Monthly self-review: may propose ONE bounded parameter change. Floor rules are never touched.

Gate (all must hold before any change is applied):
  - at least 60 journal rows (≈3 months of paper runs) since the last parameter change
  - not halted, not DEFENSIVE
  - candidate differs from current params in exactly ONE parameter, within PARAM_BOUNDS
  - candidate beats current on BOTH full-history Sharpe and last-5-year Sharpe by >= 0.05
  - candidate's full-history and 5-year max drawdown are no worse than current by > 2 points
  - candidate's minimum equity in every calendar-year restart stays above $800

Usage:  venv/bin/python review.py            (report only)
        venv/bin/python review.py --apply    (apply the best passing candidate, log it)
"""
from __future__ import annotations
import argparse, csv, json, datetime as dt
from pathlib import Path
import pandas as pd
import backtest as bt
import strategy as st

HERE = Path(__file__).resolve().parent


def evaluate(opn, cls, p):
    full = bt.stats(bt.run(opn, cls, p)[0])
    five_start = (cls.index[-1] - pd.DateOffset(years=5)).date().isoformat()
    five = bt.stats(bt.run(opn, cls, p, five_start)[0])
    worst_low = 1e9
    for y in range(2008, cls.index[-1].year + 1):
        eq = bt.run(opn, cls, p, f"{y}-01-01", f"{y}-12-31")[0]
        if len(eq) > 20:
            worst_low = min(worst_low, eq.min())
    return {"sharpe": full["sharpe"], "dd": full["max_dd"], "cagr": full["cagr"],
            "sharpe5": five["sharpe"], "dd5": five["max_dd"], "low": worst_low}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--apply", action="store_true"); a = ap.parse_args()
    state = json.loads((HERE / "state.json").read_text())
    cur = {**st.DEFAULT_PARAMS, **state["params"]}
    rows = list(csv.DictReader(open(HERE / "journal.csv")))
    since = state.get("last_param_change") or "0000"
    n = sum(1 for r in rows if r["date"] > since[:10] and not r["reason"].startswith("ABORTED"))
    gate_ok = n >= 60 and not state.get("halted") and (not rows or rows[-1]["mode"] == "NORMAL")
    print(f"Evidence gate: {n} journal rows since last change (need 60); halted={state.get('halted')}; "
          f"-> {'OPEN' if gate_ok else 'CLOSED'}")

    opn, cls = bt.load(cur["universe"])
    base = evaluate(opn, cls, cur)
    print("current", {k: cur[k] for k in st.PARAM_BOUNDS}, {k: round(v, 3) for k, v in base.items()})
    best = None
    for k, choices in st.PARAM_BOUNDS.items():
        for v in choices:
            if v == cur[k]:
                continue
            cand = dict(cur, **{k: v}); r = evaluate(opn, cls, cand)
            ok = (r["sharpe"] >= base["sharpe"] + 0.05 and r["sharpe5"] >= base["sharpe5"] + 0.05
                  and r["dd"] >= base["dd"] - 0.02 and r["dd5"] >= base["dd5"] - 0.02 and r["low"] > 800)
            print(f"  {k}={v}: {'PASS' if ok else 'fail'}", {kk: round(vv, 3) for kk, vv in r.items()})
            if ok and (best is None or r["sharpe5"] > best[2]["sharpe5"]):
                best = (k, v, r)
    if not best:
        print("No candidate passes. Keep current parameters."); return
    k, v, r = best
    print(f"Best passing candidate: {k}: {cur[k]} -> {v}")
    if a.apply and gate_ok:
        old = cur[k]; state["params"][k] = v
        state["last_param_change"] = dt.date.today().isoformat()
        (HERE / "state.json").write_text(json.dumps(state, indent=2) + "\n")
        new = not (HERE / "param_changes.csv").exists()
        with open(HERE / "param_changes.csv", "a", newline="") as f:
            w = csv.writer(f)
            if new: w.writerow(["date", "param", "old", "new", "evidence"])
            w.writerow([dt.date.today(), k, old, v, json.dumps({kk: round(vv, 3) for kk, vv in r.items()})])
        print("APPLIED and logged to param_changes.csv")
    elif a.apply:
        print("Not applied: evidence gate is closed.")


if __name__ == "__main__":
    main()

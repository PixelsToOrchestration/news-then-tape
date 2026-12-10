"""Daily signal generator for the trading desk.

Library use (run_daily.py):  compute(state, acct, no_buys=False) -> dict   (pure: no file writes)
CLI use (manual / testing):
  venv/bin/python signals.py --account account.json      # snapshot json (see examples/)
  venv/bin/python signals.py --demo [--equity 79]         # $10,000 all-cash test account
  venv/bin/python signals.py --account account.json --no-buys
The account snapshot: {"equity","cash","buying_power","positions":[{"symbol","market_value"}],"open_orders":[]}
"""
from __future__ import annotations
import argparse, json, sys, datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo
import pandas as pd
import yfinance as yf
import strategy as st

HERE = Path(__file__).resolve().parent
ET = ZoneInfo("America/New_York")


class DataError(Exception):
    pass


def load_state():
    p = HERE / "state.json"
    if not p.exists():
        raise FileNotFoundError("state.json not found. Create it once with: cp state.example.json state.json")
    return json.loads(p.read_text())


def save_state(s):
    tmp = HERE / "state.json.tmp"
    tmp.write_text(json.dumps(s, indent=2) + "\n")
    tmp.replace(HERE / "state.json")


def completed_closes(symbols, sma_days, lookback_max):
    """Daily closes for completed sessions only (drops today's partial bar during market hours)."""
    days = int((max(sma_days, lookback_max) + 30) * 1.6)
    start = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    try:
        d = yf.download(sorted(symbols), start=start, auto_adjust=True, progress=False)
    except Exception as e:
        raise DataError(f"price download failed: {type(e).__name__}")
    c = d["Close"].dropna(how="all") if len(d) else d
    now = dt.datetime.now(ET)
    if len(c) and c.index[-1].date() == now.date() and now.time() < dt.time(16, 15):
        c = c.iloc[:-1]
    missing = [s for s in symbols if s not in c.columns or c[s].dropna().empty]
    if missing:
        raise DataError(f"no price data for {missing}")
    c = c.dropna()
    if len(c) < max(sma_days, lookback_max) + 5:
        raise DataError(f"only {len(c)} days of history")
    stale = (now.date() - c.index[-1].date()).days
    if stale > 5:
        raise DataError(f"latest close {c.index[-1].date()} is {stale} days old")
    return c


def is_rebalance_due(state, today: dt.date, mode: str) -> bool:
    last = state.get("last_rebalance")
    if not last:
        return True
    last = dt.date.fromisoformat(last)
    if mode == "monthly":
        return (today.year, today.month) != (last.year, last.month)
    return today.isocalendar()[:2] != last.isocalendar()[:2]


def compute(state: dict, acct: dict, no_buys: bool = False, today: dt.date | None = None,
            reserved: float = 0.0) -> dict:
    """reserved: worst-case gap loss already committed by the catalyst sleeve (keeps the combined
    book within the $7,200 sizing floor)."""
    """Decide today's orders. Pure function of (state, account snapshot, market data)."""
    params = {**st.DEFAULT_PARAMS, **state.get("params", {})}
    equity = float(acct["equity"])
    today = today or dt.datetime.now(ET).date()
    out = {"date": today.isoformat(), "equity": round(equity, 2), "reasons": [], "orders": [],
           "new_halt": False, "rebalance_today": False}
    mode = st.account_mode(equity, state.get("halted", False))
    out["mode"] = mode
    current = {p["symbol"]: float(p["market_value"]) for p in acct.get("positions", [])
               if float(p.get("market_value", 0)) > 0}

    # ---- 1. FLOOR CHECK FIRST (before any data download can fail) ----
    if mode == "HALT":
        if not state.get("halted"):
            out["new_halt"] = True
            out["halt_reason"] = f"equity ${equity:.2f} <= halt level ${st.FLOOR['halt_level']:.0f}"
        out["reasons"].append(f"HALTED ({out.get('halt_reason') or state.get('halt_reason')}): "
                              "liquidate everything, no buys; only the owner can re-enable")
        out["orders"] = [{"symbol": s, "side": "sell", "close_all": True, "notional": round(v, 2)}
                         for s, v in current.items()]
        return out

    # Safety run: if the bot missed > 3 trading days (> 5 calendar days), no buys this run
    lr = state.get("last_run")
    if mode == "NORMAL" and lr and (today - dt.date.fromisoformat(lr[:10])).days > 5:
        mode = "DEFENSIVE"; out["mode"] = mode
        out["reasons"].append(f"SAFETY RUN: last run was {lr[:10]}; exits and trims only, no buys today")

    # ---- 2. SIGNALS ----
    syms = sorted(set(params["universe"]) | set(current))
    closes = completed_closes(syms, params["sma_days"], max(params["mom_lookbacks"]))
    score, above = st.indicators(closes, params)
    srow, arow = score.iloc[-1], above.iloc[-1]
    out["signal_date"] = str(closes.index[-1].date())
    out["scores"] = {s: (None if pd.isna(srow[s]) else round(float(srow[s]), 4)) for s in params["universe"]}
    out["above_sma"] = {s: bool(arow[s]) for s in params["universe"]}
    reb = is_rebalance_due(state, today, params["rebalance"]) and not no_buys
    out["rebalance_today"] = reb
    if mode == "DEFENSIVE" and not out["reasons"]:
        out["reasons"].append(f"DEFENSIVE: equity ${equity:.2f} < ${st.FLOOR['defensive_level']:.0f}; "
                              "no buys, only exits and trims")
    held = list(current)
    for s in [s for s in held if s not in params["universe"]]:
        out["reasons"].append(f"{s} is not in the universe: exit")
    held = [s for s in held if s in params["universe"]]
    w, why = st.target_weights(held, srow, arow, reb, params, equity, mode, reserved)
    out["reasons"] += why
    targets = {s: v * equity for s, v in w.items()}
    out["targets_usd"] = {s: round(v, 2) for s, v in targets.items()}
    orders = st.plan_orders(targets, current, equity, mode, params, reb, reserved)
    # never spend more than buying power (cash only; no margin)
    bp = float(acct.get("buying_power", acct.get("cash", 0)))
    sells = sum(o["notional"] for o in orders if o["side"] == "sell")
    budget = bp + sells * 0.995
    for o in orders:
        if o["side"] == "buy":
            o["notional"] = round(min(o["notional"], max(0.0, budget)), 2)
            budget -= o["notional"]
    out["orders"] = [o for o in orders if o["side"] == "sell" or (o["notional"] >= 1.0 and not no_buys)]
    if no_buys:
        out["reasons"].append("floor-check run: buys suppressed")
    worst = sum(v * st.gap_of(s) for s, v in targets.items())
    out["trend_worst_case_loss"] = round(worst, 2)
    out["worst_case_equity_after_gap"] = round(equity - worst - reserved, 2)
    return out


def describe(out) -> str:
    return (f"{out['mode']} | equity {out['equity']} | " + ("; ".join(out["reasons"]) or "no changes")
            + f" | {len(out['orders'])} order(s): "
            + (", ".join(f"{o['side'].upper()} {o['symbol']} {'ALL' if o.get('close_all') else '$' + format(o['notional'], '.2f')}"
                         for o in out["orders"]) or "none"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--account"); ap.add_argument("--demo", action="store_true")
    ap.add_argument("--equity", type=float)
    ap.add_argument("--no-buys", action="store_true")
    ap.add_argument("--no-write", action="store_true")
    a = ap.parse_args()
    state = load_state()
    if a.demo:
        eq = a.equity if a.equity is not None else 10000.0
        acct, a.no_write = {"equity": eq, "cash": eq, "buying_power": eq, "positions": []}, True
    elif a.account:
        acct = json.loads(Path(a.account).read_text())
    else:
        ap.error("need --account or --demo")
    try:
        out = compute(state, acct, a.no_buys)
    except DataError as e:
        raise SystemExit(f"DATA ERROR: {e}. Do not buy today; log it.")
    if out["new_halt"] and not a.no_write:
        state.update(halted=True, halt_reason=out["halt_reason"],
                     halted_at=dt.datetime.now(ET).isoformat(timespec="minutes"))
        save_state(state)
    print(json.dumps(out, indent=2)); print("\nSUMMARY:", describe(out))
    if not a.no_write:
        (HERE / "orders_today.json").write_text(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    sys.exit(main())

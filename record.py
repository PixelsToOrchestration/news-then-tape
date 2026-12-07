"""Append today's run to journal.csv and update state.json. Run at the END of every daily run,
even when no orders were placed or the run was aborted (use --reason to say why).

Usage:
  venv/bin/python record.py --account account_after.json --orders orders_today.json \
      --placed 2 --filled 2 [--costs 0.04] [--reason "text"] [--aborted]
"""
from __future__ import annotations
import argparse, csv, json, datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
ET = ZoneInfo("America/New_York")
EST_COST_RATE = 0.0005 + 0.00003  # slippage + SEC/FINRA sell fees, used when actual cost unknown


def append_journal(state, acct, orders, placed, filled, costs=None, reason="", aborted=False,
                   traded_usd=0.0, note="", count_as_run=True):
    """Append one journal row and update cumulative fields in `state` (caller saves state)."""
    now = dt.datetime.now(ET)
    today = now.date().isoformat()
    equity = float(acct["equity"])
    cash = float(acct.get("cash", 0))
    positions = ";".join(f"{p['symbol']}:{float(p['market_value']):.2f}" for p in acct.get("positions", []))
    cost_today = costs if costs is not None else traded_usd * EST_COST_RATE
    if (state.get("last_run") or "")[:10] != today:  # charge running cost once per trading day
        mrc = state.get("monthly_running_cost_usd") or 0.0
        state["cumulative_running_costs_usd"] = round(state.get("cumulative_running_costs_usd", 0) + mrc / 21.0, 4)
    state["cumulative_trading_costs_usd"] = round(state.get("cumulative_trading_costs_usd", 0) + cost_today, 4)
    state["high_water_mark"] = round(max(state.get("high_water_mark", equity), equity), 2)
    if not aborted and count_as_run:  # an aborted run (or a monitor row) doesn't count as a completed run (safety-run logic uses last_run)
        state["last_run"] = now.isoformat(timespec="minutes")
    pnl = equity - state["net_deposits"]
    net = pnl - state["cumulative_running_costs_usd"]  # trading costs are already inside equity
    dd = equity / state["high_water_mark"] - 1
    reason = reason or "; ".join(orders.get("reasons", [])) or "no changes"
    if note:
        reason += " | " + note
    if aborted:
        reason = "ABORTED: " + reason
    row = [today, now.strftime("%H:%M"), state.get("environment"), orders.get("mode", "?"),
           f"{equity:.2f}", f"{cash:.2f}", positions, placed, filled, reason.replace("\n", " "),
           f"{state['net_deposits']:.2f}", f"{pnl:.2f}", f"{state['cumulative_trading_costs_usd']:.2f}",
           f"{state['cumulative_running_costs_usd']:.2f}", f"{net:.2f}", f"{state['high_water_mark']:.2f}",
           f"{dd:.2%}"]
    with open(HERE / "journal.csv", "a", newline="") as f:
        csv.writer(f).writerow(row)
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--account", required=True)
    ap.add_argument("--orders", default=str(HERE / "orders_today.json"))
    ap.add_argument("--placed", type=int, default=0)
    ap.add_argument("--filled", type=int, default=0)
    ap.add_argument("--costs", type=float, help="actual trading costs today in USD, if known")
    ap.add_argument("--reason", default="")
    ap.add_argument("--aborted", action="store_true", help="run stopped early (data/connector error)")
    a = ap.parse_args()

    state = json.loads((HERE / "state.json").read_text())
    acct = json.loads(Path(a.account).read_text())
    orders = json.loads(Path(a.orders).read_text()) if Path(a.orders).exists() else {}
    now = dt.datetime.now(ET)
    today = now.date().isoformat()

    equity = float(acct["equity"])
    cash = float(acct.get("cash", 0))
    positions = ";".join(f"{p['symbol']}:{float(p['market_value']):.2f}" for p in acct.get("positions", []))
    traded = sum(o.get("notional", 0) for o in orders.get("orders", [])) if a.filled else 0.0
    cost_today = a.costs if a.costs is not None else traded * EST_COST_RATE
    if (state.get("last_run") or "")[:10] != today:  # charge running cost once per trading day
        mrc = state.get("monthly_running_cost_usd") or 0.0
        state["cumulative_running_costs_usd"] = round(state.get("cumulative_running_costs_usd", 0) + mrc / 21.0, 4)
    state["cumulative_trading_costs_usd"] = round(state.get("cumulative_trading_costs_usd", 0) + cost_today, 4)
    state["high_water_mark"] = round(max(state.get("high_water_mark", equity), equity), 2)
    state["last_run"] = now.isoformat(timespec="minutes")
    if orders.get("rebalance_today") and not a.aborted and orders.get("date") == today \
            and a.filled == a.placed:
        state["last_rebalance"] = today
    if orders.get("mode") == "HALT":
        state["halted"] = True

    pnl = equity - state["net_deposits"]
    net = pnl - state["cumulative_running_costs_usd"]  # trading costs are already inside equity
    dd = equity / state["high_water_mark"] - 1
    reason = a.reason or "; ".join(orders.get("reasons", [])) or "no changes"
    if a.aborted:
        reason = "ABORTED: " + reason
    row = [today, now.strftime("%H:%M"), state.get("environment"), orders.get("mode", "?"),
           f"{equity:.2f}", f"{cash:.2f}", positions, a.placed, a.filled, reason,
           f"{state['net_deposits']:.2f}", f"{pnl:.2f}", f"{state['cumulative_trading_costs_usd']:.2f}",
           f"{state['cumulative_running_costs_usd']:.2f}", f"{net:.2f}", f"{state['high_water_mark']:.2f}",
           f"{dd:.2%}"]
    with open(HERE / "journal.csv", "a", newline="") as f:
        csv.writer(f).writerow(row)
    (HERE / "state.json").write_text(json.dumps(state, indent=2) + "\n")
    print("journal row:", row)


if __name__ == "__main__":
    main()

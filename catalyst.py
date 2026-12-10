"""Catalyst sleeve: X-news catalysts, confirmed by price/volume, small sized swing trades.

Pipeline (each trading-day morning):
  1. `venv/bin/python catalyst.py --gappers`  -> universe stocks gapping up on volume right now
     (the routine uses this list to aim its X searches; see CATALYST_PLAYBOOK.md)
  2. The routine scans X and writes catalyst_candidates.json (Python can't call X).
  3. run_daily.py --catalysts catalyst_candidates.json  -> confirm(), size_entries(), exits.
  Manual check: `venv/bin/python catalyst.py --check catalyst_candidates.json` (read-only).

Parameters were set with catalyst_backtest.py (see catalyst_backtest_results.md).
"""
from __future__ import annotations
import argparse, csv, datetime as dt, json, math, sys
from pathlib import Path
from zoneinfo import ZoneInfo
import strategy as st
from universe import CATALYST_UNIVERSE

HERE = Path(__file__).resolve().parent
ET = ZoneInfo("America/New_York")

DEFAULT_CPARAMS = {
    "max_positions": 2,
    "max_position_frac": 0.25,      # of desk equity
    "risk_per_trade_usd": 150.0,    # stop-out loss per trade (2 trades -> <= $300)
    "max_total_risk_usd": 300.0,
    "stop_pct": 0.06,
    "target_pct": 0.10,
    "max_hold_days": 5,             # trading sessions after the entry day
    "gap_min": 0.03,                # open vs previous close
    "gap_max": 0.10,
    "max_extension": 0.10,          # current price vs previous close
    "fade_tolerance": 0.005,        # current price must be >= open * (1 - this)
    "relvol_min": 2.0,              # projected full-day volume / 20-day average
    "min_price": 10.0,
    "min_elapsed_min": 15,          # don't judge volume in the first 15 minutes
    "cooldown_days": 5,             # no re-entry in a symbol for N calendar days after exit
    "candidate_max_age_hours": 30,
    "min_position_usd": 200.0,
    "whole_share_min_fill": 0.70,   # use whole shares if floor(size/price)*price >= 70% of size
}

# cumulative share of a day's volume by minutes after the 9:30 ET open (typical U-shape)
_VOL_CURVE = [(0, 0.0), (15, 0.07), (30, 0.12), (60, 0.19), (90, 0.25), (120, 0.30), (180, 0.40),
              (240, 0.50), (300, 0.62), (360, 0.78), (390, 1.0)]

TRADE_LOG_FIELDS = ["time_et", "environment", "event", "sleeve", "trade_id", "symbol", "side", "qty", "price",
                    "notional", "stop", "target", "reason", "catalyst_type", "catalyst_summary", "sources",
                    "entry_price", "pnl_usd", "pnl_pct", "days_held"]


def cparams(state):
    return {**DEFAULT_CPARAMS, **state.get("catalyst", {}).get("params", {})}


def vol_fraction(minutes: float) -> float:
    if minutes >= 390:
        return 1.0
    for (m0, f0), (m1, f1) in zip(_VOL_CURVE, _VOL_CURVE[1:]):
        if m0 <= minutes <= m1:
            return f0 + (f1 - f0) * (minutes - m0) / (m1 - m0)
    return 1.0


def minutes_since_open(clock: dict, now: dt.datetime) -> float:
    if not clock.get("is_open"):
        return 390.0  # closed: today's dailyBar is a full session
    op = now.replace(hour=9, minute=30, second=0, microsecond=0)
    return max(0.0, (now - op).total_seconds() / 60)


# ------------------------------------------------------------------ market metrics
def metrics(client, symbols: list[str], clock: dict, now: dt.datetime) -> dict[str, dict]:
    """Price/volume facts per symbol from Alpaca (IEX feed, consistent IEX-vs-IEX volume ratios)."""
    symbols = sorted(set(symbols))
    snaps = client.snapshots(symbols)
    start = (now.date() - dt.timedelta(days=45)).isoformat()
    bars = client.daily_bars(symbols, start)
    mins = minutes_since_open(clock, now)
    frac = vol_fraction(mins)
    out = {}
    for s in symbols:
        sn = snaps.get(s)
        if not sn or not sn.get("dailyBar") or not sn.get("prevDailyBar"):
            out[s] = {"symbol": s, "error": "no snapshot"}; continue
        db, pb = sn["dailyBar"], sn["prevDailyBar"]
        day = db["t"][:10]
        hist = [b for b in bars.get(s, []) if b["t"][:10] < day][-20:]
        if len(hist) < 15:
            out[s] = {"symbol": s, "error": "not enough history"}; continue
        avg_v = sum(b["v"] for b in hist) / len(hist)
        sma20 = sum(b["c"] for b in hist) / len(hist)
        price = float((sn.get("latestTrade") or {}).get("p") or db["c"])
        prev_c = float(pb["c"]); op = float(db["o"])
        out[s] = {"symbol": s, "session": day, "price": price, "open": op, "prev_close": prev_c,
                  "gap": op / prev_c - 1, "change": price / prev_c - 1, "vs_open": price / op - 1,
                  "relvol": (db["v"] / (avg_v * frac)) if avg_v > 0 and frac > 0 else 0.0,
                  "sma20": sma20, "above_sma20": prev_c > sma20, "minutes_since_open": round(mins),
                  "session_is_today": day == now.date().isoformat()}
    return out


def passes(m: dict, p: dict) -> tuple[bool, list[str]]:
    why = []
    if "error" in m:
        return False, [m["error"]]
    if m["minutes_since_open"] < p["min_elapsed_min"]:
        why.append(f"too early ({m['minutes_since_open']} min after open)")
    if m["price"] < p["min_price"]:
        why.append(f"price ${m['price']:.2f} < ${p['min_price']:.0f}")
    if m["gap"] < p["gap_min"]:
        why.append(f"gap {m['gap']:+.1%} < {p['gap_min']:.0%}")
    if m["gap"] > p["gap_max"]:
        why.append(f"gap {m['gap']:+.1%} > {p['gap_max']:.0%} (too extended)")
    if m["change"] > p["max_extension"]:
        why.append(f"up {m['change']:+.1%} on the day (> {p['max_extension']:.0%})")
    if m["vs_open"] < -p["fade_tolerance"]:
        why.append(f"fading: {m['vs_open']:+.1%} vs open")
    if m["relvol"] < p["relvol_min"]:
        why.append(f"relative volume {m['relvol']:.1f}x < {p['relvol_min']:.1f}x")
    if not m["above_sma20"]:
        why.append("previous close below 20-day average")
    return (not why), why


def scan_gappers(client, clock, now, p=None, top=12) -> list[dict]:
    p = p or DEFAULT_CPARAMS
    ms = metrics(client, CATALYST_UNIVERSE, clock, now)
    rows = [m for m in ms.values() if "error" not in m and m["gap"] >= p["gap_min"] * 0.66]
    rows.sort(key=lambda m: (-(m["relvol"] >= p["relvol_min"]), -m["gap"]))
    return rows[:top]


# ------------------------------------------------------------------ candidates
def load_candidates(path: str | Path, now: dt.datetime, p: dict) -> tuple[list[dict], list[str]]:
    notes = []
    try:
        d = json.loads(Path(path).read_text())
    except Exception as e:
        return [], [f"candidates file unreadable: {type(e).__name__}"]
    gen = d.get("generated_at")
    try:
        gen_t = dt.datetime.fromisoformat(gen)
        if gen_t.tzinfo is None:
            gen_t = gen_t.replace(tzinfo=ET)
    except Exception:
        return [], ["candidates file has no valid generated_at"]
    age_h = (now - gen_t).total_seconds() / 3600
    if age_h > 18:
        return [], [f"candidates file is stale ({age_h:.0f}h old)"]
    good = []
    for c in d.get("candidates", []):
        s = str(c.get("symbol", "")).upper().replace("-", ".")
        if c.get("direction", "long") != "long":
            notes.append(f"{s}: not long, ignored"); continue
        if s not in CATALYST_UNIVERSE:
            notes.append(f"{s}: outside catalyst universe, ignored"); continue
        if not c.get("source_urls"):
            notes.append(f"{s}: no source URLs, ignored"); continue
        nt = c.get("news_time")
        if nt:
            try:
                t = dt.datetime.fromisoformat(str(nt).replace("Z", "+00:00"))
                if t.tzinfo is None:
                    raise ValueError("naive timestamp")
                too_old = (now - t).total_seconds() / 3600 > p["candidate_max_age_hours"] + 72 * (now.weekday() in (0, 5, 6))
            except (ValueError, TypeError):
                notes.append(f"{s}: news_time {nt!r} unparseable (need ISO 8601 with timezone), ignored"); continue
            if too_old:
                notes.append(f"{s}: news too old ({nt})"); continue
        c["symbol"] = s
        good.append(c)
    return good, notes


def confirm(client, cands, clock, now, p) -> list[dict]:
    if not cands:
        return []
    ms = metrics(client, [c["symbol"] for c in cands], clock, now)
    out = []
    for c in cands:
        m = ms.get(c["symbol"], {"error": "no data"})
        ok, why = passes(m, p)
        out.append({**c, "metrics": m, "confirmed": ok, "fail_reasons": why})
    out.sort(key=lambda c: (-c["confirmed"], -int(c.get("conviction", 1)),
                            -(c["metrics"].get("relvol") or 0)))
    return out


# ------------------------------------------------------------------ sizing
def size_entries(confirmed, equity, cash_avail, cushion_left, held: dict, p: dict, state, today) -> tuple[list[dict], list[str]]:
    """Return buy orders [{symbol, notional, stop_pct, target_pct, candidate}] and notes."""
    notes, orders = [], []
    slots = p["max_positions"] - len(held)
    risk_used = sum(h["qty"] * h["entry_price"] * p["stop_pct"] for h in held.values())
    recent = state.get("catalyst", {}).get("recent_exits", {})
    for c in confirmed:
        if slots <= 0:
            break
        s = c["symbol"]
        if not c["confirmed"]:
            continue
        if s in held:
            notes.append(f"{s}: already held"); continue
        last_exit = recent.get(s)
        if last_exit and (today - dt.date.fromisoformat(last_exit)).days < p["cooldown_days"]:
            notes.append(f"{s}: cooldown after exit on {last_exit}"); continue
        gap = st.gap_of(s)
        size = min(p["max_position_frac"] * equity,
                   p["risk_per_trade_usd"] / p["stop_pct"],
                   (p["max_total_risk_usd"] - risk_used) / p["stop_pct"],
                   cushion_left / gap,
                   cash_avail)
        size = math.floor(size * 100) / 100
        if size < p["min_position_usd"]:
            notes.append(f"{s}: confirmed but no room (size ${size:.2f}: cash ${cash_avail:.2f}, "
                         f"floor cushion ${cushion_left:.2f}, risk left ${p['max_total_risk_usd'] - risk_used:.2f})")
            continue
        orders.append({"symbol": s, "notional": size, "candidate": c})
        cash_avail -= size
        cushion_left -= size * gap
        risk_used += size * p["stop_pct"]
        slots -= 1
    return orders, notes


# ------------------------------------------------------------------ exits
def exit_signals(positions: dict, prices: dict, sessions_held, p: dict, mode: str,
                 late_session: bool = False) -> list[dict]:
    """positions: state.catalyst.positions. sessions_held(entry_date)->int. Returns sells.
    Max hold: exit near the close (late_session, monitor at >= 15:50 ET) of the Nth session after the
    entry day, matching the backtest; a run that finds a position past N sessions exits immediately."""
    out = []
    for s, h in positions.items():
        px = prices.get(s)
        if mode == "HALT":
            out.append({"symbol": s, "reason": "halt: liquidate"}); continue
        if px is None:
            continue
        if px <= h["stop"]:
            out.append({"symbol": s, "reason": f"stop hit (${px:.2f} <= ${h['stop']:.2f})"})
        elif px >= h["target"]:
            out.append({"symbol": s, "reason": f"target hit (${px:.2f} >= ${h['target']:.2f})"})
        elif sessions_held(h["entry_date"]) > p["max_hold_days"] or \
                (late_session and sessions_held(h["entry_date"]) >= p["max_hold_days"]):
            out.append({"symbol": s, "reason": f"max hold {p['max_hold_days']} sessions reached"})
    return out


def order_size(price: float, size_usd: float, p: dict) -> dict:
    """Whole shares when they fit (lets the protective stop rest GTC overnight); else fractional $."""
    if price > 0:
        q = math.floor(size_usd / price)
        if q >= 1 and q * price >= p.get("whole_share_min_fill", 0.7) * size_usd:
            return {"qty": float(q)}
    return {"notional": math.floor(size_usd * 100) / 100}


def worst_case(positions: dict, prices: dict) -> float:
    return sum(h["qty"] * prices.get(s, h["entry_price"]) * st.gap_of(s) for s, h in positions.items())


def log_trade(row: dict):
    path = HERE / "trades.csv"
    new = not path.exists()
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=TRADE_LOG_FIELDS, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow(row)


# ------------------------------------------------------------------ CLI
def main():
    from alpaca_client import AlpacaClient
    import signals as sg
    ap = argparse.ArgumentParser()
    ap.add_argument("--gappers", action="store_true", help="list universe stocks gapping up now")
    ap.add_argument("--check", help="confirm a candidates file against live price/volume (read-only)")
    a = ap.parse_args()
    state = sg.load_state()
    p = cparams(state)
    client = AlpacaClient(state.get("environment", "paper"))
    clock = client.clock(); now = dt.datetime.now(ET)
    if a.gappers:
        rows = scan_gappers(client, clock, now, p)
        stale = "" if clock["is_open"] else " (market closed: showing the last completed session)"
        print(f"Gappers in catalyst universe{stale}:")
        for m in rows:
            ok, why = passes(m, p)
            print(f"  {m['symbol']:6} gap {m['gap']:+.1%}  now {m['change']:+.1%}  vs open {m['vs_open']:+.1%}  "
                  f"relvol {m['relvol']:.1f}x  {'PASSES price/volume' if ok else 'fails: ' + '; '.join(why)}")
        if not rows:
            print("  none")
    if a.check:
        cands, notes = load_candidates(a.check, now, p)
        for n in notes:
            print("  note:", n)
        for c in confirm(client, cands, clock, now, p):
            m = c["metrics"]
            print(f"  {c['symbol']:6} {'CONFIRMED' if c['confirmed'] else 'rejected'}  "
                  + (f"gap {m['gap']:+.1%} relvol {m['relvol']:.1f}x now {m['change']:+.1%}  " if 'gap' in m else "")
                  + ("; ".join(c["fail_reasons"])))


if __name__ == "__main__":
    sys.exit(main())

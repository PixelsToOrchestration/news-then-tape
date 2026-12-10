"""EXPERIMENTAL intraday sleeve (PAPER ONLY): a detached process that trades 5/15-minute bar signals,
long-only, flat by 15:55 ET, never overnight.

Why "experimental": no tested intraday strategy showed a positive out-of-sample edge after costs
(intraday_research_results.md). This sleeve is a small forward test on paper to collect real fills.
It stops itself (kill switch) if the results confirm the backtest.

Loop (every LOOP_SEC, 9:30-16:00 ET on market days per the Alpaca clock), under desk_lock:
  1. book filled protective stops; reconcile positions the monitor sold (halt)
  2. exits: 15:55 flatten, target, strategy exit, daily loss limit, kill switch, mode != NORMAL
  3. entries (only on a NEW completed bar): strategy signal -> market buy (notional) -> DAY stop at Alpaca
Sizing: <= notional cap, <= risk-per-trade / stop distance, <= 25% of equity, and inside the floor budget
(equity - $7,200 >= worst-case of trend + catalyst + intraday + options). No buys unless mode NORMAL (equity >= $8,000).
Writes intraday.log, intraday_heartbeat.json, trades.csv (sleeve=intraday), journal.csv (mode INTRADAY,
not counted as a daily run), alerts.jsonl (kill switch, daily loss limit, errors, end-of-day summary).

Start/keep alive: ./start_monitor.sh (starts monitor.py and intraday.py if not running).
Stop: kill $(cat intraday.pid). Disable: state.json -> intraday.enabled=false.
One dry pass: venv/bin/python intraday.py --once --dry-run [--force-open]
"""
from __future__ import annotations
import argparse, copy, datetime as dt, json, math, os, signal, sys, time, traceback
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd
import strategy as st
import signals as sg
import record as rec
import catalyst as cat
import run_daily as rd
from alerts import alert
from alpaca_client import AlpacaClient, AlpacaError
from desk_lock import desk_lock, LockBusy

HERE = Path(__file__).resolve().parent
ET = ZoneInfo("America/New_York")
LOOP_SEC = int(os.environ.get("INTRADAY_LOOP_SEC", "60"))
HEARTBEAT = HERE / "intraday_heartbeat.json"
EPS = 1e-7
TREND_UNIVERSE = set(st.DEFAULT_PARAMS["universe"])

DEFAULT_IPARAMS = {
    "strategy": "first_bar_momentum",
    "universe": ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "AVGO", "JPM"],
    "notional_usd": 2000.0,         # max position size
    "max_positions": 2,             # at a time
    "max_entries_per_day": 2,
    "risk_per_trade_usd": 50.0,     # stop distance x qty
    "daily_loss_limit_usd": 150.0,   # realized + open loss today -> flatten, no more entries today
    "kill_after_trades": 40,        # after this many closed trades, disable if average net <= 0
    "kill_cum_loss_usd": 400.0,     # disable if cumulative sleeve P&L <= -$400
    "min_position_usd": 200.0,
    "entry_start": "09:35", "entry_end": "09:45", "flatten_at": "15:55",
    "intraday_gap": 0.10,           # worst-case move assumed for an INTRADAY position (stop resting, flat by
                                    # 15:55, single-stock LULD halts ~5-10%); overnight gaps don't apply
    "max_bar_lag_sec": 420,         # ignore signals if the newest bar is older than this (feed lag)
}

_running = True
_last_err = {}


def log(msg):
    print(f"{dt.datetime.now(ET):%Y-%m-%d %H:%M:%S} ET | {msg}", flush=True)


def heartbeat(status, **kw):
    tmp = HEARTBEAT.with_suffix(".tmp")
    tmp.write_text(json.dumps({"ts": dt.datetime.now(ET).isoformat(timespec="seconds"), "pid": os.getpid(),
                               "status": status, "loop_sec": LOOP_SEC, **kw}, default=str))
    tmp.replace(HEARTBEAT)


def err_alert(key, msg):
    now = time.time()
    if now - _last_err.get(key, 0) > 3600:
        alert("intraday_error", msg, "warning"); _last_err[key] = now


def hm(s):
    h, m = s.split(":"); return dt.time(int(h), int(m))


def ensure(state):
    i = state.setdefault("intraday", {})
    i.setdefault("enabled", True); i.setdefault("experimental", True); i.setdefault("params", {})
    i.setdefault("positions", {}); i.setdefault("day", {}); i.setdefault("killed", False)
    i.setdefault("kill_reason", None)
    i.setdefault("stats", {"trades": 0, "wins": 0, "net_usd": 0.0})
    return i


def iparams(state):
    return {**DEFAULT_IPARAMS, **ensure(state).get("params", {})}


def roll_day(i, today):
    if i["day"].get("date") != today.isoformat():
        i["day"] = {"date": today.isoformat(), "realized_usd": 0.0, "entries": 0, "stopped_for_day": False,
                    "acted_bars": {}, "summary_sent": False, "trades": 0}
    return i["day"]


def exclude_qty(state):
    return {s: h["qty"] for s, h in ensure(state)["positions"].items()}


def worst_case(state, prices):
    g = iparams(state)["intraday_gap"]
    return sum(h["qty"] * (prices.get(s) or h["entry_price"]) * g for s, h in ensure(state)["positions"].items())


# ------------------------------------------------------------------ bars + indicators
def to_df(bars):
    if not bars:
        return pd.DataFrame(columns=["o", "h", "l", "c", "v"])
    df = pd.DataFrame(bars)
    df["t"] = pd.to_datetime(df["t"], utc=True).dt.tz_convert(ET)
    df = df.set_index("t")[["o", "h", "l", "c", "v"]].astype(float).sort_index()
    tm = df.index.hour * 60 + df.index.minute
    return df[(tm >= 570) & (tm < 960)]


def completed(df, now, minutes=5):
    """Only bars whose interval has fully ended (plus 10s for the feed)."""
    if df.empty:
        return df
    end = df.index + pd.Timedelta(minutes=minutes) + pd.Timedelta(seconds=10)
    return df[end <= pd.Timestamp(now)]


def ema(x, n):
    return pd.Series(x).ewm(span=n, adjust=False).mean().to_numpy()


# ------------------------------------------------------------------ strategies (pure functions)
# Each: entry(df5, ctx, p) -> None | {"stop": float, "target": float|None, "why": str}
#       exit(df5, pos, ctx, p) -> None | reason
# df5 = today's completed 5-min bars (+ history for EMAs in ctx["hist"] if needed); the decision uses the last bar.
STRATEGIES = {}


def register(name):
    def deco(cls):
        STRATEGIES[name] = cls(); return cls
    return deco


@register("first_bar_momentum")
class FirstBarMomentum:
    """S6 in intraday_research_results.md (opening-range momentum, Zarattini/Barbon/Aziz style, long only):
    if a megacap's first 5-minute bar (9:30-9:35) closes above its open, buy right after it closes,
    stop at that bar's low, hold to 15:55. When more than max_positions qualify, take the strongest
    first bars (largest first-bar return). One entry per symbol per day."""
    def rank(self, bars, ctx, p):
        sc = []
        for s, b in bars.items():
            if len(b) and b.index[0].time() == dt.time(9, 30):
                o, c = float(b["o"].iloc[0]), float(b["c"].iloc[0])
                if c > o:
                    sc.append((c / o - 1, s))
        return [s for _, s in sorted(sc, reverse=True)]

    def entry(self, b, ctx, p, s):
        if not len(b) or b.index[0].time() != dt.time(9, 30):
            return None
        o, c, l = (float(b[k].iloc[0]) for k in ("o", "c", "l"))
        if c <= o:
            return None
        return {"stop": l, "target": None, "why": f"first 5-min bar green {c / o - 1:+.2%}, stop = its low {l:.2f}"}

    def exit(self, b, h, ctx, p):
        return None


# ------------------------------------------------------------------ the engine
class Ctx:
    pass


def cycle(client, now=None, dry=False, bars_fn=None):
    """One pass. Returns a status string. Caller holds desk_lock (unless dry)."""
    now = now or dt.datetime.now(ET)
    today = now.date()
    state = rd.ensure_state(sg.load_state())
    work = copy.deepcopy(state) if dry else state
    i = ensure(work); p = iparams(work); day = roll_day(i, today)
    strat = STRATEGIES.get(p["strategy"])
    lines, notes = [], []
    ex = rd.Executor(work, client, dry, now.strftime("%Y%m%d-%H%M%S") + "i")
    if work.get("environment") != "paper":
        if i["positions"]:
            notes.append("environment is not paper: intraday sleeve is paper-only, flattening")
        else:
            return "intraday sleeve is paper-only: idle (environment != paper)"

    # 1. book broker stop fills + reconcile with the ledger (the monitor may have sold on a halt)
    vb = work["virtual_bankroll"]
    for s, h in list(i["positions"].items()):
        oid = h.get("stop_order_id")
        if oid and not dry:
            try:
                o = client.get_order(oid)
                q, px = client.fill_of(o)
                if q > 0:
                    rd.apply_fill(work, s, "sell", q, px)
                    close_position(work, s, q, px, "stop hit (Alpaca stop order)", now)
                    lines.append(f"stop filled {s} {q:g} @ {px:.2f}")
                elif o["status"] in rd.TERMINAL and s in i["positions"]:
                    i["positions"][s]["stop_order_id"] = None
            except AlpacaError:
                pass
        if s in i["positions"]:
            held = vb["positions"].get(s, 0.0) - sum(x for x in [work["catalyst"]["positions"].get(s, {}).get("qty", 0.0)])
            if held + 1e-6 < i["positions"][s]["qty"]:
                gone = i["positions"][s]["qty"] - max(0.0, held)
                px = client.latest_prices([s]).get(s, i["positions"][s]["entry_price"])
                close_position(work, s, gone, px, "sold outside the sleeve (monitor halt or manual)", now)
    if not dry:
        rd.save(work)

    # 2. snapshot + floor mode
    exclude = rd.sleeve_exclude(work)
    snap = rd.build_snapshot(work, client, exclude=exclude)
    equity = snap["equity"]
    mode = st.account_mode(equity, work.get("halted", False))
    tnow = now.time()
    open_pnl = sum(h["qty"] * ((snap["prices"].get(s) or h["entry_price"]) - h["entry_price"]) for s, h in i["positions"].items())
    day_pnl = day["realized_usd"] + open_pnl

    bars = {}
    if i["positions"] or (strat and i["enabled"] and not i["killed"]):
        syms = sorted(set(p["universe"]) | set(i["positions"]))
        start = dt.datetime.combine(today, dt.time(9, 30), ET).isoformat()
        raw = (bars_fn or client.intraday_bars)(syms, start)
        bars = {s: completed(to_df(raw.get(s, [])), now) for s in syms}
    ctx = Ctx(); ctx.now = now; ctx.state = work; ctx.client = client

    # 3. exits
    kill_now = None
    if not i["killed"]:
        stt = i["stats"]
        if stt["net_usd"] + open_pnl <= -p["kill_cum_loss_usd"]:
            kill_now = f"cumulative sleeve P&L ${stt['net_usd'] + open_pnl:.2f} <= -${p['kill_cum_loss_usd']:.0f}"
        elif stt["trades"] >= p["kill_after_trades"] and stt["net_usd"] <= 0:
            kill_now = f"{stt['trades']} trades with average net ${stt['net_usd'] / stt['trades']:.2f} <= 0"
    if kill_now:
        i["killed"] = True; i["kill_reason"] = kill_now; i["enabled"] = False
        alert("intraday_kill_switch", f"Intraday sleeve switched OFF by its kill switch: {kill_now}. "
                                      "It stays off unless the owner re-enables it.", "warning")
    if day_pnl <= -p["daily_loss_limit_usd"] and not day["stopped_for_day"]:
        day["stopped_for_day"] = True
        alert("intraday_daily_limit", f"Intraday sleeve hit its daily loss limit (${day_pnl:.2f}); flat for the rest of today.", "warning")
    for s, h in list(i["positions"].items()):
        px = snap["prices"].get(s) or h["entry_price"]
        reason = None
        if tnow >= hm(p["flatten_at"]):
            reason = "end-of-day flatten (15:55)"
        elif mode != "NORMAL":
            reason = f"desk mode {mode}"
        elif i["killed"] or not i["enabled"]:
            reason = "sleeve disabled / kill switch"
        elif day["stopped_for_day"]:
            reason = "daily loss limit"
        elif px <= h["stop"]:
            reason = "stop (price check)"
        elif h.get("target") and px >= h["target"]:
            reason = "target"
        elif strat and s in bars and len(bars[s]):
            reason = strat.exit(bars[s], h, ctx, p)
        if reason:
            if not dry and h.get("stop_order_id"):
                client.cancel_order(h["stop_order_id"]); time.sleep(1.0)
                o = client.get_order(h["stop_order_id"]); q, spx = client.fill_of(o)
                h["stop_order_id"] = None
                if q > 0:
                    rd.apply_fill(work, s, "sell", q, spx); close_position(work, s, q, spx, "stop hit (Alpaca stop order)", now)
                    lines.append(f"stop filled {s} {q:g} @ {spx:.2f}")
                    if s not in i["positions"]:
                        continue
            q = rd.safe_sell_qty(snap, s, i["positions"][s]["qty"])
            o, fq, fpx = ex.run(s, "sell", qty=q, tag="intraday") if q > EPS else (None, 0.0, 0.0)
            if fq > 0:
                close_position(work, s, fq, fpx, reason, now)
            elif dry:
                lines.append(f"DRY-RUN would SELL {s} ({reason})")

    # 4. entries
    can_enter = (strat is not None and i["enabled"] and not i["killed"] and mode == "NORMAL"
                 and not work.get("halted") and not day["stopped_for_day"] and not snap["mismatch"]
                 and hm(p["entry_start"]) <= tnow < hm(p["entry_end"])
                 and day["entries"] < p["max_entries_per_day"] and len(i["positions"]) < p["max_positions"])
    if can_enter:
        busy = set(work["catalyst"]["positions"]) | TREND_UNIVERSE | {"SPY"} | set(i["positions"])
        trend_worst = sum(x["market_value"] * st.gap_of(x["symbol"]) for x in snap["positions"])
        cat_worst = cat.worst_case(work["catalyst"]["positions"], snap["prices"]) if work["catalyst"]["positions"] else 0.0
        cushion = equity - st.FLOOR["sizing_floor"] - trend_worst - cat_worst - worst_case(work, snap["prices"]) \
            - rd.options_max_loss(work)
        order = strat.rank(bars, ctx, p) if hasattr(strat, "rank") else list(p["universe"])
        dry_n = 0
        for s in order:
            if day["entries"] >= p["max_entries_per_day"] or len(i["positions"]) + dry_n >= p["max_positions"]:
                break
            if s in day.setdefault("traded", []):
                continue                                   # one entry per symbol per day
            if s in busy or s not in bars or bars[s].empty:
                continue
            b = bars[s]; last_ts = b.index[-1]
            if (pd.Timestamp(now) - (last_ts + pd.Timedelta(minutes=5))).total_seconds() > p["max_bar_lag_sec"]:
                continue
            if day["acted_bars"].get(s) == last_ts.isoformat():
                continue                                   # each bar is evaluated once
            day["acted_bars"][s] = last_ts.isoformat()
            sig = strat.entry(b, ctx, p, s)
            if not sig:
                continue
            px = float(b["c"].iloc[-1])
            stop_frac = (px - sig["stop"]) / px
            if stop_frac <= 0.0005:
                continue
            notional = min(p["notional_usd"], p["risk_per_trade_usd"] / stop_frac, 0.25 * equity,
                           snap["buying_power"] - 1.0, max(0.0, cushion) / p["intraday_gap"])
            notional = math.floor(notional * 100) / 100
            if notional < p["min_position_usd"]:
                notes.append(f"{s}: signal skipped, size ${notional:.2f} < ${p['min_position_usd']:.0f} (floor budget/cash)")
                continue
            o, fq, fpx = ex.run(s, "buy", notional=notional, tag="intraday")
            day["entries"] += 1; day["traded"].append(s)
            if dry:
                dry_n += 1
                lines.append(f"DRY-RUN would BUY {s} ${notional:.2f} ({sig['why']}; stop {sig['stop']:.2f})")
                continue
            if fq <= 0:
                continue
            stop = round(min(sig["stop"], fpx * 0.999), 2)
            tgt = round(fpx + (sig["target"] - px), 2) if sig.get("target") else None
            h = {"qty": fq, "entry_price": fpx, "entry_time": now.isoformat(timespec="seconds"), "stop": stop,
                 "target": tgt, "why": sig["why"], "trade_id": f"I{now:%Y%m%d%H%M}-{s}", "stop_order_id": None,
                 "strategy": p["strategy"]}
            i["positions"][s] = h
            try:
                so = client.place_stop_order(s, fq, stop, f"intra-{now:%Y%m%d-%H%M%S}-{s}-stop", tif="day")
                h["stop_order_id"] = so["id"]
            except AlpacaError as e:
                notes.append(f"stop order for {s} failed ({e}); stop enforced by the 1-minute price check")
            cushion -= fq * fpx * p["intraday_gap"]
            cat.log_trade({"time_et": now.isoformat(timespec="minutes"), "environment": work.get("environment"),
                           "event": "ENTRY", "sleeve": "intraday", "trade_id": h["trade_id"], "symbol": s, "side": "buy",
                           "qty": f"{fq:.6f}", "price": f"{fpx:.2f}", "notional": f"{fq * fpx:.2f}", "stop": stop,
                           "target": tgt, "reason": f"[{p['strategy']}] {sig['why']}"})
            rd.save(work)

    # 5. end-of-day summary alert (once)
    if tnow >= dt.time(15, 57) and not day.get("summary_sent") and (day["trades"] or day["entries"]) and not dry:
        stt = i["stats"]
        alert("intraday_summary", f"Intraday sleeve (paper, experimental) today: {day['trades']} closed trade(s), "
                                  f"net ${day['realized_usd']:+.2f}. Since start: {stt['trades']} trades, "
                                  f"net ${stt['net_usd']:+.2f}.", "info")
        day["summary_sent"] = True
    if ex.placed and not dry:
        after = rd.build_snapshot(work, client, exclude=rd.sleeve_exclude(work))
        rec.append_journal(work, {"equity": after["equity"], "cash": after["cash"], "positions": after["all_positions"]},
                           {"mode": "INTRADAY", "reasons": []}, ex.placed, ex.filled, traded_usd=ex.traded_usd,
                           reason="intraday: " + "; ".join(ex.lines), note="; ".join(notes), count_as_run=False)
        if not ex.all_ok:
            alert("intraday_order_problem", "An intraday order did not fully fill: " + "; ".join(ex.lines), "warning")
    if not dry:
        rd.save(work)
    lines += ex.lines + notes
    return (f"{mode} equity ${equity:.2f} | intraday pos {list(i['positions']) or 'none'} | day P&L ${day_pnl:+.2f} | "
            + ("; ".join(lines) if lines else "no action"))


def close_position(state, symbol, qty, px, reason, now):
    i = ensure(state); h = i["positions"].get(symbol)
    if not h:
        return
    q = min(qty, h["qty"])
    pnl = q * (px - h["entry_price"])
    h["qty"] -= q
    day = roll_day(i, now.date())
    day["realized_usd"] = round(day["realized_usd"] + pnl, 4)
    cat.log_trade({"time_et": now.isoformat(timespec="minutes"), "environment": state.get("environment"),
                   "event": "EXIT", "sleeve": "intraday", "trade_id": h["trade_id"], "symbol": symbol, "side": "sell",
                   "qty": f"{q:.6f}", "price": f"{px:.2f}", "notional": f"{q * px:.2f}", "stop": h["stop"],
                   "target": h.get("target"), "reason": reason, "entry_price": h["entry_price"], "pnl_usd": f"{pnl:.2f}",
                   "pnl_pct": f"{px / h['entry_price'] - 1:.2%}", "days_held": 0})
    h["pnl_acc"] = h.get("pnl_acc", 0.0) + pnl
    if h["qty"] <= 1e-6:
        net = h["pnl_acc"]
        i["positions"].pop(symbol, None)
        i["stats"]["trades"] += 1; i["stats"]["wins"] += int(net > 0)
        i["stats"]["net_usd"] = round(i["stats"]["net_usd"] + net, 4)
        day["trades"] += 1
    rd.save(state)


def main():
    global _running
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force-open", action="store_true", help="(with --dry-run) ignore the market clock")
    a = ap.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: globals().__setitem__("_running", False))
    log(f"intraday start pid {os.getpid()} loop {LOOP_SEC}s{' DRY-RUN' if a.dry_run else ''}")
    last_idle = 0
    status = ""
    while _running:
        try:
            state = sg.load_state()
            client = AlpacaClient(state.get("environment", "paper"))
            clock = client.clock()
            if not clock["is_open"] and not (a.dry_run and a.force_open):
                heartbeat("market_closed", next_open=clock["next_open"])
                if time.time() - last_idle > 3600:
                    log(f"market closed; next open {clock['next_open']}"); last_idle = time.time()
                if a.once:
                    print("market closed"); return 0
                nxt = dt.datetime.fromisoformat(clock["next_open"])
                _sleep(max(30, min(600, (nxt - dt.datetime.now(nxt.tzinfo)).total_seconds() - 30))); continue
            try:
                if a.dry_run:
                    status = cycle(client, dry=True)
                else:
                    crit = dt.datetime.now(ET).time() >= dt.time(15, 50)   # flatten window: wait longer
                    with desk_lock(blocking=True, timeout=150 if crit else 40, holder="intraday"):
                        status = cycle(client)
            except LockBusy as e:
                status = f"skipped: {e}"
            heartbeat("ok", last_status=status)
            if "no action" not in status or time.time() - last_idle > 1800:
                log(status); last_idle = time.time()
        except (AlpacaError, sg.DataError, rd.Abort, OSError, ValueError, KeyError) as e:
            msg = f"{type(e).__name__}: {e}"
            log("ERROR " + msg); heartbeat("error", error=msg)
            if not a.dry_run:
                err_alert(type(e).__name__, f"Intraday sleeve cycle failed (retrying next minute): {msg}")
        except Exception:
            msg = traceback.format_exc().strip().splitlines()[-1]
            log("UNEXPECTED " + traceback.format_exc()); heartbeat("error", error=msg)
            if not a.dry_run:
                err_alert("unexpected", f"Intraday sleeve unexpected error: {msg}")
        if a.once:
            print(status or "done"); return 0
        _sleep(10 if status.startswith("skipped") else LOOP_SEC)
    log("intraday stopped")
    return 0


def _sleep(sec):
    end = time.time() + sec
    while _running and time.time() < end:
        time.sleep(max(0.0, min(5, end - time.time())))


if __name__ == "__main__":
    sys.exit(main())

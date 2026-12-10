"""Intraday monitor: a lightweight long-running process (no agent, no plan usage).

During regular hours on market-open days (Alpaca clock) it runs a cycle every POLL seconds:
  1. books protective stops that filled at Alpaca
  2. FLOOR: desk equity <= $7,500 (or halted) -> cancel desk orders, sell everything, halted=true
  3. catalyst exits: stop, +10% target, max hold (near the close of the 5th session)
  4. combined floor budget: if the book's worst-case gap would breach $7,200, sell catalyst first,
     then (after 15:45 ET) trim the trend sleeve
  5. intraday strategy hooks (none enabled unless a sleeve explicitly adds one)
It never buys. It shares state.json/journal with run_daily.py under desk_lock (skips a cycle if busy),
logs to monitor.log, writes monitor_heartbeat.json every loop, and writes alerts.jsonl for anything
the owner should hear about (the daily routine relays them; the monitor cannot message anyone).

Start/keep alive: ./start_monitor.sh (idempotent). Stop: kill $(cat monitor.pid).
Test one cycle without trading: venv/bin/python monitor.py --once --dry-run [--force-open]
"""
from __future__ import annotations
import argparse, copy, datetime as dt, json, math, os, signal, sys, time, traceback
from pathlib import Path
from zoneinfo import ZoneInfo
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
POLL = int(os.environ.get("MONITOR_POLL_SEC", "120"))
HEARTBEAT = HERE / "monitor_heartbeat.json"
EPS = 1e-7
_running = True
_last_err = {}


def log(msg):
    print(f"{dt.datetime.now(ET):%Y-%m-%d %H:%M:%S} ET | {msg}", flush=True)


def heartbeat(status, **kw):
    tmp = HEARTBEAT.with_suffix(".tmp")
    tmp.write_text(json.dumps({"ts": dt.datetime.now(ET).isoformat(timespec="seconds"), "pid": os.getpid(),
                               "status": status, "poll_sec": POLL, **kw}, default=str))
    tmp.replace(HEARTBEAT)


def err_alert(key, msg):
    """At most one alert per error kind per hour."""
    now = time.time()
    if now - _last_err.get(key, 0) > 3600:
        alert("monitor_error", msg, "warning")
        _last_err[key] = now


def cancel_symbol_orders(client, symbol):
    n = 0
    for o in client.open_orders():
        if o.get("symbol") == symbol and o.get("client_order_id", "").startswith(("desk-", "intra-")):
            client.cancel_order(o["id"]); n += 1
    if n:
        time.sleep(1.5)
    return n


def cycle(client, clock, dry=False, now=None):
    """One monitoring pass. Returns a short status string."""
    now = now or dt.datetime.now(ET)
    today = now.date()
    state = rd.ensure_state(sg.load_state())
    work = copy.deepcopy(state) if dry else state
    notes = []
    if not dry:
        rd.check_broker_stops(work, client, notes, now)
    for n in notes:
        alert("catalyst_exit", n, "info")
    cpos = work["catalyst"]["positions"]
    pl = work["plumbing"]
    snap = rd.build_snapshot(work, client, exclude=rd.sleeve_exclude(work))
    equity = snap["equity"]
    mode = st.account_mode(equity, work.get("halted", False))
    ex = rd.Executor(work, client, dry, now.strftime("%Y%m%d-%H%M%S") + "m")
    actions = []

    def sell_all_of(sym, qty, tag, reason):
        q = rd.safe_sell_qty(snap, sym, qty)
        if q <= EPS:
            return 0.0, 0.0
        if not dry:
            cancel_symbol_orders(client, sym)
        o, fq, px = ex.run(sym, "sell", qty=q, tag=tag)
        actions.append(f"SELL {sym} ({reason})")
        return fq, px

    # ---------------- 2. floor / halt ----------------
    if mode == "HALT":
        if not snap["all_positions"]:
            return f"halted, flat (equity ${equity:.2f})"
        new = not work.get("halted")
        if new:
            work.update(halted=True, halt_reason=f"equity ${equity:.2f} <= halt level ${st.FLOOR['halt_level']:.0f} (monitor)",
                        halted_at=now.isoformat(timespec="minutes"))
            if not dry:
                rd.save(work)
        ipos = work.get("intraday", {}).get("positions", {})
        for p in snap["all_positions"]:
            s = p["symbol"]
            tag = "catalyst" if s in cpos else ("intraday" if s in ipos else ("plumbing" if s == "SPY" and pl.get("qty") else "trend"))
            fq, px = sell_all_of(s, p["qty"], tag, "HALT liquidation")
            if fq > 0 and s in cpos:
                rd.close_catalyst(work, s, fq, px, "halt: liquidate", now)
            if fq > 0 and s in ipos:
                import intraday
                intraday.close_position(work, s, ipos[s]["qty"], px, "halt: liquidate", now)
        if not dry and pl.get("qty"):
            pl["qty"] = 0.0; pl["stage"] = "done"
        alert("halt", f"HALT: desk equity ${equity:.2f} <= ${st.FLOOR['halt_level']:.0f}. Liquidated: "
                      f"{', '.join(ex.lines) or 'nothing'}. Trading stopped until the owner re-enables.", "critical")
    else:
        # ---------------- 3. catalyst exits ----------------
        late = now.time() >= dt.time(15, 50)
        cal_cache = {}
        def sessions_held(d0):
            if d0 not in cal_cache:
                cal = client.calendar(d0, today.isoformat())
                cal_cache[d0] = sum(1 for d in cal if d0 < d["date"] <= today.isoformat())
            return cal_cache[d0]
        cprices = {s: snap["prices"].get(s) for s in cpos}
        exits = cat.exit_signals(cpos, cprices, sessions_held, cat.cparams(work), mode, late_session=late)
        exiting = {e["symbol"] for e in exits}
        remaining = {s: h for s, h in cpos.items() if s not in exiting}
        # ---------------- 4. combined floor budget ----------------
        reserved = cat.worst_case(remaining, cprices)
        trend_worst = sum(p["market_value"] * st.gap_of(p["symbol"]) for p in snap["positions"])
        cushion = equity - st.FLOOR["sizing_floor"]
        opt_worst = rd.options_max_loss(work)                       # open option spreads count at full max loss
        day_cushion = cushion - opt_worst - rd.intraday_worst(work, snap["prices"])   # intraday only while it is open
        cushion -= opt_worst
        for s in sorted(remaining, key=lambda x: -remaining[x]["qty"] * (cprices.get(x) or 0) * st.gap_of(x)):
            if trend_worst + reserved <= day_cushion + 0.01:
                break
            exits.append({"symbol": s, "reason": "combined floor budget exceeded: trimming catalyst first"})
            reserved -= remaining[s]["qty"] * (cprices.get(s) or 0) * st.gap_of(s)
        for e in exits:
            s = e["symbol"]
            fq, px = sell_all_of(s, cpos[s]["qty"], "catalyst", e["reason"])
            if fq > 0:
                rd.close_catalyst(work, s, fq, px, e["reason"], now)
                alert("catalyst_exit", f"Monitor sold {s} {fq:g} @ ${px:.2f}: {e['reason']}", "info")
        over = trend_worst + max(0.0, reserved) - cushion
        if over > 0.01 and now.time() >= dt.time(15, 45) and snap["positions"]:
            # trim trend proportionally so the overnight worst case fits the $7,200 floor
            frac = min(1.0, over / trend_worst) if trend_worst > 0 else 0
            for p in snap["positions"]:
                s = p["symbol"]
                if s == "SPY" and pl.get("qty"):
                    continue
                n = math.ceil(p["market_value"] * frac * 100) / 100
                if n >= 1.0:
                    if not dry:
                        cancel_symbol_orders(client, s)
                    o, fq, px = ex.run(s, "sell", notional=min(n, p["market_value"]), tag="trend")
                    actions.append(f"TRIM {s} ${n:.2f} (overnight floor budget)")
            alert("floor_trim", f"Monitor trimmed trend positions to keep worst case above ${st.FLOOR['sizing_floor']:.0f}: "
                                f"{', '.join(ex.lines)}", "warning")
        # ---------------- 5. intraday strategy hooks ----------------
        # (no intraday entry strategy is enabled; see PREMARKET_RESEARCH.md)

    if ex.placed or (dry and ex.lines):
        if not dry:
            after = rd.build_snapshot(work, client)
            rec.append_journal(work, {"equity": after["equity"], "cash": after["cash"],
                                      "positions": after["all_positions"]},
                               {"mode": "MONITOR" if mode != "HALT" else "HALT", "reasons": actions},
                               ex.placed, ex.filled, traded_usd=ex.traded_usd, reason="monitor: " + "; ".join(actions),
                               note="; ".join(ex.lines), count_as_run=False)
            rd.save(work)
            if not ex.all_ok:
                alert("monitor_order_problem", "An order placed by the monitor did not fully fill: " + "; ".join(ex.lines), "warning")
        return f"{mode} equity ${equity:.2f} | " + "; ".join(ex.lines)
    return f"{mode} equity ${equity:.2f} | no action ({len(cpos)} catalyst pos, {len(snap['positions'])} trend pos)"


def main():
    global _running
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true", help="run a single cycle and exit")
    ap.add_argument("--dry-run", action="store_true", help="no orders, no state writes")
    ap.add_argument("--force-open", action="store_true", help="(with --once --dry-run) ignore the market clock")
    a = ap.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: globals().__setitem__("_running", False))
    log(f"monitor start pid {os.getpid()} poll {POLL}s{' DRY-RUN' if a.dry_run else ''}")
    last_idle_log = 0
    status = ""
    while _running:
        try:
            state = sg.load_state()
            client = AlpacaClient(state.get("environment", "paper"))
            clock = client.clock()
            if not clock["is_open"] and not (a.dry_run and a.force_open):
                nxt = dt.datetime.fromisoformat(clock["next_open"])
                heartbeat("market_closed", next_open=clock["next_open"])
                if time.time() - last_idle_log > 3600:
                    log(f"market closed; next open {clock['next_open']}"); last_idle_log = time.time()
                if a.once:
                    print("market closed"); return 0
                wait = max(30, min(600, (nxt - dt.datetime.now(nxt.tzinfo)).total_seconds() - 60))
                _sleep(wait); continue
            try:
                if a.dry_run:
                    status = cycle(client, clock, dry=True)
                else:
                    with desk_lock(blocking=True, timeout=90, holder="monitor"):
                        status = cycle(client, clock)
            except LockBusy as e:
                status = f"skipped: {e}"
            heartbeat("ok", last_status=status, market_open=clock["is_open"])
            if "no action" not in status or time.time() - last_idle_log > 1800:
                log(status); last_idle_log = time.time()
        except (AlpacaError, sg.DataError, rd.Abort, OSError, ValueError, KeyError) as e:
            msg = f"{type(e).__name__}: {e}"
            log("ERROR " + msg); heartbeat("error", error=msg)
            if not a.dry_run:
                err_alert(type(e).__name__, f"Monitor cycle failed (no orders placed after the error): {msg}")
        except Exception:
            msg = traceback.format_exc().strip().splitlines()[-1]
            log("UNEXPECTED " + traceback.format_exc()); heartbeat("error", error=msg)
            if not a.dry_run:
                err_alert("unexpected", f"Monitor unexpected error: {msg}")
        if a.once:
            print(status or "done"); return 0
        _sleep(15 if status.startswith("skipped") else POLL)
    log("monitor stopped")
    return 0


def _sleep(sec):
    end = time.time() + sec
    while _running and time.time() < end:
        time.sleep(max(0.0, min(5, end - time.time())))


if __name__ == "__main__":
    sys.exit(main())

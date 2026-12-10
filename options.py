"""EXPERIMENTAL options sleeve (PAPER ONLY): weekly SPY iron condor, $5 wings, defined risk, never to expiry.

No options strategy tested positive by a clear margin after realistic costs (options_research_results.md).
The $5-wide, 16-delta condor with no price stop (target and time exit only) was the most robust of those
tried at the size the $10,000 paper bankroll allows. It runs as a small paper forward test with a kill switch.

Rules (defaults in DEFAULT_OPARAMS; RULEBOOK section 4d):
  entry   once per ISO week, first eligible trading day, 10:15-14:00 ET, desk NORMAL, not halted, at most 2 open
          regime: SPY ~7-day ATM implied vol < 22% (~ VIX < 25)
          expiry: the listed SPY expiry closest to 7 calendar days (5-9), window must not contain a SPY
                  ex-dividend Friday (3rd Friday of Mar/Jun/Sep/Dec: early-assignment risk on short calls)
          strikes: short put ~16 delta, long put $5 lower; short call ~16 delta, long call $5 higher
          liquidity: every leg bid > 0, ask-bid <= max($0.05, 10% of mid), open interest >= 100 (when
                     Alpaca's OI figure is <= 3 days old; it lags for new weeklies)
          net credit >= $0.60; max loss = ($5 - credit) x 100 <= $500 per trade, all open <= $1,000,
          and the floor budget: equity - $7,200 >= trend + catalyst + intraday worst case + options max loss
          order: one multi-leg LIMIT (net credit) at mid, then mid-0.02, mid-0.04 (20 s each), else cancel
  exits   (checked every 2 minutes on mid quotes) target: value <= 50% of credit;
          stop: only if params.stop_mult is set (default none: the $5 wing is the stop); time: 15:45 ET on the
          trading day before expiry (never expiry day);
          also on HALT, kill switch. Close = multi-leg LIMIT debit stepping $0.02 from mid (target) or from
          the natural price (time/HALT/stop), up to the $5 max for urgent exits only, 20 s per step.
  kill    after 8 closed trades with average net <= $0, or cumulative sleeve P&L <= -$1,000 -> disabled
          (only the owner re-enables).
Ledger: credits/debits go through the virtual bankroll cash; open spreads are marked at mid in desk
equity (run_daily.build_snapshot), or at their maximum loss if quotes are unavailable.
Sources: order mechanics and delta/open-interest selection follow Alpaca's alpaca-py options examples
(Apache-2.0, examples/options/options-iron-condor.ipynb; ideas adapted, no code copied); 16-delta shorts and
the 50% take-profit follow tastytrade/spintwig. See options_research_results.md for sources and checks.
Fill quality (fill credit vs mid at entry) is recorded on every position: that is what this test measures.
Process: own detached loop (OPTIONS_LOOP_SEC, default 120), started by start_monitor.sh; desk_lock;
options.log, options_heartbeat.json, trades.csv (sleeve=options), journal (mode OPTIONS), alerts.jsonl.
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
from alpaca_client import AlpacaClient, AlpacaError, TERMINAL
from desk_lock import desk_lock, LockBusy

HERE = Path(__file__).resolve().parent
ET = ZoneInfo("America/New_York")
LOOP_SEC = int(os.environ.get("OPTIONS_LOOP_SEC", "120"))
HEARTBEAT = HERE / "options_heartbeat.json"
STEP_SEC = float(os.environ.get("OPTIONS_STEP_SEC", "20"))
_running = True
_last_err = {}

DEFAULT_OPARAMS = {
    "underlying": "SPY", "short_delta": 0.16, "wing": 5.0, "dte_target": 7, "dte_min": 5, "dte_max": 9,
    "atm_iv_max": 0.22, "min_credit": 0.60, "max_loss_per_trade_usd": 500.0, "max_total_loss_usd": 1000.0,
    "max_open": 2, "price_step": 0.02,
    "contracts": 1, "tp_frac": 0.5, "stop_mult": None, "time_exit": "15:45",
    "entry_start": "10:15", "entry_end": "14:00", "min_oi": 100, "max_width_abs": 0.05, "max_width_frac": 0.10,
    "kill_after_trades": 8, "kill_cum_loss_usd": 1000.0,
    "max_entry_attempts_per_day": 3, "attempt_cooldown_min": 30,   # failed entry attempts are spaced >= 30 min apart
    "walk_steps": 5,                                              # entry price ladder: mid -> natural credit in <= 5 steps
}


def log(msg):
    print(f"{dt.datetime.now(ET):%Y-%m-%d %H:%M:%S} ET | {msg}", flush=True)


def heartbeat(status, **kw):
    tmp = HEARTBEAT.with_suffix(".tmp")
    tmp.write_text(json.dumps({"ts": dt.datetime.now(ET).isoformat(timespec="seconds"), "pid": os.getpid(),
                               "status": status, "loop_sec": LOOP_SEC, **kw}, default=str))
    tmp.replace(HEARTBEAT)


def hm(s):
    h, m = s.split(":"); return dt.time(int(h), int(m))


def ensure(state):
    o = state.setdefault("options", {})
    o.setdefault("enabled", True); o.setdefault("experimental", True); o.setdefault("params", {})
    o.setdefault("positions", {}); o.setdefault("killed", False); o.setdefault("kill_reason", None)
    o.setdefault("stats", {"trades": 0, "wins": 0, "net_usd": 0.0}); o.setdefault("last_entry_week", None)
    o.setdefault("entry_attempts", {})
    return o


def oparams(state):
    return {**DEFAULT_OPARAMS, **ensure(state).get("params", {})}


def max_loss_open(state):
    return sum(p["max_loss_usd"] for p in ensure(state)["positions"].values())


def exdiv_fridays(year):
    out = []
    for m in (3, 6, 9, 12):
        d = dt.date(year, m, 15)
        while d.weekday() != 4:
            d += dt.timedelta(days=1)
        out.append(d)
    return out


def crosses_exdiv(d0, d1):
    return any(d0 <= f <= d1 for y in {d0.year, d1.year} for f in exdiv_fridays(y))


def q_of(snap):
    q = (snap or {}).get("latestQuote") or {}
    b, a = float(q.get("bp") or 0), float(q.get("ap") or 0)
    return b, a, (b + a) / 2 if a > 0 else None


def value_to_close(pos, quotes, side="mid"):
    """Cost to close per spread (per share): buy back shorts, sell longs. None if any quote missing."""
    v = 0.0
    for l in pos["legs"]:
        b, a, m = q_of(quotes.get(l["symbol"]))
        if m is None or a <= 0:
            return None
        if side == "mid":
            px = m
        else:   # natural: pay ask on shorts, receive bid on longs
            px = a if l["side"] == "sell" else b
        v += px if l["side"] == "sell" else -px
    return max(0.0, v)


def mark_usd(client, state):
    """Equity contribution of open spreads (negative = liability), for build_snapshot. Falls back to the
    worst case (full width) when quotes are unavailable."""
    pos = ensure(state)["positions"]
    if not pos:
        return 0.0
    try:
        syms = [l["symbol"] for p in pos.values() for l in p["legs"]]
        quotes = client.option_quotes(syms)
    except Exception:
        quotes = {}
    tot = 0.0
    for p in pos.values():
        v = value_to_close(p, quotes)
        if v is None:
            v = p["width"]
        tot -= min(v, p["width"]) * 100 * p["qty"]
    return tot


def fill_net(o):
    """Net credit (+) / debit (-) per spread from a filled mleg order's legs."""
    legs = o.get("legs") or []
    if legs and all(l.get("filled_avg_price") for l in legs):
        return sum((1 if l["side"] == "sell" else -1) * float(l["filled_avg_price"]) * float(l.get("ratio_qty") or 1)
                   for l in legs)
    p = o.get("filled_avg_price")
    return -float(p) if p is not None else None


def work_order(client, legs, qty, prices, cid_base, dry, on_submit=None):
    """Submit a multi-leg limit at each price in turn; STEP_SEC each; cancel at the end.
    prices are signed per Alpaca: >0 debit, <0 credit. Returns (order|None, filled_qty, net per spread)."""
    if dry:
        return None, 0, None
    for k, px in enumerate(prices):
        o = client.place_mleg_order(legs, qty, round(px, 2), f"{cid_base}-{k}")
        if on_submit:
            on_submit(o["id"])
        t0 = time.time()
        while time.time() - t0 < STEP_SEC:
            time.sleep(min(2.0, STEP_SEC))
            o = client.get_order(o["id"])
            if o["status"] in TERMINAL:
                break
        if o["status"] not in TERMINAL:
            client.cancel_order(o["id"]); time.sleep(1.5); o = client.get_order(o["id"])
        fq = float(o.get("filled_qty") or 0)
        if fq > 0:
            if fq < qty:
                alert("options_partial", f"Options order partially filled {fq}/{qty}: {cid_base}", "warning")
            return o, int(fq), fill_net(o)
    return None, 0, None


def credit_ladder(mid, natural, min_credit, steps=5, tick=0.01):
    """Entry limit prices (Alpaca sign: negative = credit) walking from the mid credit down toward the natural
    credit (= sell the short legs at their bid, buy the long legs at their ask). Never below min_credit.
    The last rung is the natural credit (or min_credit), so a marketable price is always tried."""
    floor = max(min_credit, 0.0)
    lo = max(natural if natural is not None else mid, floor)
    hi = mid
    if lo >= hi - 1e-9:
        return [-round(max(hi, floor), 2)] if hi >= floor - 1e-9 else []
    n = max(2, int(steps))
    out = []
    for i in range(n):
        c = hi - (hi - lo) * i / (n - 1)
        c = round(round(c / tick) * tick, 2)
        if c < floor - 1e-9:
            continue
        if -c not in out:
            out.append(-c)
    return out


def natural_credit(legs4):
    """legs4 = [short put, long put, short call, long call] rows with bid/ask. Credit if we sell at the bid and buy at the ask."""
    sp, lp, sc, lc = legs4
    return sp["bid"] + sc["bid"] - lp["ask"] - lc["ask"]


def pick_condor(client, now, p):
    """Choose expiry + strikes from the live chain: expiries 5-9 days out, closest to 7 first; the first one
    passing every check wins. Returns (dict, None) or (None, reason)."""
    u = p["underlying"]; today = now.date()
    cons = client.option_contracts(u, (today + dt.timedelta(days=p["dte_min"])).isoformat(),
                                   (today + dt.timedelta(days=p["dte_max"])).isoformat())
    exps = sorted({c["expiration_date"] for c in cons},
                  key=lambda e: abs((dt.date.fromisoformat(e) - today).days - p["dte_target"]))
    if not exps:
        return None, "no expiry 5-9 days out"
    S = client.latest_prices([u])[u]
    reasons = []
    for exp in exps:
        r, why = _condor_for(client, u, exp, S, cons, today, p)
        if r:
            return r, None
        reasons.append(f"{exp}: {why}")
    return None, "; ".join(reasons)


def _condor_for(client, u, exp, S, cons, today, p):
    if crosses_exdiv(today, dt.date.fromisoformat(exp)):
        return None, "spans a SPY ex-dividend Friday (early-assignment risk)"
    # open interest is only meaningful if Alpaca's OI date is recent (it lags several days for new weeklies);
    # stale OI -> liquidity is judged by the live bid-ask width alone
    fresh = lambda c: c.get("open_interest_date") and (today - dt.date.fromisoformat(c["open_interest_date"])).days <= 3
    oi = {c["symbol"]: (float(c.get("open_interest") or 0) if fresh(c) else None) for c in cons if c["expiration_date"] == exp}
    chain = client.option_chain(u, exp, S * 0.88, S * 1.12)
    rows = []
    for sym, sn in chain.items():
        g = sn.get("greeks") or {}
        b, a, m = q_of(sn)
        if m is None or "delta" not in g:
            continue
        rows.append({"symbol": sym, "kind": sym[-9], "K": int(sym[-8:]) / 1000, "delta": float(g["delta"]),
                     "iv": sn.get("impliedVolatility"), "bid": b, "ask": a, "mid": m, "oi": oi.get(sym)})
    puts = [r for r in rows if r["kind"] == "P"]; calls = [r for r in rows if r["kind"] == "C"]
    if not puts or not calls:
        return None, "no quotes"
    atm = min(puts, key=lambda r: abs(r["K"] - S))
    if not atm["iv"] or atm["iv"] >= p["atm_iv_max"]:
        return None, f"ATM IV {atm['iv']} >= {p['atm_iv_max']:.0%} (regime filter, ~VIX 25)"
    sp = min(puts, key=lambda r: abs(abs(r["delta"]) - p["short_delta"]))
    sc = min(calls, key=lambda r: abs(r["delta"] - p["short_delta"]))
    byk = {(r["kind"], r["K"]): r for r in rows}
    lp, lc = byk.get(("P", sp["K"] - p["wing"])), byk.get(("C", sc["K"] + p["wing"]))
    if not lp or not lc:
        return None, "wing strike not listed/quoted"
    legs4 = [sp, lp, sc, lc]
    for r in legs4:
        w = r["ask"] - r["bid"]
        if r["bid"] <= 0 or w > max(p["max_width_abs"], p["max_width_frac"] * r["mid"]):
            return None, f"{r['symbol']} too wide/illiquid (bid {r['bid']}, ask {r['ask']})"
        if r["oi"] is not None and r["oi"] < p["min_oi"]:
            return None, f"{r['symbol']} open interest {r['oi']:.0f} < {p['min_oi']}"
    credit_mid = sp["mid"] + sc["mid"] - lp["mid"] - lc["mid"]
    return {"expiration": exp, "S": S, "atm_iv": atm["iv"], "legs4": legs4, "credit_mid": credit_mid,
            "credit_nat": natural_credit(legs4), "width": p["wing"]}, None


def close_position(state, pid, net_debit, qty, reason, now):
    o = ensure(state); pos = o["positions"][pid]
    pnl = (pos["credit"] - net_debit) * 100 * qty
    vb = state["virtual_bankroll"]
    if vb["enabled"]:
        vb["cash"] = round(vb["cash"] - net_debit * 100 * qty, 6)
    pos["qty"] -= qty
    cat.log_trade({"time_et": now.isoformat(timespec="minutes"), "environment": state.get("environment"),
                   "event": "EXIT", "sleeve": "options", "trade_id": pid, "symbol": pos["underlying"],
                   "side": "buy_to_close", "qty": str(qty), "price": f"{net_debit:.2f}",
                   "notional": f"{net_debit * 100 * qty:.2f}", "reason": reason, "entry_price": f"{pos['credit']:.2f}",
                   "pnl_usd": f"{pnl:.2f}", "pnl_pct": f"{pnl / pos['max_loss_usd']:.1%}" if pos["max_loss_usd"] else "",
                   "days_held": (now.date() - dt.date.fromisoformat(pos["entry_time"][:10])).days})
    pos["pnl_acc"] = pos.get("pnl_acc", 0.0) + pnl
    if pos["qty"] <= 0:
        o["positions"].pop(pid)
        o["stats"]["trades"] += 1; o["stats"]["wins"] += int(pos["pnl_acc"] > 0)
        o["stats"]["net_usd"] = round(o["stats"]["net_usd"] + pos["pnl_acc"], 2)
    rd.save(state)
    return pnl


def close_legs(pos):
    return [{"symbol": l["symbol"], "side": "buy" if l["side"] == "sell" else "sell",
             "position_intent": "buy_to_close" if l["side"] == "sell" else "sell_to_close"} for l in pos["legs"]]


class _NullLock:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _lock(manage_lock, now):
    """desk_lock for the options sleeve, or a no-op when the caller (tests) does not want locking."""
    if not manage_lock:
        return _NullLock()
    crit = dt.time(15, 40) <= now.time() <= dt.time(16, 0)
    return desk_lock(blocking=True, timeout=150 if crit else 60, holder="options")


def _entry_gates(work, o, p, snap, equity, mode, now, paper):
    """Common entry conditions. Returns a reason string when entry is not allowed, else None."""
    t = now.time(); today = now.date()
    wk = "%d-W%02d" % today.isocalendar()[:2]
    if not paper:
        return "paper-only"
    if not o["enabled"] or o["killed"]:
        return "sleeve disabled / kill switch"
    if mode != "NORMAL" or work.get("halted"):
        return f"desk mode {mode}"
    if snap["mismatch"]:
        return "holdings mismatch"
    if not (hm(p["entry_start"]) <= t < hm(p["entry_end"])):
        return "outside entry window"
    if o.get("last_entry_week") == wk:
        return "already entered this week"
    if len(o["positions"]) >= p["max_open"]:
        return "max open spreads reached"
    if o.get("pending"):
        return "an options order is still working"
    if o["entry_attempts"].get(today.isoformat(), 0) >= p["max_entry_attempts_per_day"]:
        return "daily attempts used"
    last = o.get("last_attempt_ts")
    if last:
        gap = (now - dt.datetime.fromisoformat(last)).total_seconds() / 60
        if gap < p["attempt_cooldown_min"]:
            return f"cooldown: {p['attempt_cooldown_min'] - gap:.0f} min left since the last attempt"
    return None


def cycle(client, now=None, dry=False, manage_lock=False):
    """One options cycle in three phases:
      A (desk.lock held): reconcile a pending order, kill switch, plan exits/entries, persist bookkeeping.
      B (NO lock):        submit / poll / cancel multi-leg orders (can take minutes).
      C (desk.lock held): reload state.json and commit fills, so concurrent monitor/intraday updates are kept.
    manage_lock=True is used by main(); tests call cycle() directly without locking."""
    now = now or dt.datetime.now(ET)
    jobs, lines = [], []
    # ---------------- phase A ----------------
    with _lock(manage_lock, now):
        state = rd.ensure_state(sg.load_state())
        work = copy.deepcopy(state) if dry else state
        o = ensure(work); p = oparams(work)
        paper = work.get("environment") == "paper" and getattr(client, "environment", "paper") == "paper"
        if not paper:   # hard rule: the options sleeve never sends an order outside the paper account
            if o["positions"] and not dry and time.time() - _last_err.get("live", 0) > 3600:
                alert("options_error", "Options sleeve refused to run: environment is not paper. Paper spreads "
                                       "remain open in the paper account; close them there by hand if needed.", "critical")
                _last_err["live"] = time.time()
            return "refused: options sleeve is paper-only (environment != paper); no orders sent"
        snap = rd.build_snapshot(work, client, exclude=rd.sleeve_exclude(work))
        equity = snap["equity"]
        mode = st.account_mode(equity, work.get("halted", False))
        t = now.time(); today = now.date()
        dirty = False

        # a pending order left by a crashed/stopped process: adopt its result, never leave it working
        pend = o.get("pending")
        if pend and not dry:
            od = None
            try:
                od = client.get_order(pend["order_id"]) if pend.get("order_id") else client.get_order_by_client_id(pend["cid"])
            except AlpacaError:
                od = None
            if od is None:
                try:
                    age = (now - dt.datetime.fromisoformat(pend["ts"])).total_seconds() if pend.get("ts") else 1e9
                except ValueError:
                    age = 1e9
                if age > 900:       # cannot find the broker order after 15 min: give up tracking it and alert
                    o.pop("pending", None); dirty = True
                    alert("options_anomaly", f"Options: pending {pend.get('kind')} order {pend.get('cid')} not found at Alpaca; "
                                             f"cleared tracking. Check option positions by hand.", "warning")
            else:
                if od["status"] not in TERMINAL:
                    try:
                        client.cancel_order(od["id"]); time.sleep(1.0); od = client.get_order(od["id"])
                    except AlpacaError:
                        pass
                if od["status"] in TERMINAL:
                    fq = float(od.get("filled_qty") or 0)
                    _commit_fill(work, o, pend, od, int(fq), fill_net(od) if fq > 0 else None, now, lines, recovered=True)
                    o.pop("pending", None); dirty = True

        # kill switch
        stt = o["stats"]
        if not o["killed"]:
            why = None
            if stt["net_usd"] <= -p["kill_cum_loss_usd"]:
                why = f"cumulative options P&L ${stt['net_usd']:.2f} <= -${p['kill_cum_loss_usd']:.0f}"
            elif stt["trades"] >= p["kill_after_trades"] and stt["net_usd"] <= 0:
                why = f"{stt['trades']} trades, average net ${stt['net_usd'] / stt['trades']:.2f} <= 0"
            if why:
                o.update(killed=True, kill_reason=why, enabled=False)
                lines.append(f"kill switch: {why}")
                if not dry:
                    alert("options_kill_switch", f"Options sleeve switched OFF by its kill switch: {why}. Only the owner can re-enable it.", "warning")
                dirty = True

        # exits
        if o["positions"] and not o.get("pending"):
            syms = [l["symbol"] for ps in o["positions"].values() for l in ps["legs"]]
            quotes = client.option_quotes(syms)
            for pid, pos in list(o["positions"].items()):
                exp = dt.date.fromisoformat(pos["expiration"])
                cal = client.calendar(today.isoformat(), exp.isoformat())
                days_left = [d["date"] for d in cal if d["date"] < exp.isoformat()]
                last_day = days_left[-1] if days_left else today.isoformat()   # trading day before expiry
                v = value_to_close(pos, quotes); vn = value_to_close(pos, quotes, "natural")
                reason, urgent = None, False
                if today >= exp or (today.isoformat() >= last_day and t >= hm(p["time_exit"])):
                    reason, urgent = f"time exit (expiry {pos['expiration']}; never held into expiry day)", True
                elif mode == "HALT":
                    reason, urgent = "desk HALT: liquidate", True
                elif o["killed"]:
                    reason = "kill switch"
                elif p.get("stop_mult") and v is not None and v >= p["stop_mult"] * pos["credit"]:
                    reason, urgent = f"stop: value {v:.2f} >= {p['stop_mult']:g}x credit {pos['credit']:.2f}", True
                elif v is not None and v <= (1 - p["tp_frac"]) * pos["credit"]:
                    reason = f"target: value {v:.2f} <= {1 - p['tp_frac']:.0%} of credit {pos['credit']:.2f}"
                pos["last_value"] = v
                if not reason:
                    continue
                start = vn if (urgent and vn is not None) else (v if v is not None else pos["width"])
                ps = p["price_step"]
                steps = [min(pos["width"], round(start + k * ps + 1e-9, 2)) for k in range(3)] + ([pos["width"]] if urgent else [])
                steps = [max(0.01, s_) for s_ in steps]
                if dry:
                    lines.append(f"DRY-RUN would close {pid} ({reason}) at debit {steps[0]:.2f}..{steps[-1]:.2f}"); continue
                jobs.append({"kind": "close", "pid": pid, "legs": close_legs(pos), "qty": pos["qty"], "prices": steps,
                             "reason": reason, "urgent": urgent, "cid": f"opt-{now:%Y%m%d-%H%M%S}-close-{pid}"})

        # entries
        gate = _entry_gates(work, o, p, snap, equity, mode, now, paper)
        if gate is None and not jobs:
            pick, why = pick_condor(client, now, p)
            if not pick:
                lines.append(f"no entry: {why}")          # a data/filter miss is not an order attempt: no cooldown, no attempt used
            else:
                credit = pick["credit_mid"]
                max_loss = (pick["width"] - credit) * 100 * p["contracts"]
                trend_w = sum(x["market_value"] * st.gap_of(x["symbol"]) for x in snap["positions"])
                cat_w = cat.worst_case(work["catalyst"]["positions"], snap["prices"]) if work["catalyst"]["positions"] else 0.0
                cushion = equity - st.FLOOR["sizing_floor"] - trend_w - cat_w - rd.intraday_worst(work, snap["prices"]) - max_loss_open(work)
                sp, lp, sc, lc = pick["legs4"]
                desc = f"SPY {pick['expiration']} {lp['K']:g}/{sp['K']:g}P {sc['K']:g}/{lc['K']:g}C"
                if credit < p["min_credit"]:
                    lines.append(f"no entry: credit {credit:.2f} < {p['min_credit']:.2f} ({desc})")
                elif max_loss > p["max_loss_per_trade_usd"] or max_loss_open(work) + max_loss > p["max_total_loss_usd"]:
                    lines.append(f"no entry: max loss ${max_loss:.0f} over caps")
                elif max_loss > cushion:
                    lines.append(f"no entry: max loss ${max_loss:.0f} > floor cushion ${cushion:.0f}")
                else:
                    legs = [{"symbol": sp["symbol"], "side": "sell", "position_intent": "sell_to_open"},
                            {"symbol": lp["symbol"], "side": "buy", "position_intent": "buy_to_open"},
                            {"symbol": sc["symbol"], "side": "sell", "position_intent": "sell_to_open"},
                            {"symbol": lc["symbol"], "side": "buy", "position_intent": "buy_to_open"}]
                    prices = credit_ladder(credit, pick.get("credit_nat"), p["min_credit"], p["walk_steps"])
                    if dry:
                        lines.append(f"DRY-RUN would SELL iron condor {desc} for ~${credit:.2f} credit (natural ${pick.get('credit_nat', 0):.2f}, "
                                     f"ladder {prices}; max loss ${max_loss:.0f}, ATM IV {pick['atm_iv']:.1%}, cushion ${cushion:.0f})")
                    elif prices:
                        o["entry_attempts"] = {today.isoformat(): o["entry_attempts"].get(today.isoformat(), 0) + 1}
                        o["last_attempt_ts"] = now.isoformat(timespec="seconds")
                        dirty = True
                        jobs.append({"kind": "open", "legs": legs, "qty": p["contracts"], "prices": prices, "desc": desc,
                                     "expiration": pick["expiration"], "credit_mid": credit, "credit_nat": pick.get("credit_nat"),
                                     "width": pick["width"], "wk": "%d-W%02d" % today.isocalendar()[:2],
                                     "cid": f"opt-{now:%Y%m%d-%H%M%S}-open"})
        if dirty and not dry:
            rd.save(work)

    # ---------------- phase B: orders, no lock ----------------
    results = []
    keep = []
    for job in jobs:
        if job["kind"] == "open":
            with _lock(manage_lock, now):
                st_ = rd.ensure_state(sg.load_state()); o_ = ensure(st_)
                snap_ = rd.build_snapshot(st_, client, exclude=rd.sleeve_exclude(st_))
                mode_ = st.account_mode(snap_["equity"], st_.get("halted", False))
                blocked = (not o_["enabled"] or o_["killed"] or mode_ != "NORMAL" or st_.get("halted") or snap_["mismatch"]
                           or st_.get("environment") != "paper" or getattr(client, "environment", "paper") != "paper")
            if blocked:
                lines.append("entry cancelled before submit: desk no longer eligible (halt/defensive/kill/mismatch)")
                job["skip"] = True
        keep.append(job)
    jobs = [j for j in keep if not j.get("skip")]
    for job in jobs:
        try:
            od, fq, net = work_order(client, job["legs"], job["qty"], job["prices"], job["cid"], dry,
                                     on_submit=lambda oid, j=job: _remember_pending(j, oid, manage_lock, now))
        except AlpacaError as e:
            od, fq, net = None, 0, None
            lines.append(f"{job['kind']} order error: {e}")
        results.append((job, od, fq, net))

    # ---------------- phase C: commit on freshly loaded state ----------------
    with _lock(manage_lock, now):
        if dry:
            fresh = work
        else:
            fresh = rd.ensure_state(sg.load_state())
        of = ensure(fresh)
        for job, od, fq, net in results:
            _commit_fill(fresh, of, job, od, fq, net, now, lines)
            of.pop("pending", None)
        if not dry and (results or lines):
            after = rd.build_snapshot(fresh, client, exclude=rd.sleeve_exclude(fresh))
            rec.append_journal(fresh, {"equity": after["equity"], "cash": after["cash"], "positions": after["all_positions"]},
                               {"mode": "OPTIONS", "reasons": []}, 0, 0, reason="options: " + "; ".join(lines), count_as_run=False)
            rd.save(fresh)
        equity_c = equity
    return f"{mode} equity ${equity_c:.2f} | options pos {list(of['positions']) or 'none'} | " + ("; ".join(lines) or "no action")


def _remember_pending(job, order_id, manage_lock, now):
    """Record the working broker order in state (short lock) so a crash mid-walk can be reconciled."""
    try:
        with _lock(manage_lock, now):
            st_ = rd.ensure_state(sg.load_state())
            o = ensure(st_)
            o["pending"] = {"kind": job["kind"], "order_id": order_id, "cid": job["cid"], "ts": now.isoformat(timespec="seconds"),
                            **{k: job[k] for k in ("pid", "desc", "expiration", "credit_mid", "width", "wk", "reason") if k in job},
                            "legs": job["legs"]}
            rd.save(st_)
    except LockBusy:
        pass


def _commit_fill(state, o, job, od, fq, net, now, lines, recovered=False):
    tag = " (recovered pending order)" if recovered else ""
    if job["kind"] == "open":
        if fq > 0 and net is not None and net > 0:
            pid = f"O{now:%Y%m%d%H%M}"
            pos = {"underlying": "SPY", "expiration": job["expiration"], "qty": fq, "credit": round(net, 4),
                   "credit_mid": round(job["credit_mid"], 4), "fill_vs_mid": round(net - job["credit_mid"], 4),
                   "width": job["width"], "max_loss_usd": round((job["width"] - net) * 100 * fq, 2),
                   "entry_time": now.isoformat(timespec="seconds"), "order_id": od["id"] if od else None,
                   "legs": [{"symbol": l["symbol"], "side": l["side"]} for l in job["legs"]], "desc": job["desc"]}
            o["positions"][pid] = pos; o["last_entry_week"] = job["wk"]
            if state["virtual_bankroll"]["enabled"]:
                state["virtual_bankroll"]["cash"] = round(state["virtual_bankroll"]["cash"] + net * 100 * fq, 6)
            cat.log_trade({"time_et": now.isoformat(timespec="minutes"), "environment": state.get("environment"),
                           "event": "ENTRY", "sleeve": "options", "trade_id": pid, "symbol": "SPY",
                           "side": "sell_to_open", "qty": str(fq), "price": f"{net:.2f}",
                           "notional": f"{net * 100 * fq:.2f}",
                           "reason": f"iron condor {job['desc']}; max loss ${pos['max_loss_usd']:.0f}; mid {job['credit_mid']:.2f}, fill vs mid {net - job['credit_mid']:+.2f}{tag}"})
            alert("options_entry", f"Options (paper, experimental): sold SPY iron condor {job['desc']} for ${net:.2f} credit "
                                   f"(${net * 100 * fq:.0f}); max loss ${pos['max_loss_usd']:.0f}. Target 50%, "
                                   f"closes by 15:45 the day before expiry.{tag}", "info")
            lines.append(f"opened {pid} {job['desc']} credit {net:.2f}{tag}")
        elif fq > 0:
            alert("options_anomaly", f"Options entry filled with unexpected net {net}; check positions.", "critical")
        elif not recovered:
            lines.append(f"entry not filled at {job['prices']}; next attempt in >= {oparams(state)['attempt_cooldown_min']} min "
                         f"(max {oparams(state)['max_entry_attempts_per_day']} attempts/day)")
    else:
        pid = job["pid"]
        if pid not in o["positions"]:
            return
        if fq > 0 and net is not None:
            pnl = close_position(state, pid, -net, fq, job["reason"], now)
            alert("options_exit", f"Options: closed SPY iron condor {pid} ({job['reason']}) for ${-net:.2f} debit, P&L ${pnl:+.2f}.{tag}", "info")
            lines.append(f"closed {pid} {job['reason']} pnl {pnl:+.2f}{tag}")
        elif not recovered:
            lines.append(f"close of {pid} not filled ({job['reason']}); retrying next cycle")
            if job.get("urgent"):
                alert("options_close_failed", f"Options: could not close {pid} ({job['reason']}); retrying every cycle.", "warning")


def main():
    global _running
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force-open", action="store_true")
    a = ap.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: globals().__setitem__("_running", False))
    log(f"options start pid {os.getpid()} loop {LOOP_SEC}s{' DRY-RUN' if a.dry_run else ''}")
    last_idle, status = 0, ""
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
                    status = cycle(client, manage_lock=True)   # locks only around state reads/writes, never while orders work
            except LockBusy as e:
                status = f"skipped: {e}"
            heartbeat("ok", last_status=status)
            if "no action" not in status or time.time() - last_idle > 1800:
                log(status); last_idle = time.time()
        except (AlpacaError, sg.DataError, rd.Abort, OSError, ValueError, KeyError) as e:
            msg = f"{type(e).__name__}: {e}"
            log("ERROR " + msg); heartbeat("error", error=msg)
            if not a.dry_run and time.time() - _last_err.get(type(e).__name__, 0) > 3600:
                alert("options_error", f"Options sleeve cycle failed (retrying): {msg}", "warning"); _last_err[type(e).__name__] = time.time()
        except Exception:
            msg = traceback.format_exc().strip().splitlines()[-1]
            log("UNEXPECTED " + traceback.format_exc()); heartbeat("error", error=msg)
            if not a.dry_run and time.time() - _last_err.get("x", 0) > 3600:
                alert("options_error", f"Options sleeve unexpected error: {msg}", "warning"); _last_err["x"] = time.time()
        if a.once:
            print(status or "done"); return 0
        _sleep(15 if status.startswith("skipped") else LOOP_SEC)
    log("options stopped")
    return 0


def _sleep(sec):
    end = time.time() + sec
    while _running and time.time() < end:
        time.sleep(max(0.0, min(5, end - time.time())))


if __name__ == "__main__":
    sys.exit(main())

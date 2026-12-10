"""Run the whole daily run sheet in one command (trend sleeve + catalyst sleeve).

  venv/bin/python run_daily.py [--catalysts catalyst_candidates.json] [--dry-run] [--no-buys]

Exit codes: 0 = ok (incl. "market closed" and "halted"), 2 = error (no buys placed after it; see message).
Flags:
  --catalysts F   candidates file written by the morning X scan (CATALYST_PLAYBOOK.md). Optional.
  --dry-run       read everything, compute and print the plan, place NO orders, write NO state/journal
  --no-buys       intraday check: only sells (floor, stops/targets/max-hold, trend exits, trims)
  --force-open    (dry-run only) pretend the market is open, to exercise the open path on weekends
  --sim-cash X    (dry-run only) pretend the virtual account holds X dollars cash, to test floor paths
  --sim-paper-days N (dry-run only) pretend N paper days were already counted
"""
from __future__ import annotations
import argparse, copy, csv, datetime as dt, json, math, sys, time, traceback, uuid
from pathlib import Path
from zoneinfo import ZoneInfo
import strategy as st
import signals as sg
import record as rec
import catalyst as cat
from alpaca_client import AlpacaClient, AlpacaError
from desk_lock import desk_lock, LockBusy
import subprocess

HERE = Path(__file__).resolve().parent
ET = ZoneInfo("America/New_York")
EPS = 1e-7
TERMINAL = {"filled", "canceled", "expired", "rejected", "done_for_day", "replaced"}


class Abort(Exception):
    """Stop the run: no (further) buys. Message goes to the journal and stderr."""


_NOW_OVERRIDE: dt.datetime | None = None   # set only by the offline tests (conftest.py); never set in production


def save(state):
    sg.save_state(state)


def ensure_state(state):
    state.setdefault("catalyst", {})
    c = state["catalyst"]
    c.setdefault("enabled", True); c.setdefault("params", {}); c.setdefault("positions", {})
    c.setdefault("recent_exits", {}); c.setdefault("closed_trades", 0); c.setdefault("realized_pnl_usd", 0.0)
    return state


def sleeve_exclude(state):
    """Quantities that belong to non-trend sleeves (catalyst, plumbing, intraday), so the trend sleeve
    only sees its own holdings."""
    ex = {s: h["qty"] for s, h in state.get("catalyst", {}).get("positions", {}).items()}
    pq = float(state.get("plumbing", {}).get("qty") or 0)
    if pq > EPS:
        ex["SPY"] = ex.get("SPY", 0) + pq
    for s, h in state.get("intraday", {}).get("positions", {}).items():
        ex[s] = ex.get(s, 0) + h["qty"]
    return ex


def options_max_loss(state):
    """Open option spreads count at 100% of their maximum loss in every floor-budget check."""
    tot = 0.0
    for p in state.get("options", {}).get("positions", {}).values():
        worst = p.get("max_loss_usd", 0.0)
        lv = p.get("last_value")          # a spread that is winning on paper can still lose its full width later
        if lv is not None and p.get("width"):
            worst = max(worst, (p["width"] - lv) * 100 * p.get("qty", 1))
        tot += worst
    return tot


def options_mark(state, client):
    """Equity contribution of open option spreads (value to close, negative). Worst case if unpriceable."""
    pos = state.get("options", {}).get("positions", {})
    if not pos:
        return 0.0
    if hasattr(client, "option_quotes"):
        import options as opx
        return opx.mark_usd(client, state)
    return -sum(p["width"] * 100 * p["qty"] for p in pos.values())


def intraday_worst(state, prices):
    """Worst case of open intraday positions (stop resting, flat by 15:55): intraday_gap (10%) of value."""
    i = state.get("intraday", {})
    g = float(i.get("params", {}).get("intraday_gap", 0.10))
    return sum(h["qty"] * (prices.get(s) or h["entry_price"]) * g for s, h in i.get("positions", {}).items())


# ---------------------------------------------------------------- snapshot of the desk's own account
def build_snapshot(state, client, exclude=None, sim_cash=None):
    """The account the DESK sees: a virtual sub-account carved out of the paper account.

    exclude: {symbol: qty} removed from `positions` (catalyst + plumbing holdings, so the trend sleeve
    only sees its own). `all_positions` always has everything; equity always includes everything."""
    exclude = exclude or {}
    real = client.account()
    if real["status"] != "ACTIVE" or real["trading_blocked"] or real["account_blocked"]:
        raise Abort(f"Alpaca account not tradable (status={real['status']}, "
                    f"trading_blocked={real['trading_blocked']}, account_blocked={real['account_blocked']})")
    rpos = {p["symbol"]: p for p in client.positions()}
    vb = state["virtual_bankroll"]
    if not vb["enabled"]:
        shorts = [s for s, p in rpos.items() if p["side"] != "long"]
        if shorts:
            raise Abort(f"short position(s) found in account: {shorts}; desk never shorts. Fix manually")
        allp = {s: p["qty"] for s, p in rpos.items()}
        prices = {s: p["current_price"] for s, p in rpos.items()}
        equity, cash = real["equity"], max(0.0, real["cash"])
        bp = max(0.0, min(real["cash"], real["buying_power"]))
        mismatch = []
    else:
        allp = {s: q for s, q in vb["positions"].items() if q > EPS}
        prices = client.latest_prices(sorted(allp)) if allp else {}
        for s in allp:
            if s not in prices and s in rpos:
                prices[s] = rpos[s]["current_price"]
            if s not in prices:
                raise Abort(f"no price for held symbol {s}")
        mismatch = [f"{s}: desk thinks {q:.6f}, Alpaca account has {(rpos[s]['qty'] if s in rpos else 0):.6f}"
                    for s, q in allp.items() if (rpos[s]["qty"] if s in rpos else 0.0) + 1e-6 < q]
        v_equity = vb["cash"] + sum(q * prices[s] for s, q in allp.items()) + options_mark(state, client)
        cash = vb["cash"]
        if sim_cash is not None:
            cash, v_equity, allp = sim_cash, sim_cash, {}
        equity = v_equity
        bp = max(0.0, min(cash, real["buying_power"]))
    pos = []
    for s, q in allp.items():
        sq = q - exclude.get(s, 0.0)
        if sq > 1e-6:
            pos.append({"symbol": s, "qty": sq, "market_value": sq * prices[s]})
    return {"equity": equity, "real_equity": real["equity"], "cash": cash, "buying_power": bp,
            "positions": pos, "real_positions": rpos, "mismatch": mismatch, "prices": prices,
            "all_positions": [{"symbol": s, "qty": q, "market_value": q * prices[s]} for s, q in allp.items()]}


# ---------------------------------------------------------------- virtual ledger
def apply_fill(state, symbol, side, qty, price):
    vb = state["virtual_bankroll"]
    if not vb["enabled"] or qty <= 0:
        return
    if side == "buy":
        vb["cash"] = round(vb["cash"] - qty * price, 6)
        vb["positions"][symbol] = vb["positions"].get(symbol, 0.0) + qty
    else:
        vb["cash"] = round(vb["cash"] + qty * price, 6)
        left = vb["positions"].get(symbol, 0.0) - qty
        if left <= 1e-8:
            vb["positions"].pop(symbol, None)
        else:
            vb["positions"][symbol] = left
    save(state)


def close_catalyst(state, symbol, qty, px, reason, now):
    """Book a catalyst-sleeve sell fill: shrink/close the position, log the trade."""
    c = state["catalyst"]; h = c["positions"].get(symbol)
    if not h:
        return
    q = min(qty, h["qty"])
    pnl = q * (px - h["entry_price"])
    h["qty"] -= q
    c["realized_pnl_usd"] = round(c.get("realized_pnl_usd", 0) + pnl, 4)
    cat.log_trade({"time_et": now.isoformat(timespec="minutes"), "environment": state.get("environment"),
                   "event": "EXIT", "sleeve": "catalyst", "trade_id": h["trade_id"], "symbol": symbol, "side": "sell",
                   "qty": f"{q:.6f}", "price": f"{px:.2f}", "notional": f"{q * px:.2f}", "stop": h["stop"],
                   "target": h["target"], "reason": reason, "catalyst_type": h.get("catalyst_type"),
                   "catalyst_summary": h.get("summary"), "sources": " ".join(h.get("sources", [])),
                   "entry_price": h["entry_price"], "pnl_usd": f"{pnl:.2f}",
                   "pnl_pct": f"{px / h['entry_price'] - 1:.2%}", "days_held": (now.date() - dt.date.fromisoformat(h["entry_date"])).days})
    if h["qty"] <= 1e-6:
        c["positions"].pop(symbol, None)
        c["closed_trades"] = c.get("closed_trades", 0) + 1
        c["recent_exits"][symbol] = now.date().isoformat()
    save(state)


def reconcile_pending(state, client, log, now):
    """Apply fills from orders left unresolved by a crashed earlier run."""
    vb = state["virtual_bankroll"]
    for p in list(vb.get("pending_orders", [])):
        o = client.get_order_by_client_id(p["client_order_id"])
        if not o:
            vb["pending_orders"].remove(p); save(state); continue
        if o["status"] not in TERMINAL:
            client.cancel_order(o["id"]); time.sleep(2); o = client.get_order(o["id"])
        q, px = client.fill_of(o)
        newq = q - p.get("applied_qty", 0.0)
        if newq > 0:
            apply_fill(state, p["symbol"], p["side"], newq, px)
            log.append(f"reconciled earlier {p['side']} {p['symbol']} {newq:.6f}")
            if p.get("tag") == "plumbing" and p["side"] == "buy":
                state["plumbing"]["qty"] = state["plumbing"].get("qty", 0) + newq
            if p.get("tag") == "catalyst" and p["side"] == "sell":
                close_catalyst(state, p["symbol"], newq, px, "reconciled sell", now)
            if p.get("tag") == "catalyst" and p["side"] == "buy" and p.get("meta"):
                m = p["meta"]; m["qty"] = newq; m["entry_price"] = px
                m["stop"] = round(px * (1 - m["stop_pct"]), 2); m["target"] = round(px * (1 + m["target_pct"]), 2)
                state["catalyst"]["positions"][p["symbol"]] = m
            if p.get("tag") == "intraday" and p["side"] == "buy":
                # orphaned intraday buy (process died mid-order): hand it to the intraday sleeve, which flattens it
                ip = state.setdefault("intraday", {}).setdefault("positions", {})
                h = ip.setdefault(p["symbol"], {"qty": 0.0, "entry_price": px, "entry_time": now.isoformat(timespec="seconds"),
                                                "stop": round(px * 0.99, 2), "target": None, "why": "reconciled",
                                                "trade_id": f"I-reconciled-{p['symbol']}", "stop_order_id": None})
                h["qty"] += newq
            if p.get("tag") == "intraday" and p["side"] == "sell":
                import intraday
                intraday.close_position(state, p["symbol"], newq, px, "reconciled sell", now)
        vb["pending_orders"].remove(p); save(state)


def check_broker_stops(state, client, log, now):
    """Resting protective stops may have filled since the last run: book them first."""
    for s, h in list(state["catalyst"]["positions"].items()):
        oid = h.get("stop_order_id")
        if not oid:
            continue
        try:
            o = client.get_order(oid)
        except AlpacaError:
            h["stop_order_id"] = None; continue
        q, px = client.fill_of(o)
        if q > 0:
            apply_fill(state, s, "sell", q, px)
            close_catalyst(state, s, q, px, "broker stop filled", now)
            log.append(f"catalyst stop filled: {s} {q:.6f} @ {px:.2f}")
        if s in state["catalyst"]["positions"]:
            state["catalyst"]["positions"][s]["stop_order_id"] = None if o["status"] in TERMINAL else oid
        save(state)


# ---------------------------------------------------------------- order execution
class Executor:
    def __init__(self, state, client, dry, stamp):
        self.state, self.client, self.dry, self.stamp = state, client, dry, stamp
        self.n = self.placed = self.filled = self.strategy_filled = 0
        self.traded_usd = 0.0
        self.lines, self.all_ok = [], True

    def run(self, symbol, side, notional=None, qty=None, tag="trend", meta=None):
        """Place a market DAY order, wait for it, book the fill. Returns (order|None, qty, price)."""
        self.n += 1
        cid = f"desk-{self.stamp}-{self.n}-{symbol}-{side}"
        desc = f"{tag}: {side.upper()} {symbol} " + (f"${notional:.2f}" if notional is not None else f"{qty:.6f} sh")
        if self.dry:
            self.lines.append(f"DRY-RUN would place {desc}")
            return None, 0.0, 0.0
        vb = self.state["virtual_bankroll"]
        entry = {"client_order_id": cid, "symbol": symbol, "side": side, "tag": tag, "applied_qty": 0.0, "meta": meta}
        vb.setdefault("pending_orders", []).append(entry); save(self.state)   # recorded BEFORE the order exists
        try:
            o = self.client.place_market_order(symbol, side, cid, notional=notional, qty=qty)
        except AlpacaError as e:
            vb["pending_orders"].remove(entry); save(self.state)
            self.all_ok = False
            self.lines.append(f"ORDER FAILED {desc}: {e}")
            return None, 0.0, 0.0
        self.placed += 1
        o = self.client.wait_for_order(o["id"])
        q, px = self.client.fill_of(o)
        if q > 0:
            apply_fill(self.state, symbol, side, q, px)
            self.filled += 1
            self.traded_usd += q * px
            if tag != "plumbing":
                self.strategy_filled += 1
                self.state["plumbing"]["strategy_fills"] = self.state["plumbing"].get("strategy_fills", 0) + 1
        vb["pending_orders"] = [p for p in vb["pending_orders"] if p["client_order_id"] != cid]
        save(self.state)
        self.all_ok &= o["status"] == "filled"
        self.lines.append(f"{desc} -> {o['status']}" + (f" {q:.6f} @ {px:.2f}" if q else ""))
        return o, q, px


def safe_sell_qty(snapshot, symbol, want_qty):
    """Never sell more than the real account holds (prevents accidental shorting)."""
    rp = snapshot["real_positions"].get(symbol)
    return max(0.0, min(want_qty, rp["qty"] if rp else 0.0))


def trend_qty(snapshot, symbol):
    return next((p["qty"] for p in snapshot["positions"] if p["symbol"] == symbol), 0.0)


def log_trend_trade(state, now, symbol, side, q, px, reason):
    cat.log_trade({"time_et": now.isoformat(timespec="minutes"), "environment": state.get("environment"),
                   "event": "BUY" if side == "buy" else "SELL", "sleeve": "trend", "symbol": symbol, "side": side,
                   "qty": f"{q:.6f}", "price": f"{px:.2f}", "notional": f"{q * px:.2f}", "reason": reason})


# ---------------------------------------------------------------- main run
def run(args) -> int:
    state = ensure_state(sg.load_state())
    now = dt.datetime.now(ET)
    if _NOW_OVERRIDE is not None:          # tests only: a fixed clock so results don't depend on the wall clock
        now = _NOW_OVERRIDE
    today = now.date()
    stamp = now.strftime("%Y%m%d-%H%M%S")
    dry = args.dry_run
    notes: list[str] = []
    env = state.get("environment", "paper")
    tag = f"{now:%Y-%m-%d %H:%M} ET | {env}{' | DRY-RUN' if dry else ''}"
    for flag in ("sim_cash", "sim_paper_days"):
        if getattr(args, flag) is not None and not dry:
            raise Abort(f"--{flag.replace('_', '-')} is only allowed with --dry-run")

    if env != "paper":
        raise Abort(f"state.json environment is {env!r}: this edition is PAPER TRADING ONLY. Not trading.")
    client = AlpacaClient(env)

    clock = client.clock()
    if not clock["is_open"] and not (dry and args.force_open):
        print(f"{tag} | SKIPPED: market closed (next open {clock['next_open']})")
        return 0
    if not clock["is_open"]:
        notes.append("market actually closed: prices/volumes are from the last session")

    work = copy.deepcopy(state) if dry else state
    if not dry:
        reconcile_pending(work, client, notes, now)
        check_broker_stops(work, client, notes, now)
    cp = cat.cparams(work)
    cpos = work["catalyst"]["positions"]

    # ---- plumbing day counter (paper only, once per trading date, full runs only) ----
    pl = work["plumbing"]
    if args.sim_paper_days is not None:
        pl["paper_days"] = args.sim_paper_days
    plumbing_on = env == "paper" and pl.get("enabled") and pl["stage"] != "done"
    if plumbing_on and not args.no_buys and pl["last_counted_date"] != today.isoformat():
        pl["paper_days"] += 1
        pl["last_counted_date"] = today.isoformat()
        if not dry:
            save(work)

    # ---- cancel leftover desk orders (incl. yesterday's/this morning's protective stops) ----
    stale = [o for o in client.open_orders() if o.get("client_order_id", "").startswith("desk-")]
    if stale and not dry:
        for o in stale:
            client.cancel_order(o["id"])
        time.sleep(2)
        check_broker_stops(work, client, notes, now)  # a stop may have filled while cancelling
        for h in cpos.values():
            h["stop_order_id"] = None
        save(work)
    if stale:
        notes.append(f"cancelled {len(stale)} open desk order(s) (protective stops are re-placed at the end)")

    # ---- floor first: read the desk's account ----
    exclude = sleeve_exclude(work)
    pl_qty = float(pl.get("qty") or 0)
    sim_cash = args.sim_cash if dry else None
    snap = build_snapshot(work, client, exclude=exclude, sim_cash=sim_cash)
    if sim_cash is not None:
        cpos = {}
    if snap["mismatch"]:
        notes.append("POSITION MISMATCH, buys disabled: " + "; ".join(snap["mismatch"]))
    equity = snap["equity"]
    mode = st.account_mode(equity, work.get("halted", False))
    no_buys = args.no_buys or bool(snap["mismatch"]) or mode != "NORMAL"
    data_error = None

    # ---- catalyst exits (stop / target / max hold / halt) ----
    cal_cache = {}
    def sessions_held(entry_date):
        if entry_date not in cal_cache:
            cal = client.calendar(entry_date, today.isoformat())
            cal_cache[entry_date] = sum(1 for d in cal if entry_date < d["date"] <= today.isoformat())
        return cal_cache[entry_date]
    cprices = {s: snap["prices"].get(s) for s in cpos}
    cat_exits = cat.exit_signals(cpos, cprices, sessions_held, cp, mode)
    exiting = {e["symbol"] for e in cat_exits}
    remaining = {s: h for s, h in cpos.items() if s not in exiting}
    reserved = cat.worst_case(remaining, cprices)
    # combined floor budget on the CURRENT book: if over, drop catalyst positions first (riskiest)
    trend_worst_now = sum(p["market_value"] * st.gap_of(p["symbol"]) for p in snap["positions"])
    cushion = equity - st.FLOOR["sizing_floor"]
    for s in sorted(remaining, key=lambda x: -remaining[x]["qty"] * cprices.get(x, 0) * st.gap_of(x)):
        if trend_worst_now + reserved <= cushion + 0.01:
            break
        cat_exits.append({"symbol": s, "reason": "combined floor budget exceeded: trimming catalyst first"})
        reserved -= remaining[s]["qty"] * cprices.get(s, remaining[s]["entry_price"]) * st.gap_of(s)
        exiting.add(s)
    reserved = max(0.0, reserved) + intraday_worst(work, snap["prices"]) + options_max_loss(work)   # intraday + option spreads

    # ---- trend sleeve signals ----
    try:
        out = sg.compute(work, snap, no_buys=no_buys, today=today, reserved=reserved)
    except sg.DataError as e:
        data_error = f"trend market data error: {e}"
        out = {"mode": mode, "orders": [], "reasons": [data_error], "new_halt": False, "rebalance_today": False}
        no_buys = True
    mode = out["mode"]
    if out.get("new_halt"):
        work.update(halted=True, halt_reason=out["halt_reason"], halted_at=now.isoformat(timespec="minutes"))
        if not dry:
            save(work)
    if mode == "HALT":
        no_buys = True
        for s in cpos:
            if s not in exiting:
                cat_exits.append({"symbol": s, "reason": "halt: liquidate"}); exiting.add(s)
    pl_sell = plumbing_on and pl["stage"] == "holding" and pl_qty > EPS and \
        (mode == "HALT" or (pl["bought_on"] and pl["bought_on"] < today.isoformat()))
    ex = Executor(work, client, dry, stamp)

    # ================= SELLS FIRST =================
    for e in cat_exits:
        s = e["symbol"]; q = safe_sell_qty(snap, s, cpos[s]["qty"])
        if q > EPS:
            o, fq, px = ex.run(s, "sell", qty=q, tag="catalyst")
            if fq > 0:
                close_catalyst(work, s, fq, px, e["reason"], now)
        notes.append(f"catalyst exit {s}: {e['reason']}")
    for o in out["orders"]:
        if o["side"] != "sell":
            continue
        s = o["symbol"]
        if o.get("close_all"):
            q = safe_sell_qty(snap, s, trend_qty(snap, s))
            res = ex.run(s, "sell", qty=q) if q > EPS else (None, 0, 0)
        else:
            px0 = snap["prices"].get(s)
            q = safe_sell_qty(snap, s, o["notional"] / px0) if px0 else 0
            res = ex.run(s, "sell", notional=min(o["notional"], q * px0)) if q > EPS else (None, 0, 0)
        if res[1] > 0:
            log_trend_trade(work, now, s, "sell", res[1], res[2], "; ".join(out.get("reasons", [])))
    if pl_sell:
        q = safe_sell_qty(snap, "SPY", pl_qty)
        if q > EPS:
            o, fq, px = ex.run("SPY", "sell", qty=q, tag="plumbing")
            if not dry and o is not None and o["status"] == "filled":
                pl["qty"] = 0.0; pl["stage"] = "done"
                notes.append("plumbing test complete (SPY $5 bought and sold)")
                save(work)

    # ================= TREND BUYS (only if every sell filled) =================
    sells_ok = ex.all_ok
    buys = [o for o in out["orders"] if o["side"] == "buy"] if not no_buys else []
    if buys and not sells_ok:
        notes.append("a sell did not fill: skipping all buys this run")
        buys = []
    trend_bought_worst = 0.0
    if buys:
        snap2 = build_snapshot(work, client, exclude=exclude) if not dry else snap
        avail = max(0.0, snap2["buying_power"] - 0.50)
        for o in buys:
            n = math.floor(min(o["notional"], avail) * 100) / 100
            if n < 1.0:
                continue
            res = ex.run(o["symbol"], "buy", notional=n)
            avail -= n
            trend_bought_worst += n * st.gap_of(o["symbol"])
            if res[1] > 0:
                log_trend_trade(work, now, o["symbol"], "buy", res[1], res[2], "; ".join(out.get("reasons", [])))

    # ================= CATALYST ENTRIES =================
    cat_summary = []
    if args.catalysts and work["catalyst"].get("enabled", True):
        cands, cnotes = cat.load_candidates(args.catalysts, now, cp)
        cat_summary += cnotes
        if no_buys or not sells_ok:
            cat_summary.append(f"catalyst entries skipped (mode {mode}{', no-buys' if no_buys else ''})")
        elif cands:
            confirmed = cat.confirm(client, cands, clock, now, cp)
            ipos = work.get("intraday", {}).get("positions", {})
            for c in confirmed:
                if c["symbol"] in ipos and c["confirmed"]:
                    c["confirmed"] = False; c["fail_reasons"] = ["held by the intraday sleeve right now"]
                cat_summary.append(f"{c['symbol']}: " + ("CONFIRMED" if c["confirmed"] else "rejected: " + "; ".join(c["fail_reasons"])))
            snap3 = build_snapshot(work, client, exclude=exclude) if not dry else snap
            cash_avail = max(0.0, snap3["buying_power"] - 0.50) if not dry else max(0.0, snap["buying_power"] - 0.50 - sum(
                o["notional"] for o in buys))
            trend_worst_after = sum(p["market_value"] * st.gap_of(p["symbol"]) for p in snap3["positions"]) if not dry \
                else out.get("trend_worst_case_loss", trend_worst_now)
            if dry:
                trend_worst_after = max(trend_worst_after, trend_worst_now + trend_bought_worst)
            held_now = {s: h for s, h in work["catalyst"]["positions"].items()}
            cushion_left = snap3["equity"] - st.FLOOR["sizing_floor"] - trend_worst_after - cat.worst_case(held_now, snap3["prices"]) \
                - intraday_worst(work, snap3["prices"]) - options_max_loss(work)
            orders, snotes = cat.size_entries(confirmed, snap3["equity"], cash_avail, cushion_left, held_now, cp, work, today)
            cat_summary += snotes
            for co in orders:
                c = co["candidate"]
                meta = {"trade_id": uuid.uuid4().hex[:8], "entry_date": today.isoformat(),
                        "entry_time": now.strftime("%H:%M"), "stop_pct": cp["stop_pct"], "target_pct": cp["target_pct"],
                        "catalyst_type": c.get("catalyst_type"), "summary": c.get("summary"),
                        "sources": c.get("source_urls", [])[:5], "stop_order_id": None}
                sz = cat.order_size(c["metrics"].get("price", 0), co["notional"], cp)
                o, fq, px = ex.run(co["symbol"], "buy", tag="catalyst", meta=meta, **sz)
                if fq > 0:
                    meta.update(qty=fq, entry_price=px, stop=round(px * (1 - cp["stop_pct"]), 2),
                                target=round(px * (1 + cp["target_pct"]), 2))
                    work["catalyst"]["positions"][co["symbol"]] = meta
                    cat.log_trade({"time_et": now.isoformat(timespec="minutes"), "environment": env, "event": "ENTRY",
                                   "sleeve": "catalyst", "trade_id": meta["trade_id"], "symbol": co["symbol"],
                                   "side": "buy", "qty": f"{fq:.6f}", "price": f"{px:.2f}", "notional": f"{fq * px:.2f}",
                                   "stop": meta["stop"], "target": meta["target"], "reason": "catalyst entry",
                                   "catalyst_type": meta["catalyst_type"], "catalyst_summary": meta["summary"],
                                   "sources": " ".join(meta["sources"]), "entry_price": px})
                    save(work)
                elif dry:
                    px0 = c["metrics"]["price"]
                    cat_summary.append(f"would buy {co['symbol']} ${co['notional']:.2f} @~{px0:.2f}, stop "
                                       f"{px0 * (1 - cp['stop_pct']):.2f}, target {px0 * (1 + cp['target_pct']):.2f}, "
                                       f"max hold {cp['max_hold_days']} sessions")
        else:
            cat_summary.append("no usable catalyst candidates")
        notes.append("catalyst: " + " | ".join(cat_summary) if cat_summary else "catalyst: nothing to do")

    # ================= PLUMBING BUY (paper, first paper day, nothing else traded) =================
    strategy_traded = ex.strategy_filled > 0 or (dry and any("DRY-RUN would place" in l and "plumbing" not in l for l in ex.lines))
    if plumbing_on and pl["stage"] == "pending" and not args.no_buys and pl["paper_days"] >= 1:
        if pl.get("strategy_fills", 0) > 0:
            pl["stage"] = "done"; notes.append("plumbing test skipped: strategy orders already proved fills")
            if not dry: save(work)
        elif mode == "NORMAL" and not no_buys and not strategy_traded and ex.all_ok \
                and snap["buying_power"] >= pl["buy_notional"] + 1.0:
            o, fq, px = ex.run("SPY", "buy", notional=pl["buy_notional"], tag="plumbing")
            if not dry and fq > 0:
                pl["qty"] = pl.get("qty", 0) + fq; pl["stage"] = "holding"; pl["bought_on"] = today.isoformat()
                notes.append("plumbing test: bought $5 SPY; will sell next trading day")
                save(work)

    # ================= PROTECTIVE STOPS for catalyst positions (DAY, re-placed every run) =================
    if mode != "HALT":
        for s, h in work["catalyst"]["positions"].items():
            if dry:
                ex.lines.append(f"DRY-RUN would place protective stop {s} @ {h['stop']:.2f}")
                continue
            rp = {p["symbol"]: p for p in client.positions()}.get(s)
            q = min(h["qty"], rp["qty"] if rp else 0.0)
            if q <= EPS:
                continue
            try:
                o = client.place_stop_order(s, q, h["stop"], f"desk-{stamp}-stop-{s}")
                h["stop_order_id"] = o["id"]
                ex.lines.append(f"protective stop {s} {q:g} @ {h['stop']:.2f} ({o.get('time_in_force', 'day').upper()})")
            except AlpacaError as e:
                notes.append(f"could not place protective stop for {s}: {e} (run checks stop each time)")
            save(work)

    # ================= RECORD =================
    after = snap if dry else build_snapshot(work, client)
    if not dry:
        if out.get("rebalance_today") and ex.all_ok and not no_buys and mode == "NORMAL":
            work["last_rebalance"] = today.isoformat()
        if mode == "HALT":
            work["halted"] = True
        acct_after = {"equity": after["equity"], "cash": after["cash"], "positions": after["all_positions"]}
        reason = "; ".join(out.get("reasons", [])) or "no changes"
        if data_error:
            reason = "ABORTED (no buys): " + reason
        rec.append_journal(work, acct_after, out, ex.placed, ex.filled, traded_usd=ex.traded_usd,
                           reason=reason, note="; ".join(notes + ex.lines))
        save(work)

    # ---- human summary ----
    action = ", ".join(ex.lines) if ex.lines else "no trades"
    reason = "; ".join(out.get("reasons", [])) or "no changes"
    if notes:
        reason += " | " + "; ".join(notes)
    src = f"virtual ${work['virtual_bankroll']['start_capital']:,.0f} bankroll" if work["virtual_bankroll"]["enabled"] else "real account"
    eq = after["equity"]; pnl = eq - work["net_deposits"]
    held = ", ".join(f"{p['symbol']} ${p['market_value']:.2f}" for p in after["all_positions"]) or "none"
    print(f"{tag} | equity ${eq:.2f} ({src}; P&L {pnl:+.2f} vs ${work['net_deposits']:.0f}; cash ${after['cash']:.2f}; "
          f"holdings: {held}) | mode {mode} | action: {action} | reason: {reason}")
    if args.verbose:
        print(json.dumps(out, indent=2, default=str))
    if data_error:
        print(f"ERROR: {data_error}. Sells were still processed; no buys placed.", file=sys.stderr)
        return 2
    if not ex.all_ok:
        print("WARNING: at least one order did not fully fill; see journal", file=sys.stderr)
        return 2
    return 0


def ensure_monitor():
    """Restart the monitor / intraday sleeve if a heartbeat is missing/stale or its process is gone."""
    stale = False
    for name in ("monitor_heartbeat.json", "intraday_heartbeat.json", "options_heartbeat.json"):
        try:
            d = json.loads((HERE / name).read_text())
            age = (dt.datetime.now(ET) - dt.datetime.fromisoformat(d["ts"])).total_seconds()
            stale |= age > 900 or not Path(f"/proc/{d['pid']}").exists()
        except Exception:
            stale = True
    if stale:
        r = subprocess.run([str(HERE / "start_monitor.sh")], capture_output=True, text=True, timeout=120)
        msg = (r.stdout + r.stderr).strip().splitlines()[-1:] or ["?"]
        print(f"monitor check: heartbeat stale/missing -> {msg[0]}", file=sys.stderr)


def last_known_equity(state):
    try:
        rows = list(csv.DictReader(open(HERE / "journal.csv")))
        return float(rows[-1]["equity"]) if rows else float(state["net_deposits"])
    except Exception:
        return float(state.get("net_deposits", 0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--catalysts", help="catalyst candidates json from the morning X scan")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-buys", action="store_true")
    ap.add_argument("--force-open", action="store_true")
    ap.add_argument("--sim-cash", type=float)
    ap.add_argument("--sim-paper-days", type=int)
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--no-monitor-check", action="store_true", help="don't check/restart the intraday monitor")
    args = ap.parse_args()
    if args.force_open and not args.dry_run:
        print("ERROR: --force-open requires --dry-run", file=sys.stderr); return 2
    if not args.dry_run and not args.no_monitor_check:
        ensure_monitor()
    try:
        if args.dry_run:
            return run(args)
        with desk_lock(blocking=True, timeout=600, holder="run_daily"):
            return run(args)
    except (Abort, AlpacaError, sg.DataError, KeyError, ValueError, OSError, LockBusy) as e:
        msg = f"{type(e).__name__}: {e}"
    except Exception:
        msg = "unexpected error: " + traceback.format_exc().strip().splitlines()[-1]
    print(f"ERROR: run aborted, no buys placed. {msg}", file=sys.stderr)
    if not args.dry_run:
        try:
            state = sg.load_state()
            acct = {"equity": last_known_equity(state), "cash": state["virtual_bankroll"]["cash"], "positions": []}
            rec.append_journal(state, acct, {"mode": "ERROR", "reasons": []}, 0, 0, reason=msg, aborted=True)
            sg.save_state(state)
        except Exception as e2:
            print(f"(could not write journal: {e2})", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())

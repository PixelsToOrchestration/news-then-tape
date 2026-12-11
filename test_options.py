"""Offline tests of the experimental options sleeve (fake broker + fake option chain; no network, no orders).
Run: venv/bin/python test_options.py"""
import json, types, time as _time, datetime as dt, csv
from zoneinfo import ZoneInfo
import test_run_daily as T
import options as ox, run_daily as rd, alerts, catalyst as cat, monitor as mon, desk_lock
ET = ZoneInfo("America/New_York")
MON = dt.date(2027, 1, 11)                       # a Monday, far from the March ex-dividend Friday
EXP = MON + dt.timedelta(days=7)
ox.STEP_SEC = 0
ox.time = types.SimpleNamespace(time=_time.time, sleep=lambda s: None)


def occ(kind, K, exp=EXP):
    return f"SPY{exp:%y%m%d}{kind}{int(round(K * 1000)):08d}"


class FakeOpt(T.Fake):
    """SPY at 100; strikes 80..120; |delta| falls 0.05 per $1 from 0.5; premium falls 0.2 per $1 from 1.8 (floor 0.05)."""
    def __init__(self, prices):
        super().__init__(prices)
        self.scale, self.wide, self.fill, self.mleg, self.opt_hold, self.exp = 1.0, set(), True, [], {}, EXP
    def base(self, kind, K):
        d = (100 - K) if kind == "P" else (K - 100)
        return max(0.05, 1.8 - 0.2 * d), max(0.01, 0.5 - 0.05 * d)
    def snap(self, sym):
        kind, K = sym[-9], int(sym[-8:]) / 1000
        m, de = self.base(kind, K)
        m = max(0.05, m * self.scale); w = 0.30 if sym in self.wide else 0.01
        return {"latestQuote": {"bp": round(m - w, 2), "ap": round(m + w, 2)},
                "greeks": {"delta": -de if kind == "P" else de}, "impliedVolatility": 0.15 if K == 100 else 0.2}
    def option_contracts(self, u, a, b, kind=None):
        return [{"symbol": occ(k, K, self.exp), "expiration_date": self.exp.isoformat(), "open_interest": "5000",
                 "open_interest_date": (MON - dt.timedelta(days=1)).isoformat()} for k in "PC" for K in range(80, 121)]
    def option_chain(self, u, exp, lo, hi):
        return {occ(k, K, self.exp): self.snap(occ(k, K, self.exp)) for k in "PC" for K in range(80, 121) if lo <= K <= hi}
    def option_quotes(self, syms):
        return {s: self.snap(s) for s in syms}
    def place_mleg_order(self, legs, qty, limit_price, cid):
        self.n += 1
        mids = {l["symbol"]: (lambda q: (q["bp"] + q["ap"]) / 2)(self.snap(l["symbol"])["latestQuote"]) for l in legs}
        net = sum((1 if l["side"] == "sell" else -1) * mids[l["symbol"]] for l in legs)   # >0 credit
        ok = self.fill and (-limit_price <= net + 1e-9 if limit_price < 0 else limit_price >= -net - 1e-9)
        o = {"id": str(self.n), "client_order_id": cid, "status": "filled" if ok else "new", "limit_price": limit_price,
             "filled_qty": str(qty) if ok else "0", "legs": [dict(l, filled_avg_price=str(round(mids[l["symbol"]], 4)) if ok else None)
                                                                for l in legs]}
        if ok:
            for l in legs:
                self.opt_hold[l["symbol"]] = self.opt_hold.get(l["symbol"], 0) + (qty if l["side"] == "buy" else -qty)
        self.orders[o["id"]] = o; self.orders[cid] = o; self.mleg.append({"legs": legs, "limit": limit_price, "ok": ok})
        return o


def setup(cash=10000.0, **params):
    tmp, _ = T.setup(set(), dict(T.PR))
    fk = FakeOpt(dict(T.PR))
    rd.AlpacaClient = lambda env: fk
    cat.HERE = tmp; alerts.FILE = tmp / "alerts.jsonl"; alerts.CURSOR = tmp / "alerts_cursor.txt"
    s = T.st_(tmp); s["plumbing"]["enabled"] = False; s["virtual_bankroll"]["cash"] = cash
    s["options"] = {"params": params}
    (tmp / "state.json").write_text(json.dumps(s))
    return tmp, fk


def at(d, h, m):
    return dt.datetime.combine(d, dt.time(h, m), ET)


def run(fk, d=MON, h=10, m=30, dry=False):
    return ox.cycle(fk, now=at(d, h, m), dry=dry)


def kinds(tmp):
    f = tmp / "alerts.jsonl"
    return [json.loads(l)["kind"] for l in open(f)] if f.exists() else []


def opened(tmp, fk):
    out = run(fk)
    s = T.st_(tmp); pos = s["options"]["positions"]
    assert len(pos) == 1, out
    return s, next(iter(pos.values())), out


def test_entry_legs_ledger_and_once_per_week():
    tmp, fk = setup()
    s, p, out = opened(tmp, fk)
    legs = fk.mleg[0]["legs"]
    sells = [l for l in legs if l["side"] == "sell"]; buys = [l for l in legs if l["side"] == "buy"]
    assert len(sells) == 2 and len(buys) == 2 and fk.mleg[0]["limit"] < 0           # defined risk, net credit
    K = {l["symbol"][-9] + l["side"]: int(l["symbol"][-8:]) / 1000 for l in legs}
    assert K["Psell"] - K["Pbuy"] == 5 and K["Cbuy"] - K["Csell"] == 5 and K["Psell"] == 93 and K["Csell"] == 107
    assert all(v != 0 for v in fk.opt_hold.values()) and sum(fk.opt_hold.values()) == 0
    assert abs(p["credit"] - 0.70) < 1e-6 and abs(p["max_loss_usd"] - 430) < 1e-6
    assert abs(s["virtual_bankroll"]["cash"] - 10070.0) < 1e-6                         # credit into the ledger
    assert rd.options_max_loss(s) == 430
    snap = rd.build_snapshot(s, fk, exclude=rd.sleeve_exclude(s))                     # marked at value to close
    assert abs(snap["equity"] - 10000.0) < 0.01, snap["equity"]
    rows = list(csv.DictReader(open(tmp / "trades.csv")))
    assert rows[-1]["sleeve"] == "options" and rows[-1]["event"] == "ENTRY"
    assert "options_entry" in kinds(tmp)
    n = len(fk.mleg)
    run(fk, MON, 11, 0); run(fk, MON + dt.timedelta(days=1), 10, 30)                 # same week: nothing new
    assert len(fk.mleg) == n and len(T.st_(tmp)["options"]["positions"]) == 1


def test_target_exit_books_pnl():
    tmp, fk = setup()
    opened(tmp, fk)
    fk.scale = 0.3
    out = run(fk, MON + dt.timedelta(days=1), 11, 0)
    s = T.st_(tmp)
    assert not s["options"]["positions"] and "target" in out, out
    assert s["options"]["stats"]["trades"] == 1 and s["options"]["stats"]["wins"] == 1 and s["options"]["stats"]["net_usd"] > 0
    assert sum(abs(v) for v in fk.opt_hold.values()) == 0
    rows = list(csv.DictReader(open(tmp / "trades.csv")))
    assert rows[-1]["event"] == "EXIT" and float(rows[-1]["pnl_usd"]) > 0
    assert s["virtual_bankroll"]["cash"] > 10000.0


def test_stop_exit_only_when_enabled():
    tmp, fk = setup()                                                                  # default: no price stop (defined risk)
    opened(tmp, fk)
    fk.scale = 2.5
    out = run(fk, MON + dt.timedelta(days=2), 11, 0)
    assert T.st_(tmp)["options"]["positions"], out
    tmp, fk = setup(stop_mult=2.0)
    opened(tmp, fk)
    fk.scale = 2.5
    out = run(fk, MON + dt.timedelta(days=2), 11, 0)
    s = T.st_(tmp)
    assert "stop" in out and not s["options"]["positions"] and s["options"]["stats"]["net_usd"] < 0, out
    assert s["options"]["stats"]["net_usd"] >= -430 - 1e-6


def test_time_exit_day_before_expiry_and_on_expiry_day():
    tmp, fk = setup()
    opened(tmp, fk)
    fri = EXP - dt.timedelta(days=3)                                                   # last trading day before expiry
    assert "time exit" not in run(fk, fri, 15, 30)
    assert T.st_(tmp)["options"]["positions"]
    out = run(fk, fri, 15, 46)
    assert "time exit" in out and not T.st_(tmp)["options"]["positions"], out
    tmp, fk = setup()
    opened(tmp, fk)
    out = run(fk, EXP, 9, 35)                                                          # expiry day: close at once
    assert "time exit" in out and not T.st_(tmp)["options"]["positions"], out


def test_unfilled_close_retries_and_alerts():
    tmp, fk = setup(stop_mult=2.0)
    opened(tmp, fk)
    fk.fill = False; fk.scale = 2.5
    out = run(fk, MON + dt.timedelta(days=1), 11, 0)
    assert "not filled" in out and T.st_(tmp)["options"]["positions"] and "options_close_failed" in kinds(tmp)
    assert fk.orders[str(fk.n)]["status"] == "canceled"                               # no order left working


def test_floor_cushion_caps_and_modes_block_entry():
    tmp, fk = setup(cash=7900.0)                                                        # DEFENSIVE (< $8,000)
    assert "opened" not in run(fk) and not fk.mleg
    tmp, fk = setup(cash=8500.0)                                                        # cushion 1,300 ok
    assert "opened" in run(fk)
    tmp, fk = setup(max_loss_per_trade_usd=300.0)
    assert "over caps" in run(fk) and not fk.mleg
    tmp, fk = setup()
    s = T.st_(tmp); s["intraday"] = {"enabled": True, "params": {"intraday_gap": 1.0},
                                     "positions": {"QQQ": {"qty": 25.0, "entry_price": 100.0}}}
    s["virtual_bankroll"]["positions"] = {"QQQ": 25.0}; s["virtual_bankroll"]["cash"] = 7500.0
    fk.hold["QQQ"] = 25.0
    (tmp / "state.json").write_text(json.dumps(s))                                     # equity 10,000, cushion 2,800-2,500=300 < 430
    out = run(fk)
    assert "floor cushion" in out and not fk.mleg, out


def test_entry_filters_window_regime_liquidity_exdiv():
    tmp, fk = setup()
    assert "opened" not in run(fk, MON, 9, 50) and "opened" not in run(fk, MON, 14, 5) and not fk.mleg
    tmp, fk = setup(atm_iv_max=0.10)
    assert "ATM IV" in run(fk) and not fk.mleg
    tmp, fk = setup()
    fk.wide = {occ("P", 93)}
    assert "too wide" in run(fk) and not fk.mleg
    tmp, fk = setup()
    fk.scale = 0.5                                                                     # credit 0.35 < 0.60
    assert "credit" in run(fk) and not fk.mleg
    tmp, fk = setup()
    d = dt.date(2027, 3, 15); fk.exp = dt.date(2027, 3, 22)                            # spans Fri Mar 19 (ex-div)
    assert "ex-dividend" in run(fk, d) and not fk.mleg
    assert ox.crosses_exdiv(dt.date(2026, 12, 14), dt.date(2026, 12, 21)) and not ox.crosses_exdiv(MON, EXP)


def test_paper_only_refuses():
    tmp, fk = setup()
    s = T.st_(tmp); s["environment"] = "live"; (tmp / "state.json").write_text(json.dumps(s))
    assert "paper-only" in run(fk) and not fk.mleg
    tmp, fk = setup()
    fk.environment = "live"
    assert "paper-only" in run(fk) and not fk.mleg


def test_halt_closes_and_blocks():
    tmp, fk = setup()
    opened(tmp, fk)
    s = T.st_(tmp); s["halted"] = True; (tmp / "state.json").write_text(json.dumps(s))
    out = run(fk, MON + dt.timedelta(days=1), 10, 30)
    assert "HALT" in out and not T.st_(tmp)["options"]["positions"] and len(fk.mleg) == 2, out
    run(fk, MON + dt.timedelta(days=7), 10, 30)
    assert len(fk.mleg) == 2, "never opens when halted"


def test_kill_switch():
    tmp, fk = setup()
    s = T.st_(tmp); s["options"]["stats"] = {"trades": 8, "wins": 5, "net_usd": -1.0}; (tmp / "state.json").write_text(json.dumps(s))
    out = run(fk)
    s = T.st_(tmp)
    assert s["options"]["killed"] and not s["options"]["enabled"] and not fk.mleg, out
    assert kinds(tmp).count("options_kill_switch") == 1
    run(fk, MON, 10, 40)
    assert kinds(tmp).count("options_kill_switch") == 1, "alerts once"
    tmp, fk = setup()
    s = T.st_(tmp); s["options"]["stats"] = {"trades": 3, "wins": 0, "net_usd": -1000.0}; (tmp / "state.json").write_text(json.dumps(s))
    run(fk)
    assert T.st_(tmp)["options"]["killed"]


def test_worst_case_mark_without_quotes_and_dry_run():
    tmp, fk = setup()
    s, p, _ = opened(tmp, fk)
    fk.option_quotes = lambda syms: {}
    assert rd.options_mark(s, fk) == -500.0                                            # unpriceable -> full $5 width
    tmp, fk = setup()
    before = (tmp / "state.json").read_text()
    out = run(fk, dry=True)
    assert "DRY-RUN would SELL" in out and not fk.mleg and (tmp / "state.json").read_text() == before


def test_two_open_max_and_worst_case_follows_value():
    tmp, fk = setup()
    opened(tmp, fk)
    for wk, mm in (("2000-W01", 0), ("2000-W02", 20)):                                 # pretend a new ISO week each time
        s = T.st_(tmp); s["options"]["last_entry_week"] = wk; (tmp / "state.json").write_text(json.dumps(s))
        run(fk, MON, 11, mm)
        assert len(T.st_(tmp)["options"]["positions"]) == 2, wk
    assert len(fk.mleg) == 2, "third condor refused while two are open"
    s = T.st_(tmp); assert rd.options_max_loss(s) == 860
    p = next(iter(s["options"]["positions"].values())); p["last_value"] = 0.3         # winning on paper
    assert abs(rd.options_max_loss(s) - (430 + 470)) < 1e-6                            # but its worst case is (5 - value) x 100


def test_monitor_floor_budget_counts_options():
    tmp, fk = setup()
    alerts.FILE = tmp / "alerts.jsonl"
    fk.gaps = {"NVDA": 0.04}; fk.vols = {"NVDA": 3000}; fk.prices["NVDA"] = 105.0
    assert rd.run(T.Args(catalysts=T.cands(tmp, ["NVDA"]))) == 0
    assert "NVDA" in T.st_(tmp)["catalyst"]["positions"]
    mon.cycle(fk, {"is_open": True}, now=dt.datetime.now(ET).replace(hour=11, minute=0))
    assert "NVDA" in T.st_(tmp)["catalyst"]["positions"], "fits the budget without options"
    s = T.st_(tmp); s["options"] = {"positions": {"O1": {"max_loss_usd": 1800.0, "width": 5.0, "qty": 1, "legs": [], "credit": 0.7}}}
    (tmp / "state.json").write_text(json.dumps(s))                                     # 1,207 + 1,800 > 2,800 cushion
    fk.option_quotes = lambda syms: {}
    mon.cycle(fk, {"is_open": True}, now=dt.datetime.now(ET).replace(hour=11, minute=5))
    assert "NVDA" not in T.st_(tmp)["catalyst"]["positions"], "monitor sells catalyst first when options eat the cushion"


def _tmp_lock():
    import tempfile, pathlib
    d = pathlib.Path(tempfile.mkdtemp()); old = (desk_lock.LOCK, desk_lock.HOLDER)
    desk_lock.LOCK, desk_lock.HOLDER = d / "desk.lock", d / "desk.holder"
    return old


def _restore_lock(old):
    desk_lock.LOCK, desk_lock.HOLDER = old


def test_lock_released_while_orders_work():
    """Fix #1: desk.lock is never held while polling an order; state written by others meanwhile is kept."""
    tmp, fk = setup()
    old = _tmp_lock()
    seen = []
    orig_get = fk.get_order
    def spy_get(i):
        try:
            with desk_lock.desk_lock(blocking=False, holder="monitor-sim"):
                seen.append("free")
                # another process (monitor) updates its own sleeve while options waits for the fill
                s = T.st_(tmp); s.setdefault("intraday", {})["marker"] = "written-during-wait"
                (tmp / "state.json").write_text(json.dumps(s))
        except desk_lock.LockBusy:
            seen.append("busy")
        return orig_get(i)
    fk.get_order = spy_get
    ox.STEP_SEC = 0.01
    try:
        out = ox.cycle(fk, now=at(MON, 10, 30), manage_lock=True)
    finally:
        ox.STEP_SEC = 0; _restore_lock(old)
    s = T.st_(tmp)
    assert seen and "busy" not in seen, seen
    assert len(s["options"]["positions"]) == 1, out
    assert s.get("intraday", {}).get("marker") == "written-during-wait", "options commit clobbered a concurrent update"


def test_retry_cooldown_spreads_attempts():
    """Fix #2: failed entry attempts are >= 30 min apart; max 3 per day."""
    tmp, fk = setup()
    fk.fill = False
    run(fk, MON, 10, 16)
    assert len(fk.mleg) > 0
    n1 = len(fk.mleg)
    run(fk, MON, 10, 20)                                   # 4 min later: cooldown
    run(fk, MON, 10, 40)                                   # 24 min later: still cooldown
    assert len(fk.mleg) == n1, "retried inside the 30-minute cooldown"
    s = T.st_(tmp); assert s["options"]["entry_attempts"]["2027-01-11"] == 1
    run(fk, MON, 10, 47)                                   # 31 min later: attempt 2
    assert len(fk.mleg) > n1
    n2 = len(fk.mleg)
    run(fk, MON, 11, 18)                                   # attempt 3
    assert len(fk.mleg) > n2
    n3 = len(fk.mleg)
    run(fk, MON, 12, 30)
    assert len(fk.mleg) == n3, "4th attempt on the same day"
    assert T.st_(tmp)["options"]["entry_attempts"]["2027-01-11"] == 3


def test_credit_ladder_walks_to_natural_not_below_floor():
    L = ox.credit_ladder(1.26, 1.05, 0.60, 5)
    assert L[0] == -1.26 and L[-1] == -1.05 and all(a < b for a, b in zip(L, L[1:])), L      # decreasing credit, ends at natural
    L = ox.credit_ladder(1.26, 0.40, 0.60, 5)
    assert L[-1] == -0.60 and min(-x for x in L) >= 0.60, L                                  # never below min credit
    assert ox.credit_ladder(0.50, 0.30, 0.60, 5) == []                                       # mid below floor: no order
    # end-to-end: the ladder is built from the 4 legs' bid/ask
    tmp, fk = setup()
    fk.fill = False
    run(fk, MON, 10, 30)
    lims = [m["limit"] for m in fk.mleg]
    assert len(lims) >= 2 and lims == sorted(lims), lims                      # -1.xx increasing toward 0 = smaller credit
    assert all(-x >= 0.60 for x in lims), lims


def test_pending_order_recovered_after_crash():
    tmp, fk = setup()
    fk.fill = False
    run(fk, MON, 10, 30)                                   # places orders that never fill -> cancelled
    s = T.st_(tmp)
    assert not s["options"].get("pending"), "pending cleared after the walk"
    # simulate a crash: a filled order left recorded as pending
    fk.fill = True
    legs = [{"symbol": occ("P", 93), "side": "sell", "position_intent": "sell_to_open"},
            {"symbol": occ("P", 88), "side": "buy", "position_intent": "buy_to_open"},
            {"symbol": occ("C", 107), "side": "sell", "position_intent": "sell_to_open"},
            {"symbol": occ("C", 112), "side": "buy", "position_intent": "buy_to_open"}]
    od = fk.place_mleg_order(legs, 1, -0.60, "opt-crash-0")
    s = T.st_(tmp)
    s["options"]["pending"] = {"kind": "open", "order_id": od["id"], "cid": "opt-crash-0", "ts": at(MON, 10, 30).isoformat(),
                               "desc": "SPY test", "expiration": EXP.isoformat(), "credit_mid": 0.7, "width": 5.0,
                               "wk": "2027-W02", "legs": legs}
    (tmp / "state.json").write_text(json.dumps(s))
    out = run(fk, MON, 10, 40)
    s = T.st_(tmp)
    assert len(s["options"]["positions"]) == 1 and not s["options"].get("pending"), out


def test_lock_holder_label():
    import tempfile, pathlib
    d = pathlib.Path(tempfile.mkdtemp()); old = (desk_lock.LOCK, desk_lock.HOLDER)
    desk_lock.LOCK, desk_lock.HOLDER = d / "desk.lock", d / "desk.holder"      # never touch the live desk lock
    try:
        _lock_holder_label()
    finally:
        desk_lock.LOCK, desk_lock.HOLDER = old


def _lock_holder_label():
    with desk_lock.desk_lock(holder="unit-test"):
        h = desk_lock.current_holder()
        assert h and "unit-test" in h, h
        try:
            with desk_lock.desk_lock(blocking=True, timeout=0.6, holder="other"):
                raise AssertionError("lock should be busy")
        except desk_lock.LockBusy as e:
            assert "unit-test" in str(e), e
    assert desk_lock.current_holder() == "unknown"                                     # label cleared on release


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1; print("ok", k)
    print(f"{n} passed")

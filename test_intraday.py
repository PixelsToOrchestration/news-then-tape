"""Offline tests of the experimental intraday sleeve (fake broker, no network, no real orders).
Run: venv/bin/python test_intraday.py"""
import json, datetime as dt
import pandas as pd
from zoneinfo import ZoneInfo
import test_run_daily as T
import intraday as ix, monitor as mon, alerts, run_daily as rd, catalyst as cat
ET = ZoneInfo("America/New_York")
SYM = "XLK"


class Always:
    """Test strategy: buy on every new bar, stop 1% under the close, target +2%; never exits by signal."""
    def entry(self, b, ctx, p, s):
        c = float(b["c"].iloc[-1]); return {"stop": c * 0.99, "target": c * 1.02, "why": "test"}
    def exit(self, b, h, ctx, p):
        return None


ix.STRATEGIES["test_always"] = Always()


def at(h, m):
    return dt.datetime.combine(dt.date.today(), dt.time(h, m), ET)


def bars_fn(fk):
    def f(syms, start):
        out = {}
        for s in syms:
            t0 = pd.Timestamp(dt.datetime.combine(dt.date.today(), dt.time(9, 30), ET))
            px = fk.prices.get(s, 100.0)
            out[s] = [{"t": (t0 + pd.Timedelta(minutes=5 * k)).isoformat(), "o": px, "h": px, "l": px, "c": px, "v": 1000}
                      for k in range(78)]
        return out
    return f


def setup(**params):
    tmp, fk = T.setup(set(), {**T.PR, SYM: 100.0, "XLF": 50.0})
    for m in (ix,):
        m.HERE = tmp
    alerts.FILE = tmp / "alerts.jsonl"; alerts.CURSOR = tmp / "alerts_cursor.txt"
    s = T.st_(tmp)
    s["plumbing"]["enabled"] = False
    base = {"strategy": "test_always", "universe": [SYM], "notional_usd": 250.0, "max_positions": 1,
            "max_entries_per_day": 4, "entry_start": "10:00", "entry_end": "15:00"}
    s["intraday"] = {"enabled": True, "params": {**base, **params}}
    (tmp / "state.json").write_text(json.dumps(s))
    return tmp, fk


def run(fk, h, m):
    return ix.cycle(fk, now=at(h, m), bars_fn=bars_fn(fk))


def alerts_of(tmp, kind):
    f = tmp / "alerts.jsonl"
    return [json.loads(l) for l in open(f)] if f.exists() and kind is None else \
        [a for a in (json.loads(l) for l in open(f)) if a["kind"] == kind] if f.exists() else []


def test_entry_sizing_stop_and_trend_isolation():
    tmp, fk = setup()
    run(fk, 10, 30)
    s = T.st_(tmp); h = s["intraday"]["positions"][SYM]
    # risk cap $5 / 1% stop = $500 -> notional cap $250 wins
    assert abs(h["qty"] * h["entry_price"] - 250.0) < 0.01, h
    stops = [o for o in fk.stops if o["symbol"] == SYM]
    assert stops and stops[-1]["client_order_id"].startswith("intra-") and stops[-1]["status"] == "new"
    # the daily run must neither sell the intraday holding as "trend" nor cancel its stop
    assert rd.run(T.Args()) == 0
    assert abs(fk.hold[SYM] - h["qty"]) < 1e-9 and stops[-1]["status"] == "new"
    rows = list(__import__("csv").DictReader(open(tmp / "trades.csv")))
    assert rows[-1]["sleeve"] == "intraday" and rows[-1]["event"] == "ENTRY"


def test_target_and_one_position_at_a_time():
    tmp, fk = setup(max_entries_per_day=1)
    run(fk, 10, 30)
    run(fk, 10, 40)                               # already holding: max_positions 1 -> no second buy
    assert sum(1 for o in fk.orders.values() if "-buy" in o.get("client_order_id", "")) == 2  # 1 buy (stored twice: id+cid)
    fk.prices[SYM] = 102.5
    run(fk, 10, 50)
    s = T.st_(tmp)
    assert not s["intraday"]["positions"] and s["intraday"]["stats"]["trades"] == 1 and s["intraday"]["stats"]["wins"] == 1
    assert all(o["status"] != "new" for o in fk.stops), "stop must be cancelled before the exit sell"


def test_broker_stop_fill_is_booked():
    tmp, fk = setup(max_entries_per_day=1)
    run(fk, 10, 30)
    fk.prices[SYM] = 98.9
    fk.trigger_stop(SYM, 99.0)
    run(fk, 10, 40)
    s = T.st_(tmp)
    assert not s["intraday"]["positions"] and s["intraday"]["stats"]["net_usd"] < 0
    assert abs(s["virtual_bankroll"]["positions"].get(SYM, 0)) < 1e-9


def test_flatten_at_1555_and_no_entries_after_1500():
    tmp, fk = setup(entry_end="15:00")
    run(fk, 14, 55)
    assert T.st_(tmp)["intraday"]["positions"]
    run(fk, 15, 55)
    assert not T.st_(tmp)["intraday"]["positions"] and fk.hold.get(SYM, 0) < 1e-9
    run(fk, 15, 30)                                # after entry_end: no new entry
    assert not T.st_(tmp)["intraday"]["positions"]


def test_daily_loss_limit_and_kill_switch():
    tmp, fk = setup(daily_loss_limit_usd=3.0, kill_after_trades=2, max_entries_per_day=9)
    run(fk, 10, 30)
    fk.prices[SYM] = 98.5                          # -1.5% on $250 = -$3.75 (stop not triggered at broker)
    run(fk, 10, 40)                                # price-check stop exits; day loss -> stopped for day
    s = T.st_(tmp)
    assert not s["intraday"]["positions"] and s["intraday"]["day"]["stopped_for_day"]
    assert alerts_of(tmp, "intraday_daily_limit")
    run(fk, 10, 50)
    assert not T.st_(tmp)["intraday"]["positions"], "no entries after the daily loss limit"
    # kill switch: 2 trades with net <= 0
    s = T.st_(tmp); s["intraday"]["stats"] = {"trades": 2, "wins": 0, "net_usd": -1.0}; s["intraday"]["day"]["stopped_for_day"] = False
    s["intraday"]["day"]["realized_usd"] = 0.0
    (tmp / "state.json").write_text(json.dumps(s))
    run(fk, 11, 0)
    s = T.st_(tmp)
    assert s["intraday"]["killed"] and not s["intraday"]["enabled"] and not s["intraday"]["positions"]
    assert alerts_of(tmp, "intraday_kill_switch")


def test_no_buys_below_8000_and_paper_only():
    tmp, fk = setup()
    s = T.st_(tmp); s["virtual_bankroll"]["cash"] = 7900.0; (tmp / "state.json").write_text(json.dumps(s))
    run(fk, 10, 30)
    assert not T.st_(tmp)["intraday"]["positions"]
    tmp, fk = setup()
    s = T.st_(tmp); s["environment"] = "live"; (tmp / "state.json").write_text(json.dumps(s))
    assert "paper-only" in run(fk, 10, 30)
    assert not T.st_(tmp)["intraday"].get("positions") and not fk.hold.get(SYM)


def test_monitor_halt_liquidates_intraday():
    tmp, fk = setup()
    run(fk, 10, 30)
    s = T.st_(tmp); s["virtual_bankroll"]["cash"] -= 3000; (tmp / "state.json").write_text(json.dumps(s))   # equity ~ $7,000
    mon.cycle(fk, {"is_open": True}, now=at(10, 35))
    s = T.st_(tmp)
    assert s["halted"] and not s["intraday"]["positions"] and fk.hold.get(SYM, 0) < 1e-9
    assert all(o["status"] != "new" for o in fk.stops)
    run(fk, 10, 45)
    assert not T.st_(tmp)["intraday"]["positions"], "never buys when halted"


def test_dry_run_changes_nothing():
    tmp, fk = setup()
    before = (tmp / "state.json").read_text()
    out = ix.cycle(fk, now=at(10, 30), dry=True, bars_fn=bars_fn(fk))
    assert "DRY-RUN would BUY" in out and (tmp / "state.json").read_text() == before and not fk.hold.get(SYM)


def test_first_bar_momentum_rules():
    tmp, fk = T.setup(set(), {**T.PR, "AAPL": 100.5, "MSFT": 101.0, "NVDA": 99.0, "TSLA": 100.2, "META": 100.0})
    ix.HERE = tmp; alerts.FILE = tmp / "alerts.jsonl"; alerts.CURSOR = tmp / "alerts_cursor.txt"
    s = T.st_(tmp); s["plumbing"]["enabled"] = False
    s["intraday"] = {"enabled": True, "params": {}}                 # production defaults
    (tmp / "state.json").write_text(json.dumps(s))
    first = {"AAPL": (100, 100.5, 99.6), "MSFT": (100, 101.0, 99.7), "NVDA": (100, 99.0, 98.8), "TSLA": (100, 100.2, 99.9)}
    def bf(syms, start):
        t0 = pd.Timestamp(dt.datetime.combine(dt.date.today(), dt.time(9, 30), ET)); out = {}
        for x in syms:
            if x in first:
                o, c, l = first[x]
                out[x] = [{"t": t0.isoformat(), "o": o, "h": max(o, c) + 0.1, "l": l, "c": c, "v": 1000}]
        return out
    ix.cycle(fk, now=at(9, 36), bars_fn=bf)
    s = T.st_(tmp); pos = s["intraday"]["positions"]
    assert sorted(pos) == ["AAPL", "MSFT"], pos                     # top-2 green first bars; NVDA red; TSLA weaker
    assert pos["MSFT"]["stop"] == 99.7 and pos["AAPL"]["stop"] == 99.6 and pos["MSFT"]["target"] is None
    assert all(abs(h["qty"] * h["entry_price"] - 2000.0) < 0.01 for h in pos.values())   # $2,000 cap
    assert all(o["client_order_id"].startswith("intra-") for o in fk.stops)
    fk.trigger_stop("MSFT", 99.7)
    ix.cycle(fk, now=at(9, 41), bars_fn=bf)
    s = T.st_(tmp)
    assert sorted(s["intraday"]["positions"]) == ["AAPL"], "MSFT stopped; must not re-enter, TSLA only if a slot... "
    assert s["intraday"]["day"]["entries"] == 2                     # max 2 entries/day: TSLA not bought
    ix.cycle(fk, now=at(15, 55), bars_fn=bf)
    assert not T.st_(tmp)["intraday"]["positions"]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("PASS", name)

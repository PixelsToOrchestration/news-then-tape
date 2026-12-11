"""Offline tests of monitor.py with the fake broker from test_run_daily (no network, no real orders).
Run: venv/bin/python test_monitor.py"""
import json, datetime as dt
import test_run_daily as T
import monitor as mon, alerts, run_daily as rd, desk_lock
from zoneinfo import ZoneInfo
ET = ZoneInfo("America/New_York")
CLOCK = {"is_open": True}


def setup_with_catalyst(sym="NVDA"):
    tmp, fk = T.setup(set(), {**T.PR, sym: 105.0})
    alerts.FILE = tmp / "alerts.jsonl"; alerts.CURSOR = tmp / "alerts_cursor.txt"
    fk.gaps = {sym: 0.04}; fk.vols = {sym: 3000}
    assert rd.run(T.Args(catalysts=T.cands(tmp, [sym]))) == 0
    assert sym in T.st_(tmp)["catalyst"]["positions"]
    return tmp, fk


def buys(fk):
    return [o for k, o in fk.orders.items() if k == o["id"] and "-buy" in o.get("client_order_id", "")]


def test_stop_enforced_by_polling():
    tmp, fk = setup_with_catalyst()
    n_buys = len(buys(fk))
    fk.prices["NVDA"] = 97.0                       # below the 6% stop (98.70); broker stop not triggered
    mon.cycle(fk, CLOCK, now=dt.datetime.now(ET).replace(hour=11))
    s = T.st_(tmp)
    assert not s["catalyst"]["positions"] and not fk.hold.get("NVDA")
    assert all(o["status"] != "new" for o in fk.stops), "stop order must be cancelled before selling"
    assert len(buys(fk)) == n_buys, "monitor must never buy"
    assert any(json.loads(l)["kind"] == "catalyst_exit" for l in open(alerts.FILE))
    rows = list(__import__("csv").DictReader(open(tmp / "journal.csv")))
    assert rows[-1]["mode"] == "MONITOR"


def test_target_and_late_max_hold():
    tmp, fk = setup_with_catalyst("AAPL")
    fk.prices["AAPL"] = 106.0
    assert "no action" in mon.cycle(fk, CLOCK, now=dt.datetime.now(ET).replace(hour=11))
    s = T.st_(tmp); s["catalyst"]["positions"]["AAPL"]["entry_date"] = (dt.date.today() - dt.timedelta(days=7)).isoformat()
    (tmp / "state.json").write_text(json.dumps(s))
    fk.calendar = lambda a, b: [{"date": (dt.date.fromisoformat(a) + dt.timedelta(days=i)).isoformat()} for i in range(6)]
    assert "no action" in mon.cycle(fk, CLOCK, now=dt.datetime.now(ET).replace(hour=11)), "5th session: hold until late"
    mon.cycle(fk, CLOCK, now=dt.datetime.now(ET).replace(hour=15, minute=55))
    assert not T.st_(tmp)["catalyst"]["positions"]
    tmp, fk = setup_with_catalyst("MSFT")
    fk.prices["MSFT"] = 116.0                       # +10.5% vs ~105 entry -> target
    mon.cycle(fk, CLOCK, now=dt.datetime.now(ET).replace(hour=12))
    assert not T.st_(tmp)["catalyst"]["positions"]


def test_halt_at_750():
    tmp, fk = T.setup({"SPY", "QQQ"}, T.PR)
    alerts.FILE = tmp / "alerts.jsonl"
    assert rd.run(T.Args()) == 0
    for k in fk.prices: fk.prices[k] = 60.0         # equity well below $7,500
    mon.cycle(fk, CLOCK)
    s = T.st_(tmp)
    assert s["halted"] and not s["virtual_bankroll"]["positions"]
    a = [json.loads(l) for l in open(alerts.FILE)]
    assert a[-1]["kind"] == "halt" and a[-1]["severity"] == "critical"
    n = fk.n
    for k in fk.prices: fk.prices[k] = 100.0
    assert "halted, flat" in mon.cycle(fk, CLOCK) and fk.n == n


def test_lock_blocks_monitor():
    with desk_lock.desk_lock():
        try:
            with desk_lock.desk_lock(blocking=False):
                assert False, "second holder must not get the lock"
        except desk_lock.LockBusy:
            pass


def test_dry_cycle_changes_nothing():
    tmp, fk = setup_with_catalyst()
    before = (tmp / "state.json").read_text(); n = fk.n
    fk.prices["NVDA"] = 90.0
    out = mon.cycle(fk, CLOCK, dry=True)
    assert "DRY-RUN" in out and fk.n == n and (tmp / "state.json").read_text() == before


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(); print("PASS", n)

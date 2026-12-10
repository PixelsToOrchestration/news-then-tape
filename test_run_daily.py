"""Offline end-to-end tests of run_daily.py with a fake broker (no network, no real orders).
Run: venv/bin/python test_run_daily.py"""
import copy, json, shutil, tempfile, datetime as dt
from pathlib import Path
import numpy as np, pandas as pd
import strategy as st, signals as sg, record as rec, run_daily as rd, catalyst as cat
from alpaca_client import AlpacaError

SRC = Path(__file__).resolve().parent
UNI = ["SPY", "QQQ", "IWM", "EFA", "TLT", "IEF", "GLD"]


class Args:
    def __init__(self, **k):
        self.dry_run = False; self.no_buys = False; self.force_open = False; self.sim_cash = None
        self.sim_paper_days = None; self.verbose = False; self.catalysts = None; self.__dict__.update(k)


class Fake:
    environment = "paper"
    def __init__(self, prices, fail=False):
        self.prices, self.hold, self.cash, self.orders, self.fail, self.n = dict(prices), {}, 100000.0, {}, fail, 0
        self.gaps, self.vols, self.stops = {}, {}, []
    def clock(self): return {"is_open": True, "timestamp": "", "next_open": "", "next_close": ""}
    def account(self):
        if self.fail: raise AlpacaError("boom")
        eq = self.cash + sum(q * self.prices[s] for s, q in self.hold.items())
        return {"status": "ACTIVE", "trading_blocked": False, "account_blocked": False, "equity": eq,
                "last_equity": eq, "cash": self.cash, "buying_power": self.cash * 2}
    def positions(self):
        return [{"symbol": s, "qty": q, "side": "long", "market_value": q * self.prices[s],
                 "current_price": self.prices[s], "avg_entry_price": self.prices[s]} for s, q in self.hold.items() if q > 0]
    def latest_prices(self, syms): return {s: self.prices[s] for s in syms}
    def open_orders(self): return [o for k, o in self.orders.items() if k == o["id"] and o["status"] == "new"]
    def calendar(self, a, b):
        d = pd.bdate_range(a, b); return [{"date": x.date().isoformat()} for x in d]
    def snapshots(self, syms):
        today = dt.date.today().isoformat(); out = {}
        for s in syms:
            px = self.prices.get(s, 100.0); g = self.gaps.get(s, 0.0)
            out[s] = {"latestTrade": {"p": px}, "prevDailyBar": {"c": 100.0},
                      "dailyBar": {"t": today + "T05:00:00Z", "o": 100.0 * (1 + g), "c": px, "v": self.vols.get(s, 1000)}}
        return out
    def daily_bars(self, syms, start):
        idx = pd.bdate_range(end=pd.Timestamp.today().normalize() - pd.Timedelta(days=1), periods=25)
        return {s: [{"t": d.date().isoformat() + "T05:00:00Z", "c": 90 + i * 0.4, "v": 1000} for i, d in enumerate(idx)] for s in syms}
    def place_stop_order(self, symbol, qty, stop, cid, tif=None):
        self.n += 1; o = {"id": str(self.n), "status": "new", "time_in_force": "gtc" if float(qty).is_integer() else "day", "filled_qty": "0", "filled_avg_price": None,
                          "client_order_id": cid, "symbol": symbol, "qty": qty, "stop": stop}
        self.orders[cid] = o; self.orders[o["id"]] = o; self.stops.append(o); return o
    def trigger_stop(self, symbol, px):
        for o in self.stops:
            if o["symbol"] == symbol and o["status"] == "new":
                o.update(status="filled", filled_qty=str(o["qty"]), filled_avg_price=str(px))
                self.hold[symbol] -= o["qty"]; self.cash += o["qty"] * px
    def place_market_order(self, symbol, side, cid, notional=None, qty=None):
        self.n += 1
        px = self.prices[symbol]; q = qty if qty is not None else notional / px
        if side == "sell":
            assert q <= self.hold.get(symbol, 0) + 1e-9, "would oversell / short"
            self.hold[symbol] -= q; self.cash += q * px
        else:
            self.hold[symbol] = self.hold.get(symbol, 0) + q; self.cash -= q * px
        o = {"id": str(self.n), "status": "filled", "filled_qty": str(q), "filled_avg_price": str(px), "client_order_id": cid}
        self.orders[cid] = o; self.orders[o["id"]] = o; return o
    def get_order(self, i): return self.orders[i]
    def get_order_by_client_id(self, c): return self.orders.get(c)
    def cancel_order(self, i):
        o = self.orders.get(i)
        if o and o["status"] == "new": o["status"] = "canceled"
    def wait_for_order(self, i, **k): return self.orders[i]
    fill_of = staticmethod(lambda o: (float(o.get("filled_qty") or 0), float(o.get("filled_avg_price") or 0)))


def closes(up):
    idx = pd.bdate_range(end=pd.Timestamp.today().normalize() - pd.Timedelta(days=1), periods=320)
    d = {}
    for s in UNI:
        d[s] = np.linspace(100, 160, 320) * (1.0 + 0.0005 * UNI.index(s)) if s in up else np.linspace(160, 100, 320)
    return pd.DataFrame(d, index=idx)


def setup(up, prices, **fk):
    tmp = Path(tempfile.mkdtemp())
    for f in ["state.json", "journal.csv"]:        # clean fixtures, not the live desk files
        shutil.copy(SRC / "test_fixtures" / f, tmp / f)
    for m in (sg, rec, rd):
        m.HERE = tmp
    sg.completed_closes = lambda *a, **k: closes(up)
    cat.HERE = tmp
    fake = Fake(prices, **fk)
    rd.AlpacaClient = lambda env: fake
    return tmp, fake


def jr(tmp): return list(__import__("csv").DictReader(open(tmp / "journal.csv")))
def st_(tmp): return json.loads((tmp / "state.json").read_text())
PR = {s: 100.0 for s in UNI}


def cands(tmp, syms):
    f = tmp / "cands.json"
    f.write_text(json.dumps({"generated_at": dt.datetime.now(rd.ET).isoformat(), "candidates": [
        {"symbol": s, "direction": "long", "catalyst_type": "earnings_beat_raise", "summary": "test",
         "source_urls": ["https://x.com/i/trending/1"], "conviction": 3} for s in syms]}))
    return str(f)


def test_catalyst_entry_stop_and_log():
    tmp, fk = setup(set(), {**PR, "NVDA": 105.0, "KO": 100.5})
    for m in (cat,): m.HERE = tmp
    fk.gaps = {"NVDA": 0.04, "KO": 0.005}; fk.vols = {"NVDA": 3000, "KO": 3000}
    assert rd.run(Args(catalysts=cands(tmp, ["NVDA", "KO", "DOGE"]))) == 0
    s = st_(tmp); cp = s["catalyst"]["positions"]
    assert list(cp) == ["NVDA"], cp                                  # KO fails gap, DOGE not in universe
    h = cp["NVDA"]; val = h["qty"] * h["entry_price"]
    assert val <= 2500.0 + 0.01 and val * 0.06 <= 150 + 0.01, val     # size cap and $150 risk cap
    assert h["qty"] == 23.0, h                                         # whole shares when they fit ($2,415 of $2,500)
    assert abs(h["stop"] - 105 * 0.94) < 0.02 and h["stop_order_id"]  # resting protective stop placed
    assert s["plumbing"]["stage"] == "done"                           # real order proved fills -> no plumbing
    eq = s["virtual_bankroll"]["cash"] + sum(q * fk.prices[x] for x, q in s["virtual_bankroll"]["positions"].items())
    assert eq - val * st.gap_of("NVDA") >= 7200
    # broker stop fills overnight -> next run books it, logs EXIT, sets cooldown
    fk.prices["NVDA"] = 98.0; fk.trigger_stop("NVDA", 98.7)
    assert rd.run(Args(catalysts=cands(tmp, ["NVDA"]))) == 0
    s = st_(tmp)
    assert not s["catalyst"]["positions"] and "NVDA" in s["catalyst"]["recent_exits"]
    rows = list(__import__("csv").DictReader(open(tmp / "trades.csv")))
    assert [r["event"] for r in rows] == ["ENTRY", "EXIT"] and rows[1]["reason"] == "broker stop filled"
    assert float(rows[1]["pnl_usd"]) < 0 and rows[0]["sources"]
    assert not any(q > 1e-9 for q in fk.hold.values())


def test_catalyst_target_and_max_hold():
    tmp, fk = setup(set(), {**PR, "AAPL": 104.0})
    cat.HERE = tmp
    fk.gaps = {"AAPL": 0.035}; fk.vols = {"AAPL": 2500}
    rd.run(Args(catalysts=cands(tmp, ["AAPL"])))
    assert "AAPL" in st_(tmp)["catalyst"]["positions"]
    fk.prices["AAPL"] = 115.0                                        # +10.6% -> target
    rd.run(Args())
    assert not st_(tmp)["catalyst"]["positions"]
    # max hold
    tmp, fk = setup(set(), {**PR, "MSFT": 104.0}); cat.HERE = tmp
    fk.gaps = {"MSFT": 0.035}; fk.vols = {"MSFT": 2500}
    rd.run(Args(catalysts=cands(tmp, ["MSFT"])))
    s = st_(tmp); s["catalyst"]["positions"]["MSFT"]["entry_date"] = (dt.date.today() - dt.timedelta(days=10)).isoformat()
    (tmp / "state.json").write_text(json.dumps(s))
    rd.run(Args())
    assert not st_(tmp)["catalyst"]["positions"]


def test_combined_floor_budget_with_both_sleeves():
    tmp, fk = setup({"SPY", "QQQ"}, {**PR, "NVDA": 105.0, "AMD": 105.0}); cat.HERE = tmp
    fk.gaps = {"NVDA": 0.04, "AMD": 0.04}; fk.vols = {"NVDA": 3000, "AMD": 3000}
    rd.run(Args(catalysts=cands(tmp, ["NVDA", "AMD"])))
    s = st_(tmp); vb = s["virtual_bankroll"]
    eq = vb["cash"] + sum(q * fk.prices[x] for x, q in vb["positions"].items())
    worst = sum(q * fk.prices[x] * st.gap_of(x) for x, q in vb["positions"].items())
    assert eq - worst >= 7200 - 0.05, (eq, worst, vb)
    assert vb["cash"] >= -1e-9


def test_halt_liquidates_catalyst_too():
    tmp, fk = setup(set(), {**PR, "NVDA": 105.0}); cat.HERE = tmp
    fk.gaps = {"NVDA": 0.04}; fk.vols = {"NVDA": 3000}
    rd.run(Args(catalysts=cands(tmp, ["NVDA"])))
    s = st_(tmp); s["halted"] = True; (tmp / "state.json").write_text(json.dumps(s))
    n0 = fk.n
    rd.run(Args(catalysts=cands(tmp, ["NVDA"])))
    s = st_(tmp)
    assert not s["catalyst"]["positions"] and not s["virtual_bankroll"]["positions"]
    assert all(o["status"] != "new" for o in fk.stops), "no live protective stop may remain after halt"


def test_buys_and_ledger():
    tmp, fk = setup({"SPY", "QQQ"}, PR)
    assert rd.run(Args()) == 0
    s = st_(tmp); vb = s["virtual_bankroll"]
    assert set(vb["positions"]) == {"SPY", "QQQ"}, vb
    assert vb["cash"] >= 0 and vb["cash"] < 10000
    eq = vb["cash"] + sum(q * 100 for q in vb["positions"].values())
    assert abs(eq - 10000) < 0.05, eq
    worst = sum(q * 100 * st.gap_of(x) for x, q in vb["positions"].items())
    assert eq - worst >= 7200 - 0.05, (eq, worst)           # floor budget honoured
    assert s["last_rebalance"] and s["last_run"] and not vb["pending_orders"]
    assert len(jr(tmp)) == 1 and jr(tmp)[-1]["orders_filled"] == "2"
    assert fk.cash > 89000, "real $100k paper account: only the $10k virtual bankroll is touched"


def test_halt_liquidates_and_never_buys():
    tmp, fk = setup({"SPY", "QQQ"}, PR)
    rd.run(Args())
    for k in fk.prices: fk.prices[k] = 40.0               # crash: equity far below $7,500
    assert rd.run(Args()) == 0
    s = st_(tmp)
    assert s["halted"] and not s["virtual_bankroll"]["positions"], s["virtual_bankroll"]
    assert not any(q > 1e-9 for q in fk.hold.values())
    n_orders = fk.n
    for k in fk.prices: fk.prices[k] = 100.0              # recovery must NOT restart trading
    assert rd.run(Args()) == 0 and fk.n == n_orders, "halted desk placed an order"


def test_error_path_no_orders():
    tmp, fk = setup({"SPY", "QQQ"}, PR, fail=True)
    code = rd.main.__wrapped__(Args()) if hasattr(rd.main, "__wrapped__") else None
    try:
        rd.run(Args()); assert False
    except rd.AlpacaError:
        pass
    assert fk.n == 0
    # full main() path: nonzero exit + ABORTED journal row
    import sys
    sys.argv = ["run_daily.py", "--no-monitor-check"]
    assert rd.main() == 2 and fk.n == 0
    assert jr(tmp)[-1]["reason"].startswith("ABORTED"), jr(tmp)[-1]
    assert st_(tmp)["last_run"] is None, "aborted run must not count as a completed run"


def test_plumbing_cycle():
    tmp, fk = setup(set(), PR)                              # nothing trending -> all cash; day 1 buys
    assert rd.run(Args()) == 0
    s = st_(tmp); assert s["plumbing"]["stage"] == "holding" and abs(s["virtual_bankroll"]["cash"] - 9995) < 0.01, s["plumbing"]
    assert rd.run(Args()) == 0 and st_(tmp)["plumbing"]["stage"] == "holding", "must not sell same day"
    s = st_(tmp); s["plumbing"]["bought_on"] = "2000-01-01"; (tmp / "state.json").write_text(json.dumps(s))
    assert rd.run(Args()) == 0
    s = st_(tmp); assert s["plumbing"]["stage"] == "done" and not s["virtual_bankroll"]["positions"]
    assert abs(s["virtual_bankroll"]["cash"] - 10000) < 0.01


def test_dry_run_changes_nothing():
    tmp, fk = setup({"SPY", "QQQ"}, PR)
    before = (tmp / "state.json").read_text(), (tmp / "journal.csv").read_text()
    assert rd.run(Args(dry_run=True)) == 0
    assert fk.n == 0 and before == ((tmp / "state.json").read_text(), (tmp / "journal.csv").read_text())


def test_mismatch_blocks_buys_and_never_oversells():
    tmp, fk = setup({"SPY", "QQQ"}, PR)
    s = st_(tmp); s["virtual_bankroll"]["positions"] = {"GLD": 5.0}; s["virtual_bankroll"]["cash"] = 5000
    (tmp / "state.json").write_text(json.dumps(s))          # desk thinks it owns GLD; Alpaca doesn't
    assert rd.run(Args()) == 0
    assert fk.n == 0, "no orders may be placed on a mismatch (GLD sell is capped at 0, buys disabled)"


def test_no_buys_flag():
    tmp, fk = setup({"SPY", "QQQ"}, PR)
    assert rd.run(Args(no_buys=True)) == 0 and fk.n == 0


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(); print("PASS", n)

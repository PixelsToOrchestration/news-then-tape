"""Offline tests for the desk's hard rules: confirmation, stop, target, max-hold, sizing, floor, paper-only.
No network, no API keys needed. Run: venv/bin/python test_rules.py   (or: venv/bin/python -m pytest -q)"""
import datetime as dt, json
from pathlib import Path
import pytest
import catalyst as cat, strategy as st, run_daily as rd, alpaca_client as ac
import test_run_daily as T

P = dict(cat.DEFAULT_CPARAMS)
GOOD = dict(minutes_since_open=30, price=105.0, gap=0.04, change=0.05, vs_open=0.01, relvol=3.0, above_sma20=True)


# ---------------------------------------------------------------- confirmation (the tape must agree with the news)
def test_confirmation_accepts_a_clean_setup():
    ok, why = cat.passes(GOOD, P)
    assert ok and not why


@pytest.mark.parametrize("field,value,fragment", [
    ("gap", 0.029, "gap"),                 # gap below +3%
    ("gap", 0.101, "too extended"),        # gap above +10%
    ("change", 0.11, "on the day"),        # already up > 10% today
    ("vs_open", -0.006, "fading"),         # lost more than 0.5% vs the open
    ("relvol", 1.9, "relative volume"),    # < 2x volume
    ("price", 9.99, "price"),              # < $10
    ("minutes_since_open", 14, "too early"),
    ("above_sma20", False, "20-day"),
])
def test_confirmation_rejects(field, value, fragment):
    ok, why = cat.passes({**GOOD, field: value}, P)
    assert not ok and any(fragment in w for w in why), why


def test_confirmation_boundaries_are_inclusive():
    assert cat.passes({**GOOD, "gap": 0.03, "relvol": 2.0, "price": 10.0, "minutes_since_open": 15, "vs_open": -0.005}, P)[0]


# ---------------------------------------------------------------- exits: stop, target, max hold, halt
def _pos(entry=100.0):
    return {"XYZ": {"qty": 2.0, "entry_price": entry, "stop": round(entry * 0.94, 2), "target": round(entry * 1.10, 2),
                    "entry_date": "2026-01-02"}}


def test_stop_target_and_hold_exits():
    held = lambda d: 1                                             # 1 session held
    assert P["stop_pct"] == 0.06 and P["target_pct"] == 0.10 and P["max_hold_days"] == 5
    assert cat.exit_signals(_pos(), {"XYZ": 94.01}, held, P, "NORMAL") == []            # inside the band: hold
    assert "stop" in cat.exit_signals(_pos(), {"XYZ": 94.0}, held, P, "NORMAL")[0]["reason"]
    assert "target" in cat.exit_signals(_pos(), {"XYZ": 110.0}, held, P, "NORMAL")[0]["reason"]
    assert cat.exit_signals(_pos(), {"XYZ": 100.0}, lambda d: 5, P, "NORMAL") == []     # day 5, not yet late session
    assert cat.exit_signals(_pos(), {"XYZ": 100.0}, lambda d: 5, P, "NORMAL", late_session=True)   # day 5 near the close
    assert "max hold" in cat.exit_signals(_pos(), {"XYZ": 100.0}, lambda d: 6, P, "NORMAL")[0]["reason"]


def test_halt_sells_everything():
    out = cat.exit_signals(_pos(), {"XYZ": 100.0}, lambda d: 0, P, "HALT")
    assert [o["symbol"] for o in out] == ["XYZ"]


# ---------------------------------------------------------------- sizing caps and slots
def _conf(sym):
    return {"symbol": sym, "confirmed": True}


def test_sizing_caps_per_position_risk_and_slots():
    state = {"catalyst": {"recent_exits": {}}}
    orders, _ = cat.size_entries([_conf("NVDA"), _conf("AMD"), _conf("MSFT")], 10000.0, 10000.0, 2800.0, {}, P, state,
                                 dt.date(2026, 1, 5))
    assert len(orders) <= P["max_positions"] == 2
    for o in orders:
        assert o["notional"] <= 2500.0 + 1e-9                      # $150 risk / 6% stop; also 25% of equity
        assert o["notional"] * P["stop_pct"] <= P["risk_per_trade_usd"] + 1e-9


def test_sizing_never_spends_the_floor_cushion():
    state = {"catalyst": {"recent_exits": {}}}
    cushion = 600.0                                                 # little room above the $7,200 sizing floor
    orders, _ = cat.size_entries([_conf("NVDA")], 10000.0, 10000.0, cushion, {}, P, state, dt.date(2026, 1, 5))
    for o in orders:
        assert o["notional"] * st.gap_of(o["symbol"]) <= cushion + 1e-9   # worst-case gap stays inside the cushion
    orders, notes = cat.size_entries([_conf("NVDA")], 10000.0, 10000.0, 50.0, {}, P, state, dt.date(2026, 1, 5))
    assert orders == [] and "no room" in notes[0]


def test_cooldown_blocks_reentry():
    state = {"catalyst": {"recent_exits": {"NVDA": "2026-01-02"}}}
    orders, notes = cat.size_entries([_conf("NVDA")], 10000.0, 10000.0, 2800.0, {}, P, state, dt.date(2026, 1, 5))
    assert orders == [] and "cooldown" in notes[0]
    orders, _ = cat.size_entries([_conf("NVDA")], 10000.0, 10000.0, 2800.0, {}, P, state, dt.date(2026, 1, 8))
    assert len(orders) == 1                                         # 6 days later


# ---------------------------------------------------------------- floor rules are pinned
def test_floor_constants_are_pinned():
    assert st.FLOOR == {"hard_floor": 7000.0, "sizing_floor": 7200.0, "halt_level": 7500.0, "defensive_level": 8000.0}


def test_floor_modes_at_the_boundaries():
    assert st.account_mode(8000.0, False) == "NORMAL"
    assert st.account_mode(7999.99, False) == "DEFENSIVE"
    assert st.account_mode(7500.01, False) == "DEFENSIVE"
    assert st.account_mode(7500.0, False) == "HALT"
    assert st.account_mode(100_000.0, True) == "HALT"               # sticky


def test_risk_budget_never_breaches_with_a_stock_position_on_top():
    # trend book at its plan, then a catalyst stock sized by the cushion left over: worst case still >= $7,200
    eq = 10000.0
    w = {"SPY": 0.49, "QQQ": 0.49}
    k = st.risk_budget_scale(w, eq)
    trend_worst = sum(v * k * eq * st.gap_of(s) for s, v in w.items())
    cushion_left = eq - st.FLOOR["sizing_floor"] - trend_worst
    orders, _ = cat.size_entries([_conf("NVDA")], eq, eq * (1 - 0.98 * k), max(0.0, cushion_left), {}, P,
                                 {"catalyst": {"recent_exits": {}}}, dt.date(2026, 1, 5))
    stock_worst = sum(o["notional"] * st.gap_of(o["symbol"]) for o in orders)
    assert eq - trend_worst - stock_worst >= st.FLOOR["sizing_floor"] - 1e-6


# ---------------------------------------------------------------- paper-only by construction
def test_live_environment_is_impossible(monkeypatch):
    monkeypatch.setenv("ALPACA_PAPER_KEY_ID", "test-key-id"); monkeypatch.setenv("ALPACA_PAPER_SECRET_KEY", "x")
    assert list(ac.BASES) == ["paper"] and ac.BASES["paper"] == "https://paper-api.alpaca.markets"
    with pytest.raises(ac.AlpacaError):
        ac.AlpacaClient("live")
    c = ac.AlpacaClient("paper")
    assert c.base == "https://paper-api.alpaca.markets"


def test_run_daily_refuses_a_live_state_file():
    tmp, fk = T.setup(set(), T.PR)
    s = json.loads((tmp / "state.json").read_text()); s["environment"] = "live"; s["live_approved"] = True
    (tmp / "state.json").write_text(json.dumps(s))
    with pytest.raises(rd.Abort):
        rd.run(T.Args())
    assert fk.n == 0


def test_no_live_endpoint_or_live_keys_anywhere_in_the_source():
    needle_url = "https://api." + "alpaca.markets"                 # built at runtime so this file doesn't match itself
    needle_env = "ALPACA_" + "LIVE"
    for f in Path(__file__).resolve().parent.glob("*.py"):
        if f.name == Path(__file__).name:
            continue
        txt = f.read_text()
        assert needle_url not in txt and needle_env not in txt, f.name


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))


def test_alpaca_client_refuses_any_non_paper_host(monkeypatch):
    monkeypatch.setenv("ALPACA_PAPER_KEY_ID", "k"); monkeypatch.setenv("ALPACA_PAPER_SECRET_KEY", "s")
    c = ac.AlpacaClient("paper")
    sent = []
    monkeypatch.setattr(c.s, "request", lambda *a, **k: sent.append(a) or (_ for _ in ()).throw(AssertionError("network!")))
    for bad in ("https://api.alpaca.markets/v2/account", "https://paper-api.alpaca.markets.evil.example/v2/orders",
                "http://paper-api.alpaca.markets/v2/account", "https://evil.example/https://paper-api.alpaca.markets"):
        with pytest.raises(ac.AlpacaError):
            c._req("GET", bad)
    assert sent == []                                   # refused before any credential left the process
    c.base = "https://api.alpaca.markets"               # even if someone tampers with the base URL
    with pytest.raises(ac.AlpacaError):
        c.account()


# ---------------------------------------------------------------- tests are independent of the wall clock
def test_desk_clock_is_pinned_for_tests_and_unset_by_default(fixed_desk_clock):
    assert fixed_desk_clock.hour == 11 and fixed_desk_clock.minute == 0
    assert rd._NOW_OVERRIDE == fixed_desk_clock
    # the production default: no override, so the real clock (and the 15-minute catalyst rule) is used
    src = (Path(__file__).resolve().parent / "run_daily.py").read_text()
    assert "_NOW_OVERRIDE: dt.datetime | None = None" in src

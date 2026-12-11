"""Offline tests of the floor and order logic (no network). Run: venv/bin/python test_strategy.py"""
import numpy as np, pandas as pd
import strategy as st

P = dict(st.DEFAULT_PARAMS)

def test_budget_never_breaches():
    for eq in np.arange(7600, 30000, 50.0):
        for combo in [("QQQ", "IWM"), ("SPY", "EFA"), ("SPY", "GLD"), ("TLT", "IEF"), ("QQQ",)]:
            w = {s: P["max_invested_frac"] / P["top_n"] for s in combo}
            k = st.risk_budget_scale(w, eq)
            loss = sum(v * k * eq * st.gap_of(s) for s, v in w.items())
            assert eq - loss >= st.FLOOR["sizing_floor"] - 1e-9, (eq, combo)

def test_modes():
    assert st.account_mode(10000, False) == "NORMAL"
    assert st.account_mode(7999.99, False) == "DEFENSIVE"
    assert st.account_mode(7500.0, False) == "HALT"
    assert st.account_mode(15000, True) == "HALT"   # halt is sticky

def test_defensive_never_buys():
    o = st.plan_orders({"SPY": 3000}, {"SPY": 1000}, 7900, "DEFENSIVE", P, True)
    assert all(x["side"] == "sell" for x in o)

def test_over_budget_forces_trim():
    # $9,000 equity fully in QQQ+IWM is over budget -> trims even on a non-rebalance day
    eq = 9000; cur = {"QQQ": 4400, "IWM": 4400}
    w = {s: 0.49 for s in cur}; k = st.risk_budget_scale(w, eq)
    tgt = {s: v * k * eq for s, v in w.items()}
    o = st.plan_orders(tgt, cur, eq, "NORMAL", P, False)
    after = {s: cur[s] - sum(x["notional"] for x in o if x["symbol"] == s) for s in cur}
    assert eq - sum(v * st.gap_of(s) for s, v in after.items()) >= st.FLOOR["sizing_floor"] - 0.01

def test_signal_picks():
    idx = pd.bdate_range("2020-01-01", periods=300)
    up = pd.Series(np.linspace(100, 150, 300), idx); dn = pd.Series(np.linspace(150, 100, 300), idx)
    c = pd.DataFrame({"SPY": up, "QQQ": up * 1.001 ** np.arange(300), "TLT": dn, "GLD": up * 0 + 100})
    sc, ab = st.indicators(c, P)
    picks = st.pick_assets(sc.iloc[-1], ab.iloc[-1], P)
    assert picks == ["QQQ", "SPY"], picks
    w, _ = st.target_weights([], sc.iloc[-1], ab.iloc[-1], True, P, 10000, "NORMAL")
    assert 0 < sum(w.values()) <= 0.98

if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(); print("PASS", n)

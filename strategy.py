"""Shared strategy logic for the trading desk.

Used by BOTH backtest.py and signals.py so the live bot trades exactly what was tested.

Strategy: "Trend-filtered dual momentum with a floor-protecting risk budget"
  1. Universe of liquid, fractionable ETFs (stocks, bonds, gold).
  2. Each asset gets a momentum score = average of its 1, 3, 6 and 12-month returns.
  3. An asset is ELIGIBLE only if score > 0 AND last close > its 200-day moving average.
  4. On rebalance days hold the top N eligible assets, equal weight. Anything not eligible -> cash.
  5. Every day (not only rebalance days): exit any held asset whose close fell below its
     200-day average, and trim exposure so the floor risk budget holds (see risk_budget_scale).
  6. Floor rules (immutable): see FLOOR constants below.
"""
from __future__ import annotations
import math
import pandas as pd
import numpy as np

# ---------------- IMMUTABLE FLOOR RULES (the bot may never change these) ----------------
FLOOR = {
    "hard_floor": 7000.0,      # equity must never go below this ($10,000 paper bankroll; the owner Dec 8 2026,
                               # 10x the earlier $1,000/$700 levels)
    "sizing_floor": 7200.0,    # risk budget is computed against this ($200 slippage margin over 7,000)
    "halt_level": 7500.0,      # equity <= this -> liquidate everything, halt permanently
    "defensive_level": 8000.0, # equity < this -> no new buys, only holds/sells
}

# Assumed WORST single-period loss for each asset between two bot runs (overnight gap + a full
# day, with margin for one missed run). Historical worst 1-day closes: SPY -20.5% (1987, via S&P
# 500), QQQ ~ -12%, IWM ~ -14%, EFA ~ -11%, TLT ~ -7%, IEF ~ -3%, GLD ~ -9%.
# Anything not listed (i.e. single stocks) is assumed 0.50.
GAP_RISK = {
    "SPY": 0.30, "QQQ": 0.35, "IWM": 0.35, "EFA": 0.30,
    "TLT": 0.15, "IEF": 0.08, "GLD": 0.20,
    # catalyst-sleeve sector ETFs (single stocks use DEFAULT_GAP)
    "XLK": 0.30, "XLF": 0.30, "XLE": 0.30, "XLV": 0.30, "XLI": 0.30, "XLY": 0.30, "XLP": 0.30,
    "XLU": 0.30, "XLB": 0.30, "XLRE": 0.30, "XLC": 0.30, "SMH": 0.35,
}
DEFAULT_GAP = 0.50   # any single stock: assume it can gap down 50% between runs

# ---------------- ADJUSTABLE PARAMETERS (defaults; live values come from state.json) -------
DEFAULT_PARAMS = {
    "universe": ["SPY", "QQQ", "IWM", "EFA", "TLT", "IEF", "GLD"],
    "top_n": 2,
    "sma_days": 200,
    "mom_lookbacks": [21, 63, 126, 252],
    "rebalance": "weekly",          # weekly (first trading day of week) or monthly
    "max_invested_frac": 0.98,      # keep >=2% cash for rounding / fees
    "min_trade_usd": 100.0,         # ignore trades smaller than this (Alpaca min notional is $1)
    "drift_frac": 0.05,             # ignore rebalance drift smaller than 5% of equity
}

# Bounds the bot must respect when it adjusts its own parameters (see RULEBOOK.md section 6)
PARAM_BOUNDS = {
    "top_n": [1, 2, 3],
    "sma_days": [150, 175, 200, 225, 250],
    "rebalance": ["weekly", "monthly"],
    "drift_frac": [0.03, 0.05, 0.08, 0.10],
}


def gap_of(sym: str) -> float:
    return GAP_RISK.get(sym, DEFAULT_GAP)


def indicators(close: pd.DataFrame, params: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (momentum score, above-SMA boolean) frames aligned to close."""
    lbs = params["mom_lookbacks"]
    score = sum(close / close.shift(lb) - 1.0 for lb in lbs) / len(lbs)
    sma = close.rolling(params["sma_days"]).mean()
    above = close > sma
    return score, above


def pick_assets(score_row: pd.Series, above_row: pd.Series, params: dict) -> list[str]:
    elig = [s for s in score_row.index
            if pd.notna(score_row[s]) and score_row[s] > 0 and bool(above_row.get(s, False))]
    elig.sort(key=lambda s: score_row[s], reverse=True)
    return elig[: params["top_n"]]


def risk_budget_scale(weights: dict[str, float], equity: float, reserved: float = 0.0) -> float:
    """Scale factor k (0..1) so that sum(k * w_i * equity * gap_i) <= equity - sizing_floor.

    i.e. even if EVERY held position simultaneously suffers its assumed worst gap, equity stays
    at or above the sizing floor ($7,200)."""
    cushion = equity - FLOOR["sizing_floor"] - reserved   # reserved = worst-case loss of other sleeves
    if cushion <= 0:
        return 0.0
    worst_loss = sum(w * equity * gap_of(s) for s, w in weights.items())
    if worst_loss <= 0:
        return 1.0
    return min(1.0, cushion / worst_loss)


def is_rebalance_day(dates: pd.DatetimeIndex, i: int, mode: str) -> bool:
    """True if dates[i] is the first trading day of a new week/month vs dates[i-1]."""
    if i == 0:
        return True
    d, p = dates[i], dates[i - 1]
    if mode == "monthly":
        return d.month != p.month
    return d.isocalendar()[1] != p.isocalendar()[1] or (d - p).days > 6


def target_weights(held: list[str], score_row, above_row, rebalance_today: bool,
                   params: dict, equity: float, mode: str, reserved: float = 0.0) -> tuple[dict[str, float], list[str]]:
    """Core decision. Returns (target weights as fraction of equity, reasons).

    held: symbols currently held. mode: NORMAL / DEFENSIVE / HALT."""
    reasons = []
    if mode == "HALT":
        return {}, ["HALT: liquidate all positions"]
    if rebalance_today:
        picks = pick_assets(score_row, above_row, params)
        reasons.append(f"rebalance day: picks={picks or 'none (all cash)'}")
    else:
        # keep current holdings unless trend broke
        picks = []
        for s in held:
            if bool(above_row.get(s, False)):
                picks.append(s)
            else:
                reasons.append(f"trend exit: {s} closed below its {params['sma_days']}-day average")
    if not picks:
        return {}, reasons
    w = params["max_invested_frac"] / max(len(picks), params["top_n"]) if rebalance_today \
        else params["max_invested_frac"] / params["top_n"]
    weights = {s: w for s in picks}
    k = risk_budget_scale(weights, equity, reserved)
    if k < 1.0:
        reasons.append(f"floor risk budget: exposure scaled to {k:.0%} of plan "
                       f"(cushion ${equity - FLOOR['sizing_floor']:.2f} over ${FLOOR['sizing_floor']:.0f})")
    weights = {s: v * k for s, v in weights.items()}
    return weights, reasons


def account_mode(equity: float, halted: bool) -> str:
    if halted or equity <= FLOOR["halt_level"]:
        return "HALT"
    if equity < FLOOR["defensive_level"]:
        return "DEFENSIVE"
    return "NORMAL"


def plan_orders(targets_usd: dict[str, float], current_usd: dict[str, float], equity: float,
                mode: str, params: dict, rebalance_today: bool, reserved: float = 0.0) -> list[dict]:
    """Convert target dollar amounts into orders. Sells first, then buys.

    Rules: drop trades < min_trade_usd; on non-rebalance days only SELL (trend exits / risk trims);
    in DEFENSIVE mode never buy; full exits are expressed as 'close_all' so fractional dust is cleared."""
    orders = []
    # If the CURRENT book could breach the sizing floor on a worst-case gap, trims are mandatory
    worst_now = sum(v * gap_of(s) for s, v in current_usd.items())
    over_budget = worst_now > max(0.0, equity - FLOOR["sizing_floor"] - reserved) + 0.01
    syms = sorted(set(targets_usd) | set(current_usd))
    for s in syms:
        tgt = targets_usd.get(s, 0.0)
        cur = current_usd.get(s, 0.0)
        delta = tgt - cur
        if tgt <= 0 and cur > 0:
            orders.append({"symbol": s, "side": "sell", "close_all": True, "notional": round(cur, 2)})
            continue
        if abs(delta) < params["min_trade_usd"] and not (over_budget and delta < 0):
            continue
        if delta < 0:
            # trims: always allowed when over the risk budget; drift trims only on rebalance days
            if over_budget or rebalance_today or mode != "NORMAL" or cur - tgt > params["drift_frac"] * equity:
                orders.append({"symbol": s, "side": "sell", "close_all": False,
                               "notional": round(-delta, 2)})
        else:
            if mode != "NORMAL" or not rebalance_today:
                continue
            if cur > 0 and delta < params["drift_frac"] * equity:
                continue
            orders.append({"symbol": s, "side": "buy", "close_all": False,
                           "notional": math.floor(delta * 100) / 100})
    orders.sort(key=lambda o: 0 if o["side"] == "sell" else 1)
    return orders

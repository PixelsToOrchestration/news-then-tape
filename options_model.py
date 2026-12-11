"""Shared option pricing pieces for the options research and the options sleeve.

Black-Scholes (European; fine for the short-dated, OTM, no-dividend-date spreads we trade, and we always
close before expiry day's last hour) + a volatility model calibrated on Alpaca's live option snapshot of
Dec 8, 2026 (see options_research_results.md, "Model calibration"):
  ATM IV (short-dated):  SPY = 0.88 x VIX9D (VIX before 2011)
                         QQQ = 0.94 x VXN x (VIX9D / VIX)
                         IWM = 1.31 x SPY ATM IV
  Skew, standardized moneyness m = ln(K/S) / (IV_atm * sqrt(T)):
       puts side (m<0): IV = IV_atm * (1 + 0.22 * |m|)       (20-delta put ~ 1.23x ATM, 10-delta ~ 1.36x)
       calls side (m>0): IV = IV_atm * max(0.70, 1 - 0.15 * m)  (20-delta call ~ 0.89x ATM)
Bid-ask width per leg (median of the live chain by option price):
       SPY/QQQ: w = min(0.01 + 0.025 * price, 0.12);  IWM: w = min(0.02 + 0.03 * price, 0.15)
"""
from __future__ import annotations
import math

R = 0.04


def ncdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs(S, K, T, sig, kind):
    if T <= 1e-6 or sig <= 0:
        return max(0.0, S - K) if kind == "C" else max(0.0, K - S)
    d1 = (math.log(S / K) + (R + 0.5 * sig * sig) * T) / (sig * math.sqrt(T))
    d2 = d1 - sig * math.sqrt(T)
    if kind == "C":
        return S * ncdf(d1) - K * math.exp(-R * T) * ncdf(d2)
    return K * math.exp(-R * T) * ncdf(-d2) - S * ncdf(-d1)


def delta(S, K, T, sig, kind):
    if T <= 1e-6:
        return (1.0 if S > K else 0.0) if kind == "C" else (-1.0 if S < K else 0.0)
    d1 = (math.log(S / K) + (R + 0.5 * sig * sig) * T) / (sig * math.sqrt(T))
    return ncdf(d1) if kind == "C" else ncdf(d1) - 1


def skew_iv(S, K, T, atm):
    if T <= 1e-6:
        return atm
    m = math.log(K / S) / (atm * math.sqrt(T))
    return atm * (1 + 0.22 * -m) if m < 0 else atm * max(0.70, 1 - 0.15 * m)


def price(S, K, T, atm, kind):
    return bs(S, K, T, skew_iv(S, K, T, atm), kind)


def strike_for_delta(S, T, atm, kind, target, step=1.0):
    """Strike (on a `step` grid) whose |delta| is closest to target."""
    best, bk = 9, None
    k0 = round(S / step) * step
    for i in range(0, 400):
        K = k0 - i * step if kind == "P" else k0 + i * step
        d = abs(delta(S, K, T, skew_iv(S, K, T, atm), kind))
        if abs(d - target) < best:
            best, bk = abs(d - target), K
        if d < target - 0.05:
            break
    return bk


def leg_width(price_, underlying):
    if underlying == "IWM":
        return min(0.02 + 0.03 * price_, 0.15)
    return min(0.01 + 0.025 * price_, 0.12)

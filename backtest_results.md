# Backtest results

Data: Yahoo Finance adjusted daily OHLC, 2005-01-03 to 2026-12-04 (trading starts after a 252-day warm-up). Start $1,000. Slippage 5 bps/side. No commissions.

Params: {"universe": ["SPY", "QQQ", "IWM", "EFA", "TLT", "IEF", "GLD"], "top_n": 2, "sma_days": 200, "mom_lookbacks": [21, 63, 126, 252], "rebalance": "weekly"} 

## Strategy (with floor rules) vs buy-and-hold SPY

### Full period (2006-01-04 to 2026-12-04)
- Desk: final $6738.41 | CAGR 9.6% | maxDD -18.4% | worst day -5.6% (2026-01-30) | vol 13.9% | Sharpe~0.73 | min equity $990.29 | trades 894 | days NORMAL/DEFENSIVE/HALT 5263/0/0 | lowest mark (open or close) $990.29 | below $750: False | below $700: False | halted: False
- SPY buy&hold: final $8345.71 | CAGR 10.7% | maxDD -55.2% | worst day -10.9% (2020-03-16) | vol 19.2% | Sharpe~0.62 | min equity $568.06 | below $750: True | below $700: True

### 2015 to now (2015-01-02 to 2026-12-04)
- Desk: final $2651.10 | CAGR 8.5% | maxDD -18.5% | worst day -5.6% (2026-01-30) | vol 13.4% | Sharpe~0.68 | min equity $878.30 | trades 501 | days NORMAL/DEFENSIVE/HALT 2999/0/0 | lowest mark (open or close) $878.30 | below $750: False | below $700: False | halted: False
- SPY buy&hold: final $4299.21 | CAGR 13.0% | maxDD -33.7% | worst day -10.9% (2020-03-16) | vol 17.6% | Sharpe~0.78 | min equity $908.05 | below $750: False | below $700: False

### 2020 only (2020-01-02 to 2020-12-31)
- Desk: final $1166.90 | CAGR 16.8% | maxDD -18.2% | worst day -4.6% (2020-03-17) | vol 19.2% | Sharpe~0.90 | min equity $872.12 | trades 65 | days NORMAL/DEFENSIVE/HALT 253/0/0 | lowest mark (open or close) $872.12 | below $750: False | below $700: False | halted: False
- SPY buy&hold: final $1171.77 | CAGR 17.2% | maxDD -33.7% | worst day -10.9% (2020-03-16) | vol 33.4% | Sharpe~0.64 | min equity $689.96 | below $750: True | below $700: True

### 2022 only (2022-01-03 to 2022-12-30)
- Desk: final $910.12 | CAGR -9.1% | maxDD -10.0% | worst day -2.1% (2022-01-05) | vol 6.6% | Sharpe~-1.39 | min equity $903.57 | trades 40 | days NORMAL/DEFENSIVE/HALT 251/0/0 | lowest mark (open or close) $903.57 | below $750: False | below $700: False | halted: False
- SPY buy&hold: final $813.13 | CAGR -18.9% | maxDD -24.5% | worst day -4.3% (2022-09-13) | vol 24.2% | Sharpe~-0.74 | min equity $754.66 | below $750: False | below $700: False

### 2008 only (2008-01-02 to 2008-12-31)
- Desk: final $1164.56 | CAGR 16.5% | maxDD -12.8% | worst day -2.4% (2008-09-19) | vol 13.8% | Sharpe~1.17 | min equity $956.60 | trades 45 | days NORMAL/DEFENSIVE/HALT 253/0/0 | lowest mark (open or close) $954.71 | below $750: False | below $700: False | halted: False
- SPY buy&hold: final $637.31 | CAGR -36.4% | maxDD -47.1% | worst day -9.8% (2008-10-15) | vol 41.3% | Sharpe~-0.88 | min equity $528.57 | below $750: True | below $700: True

## Calendar-year returns (desk restarted at $1,000 each Jan 1 vs SPY)

| Year | Desk | Desk maxDD | Desk w/o floor budget | SPY | SPY maxDD | SPY low (from $1,000) | Desk trades | Desk halted |
|---|---|---|---|---|---|---|---|---|
| 2008 | +16.5% | -12.8% | +16.6% | -36.3% | -47.1% | $528.57 | 45 | False |
| 2009 | +1.7% | -11.9% | +3.3% | +22.6% | -27.1% | $732.31 | 90 | False |
| 2010 | +4.4% | -16.4% | +8.7% | +13.1% | -15.7% | $909.36 | 89 | False |
| 2011 | +1.4% | -11.1% | +1.3% | +0.8% | -18.6% | $877.40 | 62 | False |
| 2012 | +4.0% | -7.3% | +4.6% | +14.1% | -9.7% | $999.50 | 77 | False |
| 2013 | +27.8% | -5.0% | +28.7% | +28.9% | -5.6% | $996.01 | 37 | False |
| 2014 | +10.2% | -5.7% | +11.7% | +14.5% | -7.3% | $951.69 | 52 | False |
| 2015 | -9.9% | -12.8% | -11.3% | +1.2% | -11.9% | $919.66 | 77 | False |
| 2016 | +8.6% | -8.7% | +8.6% | +13.5% | -9.2% | $909.21 | 57 | False |
| 2017 | +13.9% | -3.2% | +15.5% | +20.7% | -2.6% | $999.50 | 35 | False |
| 2018 | +0.8% | -11.1% | +3.8% | -5.3% | -19.3% | $888.02 | 78 | False |
| 2019 | +2.6% | -7.1% | +3.1% | +31.0% | -6.6% | $975.65 | 59 | False |
| 2020 | +16.7% | -18.2% | +18.1% | +17.2% | -33.7% | $689.96 | 65 | False |
| 2021 | +13.4% | -7.2% | +15.5% | +30.4% | -5.1% | $999.50 | 61 | False |
| 2022 | -9.0% | -10.0% | -10.9% | -18.7% | -24.5% | $754.66 | 40 | False |
| 2023 | +18.9% | -8.9% | +18.8% | +26.6% | -10.0% | $995.72 | 57 | False |
| 2024 | +13.2% | -10.3% | +13.9% | +25.5% | -8.4% | $988.14 | 52 | False |
| 2025 | +21.6% | -10.5% | +21.3% | +17.9% | -18.8% | $851.34 | 36 | False |
| 2026 | +5.3% | -12.6% | +5.6% | +7.4% | -11.5% | $927.12 | 30 | False |

Years where a fresh $1,000 start would have hit the $750 halt: 0 of 19

## What the floor costs: same strategy without the floor risk budget

- No-floor version, full period: final $6738.53 | CAGR 9.6% | maxDD -18.4% | worst day -5.6% (2026-01-30) | vol 13.9% | Sharpe~0.73 | min equity $990.29 | trades 894

## Synthetic gap stress test of the floor risk budget

Fully deploy the plan at a given equity, then apply EVERY held asset's assumed worst gap at once.

| Equity before | Holdings (plan) | Exposure after budget | Equity after worst-case gap |
|---|---|---|---|
| $1000.00 | QQQ+IWM | $800.00 | $720.00 |
| $1000.00 | SPY+GLD | $980.00 | $755.00 |
| $1000.00 | TLT+IEF | $980.00 | $887.30 |
| $950.00 | QQQ+IWM | $657.14 | $720.00 |
| $950.00 | SPY+GLD | $920.00 | $720.00 |
| $950.00 | TLT+IEF | $931.00 | $842.93 |
| $900.00 | QQQ+IWM | $514.29 | $720.00 |
| $900.00 | SPY+GLD | $720.00 | $720.00 |
| $900.00 | TLT+IEF | $882.00 | $798.57 |
| $850.00 | QQQ+IWM | $371.43 | $720.00 |
| $850.00 | SPY+GLD | $520.00 | $720.00 |
| $850.00 | TLT+IEF | $833.00 | $754.21 |
| $800.10 | QQQ+IWM | $228.86 | $720.00 |
| $800.10 | SPY+GLD | $320.40 | $720.00 |
| $800.10 | TLT+IEF | $696.52 | $720.00 |

## Sensitivity (full period, with floor) - is the edge robust or a lucky parameter?

| top_n | sma | rebalance | CAGR | maxDD | min equity | trades |
|---|---|---|---|---|---|---|
| 1 | 150 | weekly | 10.6% | -26.8% | $1000.00 | 442 |
| 1 | 150 | monthly | 9.5% | -26.2% | $945.00 | 219 |
| 1 | 200 | weekly | 10.2% | -29.3% | $1000.00 | 410 |
| 1 | 200 | monthly | 10.9% | -30.8% | $946.56 | 192 |
| 1 | 250 | weekly | 9.3% | -31.5% | $1000.00 | 409 |
| 1 | 250 | monthly | 10.4% | -30.0% | $946.56 | 193 |
| 2 | 150 | weekly | 9.2% | -18.7% | $991.23 | 925 |
| 2 | 150 | monthly | 7.7% | -20.4% | $929.80 | 471 |
| 2 | 200 | weekly | 9.6% | -18.4% | $990.29 | 894 |
| 2 | 200 | monthly | 9.2% | -22.1% | $942.33 | 439 |
| 2 | 250 | weekly | 8.5% | -20.4% | $990.29 | 885 |
| 2 | 250 | monthly | 9.1% | -25.1% | $942.33 | 417 |
| 3 | 150 | weekly | 7.9% | -16.9% | $992.87 | 1167 |
| 3 | 150 | monthly | 8.1% | -15.3% | $954.34 | 586 |
| 3 | 200 | weekly | 8.1% | -19.2% | $992.87 | 1096 |
| 3 | 200 | monthly | 9.2% | -17.0% | $965.68 | 535 |
| 3 | 250 | weekly | 7.3% | -20.0% | $992.87 | 1061 |
| 3 | 250 | monthly | 9.3% | -18.5% | $957.23 | 493 |

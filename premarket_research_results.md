# Premarket gap research (Alpaca SIP 5-min bars incl. extended hours)

Data: 118 symbols (S&P 100 + sector ETFs + SPY/QQQ/IWM/DIA), 2023-01-04 to 2026-12-04, 115,054 symbol-days. Costs 5 bps/side (premarket entries 10 bps/side). Today's index members (survivorship bias). Per-trade returns; MDD is of an equal-weight daily portfolio of all signals that day. t = mean/sd*sqrt(n). In-sample 2023-24, out-of-sample 2025-26.

## 1. Open-to-close after a gap (A0 = buy the open, sell the close; a negative number = gaps FADE)

| setup / segment | n | win | avg/trade | t | MDD | yrs>0 | avg by year (%) |
|---|---|---|---|---|---|---|---|
| gap up 1%-2% (A0 long) | 7476 | 48% | -0.07% | -3.3 | -52% | 1/4 | 23:+0.03 24:-0.14 25:-0.07 26:-0.09 |
| gap down 1%-2% (A0 long) | 6558 | 51% | +0.02% | +1.0 | -73% | 3/4 | 23:+0.11 24:-0.26 25:+0.16 26:+0.00 |
| gap up 2%-4% (A0 long) | 2282 | 46% | -0.25% | -4.7 | -70% | 1/4 | 23:+0.11 24:-0.38 25:-0.70 26:-0.04 |
| gap down 2%-4% (A0 long) | 2068 | 53% | +0.08% | +1.3 | -51% | 3/4 | 23:+0.17 24:-0.17 25:+0.15 26:+0.10 |
| gap up 4%-8% (A0 long) | 570 | 44% | -0.52% | -4.0 | -76% | 0/4 | 23:-0.29 24:-0.08 25:-1.39 26:-0.15 |
| gap down 4%-8% (A0 long) | 582 | 51% | +0.15% | +1.1 | -51% | 3/4 | 23:-0.14 24:+0.26 25:+0.11 26:+0.27 |
| gap up 8%-100% (A0 long) | 162 | 44% | -0.47% | -1.4 | -40% | 1/4 | 23:-1.69 24:+1.06 25:-1.55 26:-0.17 |
| gap down 8%-100% (A0 long) | 144 | 53% | +1.02% | +2.3 | -29% | 4/4 | 23:+5.04 24:+0.72 25:+0.07 26:+0.10 |

## 2. Premarket -> open drift (P: buy at the 9:25 premarket price, sell the 9:30 open)

| setup / segment | n | win | avg/trade | t | MDD | yrs>0 | avg by year (%) |
|---|---|---|---|---|---|---|---|
| premarket gap up >= 1% | 9428 | 8% | -0.24% | -98.9 | -92% | 0/4 | 23:-0.25 24:-0.25 25:-0.26 26:-0.23 |
| premarket gap down >= 1% | 8653 | 23% | -0.11% | -28.6 | -56% | 0/4 | 23:-0.11 24:-0.10 25:-0.10 26:-0.12 |
| premarket gap up >= 2% | 2932 | 8% | -0.25% | -51.2 | -84% | 0/4 | 23:-0.27 24:-0.25 25:-0.25 26:-0.24 |
| premarket gap down >= 2% | 2824 | 24% | -0.09% | -11.2 | -44% | 0/4 | 23:-0.06 24:-0.07 25:-0.09 26:-0.12 |
| premarket gap up >= 4% | 747 | 8% | -0.27% | -23.6 | -62% | 0/4 | 23:-0.29 24:-0.26 25:-0.29 26:-0.25 |
| premarket gap down >= 4% | 737 | 26% | -0.07% | -5.6 | -21% | 0/4 | 23:-0.03 24:-0.05 25:-0.07 26:-0.12 |

## 3. Long setups, all gaps >= 1%

| setup / segment | n | win | avg/trade | t | MDD | yrs>0 | avg by year (%) |
|---|---|---|---|---|---|---|---|
| A gap-and-go (green 1st bar, stop 1st-bar low) | 5200 | 33% | -0.05% | -2.2 | -32% | 1/4 | 23:+0.04 24:-0.05 25:-0.12 26:-0.05 |
|    same, 10 bps/side | 5200 | 31% | -0.15% | -7.0 | -61% | 0/4 | 23:-0.06 24:-0.15 25:-0.22 26:-0.15 |
| A0 gap-up: buy open, hold to close | 10490 | 47% | -0.14% | -6.6 | -70% | 1/4 | 23:+0.01 24:-0.16 25:-0.34 26:-0.08 |
|    same, 10 bps/side | 10490 | 45% | -0.24% | -11.4 | -87% | 0/4 | 23:-0.09 24:-0.26 25:-0.44 26:-0.18 |
| B ORB-15 up after gap up (stop OR low, 2R) | 5330 | 44% | -0.10% | -5.3 | -60% | 0/4 | 23:-0.04 24:-0.01 25:-0.24 26:-0.10 |
|    same, 10 bps/side | 5330 | 41% | -0.20% | -10.5 | -81% | 0/4 | 23:-0.14 24:-0.11 25:-0.34 26:-0.20 |
| B ORB-30 up after gap up (stop OR low, 2R) | 4183 | 46% | -0.10% | -5.0 | -65% | 1/4 | 23:-0.06 24:+0.02 25:-0.26 26:-0.10 |
|    same, 10 bps/side | 4183 | 42% | -0.20% | -9.7 | -83% | 0/4 | 23:-0.16 24:-0.08 25:-0.36 26:-0.20 |
| C gap-down fill (target prev close) | 9352 | 54% | -0.00% | -0.1 | -72% | 2/4 | 23:+0.08 24:-0.12 25:-0.07 26:+0.05 |
|    same, 10 bps/side | 9352 | 52% | -0.10% | -5.4 | -86% | 0/4 | 23:-0.02 24:-0.22 25:-0.17 26:-0.05 |
| D gap-down ORB-30 reversal | 3922 | 48% | +0.02% | +1.0 | -62% | 1/4 | 23:-0.01 24:-0.20 25:+0.25 26:-0.05 |
|    same, 10 bps/side | 3922 | 44% | -0.08% | -3.1 | -80% | 1/4 | 23:-0.11 24:-0.30 25:+0.15 26:-0.15 |

## 4. Segments (5 bps/side): gap size, premarket relative volume, regime, stocks vs ETFs

| setup / segment | n | win | avg/trade | t | MDD | yrs>0 | avg by year (%) |
|---|---|---|---|---|---|---|---|
| A gap 1-2% | 3802 | 32% | -0.05% | -2.4 | -39% | 0/4 | 23:-0.00 24:-0.10 25:-0.05 26:-0.05 |
| A gap 2-4% | 1079 | 34% | -0.01% | -0.2 | -25% | 1/4 | 23:+0.29 24:-0.13 25:-0.17 26:-0.00 |
| A gap >=4% | 319 | 35% | -0.09% | -0.7 | -39% | 1/4 | 23:-0.27 24:+0.71 25:-0.53 26:-0.19 |
| A pre-rvol <1.5 | 3191 | 32% | -0.06% | -2.5 | -34% | 1/4 | 23:+0.01 24:-0.11 25:-0.11 26:-0.04 |
| A pre-rvol 1.5-3 | 942 | 33% | +0.01% | +0.1 | -24% | 3/4 | 23:+0.02 24:-0.14 25:+0.06 26:+0.05 |
| A pre-rvol >=3 (news-like) | 987 | 35% | -0.05% | -0.9 | -46% | 2/4 | 23:+0.12 24:+0.18 25:-0.33 26:-0.23 |
| A bull regime | 4495 | 33% | -0.03% | -1.5 | -33% | 1/4 | 23:+0.03 24:-0.05 25:-0.10 26:-0.03 |
| A bear regime | 705 | 29% | -0.12% | -2.0 | -8% | 1/3 | 23:+0.07 25:-0.16 26:-0.19 |
| A stocks | 4698 | 34% | -0.04% | -1.8 | -29% | 1/4 | 23:+0.05 24:-0.05 25:-0.11 26:-0.05 |
| A ETFs | 502 | 27% | -0.10% | -3.0 | -19% | 0/4 | 23:-0.08 24:-0.07 25:-0.17 26:-0.08 |
| A gap>=2% & pre-rvol>=3 | 532 | 39% | +0.02% | +0.2 | -28% | 2/4 | 23:+0.24 24:+0.33 25:-0.33 26:-0.18 |
| A0 gap 1-2% | 7476 | 48% | -0.07% | -3.3 | -52% | 1/4 | 23:+0.03 24:-0.14 25:-0.07 26:-0.09 |
| A0 gap 2-4% | 2282 | 46% | -0.25% | -4.7 | -70% | 1/4 | 23:+0.11 24:-0.38 25:-0.70 26:-0.04 |
| A0 gap >=4% | 732 | 44% | -0.51% | -4.0 | -78% | 1/4 | 23:-0.64 24:+0.23 25:-1.42 26:-0.16 |
| A0 pre-rvol <1.5 | 6417 | 47% | -0.15% | -6.2 | -46% | 0/4 | 23:-0.06 24:-0.19 25:-0.28 26:-0.10 |
| A0 pre-rvol 1.5-3 | 1871 | 48% | -0.08% | -1.5 | -50% | 1/4 | 23:-0.09 24:-0.07 25:-0.35 26:+0.06 |
| A0 pre-rvol >=3 (news-like) | 2040 | 46% | -0.20% | -3.7 | -83% | 1/4 | 23:+0.07 24:-0.16 25:-0.53 26:-0.19 |
| A0 bull regime | 8894 | 48% | -0.12% | -5.2 | -68% | 0/4 | 23:-0.04 24:-0.16 25:-0.26 26:-0.06 |
| A0 bear regime | 1596 | 46% | -0.27% | -4.6 | -12% | 1/3 | 23:+0.32 25:-0.51 26:-0.24 |
| A0 stocks | 9425 | 47% | -0.14% | -6.0 | -69% | 1/4 | 23:+0.00 24:-0.16 25:-0.32 26:-0.08 |
| A0 ETFs | 1065 | 49% | -0.17% | -3.9 | -43% | 1/4 | 23:+0.02 24:-0.18 25:-0.49 26:-0.06 |
| A0 gap>=2% & pre-rvol>=3 | 1151 | 47% | -0.26% | -3.1 | -83% | 0/4 | 23:-0.02 24:-0.19 25:-0.77 26:-0.10 |
| B15 gap 1-2% | 3876 | 44% | -0.07% | -3.6 | -58% | 0/4 | 23:-0.05 24:-0.05 25:-0.11 26:-0.07 |
| B15 gap 2-4% | 1131 | 43% | -0.19% | -3.8 | -50% | 1/4 | 23:-0.04 24:+0.00 25:-0.41 26:-0.21 |
| B15 gap >=4% | 323 | 47% | -0.15% | -1.3 | -38% | 2/4 | 23:+0.07 24:+0.38 25:-0.95 26:-0.01 |
| B15 pre-rvol <1.5 | 3370 | 43% | -0.11% | -4.9 | -60% | 0/4 | 23:-0.09 24:-0.04 25:-0.22 26:-0.09 |
| B15 pre-rvol 1.5-3 | 941 | 43% | -0.11% | -2.3 | -48% | 0/4 | 23:-0.16 24:-0.08 25:-0.27 26:-0.02 |
| B15 pre-rvol >=3 (news-like) | 917 | 47% | -0.11% | -2.0 | -61% | 1/4 | 23:-0.01 24:+0.13 25:-0.31 26:-0.26 |
| B15 bull regime | 4492 | 45% | -0.07% | -3.6 | -55% | 0/4 | 23:-0.08 24:-0.01 25:-0.12 26:-0.09 |
| B15 bear regime | 838 | 41% | -0.25% | -5.2 | -13% | 1/3 | 23:+0.17 25:-0.47 26:-0.16 |
| B15 stocks | 4690 | 45% | -0.10% | -4.5 | -59% | 0/4 | 23:-0.03 24:-0.01 25:-0.23 26:-0.10 |
| B15 ETFs | 640 | 40% | -0.13% | -4.3 | -39% | 0/4 | 23:-0.13 24:-0.01 25:-0.27 26:-0.12 |
| B15 gap>=2% & pre-rvol>=3 | 508 | 50% | -0.06% | -0.7 | -48% | 2/4 | 23:+0.10 24:+0.22 25:-0.37 26:-0.21 |
| B30 gap 1-2% | 3057 | 45% | -0.09% | -3.9 | -62% | 0/4 | 23:-0.09 24:-0.06 25:-0.12 26:-0.08 |
| B30 gap 2-4% | 870 | 45% | -0.17% | -3.1 | -39% | 1/4 | 23:-0.01 24:+0.21 25:-0.40 26:-0.25 |
| B30 gap >=4% | 256 | 50% | -0.11% | -0.9 | -35% | 3/4 | 23:+0.28 24:+0.31 25:-1.14 26:+0.16 |
| B30 pre-rvol <1.5 | 2603 | 45% | -0.13% | -5.0 | -58% | 0/4 | 23:-0.11 24:-0.05 25:-0.22 26:-0.11 |
| B30 pre-rvol 1.5-3 | 751 | 43% | -0.08% | -1.5 | -42% | 2/4 | 23:-0.11 24:+0.02 25:-0.33 26:+0.03 |
| B30 pre-rvol >=3 (news-like) | 730 | 48% | -0.09% | -1.6 | -44% | 2/4 | 23:+0.03 24:+0.17 25:-0.35 26:-0.23 |
| B30 bull regime | 3496 | 46% | -0.07% | -3.2 | -62% | 1/4 | 23:-0.08 24:+0.02 25:-0.17 26:-0.08 |
| B30 bear regime | 687 | 41% | -0.26% | -5.0 | -9% | 1/3 | 23:+0.04 25:-0.43 26:-0.21 |
| B30 stocks | 3657 | 46% | -0.10% | -4.3 | -64% | 1/4 | 23:-0.05 24:+0.01 25:-0.25 26:-0.10 |
| B30 ETFs | 526 | 43% | -0.13% | -3.7 | -34% | 1/4 | 23:-0.12 24:+0.03 25:-0.29 26:-0.10 |
| B30 gap>=2% & pre-rvol>=3 | 409 | 51% | -0.05% | -0.6 | -41% | 2/4 | 23:+0.17 24:+0.29 25:-0.50 26:-0.19 |
| C gap 1-2% | 6558 | 55% | -0.04% | -2.5 | -70% | 1/4 | 23:+0.03 24:-0.19 25:-0.05 26:-0.02 |
| C gap 2-4% | 2068 | 52% | +0.04% | +0.8 | -45% | 2/4 | 23:+0.10 24:-0.10 25:-0.14 26:+0.23 |
| C gap >=4% | 726 | 52% | +0.25% | +1.8 | -57% | 3/4 | 23:+0.91 24:+0.43 25:-0.01 26:+0.14 |
| C pre-rvol <1.5 | 5759 | 55% | +0.00% | +0.1 | -68% | 2/4 | 23:+0.14 24:-0.20 25:-0.08 26:+0.06 |
| C pre-rvol 1.5-3 | 1608 | 54% | -0.00% | -0.1 | -49% | 2/4 | 23:+0.10 24:-0.04 25:+0.07 26:-0.10 |
| C pre-rvol >=3 (news-like) | 1890 | 52% | -0.03% | -0.5 | -57% | 1/4 | 23:-0.16 24:-0.01 25:-0.13 26:+0.20 |
| C bull regime | 7960 | 54% | -0.01% | -0.5 | -71% | 2/4 | 23:+0.10 24:-0.12 25:-0.08 26:+0.02 |
| C bear regime | 1392 | 57% | +0.05% | +0.8 | -5% | 1/3 | 23:-0.07 25:-0.04 26:+0.41 |
| C stocks | 8430 | 54% | -0.00% | -0.2 | -72% | 2/4 | 23:+0.08 24:-0.11 25:-0.07 26:+0.05 |
| C ETFs | 922 | 52% | +0.02% | +0.4 | -27% | 2/4 | 23:+0.14 24:-0.15 25:-0.06 26:+0.10 |
| C gap>=2% & pre-rvol>=3 | 1160 | 50% | -0.02% | -0.3 | -62% | 2/4 | 23:-0.22 24:+0.11 25:-0.17 26:+0.24 |
| D gap 1-2% | 2775 | 46% | +0.01% | +0.3 | -52% | 2/4 | 23:+0.02 24:-0.24 25:+0.20 26:-0.04 |
| D gap 2-4% | 865 | 50% | +0.02% | +0.3 | -51% | 2/4 | 23:-0.15 24:-0.34 25:+0.28 26:+0.02 |
| D gap >=4% | 282 | 55% | +0.20% | +1.6 | -33% | 2/4 | 23:-0.10 24:+0.50 25:+0.56 26:-0.27 |
| D pre-rvol <1.5 | 2403 | 46% | -0.01% | -0.5 | -55% | 1/4 | 23:-0.06 24:-0.28 25:+0.21 26:-0.06 |
| D pre-rvol 1.5-3 | 724 | 50% | +0.10% | +1.7 | -27% | 2/4 | 23:-0.07 24:-0.19 25:+0.42 26:+0.08 |
| D pre-rvol >=3 (news-like) | 740 | 50% | +0.03% | +0.5 | -39% | 2/4 | 23:+0.01 24:-0.06 25:+0.23 26:-0.15 |
| D bull regime | 3218 | 45% | -0.11% | -5.0 | -61% | 0/4 | 23:-0.03 24:-0.20 25:-0.12 26:-0.13 |
| D bear regime | 704 | 61% | +0.66% | +7.9 | -7% | 3/3 | 23:+0.15 25:+0.82 26:+0.50 |
| D stocks | 3449 | 47% | +0.02% | +0.9 | -62% | 1/4 | 23:-0.00 24:-0.19 25:+0.25 26:-0.04 |
| D ETFs | 473 | 49% | +0.03% | +0.5 | -17% | 1/4 | 23:-0.05 24:-0.23 25:+0.30 26:-0.08 |
| D gap>=2% & pre-rvol>=3 | 436 | 52% | +0.03% | +0.4 | -40% | 2/4 | 23:-0.17 24:+0.04 25:+0.28 26:-0.25 |

## 5. In-sample (2023-24) vs out-of-sample (2025-26) for every setup x segment with IS t >= 2

| candidate | IS n | IS avg | IS t | OOS n | OOS avg | OOS t | verdict |
|---|---|---|---|---|---|---|---|
| A gap>=2%&rvol>=3 | 264 | +0.29% | +2.4 | 268 | -0.24% | -2.0 | fails out of sample |
| A0 bear | 295 | +0.32% | +3.3 | 1301 | -0.41% | -6.0 | fails out of sample |
| B30 gap>=2%&rvol>=3 | 201 | +0.23% | +2.0 | 208 | -0.32% | -2.7 | fails out of sample |
| C gap>=4% | 242 | +0.64% | +2.5 | 484 | +0.06% | +0.4 | fails out of sample |

## 6. Robustness check on the one eye-catching row (D gap-down ORB reversal in a bear regime: +0.66%/trade, t +7.9)

`premarket_robustness.py`. The 704 trades fall on only **58 distinct days** (many stocks signal on the same panic-rebound day, so they're not independent). Measured per day, the average is **+0.05%/day with t 0.3** and only 47% of days are green. Over half the profit is April 2025 (tariff crash, 292 trades). A sleeve that can take only 1 to 2 trades a day earns **+0.01%/trade (t 0.1)**. In bull regimes the same setup loses (−0.14%/day, t −3.2). **No edge.**

## Conclusion

No premarket or opening setup has a tradable edge after costs on S&P 100 stocks and sector ETFs, 2023 to 2026:
- **Gaps up fade, they don't "go".** Buying the open after a gap up loses money on average, and more so the bigger the gap (−0.07% at 1 to 2%, −0.25% at 2 to 4%, −0.5% at 4%+). Gap-and-go and opening-range breakouts on gap-ups are negative in every year after costs, for stocks and ETFs, at any premarket volume.
- **Buying in premarket to sell at the open** loses about 0.1 to 0.25% a trade to the extended-hours spread (8 to 26% win rate). The open price usually moves *back* toward the prior close.
- **Gap-down fills and reversals** are about break-even before extra slippage and negative at 10 bps/side.
- Every segment that looked good in 2023 to 2024 (t ≥ 2) failed in 2025 to 2026 (section 5).

The one useful finding is defensive: a big gap up on news is **not** a reason to chase at the open. That is consistent with the catalyst sleeve, which waits for 15 minutes of confirmation, rejects gaps over 10%, and holds for days (its edge comes from multi-day drift, not the opening move).

**Side check for the catalyst sleeve** (it buys at about 10:00 ET; its backtest bought at the close). On gap-up days of 3 to 10% that held their open at 10:00 (716 cases), the average 10:00→close move was **−0.33%** but the median was −0.03%. The by-year figures were 2023 +0.13%, 2024 +0.26%, 2025 −1.43% and 2026 +0.12%, and the day-clustered t is 0.5. Not significant, so no change. If live catalyst results lag the backtest, try moving entries to the last half hour.

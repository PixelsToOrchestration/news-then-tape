# Intraday strategy research (5-min / 15-min bars, long-only, flat by 15:55 ET)

Data: Alpaca SIP 5-min regular-session bars, 25 symbols (SPY, QQQ, IWM, DIA, XLK, XLF, XLE, XLV, XLI, XLY, XLP, XLU, XLB, XLRE, XLC, SMH, AAPL, MSFT, NVDA, AMZN, GOOGL, META, TSLA, AVGO, JPM), 2018-01-03 to 2026-12-04. In-sample 2018-01 to 2025-11 (1989 days); **out-of-sample = last 12 months, 2025-12-01 to 2026-12-04 (255 days), not used for any choice**. Costs per side: ETFs 3 bps, stocks 5 bps (doubled in the stress column). Fill at the next bar open after a signal; stops fill at the stop or worse. Returns are per trade on the position's notional. MDD = max drawdown of a daily equal-weight portfolio of that day's trades (full allocation). day-t = t-stat of daily mean P&L (trades on the same day are not independent).

Variants tried: 12 (all listed; parameters are textbook defaults, none tuned).

## 1. All symbols

| strategy | period | trades | trades/day | win | avg net/trade | PF | MDD | day-t | avg at 2x costs | avg gross (0 cost) |
|---|---|---|---|---|---|---|---|---|---|---|
| S2b EMA9/21 cross 5m | IS | 38893 | 19.55 | 27% | -0.069% | 0.68 | -77% | -10.9 | -0.142% | +0.005% |
| S2b EMA9/21 cross 5m | OOS | 4719 | 18.51 | 25% | -0.098% | 0.54 | -23% | -8.4 | -0.172% | -0.023% |
| S3 ORB-30 ETFs (no filter) | IS | 17191 | 8.64 | 46% | -0.028% | 0.91 | -85% | -7.6 | -0.088% | +0.032% |
| S3 ORB-30 ETFs (no filter) | OOS | 2095 | 8.22 | 43% | -0.087% | 0.71 | -28% | -4.9 | -0.147% | -0.027% |
| S3c ORB-30 on bar close (live-executable) | IS | 22836 | 11.48 | 47% | -0.040% | 0.89 | -93% | -8.3 | -0.113% | +0.033% |
| S3c ORB-30 on bar close (live-executable) | OOS | 2698 | 10.58 | 45% | -0.079% | 0.77 | -31% | -4.1 | -0.153% | -0.006% |
| S6 first 5-min bar green -> long to close | IS | 24241 | 12.19 | 27% | -0.046% | 0.87 | -65% | -4.1 | -0.120% | +0.029% |
| S6 first 5-min bar green -> long to close | OOS | 3091 | 12.12 | 31% | -0.049% | 0.86 | -15% | -2.0 | -0.122% | +0.025% |
| S5 last-half-hour momentum (r1>0) | IS | 26527 | 13.34 | 36% | -0.082% | 0.46 | -82% | -14.2 | -0.156% | -0.008% |
| S5 last-half-hour momentum (r1>0) | OOS | 3359 | 13.17 | 35% | -0.076% | 0.43 | -17% | -7.1 | -0.150% | -0.002% |
| S5b last-half-hour, r1>0 & 15:00-15:30 up | IS | 12992 | 6.53 | 35% | -0.079% | 0.48 | -76% | -12.3 | -0.153% | -0.004% |
| S5b last-half-hour, r1>0 & 15:00-15:30 up | OOS | 1632 | 6.40 | 33% | -0.093% | 0.36 | -19% | -7.5 | -0.167% | -0.019% |
| S1 VWAP pullback 5m | IS | 14018 | 7.05 | 33% | -0.065% | 0.63 | -74% | -14.4 | -0.139% | +0.010% |
| S1 VWAP pullback 5m | OOS | 1715 | 6.73 | 33% | -0.075% | 0.55 | -17% | -7.0 | -0.149% | -0.000% |
| S2 EMA9/21 cross 15m | IS | 11876 | 5.97 | 40% | -0.035% | 0.87 | -86% | -9.1 | -0.109% | +0.039% |
| S2 EMA9/21 cross 15m | OOS | 1382 | 5.42 | 35% | -0.103% | 0.62 | -29% | -6.0 | -0.177% | -0.028% |
| S3b ORB-30 ETFs, SMA50 up & |gap|<1% | IS | 9602 | 4.83 | 44% | -0.053% | 0.78 | -75% | -7.4 | -0.113% | +0.007% |
| S3b ORB-30 ETFs, SMA50 up & |gap|<1% | OOS | 1104 | 4.33 | 42% | -0.095% | 0.65 | -27% | -5.0 | -0.155% | -0.035% |
| S1b VWAP pullback 5m +daily SMA50 up | IS | 8947 | 4.50 | 33% | -0.075% | 0.53 | -71% | -13.8 | -0.150% | -0.001% |
| S1b VWAP pullback 5m +daily SMA50 up | OOS | 981 | 3.85 | 33% | -0.073% | 0.53 | -15% | -5.8 | -0.144% | -0.001% |
| S4 RSI2<5 5m (daily SMA200 up) | IS | 57020 | 28.67 | 45% | -0.071% | 0.46 | -61% | -19.5 | -0.145% | +0.003% |
| S4 RSI2<5 5m (daily SMA200 up) | OOS | 8792 | 34.48 | 46% | -0.071% | 0.45 | -15% | -11.8 | -0.144% | +0.001% |
| S4b RSI2<5 15m (daily SMA200 up) | IS | 21677 | 10.90 | 52% | -0.080% | 0.64 | -17% | -1.1 | -0.155% | -0.006% |
| S4b RSI2<5 15m (daily SMA200 up) | OOS | 3317 | 13.01 | 51% | -0.093% | 0.58 | -14% | -4.4 | -0.166% | -0.021% |

## 2. ETFs only vs megacap stocks only

| strategy | period | trades | trades/day | win | avg net/trade | PF | MDD | day-t | avg at 2x costs | avg gross (0 cost) |
|---|---|---|---|---|---|---|---|---|---|---|
| S2b EMA9/21 cross 5m [ETF] | IS | 25316 | 12.73 | 27% | -0.054% | 0.70 | -66% | -8.8 | -0.114% | +0.006% |
| S2b EMA9/21 cross 5m [ETF] | OOS | 2972 | 11.65 | 25% | -0.072% | 0.57 | -18% | -6.9 | -0.132% | -0.012% |
| S3 ORB-30 ETFs (no filter) [ETF] | IS | 17191 | 8.64 | 46% | -0.028% | 0.91 | -85% | -7.6 | -0.088% | +0.032% |
| S3 ORB-30 ETFs (no filter) [ETF] | OOS | 2095 | 8.22 | 43% | -0.087% | 0.71 | -28% | -4.9 | -0.147% | -0.027% |
| S3c ORB-30 on bar close (live-executable) [ETF] | IS | 15151 | 7.62 | 47% | -0.035% | 0.88 | -84% | -7.2 | -0.095% | +0.025% |
| S3c ORB-30 on bar close (live-executable) [ETF] | OOS | 1805 | 7.08 | 44% | -0.081% | 0.72 | -30% | -4.9 | -0.141% | -0.021% |
| S6 first 5-min bar green -> long to close [ETF] | IS | 15443 | 7.76 | 26% | -0.043% | 0.83 | -59% | -4.1 | -0.103% | +0.017% |
| S6 first 5-min bar green -> long to close [ETF] | OOS | 2030 | 7.96 | 30% | -0.059% | 0.78 | -15% | -2.8 | -0.119% | +0.001% |
| S5 last-half-hour momentum (r1>0) [ETF] | IS | 16956 | 8.52 | 36% | -0.069% | 0.46 | -73% | -12.5 | -0.129% | -0.009% |
| S5 last-half-hour momentum (r1>0) [ETF] | OOS | 2184 | 8.56 | 35% | -0.061% | 0.43 | -14% | -6.5 | -0.121% | -0.001% |
| S5b last-half-hour, r1>0 & 15:00-15:30 up [ETF] | IS | 8280 | 4.16 | 35% | -0.067% | 0.47 | -64% | -11.6 | -0.127% | -0.007% |
| S5b last-half-hour, r1>0 & 15:00-15:30 up [ETF] | OOS | 1055 | 4.14 | 32% | -0.073% | 0.34 | -14% | -6.7 | -0.133% | -0.013% |
| S1 VWAP pullback 5m [ETF] | IS | 8954 | 4.50 | 34% | -0.050% | 0.64 | -61% | -11.3 | -0.110% | +0.010% |
| S1 VWAP pullback 5m [ETF] | OOS | 1089 | 4.27 | 32% | -0.065% | 0.52 | -12% | -5.2 | -0.125% | -0.005% |
| S2 EMA9/21 cross 15m [ETF] | IS | 7731 | 3.89 | 40% | -0.026% | 0.88 | -75% | -7.7 | -0.086% | +0.034% |
| S2 EMA9/21 cross 15m [ETF] | OOS | 884 | 3.47 | 35% | -0.095% | 0.56 | -22% | -6.0 | -0.155% | -0.035% |
| S3b ORB-30 ETFs, SMA50 up & |gap|<1% [ETF] | IS | 9602 | 4.83 | 44% | -0.053% | 0.78 | -75% | -7.4 | -0.113% | +0.007% |
| S3b ORB-30 ETFs, SMA50 up & |gap|<1% [ETF] | OOS | 1104 | 4.33 | 42% | -0.095% | 0.65 | -27% | -5.0 | -0.155% | -0.035% |
| S1b VWAP pullback 5m +daily SMA50 up [ETF] | IS | 5749 | 2.89 | 33% | -0.063% | 0.50 | -58% | -12.3 | -0.123% | -0.003% |
| S1b VWAP pullback 5m +daily SMA50 up [ETF] | OOS | 699 | 2.74 | 32% | -0.067% | 0.50 | -13% | -4.9 | -0.127% | -0.007% |
| S4 RSI2<5 5m (daily SMA200 up) [ETF] | IS | 36762 | 18.48 | 45% | -0.059% | 0.43 | -55% | -19.6 | -0.119% | +0.001% |
| S4 RSI2<5 5m (daily SMA200 up) [ETF] | OOS | 6021 | 23.61 | 46% | -0.059% | 0.46 | -12% | -9.7 | -0.119% | +0.001% |
| S4b RSI2<5 15m (daily SMA200 up) [ETF] | IS | 13901 | 6.99 | 52% | -0.070% | 0.61 | -18% | -1.7 | -0.130% | -0.010% |
| S4b RSI2<5 15m (daily SMA200 up) [ETF] | OOS | 2268 | 8.89 | 51% | -0.068% | 0.62 | -10% | -3.5 | -0.128% | -0.008% |
| S3c ORB-30 on bar close (live-executable) [stock] | IS | 7685 | 3.86 | 47% | -0.050% | 0.90 | -95% | -6.6 | -0.150% | +0.050% |
| S3c ORB-30 on bar close (live-executable) [stock] | OOS | 893 | 3.50 | 46% | -0.076% | 0.83 | -37% | -2.8 | -0.176% | +0.024% |
| S6 first 5-min bar green -> long to close [stock] | IS | 8798 | 4.42 | 30% | -0.051% | 0.90 | -74% | -3.2 | -0.151% | +0.049% |
| S6 first 5-min bar green -> long to close [stock] | OOS | 1061 | 4.16 | 35% | -0.029% | 0.94 | -12% | -0.5 | -0.129% | +0.071% |
| S5 last-half-hour momentum (r1>0) [stock] | IS | 9571 | 4.81 | 36% | -0.106% | 0.47 | -88% | -14.4 | -0.206% | -0.006% |
| S5 last-half-hour momentum (r1>0) [stock] | OOS | 1175 | 4.61 | 36% | -0.106% | 0.44 | -21% | -5.8 | -0.206% | -0.006% |
| S1 VWAP pullback 5m [stock] | IS | 5064 | 2.55 | 33% | -0.091% | 0.62 | -82% | -12.1 | -0.191% | +0.009% |
| S1 VWAP pullback 5m [stock] | OOS | 626 | 2.45 | 35% | -0.091% | 0.59 | -18% | -4.0 | -0.191% | +0.009% |
| S2 EMA9/21 cross 15m [stock] | IS | 4145 | 2.08 | 40% | -0.053% | 0.85 | -84% | -6.4 | -0.153% | +0.047% |
| S2 EMA9/21 cross 15m [stock] | OOS | 498 | 1.95 | 36% | -0.115% | 0.67 | -27% | -3.9 | -0.215% | -0.015% |
| S2b EMA9/21 cross 5m [stock] | IS | 13577 | 6.83 | 27% | -0.096% | 0.67 | -85% | -9.8 | -0.196% | +0.004% |
| S2b EMA9/21 cross 5m [stock] | OOS | 1747 | 6.85 | 24% | -0.141% | 0.51 | -29% | -7.0 | -0.241% | -0.041% |
| S5b last-half-hour, r1>0 & 15:00-15:30 up [stock] | IS | 4712 | 2.37 | 35% | -0.099% | 0.49 | -78% | -11.3 | -0.199% | +0.001% |
| S5b last-half-hour, r1>0 & 15:00-15:30 up [stock] | OOS | 577 | 2.26 | 34% | -0.129% | 0.38 | -19% | -5.4 | -0.229% | -0.029% |
| S1b VWAP pullback 5m +daily SMA50 up [stock] | IS | 3198 | 1.61 | 32% | -0.099% | 0.55 | -74% | -10.6 | -0.199% | +0.001% |
| S1b VWAP pullback 5m +daily SMA50 up [stock] | OOS | 282 | 1.11 | 34% | -0.087% | 0.59 | -12% | -2.9 | -0.187% | +0.013% |
| S4 RSI2<5 5m (daily SMA200 up) [stock] | IS | 20258 | 10.19 | 45% | -0.092% | 0.49 | -69% | -17.8 | -0.192% | +0.008% |
| S4 RSI2<5 5m (daily SMA200 up) [stock] | OOS | 2771 | 10.87 | 45% | -0.099% | 0.43 | -20% | -10.3 | -0.199% | +0.001% |
| S4b RSI2<5 15m (daily SMA200 up) [stock] | IS | 7776 | 3.91 | 53% | -0.098% | 0.68 | -27% | -1.6 | -0.198% | +0.002% |
| S4b RSI2<5 15m (daily SMA200 up) [stock] | OOS | 1049 | 4.11 | 50% | -0.147% | 0.53 | -21% | -4.0 | -0.247% | -0.047% |

## 3. By year (avg net per trade, all symbols)

| strategy | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|
| S1 VWAP pullback 5m | -0.08% | -0.06% | -0.06% | -0.05% | -0.07% | -0.08% | -0.07% | -0.04% | -0.08% |
| S1b VWAP pullback 5m +daily SMA50 up | -0.07% | -0.08% | -0.07% | -0.07% | -0.07% | -0.09% | -0.08% | -0.08% | -0.08% |
| S2 EMA9/21 cross 15m | -0.06% | -0.07% | +0.02% | -0.03% | -0.03% | -0.02% | -0.10% | +0.01% | -0.11% |
| S2b EMA9/21 cross 5m | -0.05% | -0.07% | -0.09% | -0.07% | -0.08% | -0.05% | -0.08% | -0.06% | -0.10% |
| S3 ORB-30 ETFs (no filter) | -0.08% | -0.01% | +0.03% | -0.02% | -0.04% | -0.02% | -0.06% | -0.04% | -0.08% |
| S3b ORB-30 ETFs, SMA50 up & |gap|<1% | -0.07% | -0.06% | -0.03% | -0.02% | -0.11% | -0.02% | -0.06% | -0.09% | -0.09% |
| S3c ORB-30 on bar close (live-executable) | -0.10% | -0.04% | +0.00% | -0.02% | -0.03% | +0.00% | -0.07% | -0.08% | -0.08% |
| S4 RSI2<5 5m (daily SMA200 up) | -0.08% | -0.06% | -0.07% | -0.06% | -0.07% | -0.08% | -0.08% | -0.08% | -0.07% |
| S4b RSI2<5 15m (daily SMA200 up) | -0.12% | -0.07% | -0.09% | -0.07% | -0.12% | -0.08% | -0.07% | -0.08% | -0.10% |
| S5 last-half-hour momentum (r1>0) | -0.10% | -0.09% | -0.04% | -0.11% | -0.10% | -0.09% | -0.08% | -0.05% | -0.07% |
| S5b last-half-hour, r1>0 & 15:00-15:30 up | -0.08% | -0.10% | -0.02% | -0.10% | -0.09% | -0.11% | -0.09% | -0.04% | -0.09% |
| S6 first 5-min bar green -> long to close | -0.05% | -0.04% | -0.06% | -0.04% | -0.04% | -0.05% | -0.06% | -0.05% | -0.04% |

## 4. Follow-up on the least-bad candidate (S6, megacap stocks): which ones to take, and cost sensitivity

`intraday_s6_selection.py`. These options were fixed in advance: take all qualifying stocks, or the top 2 by first-bar relative volume, or the top 2 by first-bar return. Each is shown at 2 bps per side (a realistic cost for $200 market orders in megacaps) and at 5 bps per side (conservative).

| selection | cost/side | period | trades | avg net | win | PF | day-t |
|---|---|---|---|---|---|---|---|
| all qualifying | 2 bps | IS | 8802 | +0.010% | 31% | 1.02 | -0.1 |
| all qualifying | 2 bps | OOS | 1061 | +0.031% | 35% | 1.07 | +0.7 |
| all qualifying | 5 bps | IS | 8802 | -0.050% | 30% | 0.90 | -3.1 |
| all qualifying | 5 bps | OOS | 1061 | -0.029% | 35% | 0.94 | -0.5 |
| top-2 by first-bar rel. volume | 2 bps | IS | 3702 | +0.026% | 31% | 1.05 | +1.0 |
| top-2 by first-bar rel. volume | 2 bps | OOS | 485 | +0.050% | 38% | 1.10 | +1.0 |
| top-2 by first-bar rel. volume | 5 bps | IS | 3702 | -0.034% | 30% | 0.93 | -1.3 |
| top-2 by first-bar rel. volume | 5 bps | OOS | 485 | -0.010% | 38% | 0.98 | +0.1 |
| top-2 by first-bar return | 2 bps | IS | 3730 | +0.032% | 34% | 1.06 | +1.1 |
| top-2 by first-bar return | 2 bps | OOS | 485 | +0.053% | 41% | 1.11 | +1.0 |
| top-2 by first-bar return | 5 bps | IS | 3730 | -0.028% | 33% | 0.95 | -1.0 |
| top-2 by first-bar return | 5 bps | OOS | 485 | -0.007% | 41% | 0.99 | +0.1 |

## 5. Verdict (honest)

- **None of the 12 variants is positive after costs, either in-sample (2018 to Nov 2025) or out-of-sample (Dec 2025 to Dec 2026).** Before costs almost all of them sit within ±0.05% per trade of zero. Liquid ETFs and megacaps are efficiently priced on 5- and 15-minute bars, and the spread and slippage are the whole result. Strategies that trade more often lose more: RSI(2) on 5-minute bars made 18 to 34 trades a day at −0.07% each.
- **The least-bad and most plausible one is S6 on megacap stocks** ("opening-range momentum": first 5-minute bar green → buy, stop at that bar's low, hold to 15:55). It has published support (Zarattini, Barbon & Aziz 2023–24, "stocks in play") and the best out-of-sample profit factor (0.94 at 5 bps; 1.07 to 1.11 at 2 bps). Out of sample: 1,061 trades, 35% win rate, −0.03% net at 5 bps, +0.03% to +0.05% at 2 bps, day-t ≤ 1.0. **That is break-even at best, not a proven edge.** It loses on most days and makes its money on a few trend days.
- Because nothing is clearly positive, it runs **only on paper, labelled experimental, with a small allocation and a kill switch** (RULEBOOK section 6c). The purpose is to measure real fills and slippage. If real costs come in near 2 bps per side and the forward results are ≥ 0 after 40 trades, it is worth more study. Otherwise it switches itself off.

Execution caveats: the live process uses Alpaca's free IEX feed for the first bar, which is close to but not identical to the full-market (SIP) bars used in the research. Entries happen about 10 to 60 s after 9:35, a little later than the 9:35 open the research assumed. Survivorship: the megacap list is today's leaders.

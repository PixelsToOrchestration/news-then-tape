| strategy (real Alpaca option daily bars, Feb 2024 - late Nov 2026) | period | trades | win | avg $/trade | PF | worst $ | best $ | avg credit |
|---|---|---|---|---|---|---|---|---|
| C1 bull put 7DTE 20d $1 (trend filter) [SPY] | IS (entries 2024-02..2025-11) | 68 | 69% | -5.63 | 0.46 | -88 | 18 | 0.12 |
| C1 bull put 7DTE 20d $1 (trend filter) [SPY] | OOS (entries 2025-12..2026-12) | 42 | 60% | -8.02 | 0.35 | -104 | 20 | 0.13 |
| C3 iron condor 7DTE 16d $1 (VIX<25) [SPY] | IS (entries 2024-03..2025-11) | 61 | 61% | -3.53 | 0.67 | -55 | 41 | 0.23 |
| C3 iron condor 7DTE 16d $1 (VIX<25) [SPY] | OOS (entries 2025-12..2026-11) | 41 | 83% | +1.92 | 1.22 | -101 | 60 | 0.24 |
| C4 bull put 14DTE 20d $1 no stop (trend filter) [SPY] | IS (entries 2024-02..2025-03) | 14 | 93% | +2.11 | 1.33 | -90 | 34 | 0.17 |
| C4 bull put 14DTE 20d $1 no stop (trend filter) [SPY] | OOS (entries 2026-08..2026-08) | 1 | 100% | +12.77 | inf | 13 | 13 | 0.22 |
| T1 PCS 45DTE 16d [IWM] | IS (entries 2024-02..2025-11) | 34 | 82% | +1.51 | 1.49 | -64 | 17 | 0.15 |
| T1 PCS 45DTE 16d [IWM] | OOS (entries 2025-12..2026-10) | 18 | 61% | +0.64 | 1.25 | -35 | 11 | 0.14 |
| T1 PCS 45DTE 16d [SPY] | IS (entries 2024-03..2025-10) | 22 | 77% | +3.99 | 7.37 | -9 | 15 | 0.15 |
| T1 PCS 45DTE 16d [SPY] | OOS (entries 2025-12..2026-10) | 15 | 73% | +5.96 | 7.16 | -5 | 37 | 0.22 |
| T2 PCS 45DTE 25d [IWM] | IS (entries 2024-02..2025-11) | 48 | 85% | +5.06 | 2.35 | -98 | 65 | 0.27 |
| T2 PCS 45DTE 25d [IWM] | OOS (entries 2025-12..2026-10) | 21 | 86% | +7.52 | 4.07 | -47 | 51 | 0.29 |
| T2 PCS 45DTE 25d [SPY] | IS (entries 2024-02..2025-11) | 39 | 72% | +6.56 | 4.70 | -40 | 36 | 0.23 |
| T2 PCS 45DTE 25d [SPY] | OOS (entries 2025-12..2026-10) | 20 | 70% | +12.40 | 21.33 | -5 | 69 | 0.30 |
| T3 IC 45DTE 16d [IWM] | IS (entries 2024-02..2025-11) | 29 | 76% | +6.88 | 2.82 | -39 | 31 | 0.35 |
| T3 IC 45DTE 16d [IWM] | OOS (entries 2025-12..2026-10) | 16 | 81% | -0.24 | 0.96 | -85 | 28 | 0.32 |
| T3 IC 45DTE 16d [SPY] | IS (entries 2024-04..2025-11) | 11 | 64% | +6.10 | 4.56 | -9 | 24 | 0.30 |
| T3 IC 45DTE 16d [SPY] | OOS (entries 2025-12..2026-10) | 12 | 83% | +13.40 | 38.89 | -3 | 47 | 0.38 |

Caveat for the 45DTE rows (T1-T3): daily closing prints of far-dated $1 spreads are not simultaneous. Even after using only days on which every leg printed and clipping values to the possible range, some trades show profits larger than the credit collected (impossible), so these rows overstate results and are NOT reliable evidence. The 7DTE rows (C1-C4) are on liquid weeklies and are more trustworthy, but still daily closes, not quotes.

Stale-print check: capping every trade's profit at the credit collected changes C3 [SPY] to IS -3.94/trade (PF 0.64) and OOS +0.62/trade (PF 1.07): one impossible print in each period. So the 7DTE iron condor's real-bar holdout is roughly break-even, not clearly positive.

## Model backtest (one contract per trade, today's prices; base costs)

| strategy | underlying | period | trades | win | avg $/trade | avg % of max loss | PF | worst trade $ | worst week $ | max DD $ | avg max loss $ | avg $ at stress costs | avg $ at mid fills (fees only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C1 bull put spread 7DTE 20d $1 (above 200d & VIX<30) | SPY | IS | 790 | 66% | -8.99 | -10.4% | 0.29 | -91 | -99 | -7117 | 86 | -12.56 | -1.94 |
| C1 bull put spread 7DTE 20d $1 (above 200d & VIX<30) | SPY | OOS | 50 | 60% | -12.14 | -14.1% | 0.20 | -74 | -74 | -613 | 86 | -15.71 | -4.28 |
| C1 bull put spread 7DTE 20d $1 (above 200d & VIX<30) | QQQ | IS | 813 | 66% | -10.59 | -12.3% | 0.24 | -94 | -121 | -8632 | 86 | -14.57 | -2.88 |
| C1 bull put spread 7DTE 20d $1 (above 200d & VIX<30) | QQQ | OOS | 48 | 58% | -14.28 | -16.7% | 0.14 | -82 | -82 | -693 | 86 | -18.76 | -5.25 |
| C1 bull put spread 7DTE 20d $1 (above 200d & VIX<30) | IWM | IS | 700 | 60% | -10.84 | -12.5% | 0.23 | -95 | -95 | -7612 | 87 | -13.96 | -4.46 |
| C1 bull put spread 7DTE 20d $1 (above 200d & VIX<30) | IWM | OOS | 49 | 57% | -10.61 | -12.2% | 0.23 | -63 | -63 | -531 | 87 | -13.74 | -4.13 |
| C1 bull put spread 7DTE 20d $1 (above 200d & VIX<30) | ALL | IS | 2303 | 64% | -10.12 | -11.7% | 0.25 | -95 | -219 | -23325 | 86 | -13.70 | -3.04 |
| C1 bull put spread 7DTE 20d $1 (above 200d & VIX<30) | ALL | OOS | 147 | 59% | -12.33 | -14.3% | 0.19 | -82 | -162 | -1818 | 86 | -16.05 | -4.55 |
| C1b same, no filter | SPY | IS | 998 | 65% | -9.83 | -11.4% | 0.26 | -91 | -89 | -9828 | 86 | -13.92 | -2.13 |
| C1b same, no filter | SPY | OOS | 53 | 60% | -12.51 | -14.5% | 0.20 | -74 | -74 | -670 | 86 | -16.22 | -4.51 |
| C1b same, no filter | QQQ | IS | 998 | 65% | -10.64 | -12.4% | 0.23 | -94 | -121 | -10642 | 86 | -15.09 | -2.48 |
| C1b same, no filter | QQQ | OOS | 53 | 58% | -15.95 | -18.6% | 0.12 | -86 | -86 | -854 | 86 | -20.62 | -6.71 |
| C1b same, no filter | IWM | IS | 998 | 61% | -11.07 | -12.8% | 0.22 | -95 | -140 | -11072 | 86 | -14.61 | -4.00 |
| C1b same, no filter | IWM | OOS | 53 | 58% | -10.15 | -11.7% | 0.25 | -63 | -63 | -562 | 87 | -13.37 | -3.61 |
| C1b same, no filter | ALL | IS | 2994 | 64% | -10.51 | -12.2% | 0.24 | -95 | -229 | -31506 | 86 | -14.54 | -2.87 |
| C1b same, no filter | ALL | OOS | 159 | 59% | -12.87 | -15.0% | 0.18 | -86 | -162 | -2065 | 86 | -16.74 | -4.94 |
| C2 bear call spread 7DTE 20d $1 (below 200d) | SPY | IS | 267 | 52% | -16.38 | -21.1% | 0.28 | -71 | -71 | -4360 | 78 | -20.42 | -6.76 |
| C2 bear call spread 7DTE 20d $1 (below 200d) | QQQ | IS | 231 | 52% | -16.39 | -21.1% | 0.28 | -68 | -68 | -3802 | 78 | -20.54 | -6.61 |
| C2 bear call spread 7DTE 20d $1 (below 200d) | IWM | IS | 374 | 55% | -13.35 | -17.0% | 0.34 | -79 | -135 | -5053 | 79 | -16.51 | -5.35 |
| C2 bear call spread 7DTE 20d $1 (below 200d) | ALL | IS | 872 | 53% | -15.09 | -19.3% | 0.30 | -79 | -189 | -13134 | 78 | -18.77 | -6.12 |
| C2 bear call spread 7DTE 20d $1 (below 200d) | ALL | OOS | 25 | 48% | -17.24 | -22.1% | 0.28 | -64 | -174 | -478 | 78 | -20.77 | -7.97 |
| C3 iron condor 7DTE 16d $1 wings (VIX<25) | SPY | IS | 863 | 65% | -8.69 | -12.2% | 0.53 | -90 | -155 | -7560 | 72 | -13.86 | +0.25 |
| C3 iron condor 7DTE 16d $1 wings (VIX<25) | SPY | OOS | 52 | 69% | -5.25 | -7.5% | 0.67 | -86 | -116 | -400 | 71 | -10.66 | +3.15 |
| C3 iron condor 7DTE 16d $1 wings (VIX<25) | QQQ | IS | 862 | 62% | -10.87 | -15.3% | 0.46 | -91 | -153 | -9569 | 71 | -16.53 | -1.10 |
| C3 iron condor 7DTE 16d $1 wings (VIX<25) | QQQ | OOS | 52 | 65% | -9.36 | -13.1% | 0.50 | -88 | -114 | -691 | 71 | -15.77 | +0.90 |
| C3 iron condor 7DTE 16d $1 wings (VIX<25) | IWM | IS | 865 | 60% | -13.54 | -18.4% | 0.37 | -96 | -165 | -11771 | 73 | -18.75 | -3.79 |
| C3 iron condor 7DTE 16d $1 wings (VIX<25) | IWM | OOS | 52 | 71% | -6.30 | -8.7% | 0.60 | -65 | -118 | -345 | 73 | -11.72 | +2.69 |
| C3 iron condor 7DTE 16d $1 wings (VIX<25) | ALL | IS | 2590 | 62% | -11.03 | -15.3% | 0.45 | -96 | -453 | -28676 | 72 | -16.38 | -1.55 |
| C3 iron condor 7DTE 16d $1 wings (VIX<25) | ALL | OOS | 156 | 69% | -6.97 | -9.7% | 0.58 | -88 | -348 | -1294 | 72 | -12.72 | +2.24 |
| C4 bull put spread 14DTE 20d $1, no stop (above 200d) | SPY | IS | 598 | 84% | -4.95 | -5.8% | 0.40 | -96 | -97 | -3149 | 86 | -10.43 | +0.54 |
| C4 bull put spread 14DTE 20d $1, no stop (above 200d) | SPY | OOS | 37 | 81% | -1.56 | -1.8% | 0.67 | -95 | -95 | -132 | 86 | -6.99 | +3.87 |
| C4 bull put spread 14DTE 20d $1, no stop (above 200d) | QQQ | IS | 612 | 84% | -5.10 | -6.0% | 0.37 | -97 | -97 | -3200 | 86 | -11.13 | +0.92 |
| C4 bull put spread 14DTE 20d $1, no stop (above 200d) | QQQ | OOS | 34 | 76% | -7.13 | -8.3% | 0.26 | -96 | -96 | -282 | 86 | -13.78 | -0.48 |
| C4 bull put spread 14DTE 20d $1, no stop (above 200d) | IWM | IS | 505 | 85% | -4.71 | -5.5% | 0.46 | -97 | -97 | -2506 | 86 | -9.49 | +0.07 |
| C4 bull put spread 14DTE 20d $1, no stop (above 200d) | IWM | OOS | 36 | 86% | -4.74 | -5.5% | 0.46 | -96 | -96 | -275 | 86 | -9.50 | +0.02 |
| C4 bull put spread 14DTE 20d $1, no stop (above 200d) | ALL | IS | 1715 | 84% | -4.93 | -5.7% | 0.41 | -97 | -289 | -8658 | 86 | -10.40 | +0.54 |
| C4 bull put spread 14DTE 20d $1, no stop (above 200d) | ALL | OOS | 107 | 81% | -4.40 | -5.1% | 0.42 | -96 | -288 | -545 | 86 | -9.99 | +1.20 |
| D1 bull call debit 21DTE ATM/+$2 (above 50d & 200d) | SPY | IS | 403 | 52% | -11.85 | -10.7% | 0.63 | -118 | -153 | -4883 | 111 | -21.49 | +0.17 |
| D1 bull call debit 21DTE ATM/+$2 (above 50d & 200d) | SPY | OOS | 25 | 40% | -19.12 | -17.1% | 0.50 | -97 | -147 | -447 | 111 | -28.41 | -7.43 |
| D1 bull call debit 21DTE ATM/+$2 (above 50d & 200d) | QQQ | IS | 435 | 53% | -12.18 | -10.9% | 0.64 | -116 | -208 | -5523 | 112 | -21.81 | -0.11 |
| D1 bull call debit 21DTE ATM/+$2 (above 50d & 200d) | QQQ | OOS | 23 | 35% | -30.67 | -27.4% | 0.36 | -93 | -93 | -630 | 112 | -39.33 | -18.16 |
| D1 bull call debit 21DTE ATM/+$2 (above 50d & 200d) | IWM | IS | 378 | 42% | -24.03 | -21.7% | 0.42 | -111 | -164 | -9126 | 111 | -34.22 | -11.54 |
| D1 bull call debit 21DTE ATM/+$2 (above 50d & 200d) | IWM | OOS | 24 | 46% | -22.28 | -20.1% | 0.46 | -95 | -95 | -533 | 111 | -32.86 | -9.30 |
| D1 bull call debit 21DTE ATM/+$2 (above 50d & 200d) | ALL | IS | 1216 | 49% | -15.75 | -14.1% | 0.56 | -118 | -458 | -19274 | 111 | -25.56 | -3.57 |
| D1 bull call debit 21DTE ATM/+$2 (above 50d & 200d) | ALL | OOS | 72 | 40% | -23.86 | -21.4% | 0.44 | -97 | -236 | -1687 | 111 | -33.38 | -11.48 |
| D2 bear put debit 21DTE ATM/-$2 (below 50d & 200d) | SPY | IS | 173 | 45% | -17.22 | -20.8% | 0.52 | -79 | -129 | -2944 | 82 | -25.89 | -2.40 |
| D2 bear put debit 21DTE ATM/-$2 (below 50d & 200d) | QQQ | IS | 143 | 55% | -8.02 | -9.9% | 0.73 | -76 | -76 | -1694 | 81 | -17.29 | +6.32 |
| D2 bear put debit 21DTE ATM/-$2 (below 50d & 200d) | IWM | IS | 228 | 43% | -18.13 | -23.6% | 0.46 | -78 | -116 | -4209 | 77 | -28.74 | -2.89 |
| D2 bear put debit 21DTE ATM/-$2 (below 50d & 200d) | ALL | IS | 544 | 46% | -15.18 | -19.1% | 0.54 | -79 | -243 | -8224 | 80 | -24.83 | -0.31 |
| D2 bear put debit 21DTE ATM/-$2 (below 50d & 200d) | ALL | OOS | 22 | 50% | -13.72 | -16.6% | 0.55 | -70 | -184 | -355 | 79 | -23.42 | +1.26 |
| T1 put credit spread 45DTE 16d $1, exit 50% or 21DTE (tastytrade/spintwig) | SPY | IS | 404 | 26% | -7.13 | -8.1% | 0.03 | -90 | -90 | -2882 | 88 | -15.10 | +0.85 |
| T1 put credit spread 45DTE 16d $1, exit 50% or 21DTE (tastytrade/spintwig) | SPY | OOS | 21 | 19% | -6.06 | -6.8% | 0.01 | -30 | -30 | -127 | 88 | -14.27 | +2.15 |
| T1 put credit spread 45DTE 16d $1, exit 50% or 21DTE (tastytrade/spintwig) | QQQ | IS | 410 | 16% | -7.63 | -8.7% | 0.02 | -91 | -91 | -3125 | 88 | -16.27 | +1.02 |
| T1 put credit spread 45DTE 16d $1, exit 50% or 21DTE (tastytrade/spintwig) | QQQ | OOS | 21 | 5% | -9.17 | -10.4% | 0.00 | -34 | -34 | -191 | 88 | -18.91 | +0.58 |
| T1 put credit spread 45DTE 16d $1, exit 50% or 21DTE (tastytrade/spintwig) | IWM | IS | 402 | 48% | -7.37 | -8.4% | 0.08 | -79 | -79 | -2971 | 88 | -14.48 | -0.27 |
| T1 put credit spread 45DTE 16d $1, exit 50% or 21DTE (tastytrade/spintwig) | IWM | OOS | 20 | 40% | -4.73 | -5.4% | 0.09 | -37 | -37 | -90 | 88 | -11.42 | +1.96 |
| T1 put credit spread 45DTE 16d $1, exit 50% or 21DTE (tastytrade/spintwig) | ALL | IS | 1216 | 30% | -7.38 | -8.4% | 0.05 | -91 | -224 | -8976 | 88 | -15.29 | +0.54 |
| T1 put credit spread 45DTE 16d $1, exit 50% or 21DTE (tastytrade/spintwig) | ALL | OOS | 62 | 21% | -6.68 | -7.6% | 0.02 | -37 | -67 | -415 | 88 | -14.92 | +1.56 |
| T2 put credit spread 45DTE 25d $1, exit 50% or 21DTE (Vesper/OptionAlpha-style) | SPY | IS | 383 | 58% | -8.96 | -11.1% | 0.11 | -86 | -86 | -3439 | 81 | -19.01 | +1.08 |
| T2 put credit spread 45DTE 25d $1, exit 50% or 21DTE (Vesper/OptionAlpha-style) | SPY | OOS | 22 | 64% | -10.55 | -13.0% | 0.09 | -49 | -49 | -235 | 81 | -20.72 | -0.37 |
| T2 put credit spread 45DTE 25d $1, exit 50% or 21DTE (Vesper/OptionAlpha-style) | QQQ | IS | 377 | 53% | -8.94 | -11.2% | 0.10 | -87 | -87 | -3374 | 80 | -19.31 | +1.42 |
| T2 put credit spread 45DTE 25d $1, exit 50% or 21DTE (Vesper/OptionAlpha-style) | QQQ | OOS | 19 | 37% | -12.13 | -15.1% | 0.06 | -46 | -46 | -233 | 80 | -23.08 | -1.19 |
| T2 put credit spread 45DTE 25d $1, exit 50% or 21DTE (Vesper/OptionAlpha-style) | IWM | IS | 374 | 58% | -10.44 | -13.0% | 0.14 | -87 | -87 | -3915 | 80 | -20.05 | -0.84 |
| T2 put credit spread 45DTE 25d $1, exit 50% or 21DTE (Vesper/OptionAlpha-style) | IWM | OOS | 21 | 48% | -8.59 | -10.6% | 0.12 | -55 | -55 | -184 | 81 | -18.16 | +0.98 |
| T2 put credit spread 45DTE 25d $1, exit 50% or 21DTE (Vesper/OptionAlpha-style) | ALL | IS | 1134 | 56% | -9.44 | -11.8% | 0.12 | -87 | -249 | -10719 | 80 | -19.45 | +0.56 |
| T2 put credit spread 45DTE 25d $1, exit 50% or 21DTE (Vesper/OptionAlpha-style) | ALL | OOS | 62 | 50% | -10.37 | -12.9% | 0.09 | -55 | -104 | -646 | 81 | -20.57 | -0.17 |
| T3 iron condor 45DTE 16d $1 wings, exit 50% or 21DTE (spintwig best IC) | SPY | IS | 299 | 25% | -13.43 | -19.1% | 0.06 | -85 | -85 | -4018 | 70 | -27.89 | +1.02 |
| T3 iron condor 45DTE 16d $1 wings, exit 50% or 21DTE (spintwig best IC) | SPY | OOS | 16 | 31% | -14.44 | -20.5% | 0.08 | -53 | -53 | -205 | 71 | -28.73 | -0.16 |
| T3 iron condor 45DTE 16d $1 wings, exit 50% or 21DTE (spintwig best IC) | QQQ | IS | 294 | 22% | -17.31 | -24.6% | 0.03 | -78 | -78 | -5073 | 70 | -32.94 | -1.67 |
| T3 iron condor 45DTE 16d $1 wings, exit 50% or 21DTE (spintwig best IC) | QQQ | OOS | 16 | 19% | -20.83 | -29.6% | 0.02 | -75 | -75 | -311 | 70 | -37.83 | -3.84 |
| T3 iron condor 45DTE 16d $1 wings, exit 50% or 21DTE (spintwig best IC) | IWM | IS | 310 | 41% | -11.52 | -16.2% | 0.14 | -83 | -83 | -3577 | 71 | -24.18 | +1.14 |
| T3 iron condor 45DTE 16d $1 wings, exit 50% or 21DTE (spintwig best IC) | IWM | OOS | 18 | 50% | -10.02 | -14.1% | 0.18 | -56 | -56 | -188 | 71 | -22.13 | +2.10 |
| T3 iron condor 45DTE 16d $1 wings, exit 50% or 21DTE (spintwig best IC) | ALL | IS | 903 | 30% | -14.04 | -19.9% | 0.07 | -85 | -195 | -12672 | 71 | -28.26 | +0.19 |
| T3 iron condor 45DTE 16d $1 wings, exit 50% or 21DTE (spintwig best IC) | ALL | OOS | 50 | 34% | -14.89 | -21.1% | 0.08 | -75 | -135 | -719 | 71 | -29.27 | -0.52 |
| Z1 SPY 0DTE iron condor 10d $1 wings | SPY | IS | 725 | 30% | -13.86 | -15.9% | 0.08 | -96 | -180 | -10024 | 88 | -15.48 | -9.99 |
| Z1 SPY 0DTE iron condor 10d $1 wings | SPY | OOS | 255 | 29% | -14.71 | -16.9% | 0.07 | -66 | -132 | -3737 | 87 | -16.33 | -10.79 |
| Z1 SPY 0DTE iron condor 10d $1 wings | ALL | IS | 725 | 30% | -13.86 | -15.9% | 0.08 | -96 | -180 | -10024 | 88 | -15.48 | -9.99 |
| Z1 SPY 0DTE iron condor 10d $1 wings | ALL | OOS | 255 | 29% | -14.71 | -16.9% | 0.07 | -66 | -132 | -3737 | 87 | -16.33 | -10.79 |

## By year, all underlyings (avg $ per trade, base costs)

| strategy | 2006 | 2007 | 2008 | 2009 | 2010 | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C1 bull put spread 7DTE 20d $1 (above 200d & VIX<30) | -9.2 | -10.5 | -18.4 | -10.1 | -8.5 | -8.5 | -9.5 | -7.4 | -9.0 | -15.8 | -9.0 | -6.7 | -10.5 | -7.4 | -6.1 | -13.2 | -29.0 | -10.6 | -12.5 | -12.0 | -12.7 |
| C1b same, no filter | -9.2 | -10.4 | -18.0 | -10.9 | -7.3 | -11.4 | -8.6 | -7.4 | -9.8 | -13.7 | -11.4 | -6.6 | -10.2 | -6.3 | -8.2 | -13.2 | -12.7 | -10.3 | -12.5 | -10.8 | -13.3 |
| C2 bear call spread 7DTE 20d $1 (below 200d) |  | -12.2 | -15.2 | -18.5 | -24.3 | -15.4 | -11.0 |  | -13.3 | -11.0 | -7.0 | +9.5 | -17.8 | -17.1 | -22.8 | -27.1 | -14.2 | -18.8 |  | -4.7 | -17.2 |
| C3 iron condor 7DTE 16d $1 wings (VIX<25) | +1.7 | -12.5 | -11.8 | +2.2 | -4.9 | -8.7 | -3.4 | -3.9 | -9.5 | -14.0 | -14.0 | -10.5 | -18.2 | -9.2 | -12.0 | -8.7 | -21.3 | -14.0 | -21.1 | -10.9 | -8.5 |
| C4 bull put spread 14DTE 20d $1, no stop (above 200d) | +2.5 | -4.6 | -24.0 | -4.6 | -4.8 | -10.6 | -4.2 | +0.8 | -9.0 | -5.4 | -0.7 | +3.1 | -12.6 | -7.2 | -5.9 | -3.1 | -34.4 | -6.7 | -4.7 | -0.9 | -5.5 |
| D1 bull call debit 21DTE ATM/+$2 (above 50d & 200d) | -19.1 | -28.0 | -42.4 | -5.8 | -9.5 | -33.8 | -17.2 | -1.5 | -21.4 | -31.1 | -16.0 | -3.7 | -20.1 | -10.9 | -2.3 | -20.2 | -70.4 | -12.1 | -17.6 | -11.3 | -22.9 |
| D2 bear put debit 21DTE ATM/-$2 (below 50d & 200d) |  | -11.4 | +1.6 | -20.9 | -29.6 | -19.3 | -30.3 |  | -30.6 | -21.8 | -20.8 | -45.5 | -12.4 | -38.5 | -19.2 | -38.2 | -7.1 | -24.1 |  | -18.9 | -13.7 |
| T1 put credit spread 45DTE 16d $1, exit 50% or 21DTE (tastytrade/spintwig) | -1.5 | -10.5 | -14.7 | -5.6 | -8.2 | -10.1 | -6.1 | -1.9 | -6.3 | -9.0 | -3.4 | -1.6 | -9.6 | -3.8 | -8.9 | -8.1 | -13.2 | -6.4 | -7.0 | -8.9 | -7.1 |
| T2 put credit spread 45DTE 25d $1, exit 50% or 21DTE (Vesper/OptionAlpha-style) | -2.6 | -14.3 | -21.1 | -4.9 | -9.2 | -13.5 | -8.5 | -2.5 | -11.6 | -12.0 | -4.4 | -2.5 | -11.4 | -5.0 | -8.8 | -8.9 | -20.4 | -8.5 | -7.0 | -10.3 | -10.2 |
| T3 iron condor 45DTE 16d $1 wings, exit 50% or 21DTE (spintwig best IC) | -2.6 | -11.2 | -16.1 | -14.3 | -20.1 | -10.5 | -12.8 | -12.2 | -11.2 | -8.1 | -15.1 | -13.4 | -11.6 | -15.8 | -21.1 | -12.5 | -15.1 | -16.6 | -15.6 | -17.6 | -14.1 |
| Z1 SPY 0DTE iron condor 10d $1 wings |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | -14.0 | -13.3 | -14.0 | -15.0 |

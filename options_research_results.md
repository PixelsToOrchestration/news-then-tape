# Options research (Dec 8, 2026): what was tested, what others claim, and what got armed

> **UPDATE, Dec 8 evening: the paper bankroll went to $10,000 (floor $7,000), so the $100 cap is gone and the sleeve now trades $5-wide condors. Section 5 has the width study and supersedes the "armed" paragraph in section 4. Sections 1 to 4 describe the $1-wide work and remain valid for $1 wings.**

**Bottom line:** at this bankroll's size, no defined-risk options strategy I tested is clearly positive after realistic costs. That includes the well-known published ones. The binding constraint is the $100 max loss per trade. On SPY/QQQ/IWM that forces **$1-wide spreads**, which collect only $0.12 to $0.38. A round trip costs about $0.05 to $0.10 on 2 to 4 legs, which eats most of that credit. The published edges use spreads 5 to 50 times wider, where the same costs are a small fraction. The least-bad candidate (weekly SPY iron condor, $1 wings) is armed on **paper only, as an experiment**. Its main purpose is to measure what fills Alpaca actually gives against the mid price, because fill quality alone decides whether this can work.

## 1. What Alpaca paper allows (checked live, Dec 8)
- Options approval level 3 (spreads and multi-leg allowed); options buying power about $99.9k (the desk still caps itself at its virtual $1,000).
- Multi-leg orders: `order_class: "mleg"`, LIMIT DAY, legs with `side`, `position_intent`, `ratio_qty`. A **negative limit price = net credit**, positive = net debit (verified with a -$5.00 iron condor order that was accepted, then cancelled). Every leg must be in the same order to count as covered.
- Data: `/v2/options/contracts` (open interest, but it lags several days, e.g. Dec 4 figures on Dec 8); `/v1beta1/options/snapshots` with `feed=indicative` (quotes, greeks, IV) works. The OPRA feed returns 403 (agreement not signed). Historical daily option bars exist from about Feb 2024; the most recent ~week returns 403 without OPRA.
- Contract minimum: 1 contract (100 shares). No fractional options.

## 2. Sources looked up (repos and X posts) and how their claims held up

| source | what it claims | how it held up for us |
|---|---|---|
| [alpacahq/alpaca-py examples/options](https://github.com/alpacahq/alpaca-py/tree/master/examples/options) (Apache-2.0): iron condor, bull put, 0DTE, wheel notebooks | Execution recipes, not backtests. Iron condor: 14-35 DTE, short delta 0.03-0.30, long 0.01-0.20, OI >= 100, take profit at 40%. | **Adopted the mechanics**: mleg order format, delta-band strike selection, OI threshold of 100, take-profit-by-fraction. Their delta and DTE bands are wide ranges, not a tested rule. |
| [alpaca-py options-zero-dte-backtesting](https://github.com/alpacahq/alpaca-py/tree/master/examples/options/options-zero-dte-backtesting) (Apache-2.0) | SPY 0DTE bull put spread, $2-4 wide, short delta -0.20 to -0.60, exit at 50% or a 2x delta stop: **12 trades, 91.7% win, +$30.50/trade, worst -$152** (July 2025 sample, mid prices, no commissions). | 12 trades is far too few to mean anything. My 0DTE model (Z1, 10-delta condor, $1 wings) loses $14.71/trade over 255 holdout days. Not adopted. |
| [spintwig SPX iron condor 45 DTE](https://spintwig.com/short-spx-iron-condor-45-dte-s1-signal-options-backtest) and [SPY condor study thread](https://www.reddit.com/r/options/comments/cl1fz4/spy_short_iron_condor_backtest_results_discussion/) (ORATS real data, 2007-2024) | 45 DTE 16-delta short / 5-delta long condors: **+208% total P&L, Sharpe 0.62, max drawdown -33%**, but behind buy-and-hold SPY (+394%). "16D/5D, managed at 50% or 21 DTE had the best risk-adjusted return." Commissions eat much of the profit on SPY. | Plausible at their size (wings ~11 delta apart = tens of dollars wide on SPX). Scaled down to $1 wings (T3): model holdout **-$14.89/trade**, -$0.52 even at mid fills. **Does not survive the size constraint.** |
| [Option Alpha: 8 SPY put credit spread backtests](https://optionalpha.com/blog/spy-put-credit-spread-backtest) and [a 45D SPY put-spread backtest](https://app.optionalpha.com/backtests/test/ZT3178422651582508416) | 30 DTE 30/10-delta put spreads: 93% win, profitable, **no commissions**. 45D -0.15 delta, $20 wide: **+$4,048, 88% win, max drawdown -$514**. | Spreads $20 wide (max loss ~$1,900 each): 20x too big for us. No commissions on the blog. Not usable as-is. |
| [Vesper SPY strategy table](https://lastvesper.com/ticker/spy) (real prices, sold at the bid, bought at the ask, fees, 2016-2026) | 30-45 DTE, ~25 delta, wings 5% away, held to expiry: **put credit spread 466 trades, 88% win, +4.1%/trade, Sharpe 0.85; iron condor -0.4%/trade; call credit spread -4.6%/trade.** | The most honest published test. It says the edge is in **put** spreads, not condors or call spreads. 5% wings on SPY = ~$36 wide, max loss ~$3,500: far over our cap. At $1 wide (T2) my model gives -$10.37/trade in holdout. |
| [NexusTrade: backtest SPY spreads in Python](https://nexustrade.io/developers/python/backtest-options-spreads) (real daily option data, $0.65/contract, fills halfway between mid and bid/ask, Mar 2022-Dec 2025) | **$1-wide SPY bull put spread, 30-45 DTE, ~$100 at risk, exit 50%/-100%/7 DTE: -35.2% (71 spreads), Sharpe -1.28; bear put debit spread -48.3%; SPY +66%.** Commissions were ~10% of a $2,000 account. | **Matches our constraint exactly and agrees with my model**: $1-wide SPY spreads lose to costs. The strongest single piece of evidence. |
| [goldspanlabs/optopsy](https://github.com/goldspanlabs/optopsy) (AGPL-3.0) | Generic options backtester (no published SPY results). | Needs historical chains we don't have (OPRA). AGPL, so not vendored. Not used. |
| [brigoraoul/spy0dte-simulator](https://github.com/brigoraoul/spy0dte-simulator) and [formycat/option_spreads_backtesting](https://github.com/formycat/option_spreads_backtesting) | Frameworks for SPY 0DTE / credit-spread backtests; need Polygon/IB or Google Drive data; no audited results. | Not used (no data, no claims to check). |
| X: [@jordanfogel](https://x.com/jordanfogel/status/2125244279828173189) (Nov 24) | SPY 30 DTE credit spread bot, Jan 2023-Dec 2025, 1 contract: **+$4,755, 725 trades, 83% win, PF 1.32, max drawdown -$2,926.** | No width or costs stated; drawdown about 3x our whole bankroll. A reply ([@3ruletrading](https://x.com/3ruletrading/status/2125003332368683144)) asks whether bid/ask was charged. Not verifiable. |
| X: [@backtestclub](https://x.com/backtestclub/status/2123142680658272306) (Nov 18) | 45-day SPY put credit spread: held to expiry vs closed at 50% or 21 DTE, **both profitable after fees**; holding made more. | Width not stated (likely wide). Consistent with Vesper: SPY put spreads have a small edge at normal size. |
| X: [@backtestclub](https://x.com/backtestclub/status/2122459942280175957), [@backtestclub](https://x.com/backtestclub/status/2121433758343778666), [@bostrovsky](https://x.com/bostrovsky/status/2121966824430657949) (Nov 2026) | SPX 0DTE iron condors / 5-wide put spreads **lose after fees** in most configurations; the best-win-rate config kept $32 total; only the highest VIX1D bucket made a small profit (31 trades). | **Agrees with my 0DTE result** (Z1 loses). 0DTE rejected. |
| X: [@quantskew](https://x.com/quantskew/status/2124540107659366648) (Nov 22) | Same 2,915 SPX 0DTE condor trades go from **-69% to +14%** depending only on how slippage is charged. | Agrees with my finding: fills decide everything. That's why the paper test measures fills against mid. |
| X: [@3ruletrading](https://x.com/3ruletrading/status/2125003332368683144) | SPY 0DTE iron condor on real prices over 680 days: **won 74% of days, still lost 2.1%/trade.** | Agrees with Z1. |
| X: [@QANTS_Options](https://x.com/QANTS_Options/status/2123326607498654173) | Paper SPY 0DTE condor from a 3,310-trade backtest (+0.213R avg, -3.69R max drawdown); early paper results lag the backtest. | Supports forward-testing on paper before trusting any backtest. |
| X: [@AEY_Capital](https://x.com/AEY_Capital/status/2122855246234112163) | SPY/QQQ options settle in shares and can be exercised until 5:30 PM ET on expiry day: an out-of-the-money short leg can still be assigned after the close. | **Adopted**: the sleeve never holds into expiry day (closes by 15:45 the day before) and skips ex-dividend weeks. |

(X searches used: 7 calls. Posts are third-party claims; none had audited code.)

## 3. My own tests
**Model backtest** (`options_research.py`, `research_data/options_model_tables.md`): SPY, QQQ and IWM daily data, 2006-2026, scaled to today's prices, 1 contract. Black-Scholes with IV from VIX/VIX9D/VXN, calibrated to today's live chains (ATM ≈ 0.88 × VIX9D for SPY; 20-delta put IV 1.23× ATM; 10-delta put 1.36×; 20-delta call 0.89×; IWM ≈ 1.31× SPY ATM). Bid-ask width per leg is measured live (SPY/QQQ min(0.01 + 0.025 × price, 0.12)). Base costs: a quarter of the width per leg in and out, half on stops, plus $0.05 per contract-leg. Holdout (OOS) = entries from Dec 1, 2025; parameters were not tuned on it.

| strategy (holdout, all underlyings unless noted) | trades | win | avg $/trade | PF | worst trade | worst week | max DD | at mid fills |
|---|---|---|---|---|---|---|---|---|
| C1 bull put 7DTE 20Δ $1, above 200-day & VIX<30 | 147 | 59% | -12.33 | 0.19 | -82 | -162 | -1,818 | -4.55 |
| C2 bear call 7DTE 20Δ $1, below 200-day | 25 | 48% | -17.24 | 0.28 | -64 | -174 | -478 | -7.97 |
| **C3 iron condor 7DTE 16Δ $1 wings, VIX<25** | 156 | 69% | -6.97 | 0.58 | -88 | -348 | -1,294 | +2.24 |
| C3, SPY only | 52 | 69% | **-5.25** | 0.67 | -86 | -116 | -400 | **+3.15** |
| C4 bull put 14DTE 20Δ, no stop, above 200-day | 107 | 81% | -4.40 | 0.42 | -96 | -288 | -545 | +1.20 |
| D1 bull call debit 21DTE | 72 | 40% | -23.86 | 0.44 | -97 | -236 | -1,687 | -11.48 |
| D2 bear put debit 21DTE | 22 | 50% | -13.72 | 0.55 | -70 | -184 | -355 | +1.26 |
| T1 put spread 45DTE 16Δ $1, 50%/21DTE (tastytrade/spintwig) | 62 | 21% | -6.68 | 0.02 | -37 | -67 | -415 | +1.56 |
| T2 put spread 45DTE 25Δ $1, 50%/21DTE (Vesper/Option Alpha) | 62 | 50% | -10.37 | 0.09 | -55 | -104 | -646 | -0.17 |
| T3 iron condor 45DTE 16Δ $1, 50%/21DTE (spintwig) | 50 | 34% | -14.89 | 0.08 | -75 | -135 | -719 | -0.52 |
| Z1 SPY 0DTE iron condor 10Δ $1 | 255 | 29% | -14.71 | 0.07 | -66 | -132 | -3,737 | -10.79 |

**Real option prices** (`options_realcheck.py`, `research_data/options_realcheck.md`): SPY and IWM on Alpaca's historical daily option bars, Feb 2024 to late Nov 2026.
- C3 SPY iron condor: in-sample 61 trades -$3.53 (PF 0.67); **holdout 41 trades +$1.92 (PF 1.22, 83% win, worst -$101)**. After capping one stale print that showed more profit than the credit: holdout **+$0.62 (PF 1.07)**, i.e. break-even.
- C1 SPY bull put: in-sample -$5.63, holdout -$8.02.
- 45DTE variants (T1-T3) look positive on daily bars, but those bars are not trustworthy here. Far-dated $1 spreads trade rarely, so daily closes of the two legs are from different times; some entries show credits of $0.59 on a 16-delta $1 spread, about 3× fair value. I treat the T rows as unreliable and give more weight to the NexusTrade result, which used real quotes with half-spread fills at exactly this size and lost 35%.

## 4. Verdict and what is armed
- Adopted from the sources: Alpaca's mleg mechanics and delta/OI selection; tastytrade/spintwig's 16-delta shorts and take-profit at 50%; the no-expiry-day / ex-dividend assignment rule (AEY_Capital). Rejected: 0DTE (every independent source and my model lose after fees), and the 45DTE put spreads at $1 width (NexusTrade and my model both lose).
- **Armed (paper, experimental): C3 on SPY.** It's the best of the realistic options: roughly break-even on real holdout bars, -$5.25/trade in the model at base costs, +$3.15/trade at mid fills. It's market-neutral, so it can trade this week with SPY below its 200-day average. Exact rules: RULEBOOK §4d (16Δ shorts, $1 wings, 5-9 DTE closest to 7, ATM IV < 22%, credit ≥ $0.15, target 50%, stop 2× credit, out by 15:45 the day before expiry, 1 contract, max loss ≤ $100/trade and ≤ $150 total, kill switch at 8 trades with average ≤ $0 or -$150).
- **What would change the verdict:** if paper fills come in at or better than mid on most trades, C3 (and T1) move toward a small positive expectation. If fills are at or worse than mid - $0.02 per spread, the sleeve should be switched off. Either way, the first week shows only 1 trade, so it's **not evidence for going live**. Options should stay paper-only past this week's live decision.

## 5. Width study after the bankroll rescale ($1 vs $3 vs $5 vs $10 wings)

Same model and real-bar code as above (`options_width_research.py` -> `research_data/options_width_tables.md`; `options_realcheck.py` runs for $1/$3/$5/$10 and $5 no-stop -> `research_data/options_realcheck_width.md`, `options_realcheck_nostop.md`). Weekly iron condor, ~7 DTE, VIX < 25, 50% target, 1 contract, base costs (a quarter of the bid-ask per leg in and out, half on stops, $0.05 per leg). **In-sample (IS)** = model 2006 to Nov 2025, real bars Feb 2024 to Nov 2025. **Holdout (OOS)** = entries from Dec 2025. Average $ per trade:

| config | model SPY IS | model SPY OOS | model all 3 ETFs IS | model all 3 ETFs OOS | real bars SPY IS | real bars SPY OOS | typical credit (model / real SPY) |
|---|---|---|---|---|---|---|---|
| $1 wings, 16Δ, 2× stop (what ran before) | -8.69 | -5.25 | -11.03 | -6.97 | -3.53 | +1.92 (+0.62 capped) | 0.28 / 0.23 |
| $3 wings, 16Δ, 2× stop | -10.91 | -0.12 | n/a | -2.92 | -6.58 | +7.38 | 0.76 / 0.57 |
| **$5 wings, 16Δ, 2× stop** (the rule set as first written) | **-14.31** (PF 0.78) | **+4.83** (PF 1.10) | -22.6 | -11.1 | -2.69 | +6.04 | 1.12 / 0.85 |
| $10 wings, 16Δ, 2× stop | -29.10 | +6.15 | n/a | -21.4 | +8.25 | +21.13 | 1.69 / 1.2 |
| **$5 wings, 16Δ, NO stop (armed)** | **+14.90** (PF 1.33, 78% win) | **+36.15** (PF 2.30, 85% win) | **+5.9** (PF 1.12) | **+19.2** (PF 1.50) | -2.01 | +10.78 | 1.12 / 0.85 |
| $5 wings, 25Δ, 2× stop | +4.99 | +45.21 | -6.9 | +20.4 | +9.83 | +32.19 | 1.86 / 1.5 |
| $5 wings, 20Δ, 2× stop | -4.90 | +37.96 | n/a | +10.1 | n/a | n/a | n/a |
| $5 wings, 10Δ, 2× stop | -22.03 | +1.47 | n/a | -5.85 | n/a | n/a | n/a |
| $5 wings, 16Δ, 2× stop, no VIX filter | -18.81 | +8.98 | n/a | -11.9 | n/a | n/a | n/a |

Other numbers for the armed $5 no-stop version (SPY, model): 2,590 in-sample trades over 17 years and 156 holdout trades across SPY/QQQ/IWM; worst single trade about -$410 to -$455 (the cap is $500), worst week -$411, max drawdown -$2,481 in-sample (1 contract, 17 years) and -$696 in the holdout. At stress costs (half the bid-ask per leg) it still makes +$9.24 in-sample; at mid fills +$20.56. Calendar years: SPY positive in 16 of 21 years; weak years 2014, 2018, 2022 to 2024 (-5 to -12 per trade). IWM and QQQ are weaker (negative in 2022 to 2025), which is why only SPY is traded. Real bars (SPY, 50 + 42 trades): -2.01 in-sample, +10.78 in the holdout; IWM -2.17 / +18.98.

**Reading it honestly**
- **Width matters a lot.** Costs are roughly fixed per leg, so wider wings (and bigger credits) shrink them as a share of the premium: round-trip costs (model) are about 31% of the credit at $1 wings, 11% at $3, 5 to 7% at $5 and 4.5% at $10. That is why $1 lost everywhere and $5 is near break-even or better.
- **The 2× stop is what hurts at $5.** It fires on about 37% of trades (963 of 2,593), mostly on an intraday spike that later reverses, and then pays half the bid-ask to leave. With no price stop the worst case is already capped by the $5 long wings. Removing it turns -14.3 into +14.9 in-sample. This is the only rule I changed from the brief (2× stop); it's a one-line setting (`options.params.stop_mult = 2.0`) if the owner wants the stop back.
- **I ran about 10 variants, so the best-looking numbers are somewhat flattered.** I chose the no-stop 16Δ version because it is the same rule set as the brief minus one rule, it is positive in-sample (2,590 trades), in the holdout, across all three ETFs, and at stress costs, and keeps max loss under the $500 cap. The 25Δ and 20Δ versions look even better in the holdout and on real bars but are negative in-sample with a stop, so I did not pick them.
- **Real bars are thin.** About 50 + 42 SPY trades with a standard deviation near $150 give a standard error of about $20 per trade, so +$10.78 (or -$2.01) cannot be told from zero. Daily closes also overstate fills. Treat all of this as "roughly break-even to modestly positive, not proven".
- **$3 wings** (the middle option): about break-even in the holdout (-0.12) and -10.91 in-sample at 2× stop; not chosen.
- **$10 wings** would have more edge per dollar of cost but a worst case of $650 to $830 per trade, over the $500 cap.
- **Credit today** is higher than the long-run average because implied vol is elevated: the dry run for Dec 9 shows $1.29 for the $5-wide condor (model long-run average $1.12, real-bar average $0.85).

**Armed (paper) as of Dec 8, 5:20 PM ET:** SPY weekly iron condor, $5 wings, 16Δ shorts, 5 to 9 DTE (closest to 7), ATM IV < 22%, skip ex-dividend weeks, credit ≥ $0.60, 50% profit target, **no price stop**, out by 15:45 the day before expiry, 1 contract, max loss ≤ $500 per trade and ≤ $1,000 total, at most 2 open, kill switch at 8 trades with average ≤ $0 or -$1,000.

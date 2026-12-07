# Trading Desk Rulebook

**Paper trading research. Not financial advice.** Broker: Alpaca **paper** account only. Virtual bankroll **$1,000** with a **$700** cutoff (an earlier prototype used $100/$70).
Code that enforces this rulebook: `strategy.py` (rules), `signals.py` (daily orders), `record.py` (journal), `review.py` (self-tuning).

## 0. Priorities, in order
1. **Equity never goes below $700.** This outranks everything, including making money.
2. Grow the account steadily, with controlled risk.
3. Track profit honestly against the bot's own running costs.

A note on "paying for itself": a $1,000 account making a realistic ~8 to 10% a year earns about **$6.50 to $8.50 a month**. That won't cover a subscription or an API usage bill. The journal tracks profit after running costs so the gap stays visible. The only honest ways to close it are more capital or lower running costs, never more risk.

## 1. What it trades (trend sleeve; the catalyst sleeve is section 4b)
- **Universe:** 7 liquid, fractionable ETFs: SPY (US large cap), QQQ (Nasdaq 100), IWM (US small cap), EFA (developed international), TLT (long Treasuries), IEF (7 to 10 yr Treasuries), GLD (gold).
- **Never:** options, margin/leverage, short selling, leveraged or inverse ETFs, crypto, single stocks, penny stocks (in the trend sleeve; the catalyst sleeve trades large-cap stocks and sector ETFs only, section 4b).
  - Why: each of these can lose more than its position size overnight, or decays, or can't be sized for the floor guarantee in section 3. Crypto trades 24/7 and gaps 20 to 40%. With $1,000 there's no diversification benefit that justifies those risks.
- Idle money stays as cash in the Alpaca account.

## 2. Strategy: trend-filtered dual momentum
All signals use **completed daily closes** (the previous session). No intraday signals.

1. **Momentum score** for each ETF = average of its 1, 3, 6 and 12-month total returns (21/63/126/252 trading days).
2. **Eligible** = score > 0 **and** last close above its 200-day simple moving average.
3. **Entry (rebalance day, i.e. the first run of each ISO week):** hold the **top 2** eligible ETFs, each at up to 49% of equity (98% max invested). If only one is eligible it gets 49% and the rest stays cash. If none are eligible, the whole account is cash.
4. **Exit (checked every day):** sell a holding completely if its close falls below its 200-day average. On rebalance days, also sell anything that dropped out of the top 2.
5. **Rebalancing noise filter:** skip trades under $10, and skip drift adjustments under 5% of equity. Risk-budget trims (section 3) are **never** skipped.
6. **Position limits:** max 2 open positions (the `top_n` setting), max 49% of equity in one ETF, after the floor risk budget is applied.
7. **Max risk per trade:** no stop-loss, because Alpaca fractional orders can't rest as GTC stops (see section 4). Risk is controlled with gap-based sizing instead. Each position's assumed worst-case loss is `value × gap_risk`. The sum across all positions may not exceed `equity − $720`. At $1,000 equity, the worst case across the whole book is capped at $280, and the strategy's realistic loss (a trend exit after a typical decline) is about 5 to 10% of a position.

Why this strategy: it's a well-known, published family (Antonacci's dual momentum, Faber's 200-day trend filter). It needs no prediction and trades about weekly. In the backtest (`backtest_results.md`) it lost far less than SPY in 2008 (+16.5% vs -36.3%), 2020 drawdown (-18.2% vs -33.7%) and 2022 (-9.0% vs -18.7%), which matters more than upside when there's a hard floor. It **lags SPY in strong bull markets** (2015 to now: 8.5% CAGR vs 13.0%).

## 3. Floor rules (IMMUTABLE: the bot may never change these)
| Level | Equity | What happens |
|---|---|---|
| Normal | ≥ $800 | Strategy trades normally, within the risk budget. |
| **Defensive** | < $800 | **No buys.** Only exits and trims. Holdings run off as trends break. |
| **Halt** | ≤ $750 | **Sell everything at market and halt permanently.** `state.json` → `halted: true`. Only the owner can re-enable it (edit `state.json` by hand). The bot must not re-enable itself. |
| Sizing floor | $720 | The risk budget is computed against $720. That leaves $20 over the hard floor for slippage. |
| Hard floor | $700 | Must never be crossed. |

**Gap-proof sizing (the risk budget).** Every run, for the target and for the current book:

    sum over positions of (position value × gap_risk[asset])  ≤  equity − $720

`gap_risk` is the assumed worst loss between two bot runs: SPY 30%, EFA 30%, QQQ 35%, IWM 35%, GLD 20%, TLT 15%, IEF 8%, single stocks (anything not listed) 50%. For reference, the worst historical one-day losses are about 20.5% for the S&P 500 (Oct 1987, the all-time record), about 12% for QQQ, 14% for IWM, 9% for GLD and 7% for TLT. If the budget is exceeded, positions are scaled down proportionally. **Even if every holding hit its worst assumed gap at the same time, equity would still be ≥ $720.** Examples: at $1,000 equity the bot can hold $800 of QQQ+IWM or $980 of SPY+GLD. At $850 it can hold only $371 of QQQ+IWM. At $800 it can hold about $229. So risk shrinks automatically as equity falls toward the floor (a constant-proportion portfolio insurance, or CPPI, style rule).

Other floor protections:
- The floor check runs **first** in every run, before any data download or signal math.
- If the bot can't read the account (API error), it places **no buys**.
- If the bot misses runs for more than 3 trading days, the first run back is a "safety run": floor check plus trims only, no buys, until a normal run completes.
- Deposits and withdrawals change `net_deposits` in `state.json`. The floor stays at $700 in absolute dollars unless the owner edits `strategy.py`.
- **Residual risk (be honest):** the budget protects against gaps up to the assumed sizes. A move beyond them (bigger than 1987 in a broad ETF), a broker failure, or several missed runs during a crash could still breach $700. A 1987-sized drop at the $1,000 starting point, with the full $800 in QQQ+IWM down 20.5%, would leave about $836.

## 4. Alpaca specifics (as understood in Dec 2026; check the current Alpaca docs)
- **Orders:** fractional/notional orders support market, limit, stop and stop-limit, but **only with `time_in_force=day`**. Notional amounts are limited to 2 decimals, minimum $1. The bot uses **notional market DAY orders during regular hours** for buys. Full exits use Alpaca's "close position" for the whole quantity, which clears fractional dust. It never uses GTC, brackets, OCO or extended hours.
- **No resting stops:** fractional stops expire daily, and opposing orders on the same symbol get rejected by Alpaca's wash-trade protection (403). That's why the floor relies on gap-proof sizing, not stop orders.
- **PDT:** the strategy holds positions for days to weeks and never buys and sells the same symbol on the same day, so the Pattern Day Trader rule is not expected to matter. Check current FINRA/Alpaca rules yourself.
- **No margin:** accounts under $2,000 equity get 1x buying power at Alpaca. The bot also never spends more than `buying_power`. In the Alpaca dashboard, set the paper account's max margin multiplier to 1 and disable shorting.
- **Settlement (T+1):** sells are placed before buys. Buys are sized to buying power after sell fills. If the account is a *cash* account, buy only with settled cash. A position bought with unsettled funds is not sold before settlement, except by the halt rule.
- **Costs:** Alpaca charges no commission on US ETFs. Small SEC/FINRA fees apply on sells. The real cost is the bid/ask spread and slippage, budgeted at 5 bps per side in the backtest.

## 4b. Catalyst sleeve
A second sleeve trades fresh **news catalysts found on X** (via Grok live search: a Grok Bot routine or `xai_catalyst_scan.py`) (earnings beat-and-raise, upgrades, big contracts or products, regulatory relief, sector moves). Each must be **confirmed on the tape**: a gap up of 3 to 10% on at least 2× relative volume, holding the gap, previous close above the 20-day average.
- **Universe:** S&P 100 stocks plus SPDR sector ETFs and SMH (`universe.py`). Long only. No penny stocks, no leveraged or inverse ETFs, options, shorting or crypto.
- **Size:** max 2 positions. Each is at most 25% of equity and at most $250, so a 6% stop costs at most $15 and total catalyst stop-risk is at most $30. **Whole shares** are bought when they fit (at least 70% of the intended size), so the protective stop can rest at Alpaca **GTC** (overnight too); otherwise fractional dollars with a DAY stop.
- **Floor sizing:** single stocks assume a **50%** worst-case gap, sector ETFs 30 to 35%. Catalyst positions only get the floor cushion left after the trend sleeve. The combined book always passes the $720 check, and if it doesn't, catalyst positions are cut first.
- **Exits:** stop −6% (resting DAY stop at Alpaca, re-placed every run, also checked each run); target +10%; max hold 5 sessions; HALT sells everything. No trailing stop.
- **Procedure and selection rules:** `CATALYST_PLAYBOOK.md`. **Evidence:** `catalyst_backtest_results.md`.
- **Kill switch:** if catalyst trades average ≤ 0 after 30 closed trades, set `catalyst.enabled=false` in `state.json`.

Gap-risk table change: single stocks (the default) changed from 35% to 50%, and sector ETFs were added at 30 to 35%. Both make sizing more conservative. The floor levels themselves are unchanged.

## 5. Daily procedure
See `RUN_SHEET.md`; it's one command (`venv/bin/python run_daily.py`). Orders go through the Alpaca REST API with API keys from environment variables. The desk trades a virtual $1,000 bankroll inside the (default $100,000) paper account; every floor rule applies to that virtual equity. Each trading day: a catalyst scan at about 9:50 AM ET, then the desk at about 10:00 to 10:15 AM ET. `monitor.py` enforces stops, targets and the floor intraday.

## 6. How the bot may change its own rules (bounded, logged, evidence-gated)
The bot **may** tune only these parameters, and only to these values:

| Parameter | Allowed values | Default |
|---|---|---|
| `top_n` (max positions) | 1, 2, 3 | 2 |
| `sma_days` (trend filter) | 150, 175, 200, 225, 250 | 200 |
| `rebalance` | weekly, monthly | weekly |
| `drift_frac` | 0.03, 0.05, 0.08, 0.10 | 0.05 |

Process: run `venv/bin/python review.py` on the **first trading day of each month**. A change is applied (`--apply`) only if all of the following hold:
- at least 60 journal rows (about 3 months) since the last change, and the account is not halted or defensive
- only **one** parameter changes per review, and only within the table above
- the candidate beats the current settings on Sharpe ratio by at least 0.05, over **both** the full history and the last 5 years
- the candidate's max drawdown is no worse than the current settings by more than 2 points, over both periods
- every calendar-year restart of the candidate stays above $800

Every change is written to `param_changes.csv` and `state.json` (`last_param_change`), and noted in the journal reason. The owner can revert any change by hand.

The bot may **never**: change the floor levels, gap_risk numbers or universe exclusions; add leverage, shorting, options or crypto; raise per-position size above 49%; re-enable itself after a halt; or withdraw or move money. Universe additions (another liquid, fractionable, unleveraged ETF) need the owner's approval (a code/config change).

## 7. Paper only, by design
This edition has **no live-trading code path**: `alpaca_client.py` contains only the Alpaca paper base URL and refuses any other environment, and `run_daily.py` aborts if `state.json` says anything but `paper`. `test_rules.py` pins both facts. Running it against real money would require you to deliberately write that code yourself, and to re-validate the whole system first. Nothing here is a recommendation to do so.

Before trusting even the paper results:
- [ ] Paper ran every trading day for a meaningful stretch with no missed runs, and each run left a journal row.
- [ ] At least one order round trip (buy and sell) filled correctly on paper. The $5 SPY plumbing test runs automatically on the first paper day if nothing else trades.
- [ ] The floor halt was tested in demo mode (`run_daily.py --dry-run --force-open --sim-cash 740`).
- [ ] `monthly_running_cost_usd` set, so profit after costs is tracked.

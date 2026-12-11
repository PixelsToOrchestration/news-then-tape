# Trading Desk Rulebook

**Paper trading research. Not financial advice.** Broker: Alpaca **paper** account only. Virtual bankroll **$10,000** with a **$7,000** cutoff (earlier prototypes used $100/$70 and $1,000/$700; the defaults were rescaled 10x for the paper test).
Code that enforces this rulebook: `strategy.py` (rules), `signals.py` (daily orders), `record.py` (journal), `review.py` (self-tuning).

## 0. Priorities, in order
1. **Equity never goes below $7,000.** This outranks everything, including making money.
2. Grow the account steadily, with controlled risk.
3. Track profit honestly against the bot's own running costs.

A note on "paying for itself": a $10,000 account making a realistic ~8 to 10% a year earns about **$65 to $85 a month** (a $1,000 account, about $6.50 to $8.50). That won't cover a subscription or an API usage bill. The journal tracks profit after running costs so the gap stays visible. The only honest ways to close it are more capital or lower running costs, never more risk.

## 1. What it trades (trend sleeve; the catalyst sleeve is section 4b)
- **Universe:** 7 liquid, fractionable ETFs: SPY (US large cap), QQQ (Nasdaq 100), IWM (US small cap), EFA (developed international), TLT (long Treasuries), IEF (7 to 10 yr Treasuries), GLD (gold).
- **Never:** options, margin/leverage, short selling, leveraged or inverse ETFs, crypto, single stocks, penny stocks (in the trend sleeve; the experimental paper-only intraday and options sleeves are sections 4c and 4d; the catalyst sleeve trades large-cap stocks and sector ETFs only, section 4b).
  - Why: each of these can lose more than its position size overnight, or decays, or can't be sized for the floor guarantee in section 3. Crypto trades 24/7 and gaps 20 to 40%. With $10,000 there's no diversification benefit that justifies those risks.
- Idle money stays as cash in the Alpaca account.

## 2. Strategy: trend-filtered dual momentum
All signals use **completed daily closes** (the previous session). No intraday signals.

1. **Momentum score** for each ETF = average of its 1, 3, 6 and 12-month total returns (21/63/126/252 trading days).
2. **Eligible** = score > 0 **and** last close above its 200-day simple moving average.
3. **Entry (rebalance day, i.e. the first run of each ISO week):** hold the **top 2** eligible ETFs, each at up to 49% of equity (98% max invested). If only one is eligible it gets 49% and the rest stays cash. If none are eligible, the whole account is cash.
4. **Exit (checked every day):** sell a holding completely if its close falls below its 200-day average. On rebalance days, also sell anything that dropped out of the top 2.
5. **Rebalancing noise filter:** skip trades under $100, and skip drift adjustments under 5% of equity. Risk-budget trims (section 3) are **never** skipped.
6. **Position limits:** max 2 open positions (the `top_n` setting), max 49% of equity in one ETF, after the floor risk budget is applied.
7. **Max risk per trade:** no stop-loss, because Alpaca fractional orders can't rest as GTC stops (see section 4). Risk is controlled with gap-based sizing instead. Each position's assumed worst-case loss is `value × gap_risk`. The sum across all positions may not exceed `equity − $7,200`. At $10,000 equity, the worst case across the whole book is capped at $2,800, and the strategy's realistic loss (a trend exit after a typical decline) is about 5 to 10% of a position.

Why this strategy: it's a well-known, published family (Antonacci's dual momentum, Faber's 200-day trend filter). It needs no prediction and trades about weekly. In the backtest (`backtest_results.md`) it lost far less than SPY in 2008 (+16.5% vs -36.3%), 2020 drawdown (-18.2% vs -33.7%) and 2022 (-9.0% vs -18.7%), which matters more than upside when there's a hard floor. It **lags SPY in strong bull markets** (2015 to now: 8.5% CAGR vs 13.0%).

## 3. Floor rules (IMMUTABLE: the bot may never change these)
| Level | Equity | What happens |
|---|---|---|
| Normal | ≥ $8,000 | Strategy trades normally, within the risk budget. |
| **Defensive** | < $8,000 | **No buys.** Only exits and trims. Holdings run off as trends break. |
| **Halt** | ≤ $7,500 | **Sell everything at market and halt permanently.** `state.json` → `halted: true`. Only the owner can re-enable it (edit `state.json` by hand). The bot must not re-enable itself. |
| Sizing floor | $7,200 | The risk budget is computed against $7,200. That leaves $200 over the hard floor for slippage. |
| Hard floor | $7,000 | Must never be crossed. |

**Gap-proof sizing (the risk budget).** Every run, for the target and for the current book:

    sum over positions of (position value × gap_risk[asset])  ≤  equity − $7,200

`gap_risk` is the assumed worst loss between two bot runs: SPY 30%, EFA 30%, QQQ 35%, IWM 35%, GLD 20%, TLT 15%, IEF 8%, single stocks (anything not listed) 50%. For reference, the worst historical one-day losses are about 20.5% for the S&P 500 (Oct 1987, the all-time record), about 12% for QQQ, 14% for IWM, 9% for GLD and 7% for TLT. If the budget is exceeded, positions are scaled down proportionally. **Even if every holding hit its worst assumed gap at the same time, equity would still be ≥ $7,200.** Examples: at $10,000 equity the bot can hold $8,000 of QQQ+IWM or $9,800 of SPY+GLD. At $8,500 it can hold only $3,710 of QQQ+IWM. At $8,000 it can hold about $2,290. So risk shrinks automatically as equity falls toward the floor (a constant-proportion portfolio insurance, or CPPI, style rule).

Other floor protections:
- The floor check runs **first** in every run, before any data download or signal math.
- If the bot can't read the account (API error), it places **no buys**.
- If the bot misses runs for more than 3 trading days, the first run back is a "safety run": floor check plus trims only, no buys, until a normal run completes.
- Deposits and withdrawals change `net_deposits` in `state.json`. The floor stays at $7,000 in absolute dollars unless the owner edits `strategy.py`.
- **Residual risk (be honest):** the budget protects against gaps up to the assumed sizes. A move beyond them (bigger than 1987 in a broad ETF), a broker failure, or several missed runs during a crash could still breach $7,000. A 1987-sized drop at the $10,000 starting point, with the full $8,000 in QQQ+IWM down 20.5%, would leave about $8,360.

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
- **Size:** max 2 positions. Each is at most 25% of equity and at most $2,500, so a 6% stop costs at most $150, and total catalyst stop-risk is at most $300. **Whole shares** are bought when they fit (at least 70% of the intended size), so the protective stop can rest at Alpaca **GTC** (overnight too); otherwise fractional dollars with a DAY stop.
- **Floor sizing:** single stocks assume a **50%** worst-case gap, sector ETFs 30 to 35%. Catalyst positions only get the floor cushion left after the trend sleeve. The combined book always passes the $7,200 check, and if it doesn't, catalyst positions are cut first.
- **Exits:** stop −6% (resting DAY stop at Alpaca, re-placed every run, also checked each run); target +10%; max hold 5 sessions; HALT sells everything. No trailing stop.
- **Procedure and selection rules:** `CATALYST_PLAYBOOK.md`. **Evidence:** `catalyst_backtest_results.md`.
- **Kill switch:** if catalyst trades average ≤ 0 after 30 closed trades, set `catalyst.enabled=false` in `state.json`.

Gap-risk table change: single stocks (the default) changed from 35% to 50%, and sector ETFs were added at 30 to 35%. Both make sizing more conservative. The floor levels themselves are unchanged.

## 4c. Intraday sleeve: EXPERIMENTAL, PAPER ONLY (added Dec 7, 2026)
The operator wanted something more active on 5- and 15-minute candles. 12 intraday variants were tested (`intraday_research_results.md`), and **none was positive after costs**, in-sample or out-of-sample. The least-bad one runs as a **forward test on paper only**. It refuses to trade if `environment` isn't `paper`.
- **Strategy (first_bar_momentum):**
  - Universe: AAPL MSFT NVDA AMZN GOOGL META TSLA AVGO JPM.
  - At 9:35 ET, once the first 5-minute bar (9:30 to 9:35) has closed: any stock whose first bar closed above its open qualifies.
  - Take up to 2, the largest first-bar gains first. Buy at market (fractional, notional).
  - Protective **stop = the first bar's low**, resting at Alpaca as a DAY stop, plus a 1-minute price check.
  - **No target. Flat by 15:55 ET**, never overnight.
  - Entries only from 9:35 to 9:45. One entry per stock per day.
  - Skips any stock the catalyst sleeve holds; the catalyst sleeve skips stocks this sleeve holds.
- **Allocation:**
  - At most $2,000 per position, at most 2 positions (≤ $4,000, 40% of the bankroll; minimum position $200).
  - Each position's risk (entry − stop) × shares is at most $50.
  - It also stays inside the floor budget: equity − $7,200 ≥ worst case of trend + catalyst + intraday + options, where an intraday position counts 10% of its value (a resting stop, single-stock trading halts at about 5 to 10%, and no overnight hold).
  - No buys unless the desk is NORMAL (≥ $8,000) and not halted.
- **Daily loss limit: $150** (realized plus open). Hitting it sells everything and stops new entries for the day.
- **Kill switch:** the sleeve turns itself off (`intraday.enabled=false`, `killed=true`, alert) if:
  - after **40 closed trades** the average net is ≤ $0, or
  - cumulative sleeve P&L reaches **−$400**.

  Only the operator can turn it back on.
- **Process:** `intraday.py`, started by `start_monitor.sh` together with the monitor. It shares `desk_lock` and `state.json` (`intraday` block). Its trades go to `trades.csv` with `sleeve=intraday`. It logs to `journal.csv` with mode INTRADAY (these rows don't count as a daily run) and writes alerts for the kill switch, the daily limit, errors, and an end-of-day summary. Its stop orders use the `intra-` client-order-id prefix, so run_daily's morning cancel of `desk-` orders leaves them alone. The monitor cancels them only to liquidate on a halt.

## 4d. Options sleeve: EXPERIMENTAL, PAPER ONLY (added Dec 8, 2026; rescaled to $5 wings the same evening)
The operator wanted options on the most liquid ETFs (SPY, QQQ, IWM). Published strategies (tastytrade/spintwig 45DTE 16-delta managed at 50%/21 DTE, Option Alpha, Vesper, Alpaca's own examples) and additional variants were checked (`options_research_results.md`). At **$1 wide** (forced by the old $100 per-trade cap) **everything lost to costs**. After the paper bankroll went to $10,000, **$5-wide** spreads fit. At $5 wide the 16-delta condor is roughly break-even to modestly positive in the model and on real option bars, and **clearly better with no price stop** than with a 2× stop. It is still a **paper forward test**, not proof of an edge; its main job is to measure real fills against mid.
- **Hard limits:** paper only (the sleeve refuses to run, and sends no order, unless both `state.environment` and the client are `paper`). **Defined risk only**: every position is one multi-leg order in which each short option has a long option $5 further out in the same expiry. Never naked, never more short than long legs, never held into expiry day, never exercised.
- **Strategy (SPY weekly iron condor):**
  - At most one entry per ISO week, 10:15 to 14:00 ET, at most **2 open** at once, only when the desk is NORMAL (≥ $8,000), not halted, and holdings match Alpaca.
  - Regime: SPY ~7-day at-the-money implied volatility < 22% (about VIX < 25).
  - Expiry: the listed SPY expiry closest to 7 calendar days out (5 to 9). Skip any expiry window that contains a SPY ex-dividend Friday (third Friday of Mar/Jun/Sep/Dec), to avoid early assignment of short calls.
  - Strikes: short put closest to 16 delta, long put **$5** lower; short call closest to 16 delta, long call **$5** higher.
  - Liquidity: every leg has a bid > 0 and ask − bid ≤ max($0.05, 10% of mid); open interest ≥ 100 when Alpaca's OI figure is ≤ 3 days old.
  - Net credit ≥ **$0.60** at mid (12% of the width). Order: one multi-leg LIMIT for a net credit at mid, then mid − $0.02, mid − $0.04 (20 s each, never below $0.60), else cancel. Up to 3 attempts a day.
- **Exits** (checked every 2 minutes):
  - Target: cost to close ≤ 50% of the credit.
  - **No price stop by default** (`stop_mult` = none): the $5 long wings are the stop. In the model a 2× stop fired on 37% of trades, mostly on intraday spikes that reversed, and turned a positive strategy negative. Set `options.params.stop_mult` to 2.0 in `state.json` to turn it on.
  - Time: 15:45 ET on the trading day before expiry; on expiry day (should never happen) at once.
  - Also on desk HALT and when the kill switch trips.
  - Closing order: multi-leg LIMIT debit stepping $0.02 from mid (target) or from the natural price (time/HALT/stop), and for urgent exits finally up to the full $5 width; alert if it doesn't fill, retried every cycle.
- **Caps:** 1 contract. Max loss per trade = ($5 − credit) × 100 ≤ **$500** (about $370 to $440 in practice). All open options max loss ≤ **$1,000**. Every open spread counts at **100% of its max loss** (or ($5 − its current cost to close) × 100 if that is larger) in every floor-budget check (run_daily, monitor, intraday, catalyst, options): equity − $7,200 ≥ trend + catalyst + intraday worst case + options max loss. Open spreads are marked in desk equity at the cost to close (mid), or at the full $5 width if quotes are missing.
- **Kill switch:** the sleeve turns itself off (`options.enabled=false`, `killed=true`, one alert) after **8 closed trades with average net ≤ $0**, or when cumulative sleeve P&L reaches **−$1,000**. Only the operator can turn it back on.
- **Process:** `options.py`, started by `start_monitor.sh` with the monitor and intraday. It shares `desk_lock` and `state.json` (`options` block). Trades go to `trades.csv` with `sleeve=options`; journal rows use mode OPTIONS; alerts: options_entry, options_exit, options_close_failed, options_kill_switch, options_error, options_partial, options_anomaly. Order ids start with `opt-`, so run_daily's and the monitor's cancels leave them alone.
- **Combined budget at $10,000 (cushion $2,800 above the $7,200 sizing floor):** options max loss ($370 to $440 each, up to $1,000 for two) + intraday at 10% of value (≤ $400 for $4,000 of positions) + catalyst at 50% of a single stock's value ($1,250 for a full $2,500 position) + trend ETFs at 15 to 35%. All four cannot be at their caps at once; each sleeve sizes itself to what is left and the monitor sells catalyst positions first if the book ever exceeds the budget.
- **Not allowed without the operator:** wider spreads than $5, more contracts, other underlyings, 0DTE, or any live trading.

### 4d-1. Options execution fixes (Dec 9, 2026, paper)
- desk.lock is held only for short phases: (A) read state / decide / record the attempt, (C) reload state.json and commit fills. Orders are submitted, polled and cancelled with no lock held (fixes the Dec 9 10:15-10:22 lock hold that made monitor and intraday skip cycles).
- A working broker order is recorded as `options.pending`; if options.py stops mid-walk, the next cycle cancels/adopts it and books any fill.
- Failed entry attempts: at most 3 per day, and at least `attempt_cooldown_min` = 30 min apart (`options.last_attempt_ts`, persisted). A filter/data miss (no candidate condor) is not counted as an attempt.
- Entry price ladder: up to 5 steps of 20 s from the mid credit down to the natural credit (short legs at bid, long wings at ask), never below the $0.60 minimum credit. Before: 3 steps of $0.02. The $500 max-loss cap is unchanged (at $0.60 credit, max loss is $440).

## 5. Daily procedure
See `RUN_SHEET.md`; it's one command (`venv/bin/python run_daily.py`). Orders go through the Alpaca REST API with API keys from environment variables. The desk trades a virtual $10,000 bankroll inside the (default $100,000) paper account; every floor rule applies to that virtual equity. Each trading day: a catalyst scan at about 9:50 AM ET, then the desk at about 10:00 to 10:15 AM ET. `monitor.py` enforces stops, targets and the floor intraday.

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
- every calendar-year restart of the candidate stays above $8,000

Every change is written to `param_changes.csv` and `state.json` (`last_param_change`), and noted in the journal reason. The owner can revert any change by hand.

The bot may **never**: change the floor levels, gap_risk numbers or universe exclusions; add leverage, shorting, crypto, or any options beyond the capped paper-only sleeve in section 4d; raise per-position size above 49%; re-enable itself after a halt; or withdraw or move money. Universe additions (another liquid, fractionable, unleveraged ETF) need the owner's approval (a code/config change).

## 7. Paper only, by design
This edition has **no live-trading code path**: `alpaca_client.py` contains only the Alpaca paper base URL and refuses any other environment, and `run_daily.py` aborts if `state.json` says anything but `paper`. `test_rules.py` pins both facts. Running it against real money would require you to deliberately write that code yourself, and to re-validate the whole system first. Nothing here is a recommendation to do so.

Before trusting even the paper results:
- [ ] Paper ran every trading day for a meaningful stretch with no missed runs, and each run left a journal row.
- [ ] At least one order round trip (buy and sell) filled correctly on paper. The $5 SPY plumbing test runs automatically on the first paper day if nothing else trades.
- [ ] The floor halt was tested in demo mode (`run_daily.py --dry-run --force-open --sim-cash 740`).
- [ ] `monthly_running_cost_usd` set, so profit after costs is tracked.

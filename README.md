# news-then-tape

**A small, rule-based paper-trading desk: Grok finds the news on X, the tape has to agree before anything is bought, and a hard equity floor sits underneath everything.**

> ⚠️ **Disclaimer.** This is **paper-trading research**. It is **not financial advice**, not a recommendation to buy or sell anything, and not an offer of any service. **Past results and paper results do not predict future results.** The backtests here use free data, today's index members (survivorship bias) and simplified fills, and the catalyst idea has never been tested on real historical news. The code is **paper only by design** (see below). If you adapt it for real money you are on your own: you can lose all of it. No warranty (see `LICENSE`).

## What it is

A Python desk that runs once a morning against an [Alpaca](https://alpaca.markets) **paper** account and trades a virtual **$10,000** bankroll with a **$7,000** floor (the defaults were rescaled 10x from $1,000/$700 for the paper test; every dollar figure lives in `strategy.py`/`catalyst.py` and can be changed). It has two main "sleeves" plus two **experimental, paper-only** ones. All share that bankroll and the same floor rules:

| sleeve | idea | cadence |
|---|---|---|
| **Trend** | weekly dual momentum over 7 ETFs, risk-sized so the floor can't be breached by an assumed worst-case gap | rebalance weekly, exits checked daily |
| **Catalyst** | fresh positive news on X (found with Grok live search) **confirmed on the tape** by price and volume, small swing trades with a stop and target | one scan around 9:50 AM ET, entries about 10:00 AM ET |
| **Intraday** (experimental) | first 5-minute bar of 9 megacaps closes green, buy with a stop at the bar's low, flat by 15:55 ET | `intraday.py`, a background process, entries 9:35 to 9:45 ET |
| **Options** (experimental) | weekly SPY iron condor, 16-delta shorts, **$5-wide wings**, defined risk, 1 contract | `options.py`, a background process, entries 10:15 to 14:00 ET, at most one a week |

A background `monitor.py` (no LLM, no API calls to X or xAI) enforces stops, targets and the floor every 2 minutes during market hours. It never buys. `start_monitor.sh` starts it together with `intraday.py` and `options.py`.

## The two strategies

**Trend sleeve** (`strategy.py`, `signals.py`, rules in `RULEBOOK.md`). Universe: SPY, QQQ, IWM, EFA, TLT, IEF, GLD. Momentum score = average of 1, 3, 6 and 12-month returns. An ETF is eligible if its score is above 0 **and** its close is above its 200-day average. Hold the top 2 eligible (up to 49% each); otherwise cash. Signals use completed daily closes only.

**Catalyst sleeve** (`catalyst.py`, selection spec in `CATALYST_PLAYBOOK.md`). Universe: S&P 100 stocks plus the SPDR sector ETFs and SMH, long only.
1. *Scan:* Grok looks for fresh, positive, credibly sourced catalysts on X (earnings beat-and-raise, analyst upgrade, material contract/deal, product or approval, sector move, regulatory relief), with explicit disqualifiers (guidance cut, dilution, short report, meme chatter, binary event within 2 sessions…). At most 5 candidates.
2. *Confirm on the tape* (Alpaca IEX data, at least 15 minutes after the open): gap up **+3% to +10%**, up no more than 10% on the day, **holding the gap** (price ≥ open − 0.5%), projected relative volume **≥ 2×**, previous close above its 20-day average, price ≥ $10. **If the tape doesn't agree, nothing is bought.**
3. *Size:* max 2 positions, each at most 25% of equity and **$2,500** (so a 6% stop risks at most $150; total catalyst stop-risk ≤ $300), further limited by the floor cushion left after the trend sleeve.
4. *Exit:* stop **−6%** (a resting stop order at Alpaca, GTC for whole shares), target **+10%**, max hold **5 sessions**, 5-day re-entry cooldown. No trailing stop (the backtest showed it hurt).

## Experimental sleeves (paper only, forward tests, not edges)

Both were added on request, researched first (published strategies, GitHub examples, X posts, own backtests), and both are **forward tests that refuse to run unless `environment` is `paper`**. Details: `RULEBOOK.md` sections 4c and 4d.

**Intraday sleeve** (`intraday.py`; research in `intraday_research_results.md` from `intraday_research.py`, `intraday_s6_selection.py`, `intraday_sector_cap.py`). Buys up to 2 of 9 megacaps whose first 5-minute bar closed green (largest first-bar gain first), stop at that bar's low, no target, flat by 15:55 ET, at most $2,000 and $50 of risk per position, a $150 daily loss limit, and a kill switch (40 trades averaging ≤ 0, or −$400). **None of the 12 intraday variants tested was positive after costs out of sample**, including this one; a one-stock-per-sector cap also did not help in the held-out year. It exists to measure real fills, not because an edge was found.

**Options sleeve** (`options.py`, `options_model.py`; research in `options_research_results.md` from `options_research.py`, `options_realcheck.py`, `options_width_research.py`). A weekly SPY iron condor (16-delta shorts, **$5 wings**, 5 to 9 days to expiry, credit ≥ $0.60, skips high-volatility and ex-dividend weeks), defined risk only, closed at a 50% profit target or the day before expiry, **no price stop by default** (a 2x stop fired on ~37% of trades, mostly on spikes that reversed, and turned the model negative; `options.params.stop_mult` restores it). Max loss is capped at $500 per trade and $1,000 in total, and every open spread counts at 100% of its max loss in the floor check. At $1 wide, costs ate about 31% of the credit and everything lost. At $5 wide the model and real option bars are modestly positive but thin (the 2006 to 2025 model: about +$15 per trade; real bars since Dec 2025: about +$11 per trade), so treat it as unproven.

**Shared plumbing.** `desk_lock.py` records who holds the lock; the monitor, intraday and options processes wait briefly for it instead of skipping a cycle. The options process releases the lock while waiting for fills, spaces failed entry attempts at least 30 minutes apart (3 a day at most), and walks its limit price from mid toward the natural price, never below the minimum credit. A working order is recorded so a restart can adopt or cancel it.

## Risk rules

These are in `strategy.py` (`FLOOR`) and pinned by tests:

| equity | what happens |
|---|---|
| ≥ $8,000 | normal |
| < $8,000 | **defensive**: no new buys |
| ≤ $7,500 | **halt**: sell everything, `halted: true`, never trade again until a human edits `state.json` |
| $7,200 | sizing floor: every position is sized so that, if **every** holding hit its assumed worst-case gap at once, equity would still be ≥ $7,200 |
| $7,000 | hard floor |

Assumed worst-case gaps: SPY 30%, QQQ 35%, IWM 35%, EFA 30%, GLD 20%, TLT 15%, IEF 8%, sector ETFs 30% (SMH 35%), **any single stock 50%**. Risk shrinks automatically as equity falls toward the floor (CPPI-style). Other protections: any API/data/account error means **no buys**; order POSTs are never auto-retried; a broker/ledger position mismatch disables buys and never oversells; floor check runs first on every run. **Residual risk:** a move beyond the assumed gaps, a broker failure, or several missed runs in a crash could still breach the floor. A floor is a rule in code, not a guarantee.

## What the research says (read this before getting excited)

All numbers below are copied from the result files in this repo; regenerate with the scripts named.

**Trend sleeve** (`backtest_results.md`, from `backtest.py`; Yahoo adjusted daily data 2005 to 2026-12-04, $1,000 start, 5 bps/side slippage):
- Full period (2006 to 2026-12-04): CAGR **9.6%**, max drawdown **−18.4%**, Sharpe ~0.73, vs SPY buy-and-hold CAGR **10.7%**, max drawdown **−55.2%**, Sharpe ~0.62.
- 2015 to 2026-12-04: **8.5%** CAGR vs SPY **13.0%** (max drawdown −18.5% vs −33.7%).
- It **lags SPY in strong bull years** (e.g. 2019: +2.6% vs +31.0%) and lost less in bad ones (2008: +16.5% vs −36.3%; 2022: −9.0% vs −18.7%). It still had losing years (2015: −9.9%, 2022).

**Catalyst sleeve, tape-confirmation proxy** (`catalyst_backtest_results.md`, from `catalyst_backtest.py`; 114 S&P 100 stocks plus sector ETFs, 2018-01 to 2026-12-04, 10 bps/side; **survivorship bias**):
- There is no history of X news to replay, so the backtest tests only the mechanical proxy a news catalyst leaves on the tape: **gap ≥ 3% on ≥ 2× relative volume**, entry at the event-day close (no look-ahead), stop 6% / target 10% / max 5 days: n = 339 events, win 55%, **average +0.75% per trade**, profit factor 1.45, worst trade −13.8%.
- The honest baseline: random entry days with the same filters, same exits, averaged **−0.01%** per trade (profit factor 0.99), so the gap-plus-volume filter does carry something in this sample.
- But it is **not steady**: by calendar year the average per trade ranged from about −0.2% (2023) to +2.6% (2022); 2018, 2019 and 2023 were flat to negative.
- **The part that matters most is untested:** whether adding Grok's X-news selection improves on gap-plus-volume. The live desk has to answer that, slowly. Before the first release there was **no meaningful paper track record** (the paper run had just started); don't read anything into early results.

**Premarket-gap study: tested, then dropped** (`premarket_research_results.md`, from `premarket_data.py`, `premarket_research.py`, `premarket_robustness.py`; Alpaca SIP 5-minute bars incl. extended hours, 118 symbols, 2023-01-04 to 2026-12-04, **115,054 symbol-days**; 5 bps/side, premarket entries 10 bps/side; in-sample 2023-24, out-of-sample 2025-26). The question was whether a premarket gap or an opening setup could be traded before the 10 AM catalyst entry. It couldn't:
- **Gaps up fade.** Buying the open after a gap up and selling the close averaged **−0.07%** (gap 1–2%, n = 7,476), **−0.25%** (2–4%, n = 2,282), **−0.52%** (4–8%, n = 570) and **−0.47%** (8%+, n = 162) per trade.
- **Buying premarket to sell at the open** after a ≥ 1% premarket gap up averaged **−0.24%** per trade (n = 9,428, 8% win rate, negative in all 4 years): the extended-hours spread eats it.
- Gap-and-go (gap ≥ 1%, n = 5,200) averaged **−0.05%** per trade at 5 bps/side and **−0.15%** at 10 bps/side; opening-range breakouts were also negative; gap-down fills were about break-even before extra costs and negative at 10 bps/side.
- Every segment that looked good in-sample (t ≥ 2) **failed out of sample** (e.g. gap-and-go with gap ≥ 2% and high premarket volume: +0.29% in 2023-24, −0.24% in 2025-26).
- The most eye-catching row (gap-down reversal in a bear regime, +0.66% per trade, t = +7.9) was an artifact: the 704 trades fall on only **58 distinct days**; per day it is +0.05% (t = 0.3), more than half the profit is April 2025, and a sleeve that could take 1–2 trades a day earns +0.01% per trade.
- Decision: **no premarket/opening strategy was added.** The one useful takeaway is defensive: a big gap up on news is not a reason to chase the open, which is why the catalyst sleeve waits 15 minutes for confirmation and rejects gaps over 10%.
- A side check on the catalyst entry time (716 gap-up days of 3–10% that held their open at 10:00): average 10:00→close move **−0.33%**, median **−0.03%**, day-clustered t = 0.5, not significant.

## Architecture

```
  ┌────────────────────────────── once a day, ~9:50 AM ET (cron or a Grok Bot routine) ───────────────────────────┐
  │                                                                                                              │
  │  catalyst source                                    run_daily.py                          monitor.py          │
  │  ───────────────                                    ────────────                          ──────────          │
  │  xai_catalyst_scan.py  ─┐                           1 floor check first                   every 2 min, market   │
  │   (xAI API + x_search)  ├─► catalyst_candidates ─►  2 trend sleeve: sells, then buys      hours (no LLM):       │
  │  or a Grok Bot routine ─┘        .json              3 catalyst sleeve:                    · books stop fills    │
  │   (X connector)                  (untrusted         · confirm on tape (Alpaca data)       · stop / target /     │
  │                                   proposals)        · size within floor cushion             max-hold exits      │
  │                                                     · buy + resting stop                  · HALT at ≤ $7,500      │
  │                                                     4 journal.csv / trades.csv / state    · never buys          │
  └──────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
                          shared: state.json (virtual bankroll) · desk.lock · Alpaca PAPER REST only
```

Files: `strategy.py` (rules, floor, sizing), `signals.py` (trend signals), `catalyst.py` (confirmation, sizing, exits), `run_daily.py` (the daily run), `monitor.py` (stops and floor), `intraday.py` and `options.py` (experimental sleeves), `alpaca_client.py` (paper-only REST adapter), `xai_catalyst_scan.py` (catalyst source), `record.py`/`review.py` (journal, bounded monthly self-review), tests, research scripts. Full list: `RUN_SHEET.md`.

## Setup

Requirements: **Linux** (the monitor uses `fcntl` and `/proc`; the rest is portable but untested elsewhere), Python 3.13 (developed and tested on 3.13; other versions are untested), an Alpaca **paper** account, optionally an xAI API key.

```bash
git clone https://github.com/PixelsToOrchestration/news-then-tape.git && cd news-then-tape
python3 -m venv venv && venv/bin/pip install -r requirements.txt pytest
cp .env.example .env            # fill in your PAPER keys (and XAI_API_KEY for the scan). Never commit .env
set -a; source .env; set +a
cp state.example.json state.json
venv/bin/python -m pytest -q    # offline, no keys needed
venv/bin/python run_daily.py --dry-run --force-open     # reads Alpaca, places nothing, writes nothing
```

Config is **environment variables only** (`.env.example`): `ALPACA_PAPER_KEY_ID`, `ALPACA_PAPER_SECRET_KEY`, optional `XAI_API_KEY`, `XAI_MODEL`, `XAI_MAX_TURNS`, `XAI_WEB_SEARCH`, `XAI_DAILY_COST_CAP_USD`, `XAI_COST_WARN_USD`, `MONITOR_POLL_SEC`. Keys are never printed or written to files. `state.json` holds your desk's live state and is git-ignored; `state.example.json` is the clean template.

### Where the catalysts come from: Grok live search on X

The catalyst sleeve needs a `catalyst_candidates.json` each morning. Plain Python can't read X, so there are two interchangeable sources that write the **same file schema**:

1. **`xai_catalyst_scan.py` (standalone).** One call to the xAI Responses API (`POST https://api.x.ai/v1/responses`) with the server-side `x_search` (and `web_search`) tools; Grok runs the X searches. The script gives it the selection rules from `CATALYST_PLAYBOOK.md`, then **validates the answer in code**: symbol in the universe, long only, allowed catalyst type, conviction 1–3, at most 5, and every source URL must be one the API actually returned as a citation or a tool source (a candidate with no grounded URL is rejected). Output feeds `run_daily.py --catalysts` unchanged. X posts are treated as untrusted data. **Status:** checked with one live call on 2026-12-07 (model `grok-4.7`): request shape, tool names, and citation validation all worked. The live payload had no top-level `citations` field; URLs arrived as message annotations and on `web_search_call` sources (covered in `test_xai_scan.py`). A 3-turn scan in that test used about 458k tokens and 24 tool calls and cost about **$1.05**, because the prompt crossed Grok 4.7's 200k long-context threshold (higher token rates). Spend guards: `XAI_MAX_TURNS` (default 3, the setting that was measured) bounds the rounds of tool use; a client-side ledger (`xai_scan_costs.csv`, git-ignored) records the API-reported cost of every call and **refuses to start a scan once today's recorded cost reaches `XAI_DAILY_COST_CAP_USD` (default $3)**; a warning prints if one scan costs more than `XAI_COST_WARN_USD` (default $2); `XAI_WEB_SEARCH=0` drops the web-search tool (unmeasured). The API's `max_tool_calls` parameter is deliberately not used: in a live check it was accepted but **not enforced** (5 searches ran with a cap of 2). Error messages are scrubbed of the key. Check the [pricing page](https://docs.grok.com/developers/pricing).
2. **A Grok Bot routine** that follows `CATALYST_PLAYBOOK.md` with its X connector: see `GROK_BOT_ROUTINE.md`.

Either way the candidates are only *proposals*; `catalyst.py` still requires the tape to confirm them.

### Run the daily job with cron

`run_desk.sh` does: skip if the market is closed → catalyst scan (if `XAI_API_KEY` is set) → `run_daily.py --catalysts …` → print monitor alerts. It fails safe (no buys if anything before trading breaks).

```cron
CRON_TZ=America/New_York
50 9 * * 1-5  /path/to/repo/run_desk.sh >> /path/to/repo/cron.log 2>&1
```

If your cron lacks `CRON_TZ`, set the machine's timezone to US Eastern or convert the hour. `run_daily.py` starts the monitor if it isn't running (`./start_monitor.sh`, idempotent). Check on it with `cat monitor_heartbeat.json`, `tail monitor.log`, `tail journal.csv`. Alerts (halts, monitor trades, errors) are printed at the end of each `run_desk.sh` run via `alerts.py --new --mark`; a midday halt reaches you at the next run unless you add a second cheap cron entry that only runs `venv/bin/python alerts.py --new --mark`. Run `venv/bin/python review.py` (report only) on the first trading day of each month. More detail: `RUN_SHEET.md`.

### Run it as a Grok Bot routine

Instead of cron: create a weekday 9:50 AM ET routine on a Grok Bot with the X connector, with the generic prompt in **`GROK_BOT_ROUTINE.md`**. The routine runs the same scripts; it only replaces cron and `xai_catalyst_scan.py`.

## Paper only, by design

There is no live-trading code path. `alpaca_client.py` contains only the Alpaca paper URL, raises on any other environment, and refuses every request whose host is not the paper API or the market-data API (checked per request, so even a tampered base URL cannot send your keys elsewhere); `run_daily.py` aborts unless `state.json` says `paper`; there are no live key variables. `test_rules.py` pins this. Making it trade real money would mean deliberately writing that yourself and re-validating everything, which this project does not recommend.

## Tests

`venv/bin/python -m pytest -q` runs offline tests with a fake broker (no network, no keys): the floor/risk-budget math, stop/target/max-hold exits, tape confirmation boundaries, sizing caps and cooldown, halt behavior, the monitor, the ledger, the intraday and options sleeves (entries, exits, kill switches, the lock-free fill handling, floor accounting), the paper-only guarantees, and the xAI scan's parsing and validation. Tests use the clean fixtures in `test_fixtures/` and never touch your `state.json`.

## Known limitations

- Small account, small samples; the live catalyst sleeve will take many months to produce enough closed trades to judge (the playbook suggests judging after 20–30).
- Backtests: free daily data, today's index members, simplified fills (stop assumed first on ambiguous days). The catalyst backtest has no news filter.
- Alpaca's free IEX data feed is thin for volume; relative-volume is projected from a typical intraday volume curve.
- The premarket study downloads SIP bars (`premarket_data.py`), which needs an Alpaca data plan that allows them; the live desk itself only uses the free IEX feed.
- Linux only for the monitor. The Alpaca paper account may be reset at any time; the desk will see a position mismatch and stop buying until you reconcile `virtual_bankroll` in `state.json`.
- `xai_catalyst_scan.py` can get expensive: one 3-turn live test cost about $1.05 after crossing the 200k long-context threshold. The daily cost cap, `XAI_MAX_TURNS` and the printed cost are your guards; none is a hard limit set at xAI, so also set a spending limit in the xAI console.

- The intraday and options sleeves are experiments with thin or negative evidence (see above); the real-bar options sample in particular is small. Alpaca's options data is the free indicative feed, so measured fills against mid are the real test.

## License

MIT, see `LICENSE`. Copyright (c) 2026 Madhvi.

# Daily Run Sheet

> Paper trading research. Not financial advice. See the disclaimer in `README.md`.

The desk has two main sleeves: **trend** (weekly ETF rotation, `RULEBOOK.md`) and **catalyst** (X-news swing trades, `CATALYST_PLAYBOOK.md`), plus two experimental paper-only sleeves, **intraday** and **options** (`RULEBOOK.md` 4c and 4d, run by their own background processes). All share one virtual **$10,000** bankroll and the same floor rules: no buys below $8,000, liquidate and halt at $7,500 or less, worst-case gap check at $7,200 or more, never below $7,000.

Two processes run the desk:
- **The daily job** (once a day, by cron or a Grok Bot routine): catalyst scan, trend and catalyst entries, exits, alert relay.
- **`monitor.py`** (a background process, no LLM, no API usage): every 2 minutes during market hours it enforces catalyst stops, targets and max-hold exits and the floor rules (halt at $7,500). It never buys. It writes `monitor.log`, `monitor_heartbeat.json`, and `alerts.jsonl` for anything the owner should hear about.

## The daily job (Mon to Fri, about 9:50 AM ET)
With cron this is just `./run_desk.sh` (see `README.md`). The steps it performs:
1. `venv/bin/python run_daily.py --dry-run`. If it prints `SKIPPED: market closed`, relay alerts (step 5) and stop.
2. Optional: `venv/bin/python catalyst.py --gappers` (after 9:45 ET) lists universe names gapping up on volume.
3. Catalyst scan, written to `catalyst_candidates.json` (an empty candidate list is fine):
   - standalone: `venv/bin/python xai_catalyst_scan.py` (xAI API with live X search, needs `XAI_API_KEY`), or
   - Grok Bot routine: see `GROK_BOT_ROUTINE.md` and `CATALYST_PLAYBOOK.md`.
4. Run the desk (aim for 10:00 to 10:15 ET): `venv/bin/python run_daily.py --catalysts catalyst_candidates.json`. It also checks the heartbeats of the monitor, intraday and options processes and restarts them if one is dead (Linux only; `--no-monitor-check` disables that).
5. Relay what happened since the last run: `venv/bin/python alerts.py --new --mark`. It prints `NO NEW ALERTS` if there are none; CRITICAL lines (halt) come first.
6. Report the `run_daily.py` summary line.

If the catalyst scan fails or you have no key, run `venv/bin/python run_daily.py` without `--catalysts`. The trend sleeve and all exits still run.

**Why not check more often with an LLM?** Every LLM run costs money or plan allowance. The monitor does the frequent checking for free. It can't message anyone, so the daily job relays its alerts. A midday halt reaches you at the next daily run unless you add a second cheap job (for example 4:15 PM ET) that only runs `alerts.py --new --mark`.

Uses the Alpaca REST API directly with API keys from env vars (`.env.example`). Keys are never printed or written to files.

## What to do with the output
- Exit code **0**: nothing needed unless something happened (an order, a mode change, plumbing test step, halt). A line containing `SKIPPED: market closed` means holiday or weekend.
- Exit code **2**: the run aborted. **No buys were placed.** The `ERROR:` line is on stderr and in `journal.csv` as an `ABORTED:` row.
- If the summary says `mode HALT` or `HALTED`: all positions were sold and the desk will not trade again until you re-enable it by hand (`halted` in `state.json`). Nothing in the code ever resets `halted` itself.
- First trading day of a month: run `venv/bin/python review.py` (report only). Apply with `--apply` only if it says the evidence gate is OPEN and names a passing candidate.

Summary line format (SYNTHETIC example):
`2026-01-05 10:00 ET | paper | equity $10,000.00 (virtual $10,000 bankroll; P&L +0.00 vs $10,000; cash $10,000.00; holdings: none) | mode NORMAL | action: ... | reason: ...`

## What run_daily.py does (in order)
1. Requires `state.json` → `environment` to be `paper` (anything else aborts) and uses `ALPACA_PAPER_KEY_ID`/`ALPACA_PAPER_SECRET_KEY` at paper-api.alpaca.markets.
2. Reads the market clock. Closed → prints `SKIPPED: market closed` and exits 0.
3. Applies fills from any order left unresolved by an earlier crashed run.
4. Reads account and positions, checks the account is ACTIVE and not blocked, and builds **the desk's account**: a virtual $10,000 bankroll. The paper account holds far more (default $100,000), so the desk tracks its own cash, positions and fills in `state.json` → `virtual_bankroll`. Equity = virtual cash + virtual positions at the latest price. It never spends more than its virtual cash and never sells more than it owns.
5. **Floor first:** equity ≤ $7,500 → sell everything, write `halted: true`, never buy again. Equity < $8,000 → no buys. (Rules in `strategy.py`.)
6. Cancels any leftover desk orders, then computes signals (`signals.py` logic).
7. Places **sells first** (market, DAY, regular hours, whole-position exits by exact quantity), waits for each to reach a final state (up to 2 minutes, then cancels the remainder), and updates the virtual ledger from the actual fills. Buys happen only if every sell filled. Buys are notional market DAY orders, capped by virtual cash minus $0.50.
8. **Catalyst sleeve:** books any protective stops that filled since the last run, exits on stop, target or max hold (catalyst positions are trimmed first if the combined floor budget is exceeded), then, after the trend buys, confirms `--catalysts` candidates with Alpaca price and volume data and buys at most 2 positions of up to $2,500 (whole shares when they fit). Each gets a protective stop at -6%: GTC for whole shares, DAY for fractional. Every trade goes to `trades.csv` with its catalyst and sources.
9. **Paper plumbing test:** on the **first** paper trading day, if no strategy order filled in that run, buys $5 of SPY and sells it on the next trading day. Tracked in `state.json` → `plumbing`.
10. Appends a row to `journal.csv` and saves `state.json`.

## Monitor (monitor.py)
- Started by `./start_monitor.sh` (idempotent: pidfile plus process check; uses `setsid nohup`). **Linux only** (it checks `/proc` and uses `fcntl`). `run_daily.py` restarts it if its heartbeat is older than 15 minutes.
- Loop: it reads the Alpaca clock. Market closed → sleeps up to 10 minutes at a time. Open → a cycle every 120 s (`MONITOR_POLL_SEC`).
- Each cycle: books filled protective stops; **halts** if desk equity ≤ $7,500 (cancel desk orders, sell everything, `halted=true`, CRITICAL alert); catalyst stop (−6%), target (+10%) and max-hold exits (max hold sells at ≥ 15:50 ET on the 5th session after entry); the combined worst-case check (catalyst first; trend trims after 15:45 ET).
- **It never buys.** It cancels a symbol's resting stop before selling it.
- Shares `state.json`, `journal.csv` and `trades.csv` with run_daily under `desk.lock` (fcntl). run_daily waits for the lock (up to 10 min); the monitor waits up to 90 s, then skips and retries 15 s later. Monitor journal rows have mode `MONITOR`.
- Errors: no orders after an error in a cycle, a line in `monitor.log`, at most one alert per error type per hour; it retries next cycle.
- Check it: `cat monitor_heartbeat.json`, `tail monitor.log`. One-off test: `venv/bin/python monitor.py --once --dry-run --force-open`. Stop it: `kill $(cat monitor.pid)`.

## Intraday sleeve (intraday.py)
- Every 60 s during market hours (Alpaca clock), it runs a cycle under `desk_lock`. If the lock is busy it waits up to 40 s (150 s from 15:50), then skips and retries 10 s later.
- Each cycle:
  - book filled stops;
  - reconcile with the ledger;
  - exits (15:55 flatten, stop price check, daily loss limit, kill switch, desk mode not NORMAL);
  - entries (9:35 to 9:45 only).
- Check it: `cat intraday_heartbeat.json`, `tail intraday.log`, `grep intraday trades.csv`, and the `intraday` block in `state.json` (`stats`, `day`).
- One test pass: `venv/bin/python intraday.py --once --dry-run`. Stop the process: `kill $(cat intraday.pid)`. Turn the sleeve off but keep the process: set `state.json` → `intraday.enabled` to `false`.
- **It must be running at 9:35 ET to trade that day.** The daily routine at 9:50 is too late to restart it for the same morning. If the box was replaced overnight, the sleeve misses that day's entries; nothing else breaks.

## Options sleeve (options.py), EXPERIMENTAL, PAPER ONLY
- Weekly SPY iron condor, 16-delta shorts, $5 wings, ~7 days to expiry, 1 contract, no price stop (target 50% and time exit), max loss ≤ $500 per trade and ≤ $1,000 total, at most 2 open; full rules in RULEBOOK §4d.
- Loop: every 120 s during market hours (`OPTIONS_LOOP_SEC`). Entries 10:15 to 14:00 ET, once per week; exits any time (target 50%, optional stop (off by default), time 15:45 ET the day before expiry, HALT, kill switch).
- Check it: `cat options_heartbeat.json`, `tail options.log`, `grep options trades.csv`, and the `options` block in `state.json` (`positions`, `stats`, `killed`).
- Try it without trading: `venv/bin/python options.py --once --dry-run --force-open` (between 10:15 and 14:00 ET it shows what it would sell; changes nothing).
- Turn it off: set `options.enabled` to false in `state.json` (positions still get managed and closed).

## Desk lock (desk_lock.py)
- One `flock` lock for every process that changes state. The kernel releases it when a process dies, so it can never go stale.
- The holder writes its name, pid and start time to `desk.holder`; a busy lock is reported with the real holder (`skipped: desk lock busy after Ns; holder: intraday 412250 since 15:09:02`).
- Waits: run_daily up to 10 min; monitor 90 s; intraday 40 s (150 s from 15:50, so the 15:55 flatten can't be starved); options 60 s (150 s from 15:40 to 16:00). After a skip, each loop retries after 10 to 15 s instead of a full cycle.

## Safety behaviour
- Any API, data or account error: **no buys**, error logged, exit 2. Order POSTs are never auto-retried (duplicate-order risk). A network failure on an order lookup is checked by `client_order_id` first.
- A position mismatch (the desk thinks it holds something Alpaca doesn't, e.g. after a paper-account reset): buys disabled and the desk never sells more than Alpaca shows. Reconcile `virtual_bankroll` by hand.
- If halted, the only orders ever placed are the sells that flatten remaining positions.
- Missing runs for more than 5 calendar days: the next run is a "safety run" (sells only).

## Flags (`run_daily.py`)
| Flag | Effect |
|---|---|
| `--catalysts FILE` | Catalyst candidates from the morning scan. Without it, the catalyst sleeve only manages exits. |
| `--dry-run` | Reads Alpaca (read-only), computes and prints the plan. **Places no orders and writes no state or journal.** |
| `--no-buys` | Intraday/floor check: sells only (stops, targets, max hold, floor, trend exits). |
| `--force-open` | Dry-run only: pretend the market is open (weekend testing). |
| `--sim-cash X` | Dry-run only: pretend the desk holds X dollars (try 780 for DEFENSIVE, 740 for HALT). |
| `--sim-paper-days N` | Dry-run only: pretend N paper days are already counted. |
| `--verbose` | Dry-run: also print the full signal JSON. |
| `--no-monitor-check` | Don't check or restart the intraday monitor. |

## Files
| File | Purpose |
|---|---|
| `state.example.json` → `state.json` | template (committed) and your live state (git-ignored): environment (`paper` only), halted flag, net deposits, high-water mark, last run/rebalance, `virtual_bankroll`, `plumbing`, adjustable `params` |
| `journal.csv` | one row per run (equity, positions, orders, reason, P&L, costs, drawdown). Created on first run; git-ignored |
| `alpaca_client.py` | REST adapter (paper only) |
| `run_daily.py` | the daily run (both sleeves) |
| `run_desk.sh` | cron wrapper around the daily job |
| `monitor.py`, `start_monitor.sh`, `desk_lock.py`, `alerts.py` | intraday monitor, its idempotent starter, the shared lock, alert writer/reader |
| `monitor.log`, `monitor_heartbeat.json`, `monitor.pid`, `alerts.jsonl`, `alerts_cursor.txt` | monitor output and alert relay state (git-ignored) |
| `intraday.py`, `intraday.log`, `intraday_heartbeat.json`, `intraday.pid` | experimental paper-only intraday sleeve (git-ignored runtime files) |
| `options.py`, `options_model.py`, `options.log`, `options_heartbeat.json`, `options.pid` | experimental paper-only options sleeve and its Black-Scholes helpers |
| `options_research.py`, `options_realcheck.py`, `options_width_research.py`, `options_research_results.md` | options research (model backtest, real-bar check, wing-width study, sources) |
| `intraday_data.py`, `intraday_research.py`, `intraday_s6_selection.py`, `intraday_sector_cap.py`, `intraday_research_results.md` | intraday research (5- and 15-minute bars, 2018 to 2026) |
| `test_fixtures/` | clean state and journal used by the tests (the tests never touch the live files) |
| `catalyst.py`, `universe.py` | catalyst confirmation, sizing, exits; its universe |
| `xai_catalyst_scan.py` | standalone catalyst source (xAI API live X search); writes `catalyst_candidates.json` |
| `x_digest.py` | optional helper for the Grok Bot routine version of the scan |
| `catalyst_candidates.json` | written by the scan, read by run_daily (git-ignored) |
| `trades.csv` | every trade (both sleeves) with reason; catalyst rows include catalyst summary, sources, P&L (git-ignored) |
| `signals.py`, `strategy.py` | rules and signals (also usable by hand: `signals.py --demo`) |
| `record.py`, `review.py` | journal helper, monthly bounded self-review |
| `backtest.py`, `catalyst_backtest.py` + `*_results.md` | backtests and their saved results (Dec 2026 snapshot) |
| `premarket_data.py`, `premarket_research.py`, `premarket_robustness.py`, `premarket_research_results.md` | premarket gap study (downloads Alpaca SIP data into git-ignored `research_data/`) |
| `test_*.py` | offline tests (fake broker, no keys). Run `venv/bin/python -m pytest -q` before changing anything |
| `examples/` | SYNTHETIC samples of the file formats |
| `param_changes.csv` | self-tuning log (created on first change) |

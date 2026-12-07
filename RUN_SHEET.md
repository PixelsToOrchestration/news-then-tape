# Daily Run Sheet

> Paper trading research. Not financial advice. See the disclaimer in `README.md`.

The desk has two sleeves: **trend** (weekly ETF rotation, `RULEBOOK.md`) and **catalyst** (X-news swing trades, `CATALYST_PLAYBOOK.md`). Both share one virtual **$1,000** bankroll and the same floor rules: no buys below $800, liquidate and halt at $750 or less, worst-case gap check at $720 or more, never below $700.

Two processes run the desk:
- **The daily job** (once a day, by cron or a Grok Bot routine): catalyst scan, trend and catalyst entries, exits, alert relay.
- **`monitor.py`** (a background process, no LLM, no API usage): every 2 minutes during market hours it enforces catalyst stops, targets and max-hold exits and the floor rules (halt at $750). It never buys. It writes `monitor.log`, `monitor_heartbeat.json`, and `alerts.jsonl` for anything the owner should hear about.

## The daily job (Mon to Fri, about 9:50 AM ET)
With cron this is just `./run_desk.sh` (see `README.md`). The steps it performs:
1. `venv/bin/python run_daily.py --dry-run`. If it prints `SKIPPED: market closed`, relay alerts (step 5) and stop.
2. Optional: `venv/bin/python catalyst.py --gappers` (after 9:45 ET) lists universe names gapping up on volume.
3. Catalyst scan, written to `catalyst_candidates.json` (an empty candidate list is fine):
   - standalone: `venv/bin/python xai_catalyst_scan.py` (xAI API with live X search, needs `XAI_API_KEY`), or
   - Grok Bot routine: see `GROK_BOT_ROUTINE.md` and `CATALYST_PLAYBOOK.md`.
4. Run the desk (aim for 10:00 to 10:15 ET): `venv/bin/python run_daily.py --catalysts catalyst_candidates.json`. It also checks the monitor's heartbeat and restarts it if it's dead (Linux only; `--no-monitor-check` disables that).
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
`2026-01-05 10:00 ET | paper | equity $1000.00 (virtual $1,000 bankroll; P&L +0.00 vs $1000; cash $1000.00; holdings: none) | mode NORMAL | action: ... | reason: ...`

## What run_daily.py does (in order)
1. Requires `state.json` → `environment` to be `paper` (anything else aborts) and uses `ALPACA_PAPER_KEY_ID`/`ALPACA_PAPER_SECRET_KEY` at paper-api.alpaca.markets.
2. Reads the market clock. Closed → prints `SKIPPED: market closed` and exits 0.
3. Applies fills from any order left unresolved by an earlier crashed run.
4. Reads account and positions, checks the account is ACTIVE and not blocked, and builds **the desk's account**: a virtual $1,000 bankroll. The paper account holds far more (default $100,000), so the desk tracks its own cash, positions and fills in `state.json` → `virtual_bankroll`. Equity = virtual cash + virtual positions at the latest price. It never spends more than its virtual cash and never sells more than it owns.
5. **Floor first:** equity ≤ $750 → sell everything, write `halted: true`, never buy again. Equity < $800 → no buys. (Rules in `strategy.py`.)
6. Cancels any leftover desk orders, then computes signals (`signals.py` logic).
7. Places **sells first** (market, DAY, regular hours, whole-position exits by exact quantity), waits for each to reach a final state (up to 2 minutes, then cancels the remainder), and updates the virtual ledger from the actual fills. Buys happen only if every sell filled. Buys are notional market DAY orders, capped by virtual cash minus $0.50.
8. **Catalyst sleeve:** books any protective stops that filled since the last run, exits on stop, target or max hold (catalyst positions are trimmed first if the combined floor budget is exceeded), then, after the trend buys, confirms `--catalysts` candidates with Alpaca price and volume data and buys at most 2 positions of up to $250 (whole shares when they fit). Each gets a protective stop at -6%: GTC for whole shares, DAY for fractional. Every trade goes to `trades.csv` with its catalyst and sources.
9. **Paper plumbing test:** on the **first** paper trading day, if no strategy order filled in that run, buys $5 of SPY and sells it on the next trading day. Tracked in `state.json` → `plumbing`.
10. Appends a row to `journal.csv` and saves `state.json`.

## Monitor (monitor.py)
- Started by `./start_monitor.sh` (idempotent: pidfile plus process check; uses `setsid nohup`). **Linux only** (it checks `/proc` and uses `fcntl`). `run_daily.py` restarts it if its heartbeat is older than 15 minutes.
- Loop: it reads the Alpaca clock. Market closed → sleeps up to 10 minutes at a time. Open → a cycle every 120 s (`MONITOR_POLL_SEC`).
- Each cycle: books filled protective stops; **halts** if desk equity ≤ $750 (cancel desk orders, sell everything, `halted=true`, CRITICAL alert); catalyst stop (−6%), target (+10%) and max-hold exits (max hold sells at ≥ 15:50 ET on the 5th session after entry); the combined worst-case check (catalyst first; trend trims after 15:45 ET).
- **It never buys.** It cancels a symbol's resting stop before selling it.
- Shares `state.json`, `journal.csv` and `trades.csv` with run_daily under `desk.lock` (fcntl). run_daily waits for the lock; the monitor skips a cycle if it's busy. Monitor journal rows have mode `MONITOR`.
- Errors: no orders after an error in a cycle, a line in `monitor.log`, at most one alert per error type per hour; it retries next cycle.
- Check it: `cat monitor_heartbeat.json`, `tail monitor.log`. One-off test: `venv/bin/python monitor.py --once --dry-run --force-open`. Stop it: `kill $(cat monitor.pid)`.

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

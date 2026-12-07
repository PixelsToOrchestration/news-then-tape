#!/usr/bin/env bash
# Daily job for cron (or any scheduler). PAPER TRADING ONLY.
#   1. skip quietly if the market is closed
#   2. catalyst scan via the xAI API (needs XAI_API_KEY; skipped otherwise)
#   3. run the desk (trend sleeve + catalyst sleeve + exits)
#   4. print any alerts the intraday monitor raised since the last run
# Fails safe: if anything before step 3 breaks, the desk still runs WITHOUT catalysts (exits still run),
# and if the desk itself errors, no buys are placed (run_daily.py exits 2).
# Schedule it for about 09:50 America/New_York, Mon-Fri. See README.md.
set -u
cd "$(dirname "$0")" || exit 1
if [ -f .env ]; then set -a; . ./.env; set +a; fi
PY=venv/bin/python
if [ ! -x "$PY" ]; then
  echo "ERROR: venv missing. Run: python3 -m venv venv && venv/bin/pip install -r requirements.txt"; exit 2
fi
if [ ! -f state.json ]; then cp state.example.json state.json && echo "created state.json from state.example.json"; fi

# 1. market open?  (a dry run reads Alpaca, places nothing, writes nothing)
probe=$("$PY" run_daily.py --dry-run --no-monitor-check 2>&1); rc=$?
if echo "$probe" | grep -q "SKIPPED: market closed"; then
  echo "$probe" | grep "SKIPPED"; "$PY" alerts.py --new --mark; exit 0
fi
if [ $rc -ne 0 ]; then echo "$probe"; echo "ABORTED before trading (dry run failed). No orders placed."; exit 2; fi

# 2. catalysts (optional)
rm -f catalyst_candidates.json
if [ -n "${XAI_API_KEY:-}" ]; then
  "$PY" xai_catalyst_scan.py || echo "catalyst scan failed; continuing without new catalysts"
else
  echo "XAI_API_KEY not set: catalyst sleeve will only manage exits (or provide catalyst_candidates.json yourself)"
fi

# 3. the desk
if [ -f catalyst_candidates.json ]; then "$PY" run_daily.py --catalysts catalyst_candidates.json; else "$PY" run_daily.py; fi
rc=$?

# 4. alerts from the intraday monitor
"$PY" alerts.py --new --mark
exit $rc

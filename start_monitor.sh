#!/usr/bin/env bash
# Idempotent: starts the desk's background processes only if they are not already running:
#   monitor.py   (stops/targets/floor; never buys)
#   intraday.py  (EXPERIMENTAL paper-only intraday sleeve)
#   options.py   (EXPERIMENTAL paper-only options sleeve: weekly SPY iron condor)
# Safe to call any time (run_daily calls it via its heartbeat check; the daily routine calls it first).
cd "$(dirname "$0")" || exit 1
if [ ! -x venv/bin/python ]; then
  python3 -m venv venv && venv/bin/pip install -q -r requirements.txt || { echo "venv setup failed"; exit 1; }
fi
if [ -z "$ALPACA_PAPER_KEY_ID" ]; then
  echo "WARNING: Alpaca key env vars not set in this shell; processes will fail to authenticate"
fi
rc=0
for NAME in monitor intraday options; do
  PIDFILE=$NAME.pid
  if [ -f "$PIDFILE" ]; then
    PID=$(cat "$PIDFILE" 2>/dev/null)
    if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null && grep -q "$NAME.py" "/proc/$PID/cmdline" 2>/dev/null; then
      echo "$NAME already running (pid $PID)"
      continue
    fi
  fi
  setsid nohup venv/bin/python $NAME.py >> $NAME.log 2>&1 < /dev/null &
  echo $! > "$PIDFILE"
  sleep 2
  if kill -0 "$(cat $PIDFILE)" 2>/dev/null; then echo "$NAME started (pid $(cat $PIDFILE))"; else echo "$NAME failed to start; see $NAME.log"; rc=1; fi
done
exit $rc

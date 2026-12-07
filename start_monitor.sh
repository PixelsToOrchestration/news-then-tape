#!/usr/bin/env bash
# Idempotent: starts monitor.py in the background only if it is not already running.
# Safe to call any time (the daily run calls it; also after a box replacement).
cd "$(dirname "$0")" || exit 1
PIDFILE=monitor.pid
if [ -f "$PIDFILE" ]; then
  PID=$(cat "$PIDFILE" 2>/dev/null)
  if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null && grep -q "monitor.py" "/proc/$PID/cmdline" 2>/dev/null; then
    echo "monitor already running (pid $PID)"
    exit 0
  fi
fi
if [ ! -x venv/bin/python ]; then
  python3 -m venv venv && venv/bin/pip install -q -r requirements.txt || { echo "venv setup failed"; exit 1; }
fi
if [ -z "$ALPACA_PAPER_KEY_ID" ]; then
  echo "WARNING: Alpaca key env vars not set in this shell; monitor will fail to authenticate"
fi
setsid nohup venv/bin/python monitor.py >> monitor.log 2>&1 < /dev/null &
echo $! > "$PIDFILE"
sleep 2
if kill -0 "$(cat $PIDFILE)" 2>/dev/null; then echo "monitor started (pid $(cat $PIDFILE))"; else echo "monitor failed to start; see monitor.log"; exit 1; fi

"""Alerts that need the owner's attention (halt, errors, trades made by the monitor).

Writers: alert(kind, message, severity, **data) appends one JSON line to alerts.jsonl.
Reader (the daily routine): `venv/bin/python alerts.py --new --mark`
  prints every alert not yet relayed (oldest first) and marks them relayed (alerts_cursor.txt).
  Prints "NO NEW ALERTS" if there are none.
"""
from __future__ import annotations
import argparse, datetime as dt, json, sys
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
ET = ZoneInfo("America/New_York")
FILE, CURSOR = HERE / "alerts.jsonl", HERE / "alerts_cursor.txt"


def alert(kind: str, message: str, severity: str = "info", **data):
    row = {"ts": dt.datetime.now(ET).isoformat(timespec="seconds"), "kind": kind, "severity": severity,
           "message": message, **data}
    with open(FILE, "a") as f:
        f.write(json.dumps(row, default=str) + "\n")


def new_alerts():
    if not FILE.exists():
        return [], 0
    lines = FILE.read_text().splitlines()
    done = int(CURSOR.read_text().strip() or 0) if CURSOR.exists() else 0
    return [json.loads(l) for l in lines[done:] if l.strip()], len(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--new", action="store_true"); ap.add_argument("--mark", action="store_true")
    a = ap.parse_args()
    rows, n = new_alerts()
    if not rows:
        print("NO NEW ALERTS")
    for r in rows:
        print(f"[{r['severity'].upper()}] {r['ts']} {r['kind']}: {r['message']}")
    if a.mark:
        CURSOR.write_text(str(n))


if __name__ == "__main__":
    sys.exit(main())

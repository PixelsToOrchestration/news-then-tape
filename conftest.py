"""Shared pytest setup: pin the desk clock to a fixed intraday time.

run_daily.run() reads the wall clock, and the catalyst sleeve rejects entries in the first
15 minutes after the 9:30 ET open. Without this, tests that open a catalyst position fail
whenever the suite runs before 9:45 ET (this happened in CI at 9:07 ET). The pinned time is
11:00 ET on today's date; the fake broker always reports the market as open. Tests can ask for
the ``fixed_desk_clock`` fixture to learn the pinned time. Production never sets
run_daily._NOW_OVERRIDE.
"""
import datetime as dt

import pytest

import run_daily as rd


@pytest.fixture(autouse=True)
def fixed_desk_clock(monkeypatch):
    fixed = dt.datetime.now(rd.ET).replace(hour=11, minute=0, second=0, microsecond=0)
    monkeypatch.setattr(rd, "_NOW_OVERRIDE", fixed)
    return fixed

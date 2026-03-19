"""Time zone helpers."""

from __future__ import annotations

from zoneinfo import ZoneInfo


def london_tz() -> ZoneInfo:
    return ZoneInfo("Europe/London")


def new_york_tz() -> ZoneInfo:
    return ZoneInfo("America/New_York")

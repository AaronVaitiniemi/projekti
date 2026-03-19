from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from .trading_types import BarRecord

PIP_SIZE = 0.0001
LONDON_TZ = ZoneInfo("Europe/London")


DayBars = tuple[date, list[BarRecord]]

_ADR_CACHE: dict[int, dict[date, float | None]] = {}


def compute_daily_adr_pips(days: list[DayBars], lookback: int = 20) -> dict[date, float | None]:
    daily_ranges: list[tuple[date, float]] = []
    for d, bars in sorted(days, key=lambda item: item[0]):
        if not bars:
            continue
        highs = max(bar.high for bar in bars)
        lows = min(bar.low for bar in bars)
        daily_ranges.append((d, (highs - lows) / PIP_SIZE))

    adr: dict[date, float | None] = {}
    for i in range(len(daily_ranges)):
        if i < lookback:
            adr[daily_ranges[i][0]] = None
            continue
        window = daily_ranges[i - lookback : i]
        if len(window) < lookback:
            adr[daily_ranges[i][0]] = None
            continue
        avg = sum(item[1] for item in window) / float(len(window))
        adr[daily_ranges[i][0]] = avg
    return adr


def _parse_time(value: str) -> time:
    parts = value.split(":")
    if len(parts) != 2:
        raise ValueError(f"Invalid time string: {value}")
    hour = int(parts[0])
    minute = int(parts[1])
    return time(hour=hour, minute=minute)


def _london_dt(day: date, t: time) -> datetime:
    return datetime.combine(day, t).replace(tzinfo=LONDON_TZ)


def compute_opening_range_features(
    day_bars: list[DayBars],
    london_date: date,
    or_start: str = "08:00",
    or_minutes: int = 15,
    eval_end: str = "12:00",
) -> dict[str, Any] | None:
    if or_minutes not in (15, 30):
        raise ValueError("or_minutes must be 15 or 30")

    if not day_bars:
        return None

    cache_key = id(day_bars)
    adr_lookup = _ADR_CACHE.get(cache_key)
    if adr_lookup is None:
        adr_lookup = compute_daily_adr_pips(day_bars)
        _ADR_CACHE[cache_key] = adr_lookup

    bars_map = dict(day_bars)
    bars = bars_map.get(london_date)
    if not bars:
        return None

    or_start_time = _parse_time(or_start)
    or_end_time = (datetime.combine(london_date, or_start_time) + timedelta(minutes=or_minutes)).time()
    eval_end_time = _parse_time(eval_end)

    or_start_dt = _london_dt(london_date, or_start_time)
    or_end_dt = _london_dt(london_date, or_end_time)
    eval_end_dt = _london_dt(london_date, eval_end_time)

    or_bars: list[BarRecord] = []
    eval_bars: list[BarRecord] = []
    for bar in bars:
        local_ts = bar.timestamp.astimezone(LONDON_TZ)
        if or_start_dt <= local_ts < or_end_dt:
            or_bars.append(bar)
        elif or_end_dt <= local_ts < eval_end_dt:
            eval_bars.append(bar)

    if not or_bars or not eval_bars:
        return None

    or_high = max(bar.high for bar in or_bars)
    or_low = min(bar.low for bar in or_bars)

    max_high = max(bar.high for bar in eval_bars)
    min_low = min(bar.low for bar in eval_bars)
    mfe_up_pips = (max_high - or_high) / PIP_SIZE
    mfe_dn_pips = (or_low - min_low) / PIP_SIZE

    first_break_side: str | None = None
    time_to_break_min: int | None = None
    broke_up = False
    broke_dn = False

    for bar in eval_bars:
        local_ts = bar.timestamp.astimezone(LONDON_TZ)
        up = bar.high >= or_high
        dn = bar.low <= or_low
        if up:
            broke_up = True
        if dn:
            broke_dn = True
        if first_break_side is None and (up or dn):
            if up and dn:
                first_break_side = "both"
            elif up:
                first_break_side = "up"
            else:
                first_break_side = "down"
            time_to_break_min = int((local_ts - or_end_dt).total_seconds() // 60)

    both_sides_broke = broke_up and broke_dn

    max_close_outside = 0.0
    for bar in eval_bars:
        if bar.close > or_high:
            max_close_outside = max(max_close_outside, bar.close - or_high)
        elif bar.close < or_low:
            max_close_outside = max(max_close_outside, or_low - bar.close)

    adr_20 = adr_lookup.get(london_date)
    or_pips = (or_high - or_low) / PIP_SIZE
    or_pct_adr = (or_pips / adr_20) if adr_20 else None

    return {
        "date": london_date.isoformat(),
        "or_minutes": or_minutes,
        "or_high": or_high,
        "or_low": or_low,
        "or_pips": or_pips,
        "or_pct_adr": or_pct_adr,
        "mfe_up_pips": mfe_up_pips,
        "mfe_dn_pips": mfe_dn_pips,
        "time_to_break_min": time_to_break_min,
        "both_sides_broke": both_sides_broke,
        "first_break_side": first_break_side,
        "max_close_outside_pips": max_close_outside / PIP_SIZE,
        "adr_20_pips": adr_20,
    }

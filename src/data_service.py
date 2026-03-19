from __future__ import annotations

import csv
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import Iterable

from src.trading_types import BarRecord

from zoneinfo import ZoneInfo

LONDON_TZ = ZoneInfo("Europe/London")

PRICE_COLS = (
    "bid_open",
    "bid_high",
    "bid_low",
    "bid_close",
    "ask_open",
    "ask_high",
    "ask_low",
    "ask_close",
    "mid_open",
    "mid_high",
    "mid_low",
    "mid_close",
)


def group_bars_by_london_date(bars: Iterable[BarRecord]) -> dict[date, list[BarRecord]]:
    grouped: dict[date, list[BarRecord]] = defaultdict(list)
    for b in bars:
        london_day = b.timestamp.astimezone(LONDON_TZ).date()
        grouped[london_day].append(b)

    for d in grouped:
        grouped[d].sort(key=lambda x: x.timestamp)

    return dict(grouped)


def group_bars_by_date(bars: Iterable[BarRecord]) -> dict[date, list[BarRecord]]:
    grouped: dict[date, list[BarRecord]] = defaultdict(list)
    for b in bars:
        grouped[b.timestamp.date()].append(b)

    # Ensure bars are time-sorted within each date (important for session slicing)
    for d in grouped:
        grouped[d].sort(key=lambda x: x.timestamp)

    return dict(grouped)


def _parse_mt_timestamp(d: str, t: str) -> datetime:
    # MT export: 2025.11.10 and 00:05:00 (no timezone). Assume UTC.
    return datetime.strptime(f"{d} {t}", "%Y.%m.%d %H:%M:%S").replace(tzinfo=ZoneInfo("UTC"))

def _parse_timestamp(ts: str) -> datetime:
    # Example: "2016-01-03 22:00:00+0000"
    try:
        return datetime.strptime(ts, "%Y-%m-%d %H:%M:%S%z")
    except ValueError:
        dt = datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")
        return dt.replace(tzinfo=ZoneInfo("UTC"))


def load_bars(path: Path) -> list[BarRecord]:
    bars: list[BarRecord] = []
    filtered_invalid_prices = 0

    with path.open("r", encoding="utf-8", newline="") as f:
        # Detect delimiter from header line
        first_line = f.readline()
        if not first_line:
            return []
        delimiter = "\t" if "\t" in first_line else ","
        f.seek(0)

        reader = csv.DictReader(f, delimiter=delimiter)
        if not reader.fieldnames:
            return []

        cols = set(reader.fieldnames)

        # --- MetaTrader TSV schema ---
        is_mt = {"<DATE>", "<TIME>", "<OPEN>", "<HIGH>", "<LOW>", "<CLOSE>"}.issubset(cols)
        if is_mt:
            for row in reader:
                try:
                    ts = _parse_mt_timestamp(row["<DATE>"], row["<TIME>"])
                    o = float(row["<OPEN>"])
                    h = float(row["<HIGH>"])
                    l = float(row["<LOW>"])
                    c = float(row["<CLOSE>"])
                    tick_vol = float(row.get("<TICKVOL>", 0.0) or 0.0)
                    spread = float(row.get("<SPREAD>", 0.0) or 0.0)

                    bars.append(
                        BarRecord(
                            timestamp=ts,
                            open=o,
                            high=h,
                            low=l,
                            close=c,
                            tick_volume=tick_vol,
                            volume=float(row.get("<VOL>", tick_vol) or tick_vol),
                            spread=spread,
                        )
                    )
                except Exception:
                    continue

            bars.sort(key=lambda b: b.timestamp)
            return bars

        # --- Existing schemas (your current logic) ---
        has_full_price_cols = set(PRICE_COLS).issubset(cols)
        has_mid = {"mid_open", "mid_high", "mid_low", "mid_close"}.issubset(cols)
        has_spread_mean = "spread_mean" in cols
        has_tick_volume = "tick_volume" in cols
        has_ohlc = {"open", "high", "low", "close"}.issubset(cols)

        if not (has_mid or has_ohlc):
            return []

        for row in reader:
            try:
                ts = _parse_timestamp(row["timestamp"])

                if has_full_price_cols:
                    if any(float(row[c]) <= 0 for c in PRICE_COLS):
                        filtered_invalid_prices += 1
                        continue

                if has_mid:
                    o = float(row["mid_open"])
                    h = float(row["mid_high"])
                    l = float(row["mid_low"])
                    c = float(row["mid_close"])
                    spread = float(row["spread_mean"]) if has_spread_mean else 0.0
                    tick_vol = float(row["tick_volume"]) if has_tick_volume else 0.0
                else:
                    o = float(row["open"])
                    h = float(row["high"])
                    l = float(row["low"])
                    c = float(row["close"])
                    spread = float(row.get("spread", 0.0) or 0.0)
                    tick_vol = float(row.get("tick_volume", 0.0) or 0.0)

                bars.append(
                    BarRecord(
                        timestamp=ts,
                        open=o,
                        high=h,
                        low=l,
                        close=c,
                        tick_volume=tick_vol,
                        volume=tick_vol,
                        spread=spread,
                    )
                )

            except Exception:
                continue

    bars.sort(key=lambda b: b.timestamp)
    if has_full_price_cols:
        print(f"Filtered {filtered_invalid_prices} invalid price rows (<=0)")
    return bars

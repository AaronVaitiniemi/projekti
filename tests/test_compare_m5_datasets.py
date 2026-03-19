from __future__ import annotations

from pathlib import Path

import pandas as pd

from scripts.compare_m5_datasets import (
    _detect_timestamp_series,
    _normalize_ohlc_columns,
    _filter_range,
)
from scripts.extract_year_slice import extract_year_slice


def _write_csv(tmp_path: Path, name: str, df: pd.DataFrame) -> Path:
    path = tmp_path / name
    df.to_csv(path, index=False)
    return path


def test_detect_timestamp_series_with_date_time_columns() -> None:
    df = pd.DataFrame(
        {
            "Date": ["2025-01-02", "2025-01-02"],
            "Time": ["00:00:00", "00:05:00"],
            "Open": [1.0, 1.1],
            "High": [1.2, 1.3],
            "Low": [0.9, 1.0],
            "Close": [1.1, 1.2],
        }
    )
    ts = _detect_timestamp_series(df)
    assert ts.notna().all()
    assert ts.iloc[0].hour == 0


def test_normalize_ohlc_columns_prefers_bid() -> None:
    df = pd.DataFrame(
        {
            "timestamp": ["2025-01-02 00:00:00"],
            "Bid_Open": [1.0],
            "Bid_High": [1.2],
            "Bid_Low": [0.9],
            "Bid_Close": [1.1],
            "Ask_Open": [1.01],
            "Ask_High": [1.21],
            "Ask_Low": [0.91],
            "Ask_Close": [1.11],
        }
    )
    normalized, info = _normalize_ohlc_columns(df, prefer_bid=True)
    assert info["source"] == "bid"
    assert all(col in normalized.columns for col in ["open", "high", "low", "close"])
    assert "ask_open" in normalized.columns


def test_filter_range_inclusive(tmp_path: Path) -> None:
    df = pd.DataFrame(
        {
            "timestamp": [
                "2025-01-01 23:55:00",
                "2025-01-02 00:00:00",
                "2025-12-31 23:55:00",
                "2026-01-01 00:00:00",
            ],
            "open": [1, 2, 3, 4],
            "high": [1, 2, 3, 4],
            "low": [1, 2, 3, 4],
            "close": [1, 2, 3, 4],
        }
    )
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    filtered = _filter_range(df, "2025-01-02", "2025-12-31")
    assert len(filtered) == 2


def test_extract_year_slice(tmp_path: Path) -> None:
    df = pd.DataFrame(
        {
            "Date": ["2024-12-31", "2025-01-02", "2025-12-31", "2026-01-01"],
            "Time": ["23:55:00", "00:00:00", "23:55:00", "00:00:00"],
            "Open": [1, 2, 3, 4],
            "High": [1, 2, 3, 4],
            "Low": [1, 2, 3, 4],
            "Close": [1, 2, 3, 4],
        }
    )
    in_csv = _write_csv(tmp_path, "input.csv", df)
    out_csv = tmp_path / "slice.csv"
    count = extract_year_slice(in_csv, out_csv, "2025-01-02", "2025-12-31")
    out_df = pd.read_csv(out_csv)
    assert count == 2
    assert len(out_df) == 2

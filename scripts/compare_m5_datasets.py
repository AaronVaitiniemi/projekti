"""Compare two M5 datasets for a specific date range.

Usage examples:
  python scripts/compare_m5_datasets.py --mt5_csv data/GBPUSD_M5_202501020000_202512312355.csv --tick_csv data/GBPUSD_M5_tickbuilt.csv --out_dir out/compare_gbpusd_2025 --start 2025-01-02 --end 2025-12-31
  python scripts/compare_m5_datasets.py --mt5_csv data/mt5.csv --tick_csv data/tick.csv
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import pandas as pd

PIP_SIZE_GBPUSD = 0.0001
DEFAULT_OUT_DIR = Path("out") / "compare_gbpusd_2025"


def _clean_col_name(name: str) -> str:
    cleaned = name.strip()
    if cleaned.startswith("<") and cleaned.endswith(">"):
        cleaned = cleaned[1:-1]
    return cleaned.strip().lower()


def _clean_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [_clean_col_name(col) for col in df.columns]
    return df


def _read_csv_detect(path: Path) -> pd.DataFrame:
    with path.open("r", encoding="utf-8", errors="ignore") as f:
        first_line = f.readline()
    sep = "\t" if "\t" in first_line else ","
    return pd.read_csv(path, sep=sep)


def _combine_date_time(df: pd.DataFrame, date_col: str, time_col: str) -> pd.Series:
    return df[date_col].astype(str).str.strip() + " " + df[time_col].astype(str).str.strip()


def _detect_timestamp_series(df: pd.DataFrame) -> pd.Series:
    lower_map = {str(c).lower(): c for c in df.columns}
    date_col = lower_map.get("date")
    time_col = lower_map.get("time")
    if date_col and time_col:
        return pd.to_datetime(_combine_date_time(df, date_col, time_col), errors="coerce")

    for key in ("datetime", "timestamp", "time", "date"):
        col = lower_map.get(key)
        if col:
            return pd.to_datetime(df[col], errors="coerce")

    raise SystemExit(
        "Could not detect timestamp column. Expected one of: datetime, timestamp, time, date, or Date+Time."
    )


def _normalize_timezone(ts: pd.Series) -> pd.Series:
    ts = pd.to_datetime(ts, errors="coerce")
    if hasattr(ts.dt, "tz") and ts.dt.tz is not None:
        return ts.dt.tz_localize(None)
    return ts


def _normalize_ohlc_columns(df: pd.DataFrame, prefer_bid: bool = True) -> tuple[pd.DataFrame, dict]:
    lower_map = {c.lower(): c for c in df.columns}

    def find_group(prefix: str) -> dict[str, str] | None:
        mapping: dict[str, str] = {}
        for name in ("open", "high", "low", "close"):
            if prefix:
                candidates = (f"{prefix}{name}", f"{prefix}_{name}")
            else:
                candidates = (name,)
            col = None
            for cand in candidates:
                col = lower_map.get(cand)
                if col:
                    break
            if not col:
                return None
            mapping[name] = col
        return mapping

    bid = find_group("bid")
    ask = find_group("ask")
    standard = find_group("")

    source = None
    base = None
    if prefer_bid and bid:
        source = "bid"
        base = bid
    elif standard:
        source = "standard"
        base = standard
    elif bid:
        source = "bid"
        base = bid

    if base is None:
        raise SystemExit(
            "Could not detect OHLC columns. Expected open/high/low/close or bid_open/bid_high/bid_low/bid_close."
        )

    out = df.copy()
    for name, col in base.items():
        out = out.rename(columns={col: name})

    if ask:
        for name, col in ask.items():
            out = out.rename(columns={col: f"ask_{name}"})

    return out, {"source": source, "has_ask": bool(ask)}


def _prepare_m5_dataframe(df: pd.DataFrame, label: str) -> tuple[pd.DataFrame, dict]:
    ts = _detect_timestamp_series(df)
    ts = _normalize_timezone(ts)
    if ts.isna().all():
        raise SystemExit(f"{label}: timestamp parsing failed (all values are NaT).")

    na_count = int(ts.isna().sum())
    if na_count:
        logging.warning("%s: dropping %d rows with invalid timestamps.", label, na_count)
        df = df.loc[~ts.isna()].copy()
        ts = ts.loc[~ts.isna()]

    df = df.copy()
    existing_ts_cols = [col for col in df.columns if col.lower() == "timestamp"]
    if existing_ts_cols:
        df = df.drop(columns=existing_ts_cols)
    df.insert(0, "timestamp", ts.values)

    df, ohlc_info = _normalize_ohlc_columns(df, prefer_bid=True)

    dupes = int(df.duplicated("timestamp").sum())
    if dupes:
        logging.warning("%s: dropping %d duplicate timestamps.", label, dupes)
        df = df.drop_duplicates(subset="timestamp", keep="first")

    df = df.sort_values("timestamp").reset_index(drop=True)

    meta = {"dupe_rows": dupes}
    meta.update(ohlc_info)
    return df, meta


def _prepare_mt5_dataframe(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    df = _clean_columns(df)
    ts = _detect_timestamp_series(df)
    ts = _normalize_timezone(ts)
    if ts.isna().all():
        raise SystemExit("mt5: timestamp parsing failed (all values are NaT).")

    na_count = int(ts.isna().sum())
    if na_count:
        logging.warning("mt5: dropping %d rows with invalid timestamps.", na_count)
        df = df.loc[~ts.isna()].copy()
        ts = ts.loc[~ts.isna()]

    existing_ts_cols = [col for col in df.columns if col.lower() == "timestamp"]
    if existing_ts_cols:
        df = df.drop(columns=existing_ts_cols)
    df.insert(0, "timestamp", ts.values)

    required = ["open", "high", "low", "close"]
    missing = [col for col in required if col not in df.columns]
    if missing:
        raise SystemExit(f"mt5: missing required columns: {missing}")

    df = df.sort_values("timestamp").reset_index(drop=True)
    dupes = int(df.duplicated("timestamp").sum())
    if dupes:
        logging.warning("mt5: dropping %d duplicate timestamps.", dupes)
        df = df.drop_duplicates(subset="timestamp", keep="first")

    return df, {"source": "mt5", "dupe_rows": dupes}


def _prepare_tick_dataframe(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    df = _clean_columns(df)
    if "timestamp" not in df.columns:
        raise SystemExit("tick: missing required column 'timestamp'.")
    ts = _normalize_timezone(pd.to_datetime(df["timestamp"], errors="coerce"))
    if ts.isna().all():
        raise SystemExit("tick: timestamp parsing failed (all values are NaT).")

    na_count = int(ts.isna().sum())
    if na_count:
        logging.warning("tick: dropping %d rows with invalid timestamps.", na_count)
        df = df.loc[~ts.isna()].copy()
        ts = ts.loc[~ts.isna()]

    df = df.drop(columns=["timestamp"])
    df.insert(0, "timestamp", ts.values)

    required = ["bid_open", "bid_high", "bid_low", "bid_close"]
    missing = [col for col in required if col not in df.columns]
    if missing:
        raise SystemExit(f"tick: missing required columns: {missing}")

    df = df.rename(
        columns={
            "bid_open": "open",
            "bid_high": "high",
            "bid_low": "low",
            "bid_close": "close",
        }
    )

    df = df.sort_values("timestamp").reset_index(drop=True)
    dupes = int(df.duplicated("timestamp").sum())
    if dupes:
        logging.warning("tick: dropping %d duplicate timestamps.", dupes)
        df = df.drop_duplicates(subset="timestamp", keep="first")

    return df, {"source": "tick_bid", "dupe_rows": dupes}


def _filter_range(df: pd.DataFrame, start: str, end: str) -> pd.DataFrame:
    start_ts = pd.to_datetime(start)
    end_ts = pd.to_datetime(end) + pd.Timedelta(days=1) - pd.Timedelta(nanoseconds=1)
    return df[(df["timestamp"] >= start_ts) & (df["timestamp"] <= end_ts)].copy()


def _diff_thresholds(values: pd.Series, thresholds: list[float]) -> dict[str, float]:
    total = len(values)
    if total == 0:
        return {f"pct_gt_{thresh}": 0.0 for thresh in thresholds}
    return {f"pct_gt_{thresh}": float((values > thresh).mean()) * 100.0 for thresh in thresholds}


def _range_stats(values: pd.Series) -> dict[str, float]:
    if values.empty:
        return {"min": 0.0, "max": 0.0, "mean": 0.0, "median": 0.0, "p95": 0.0}
    return {
        "min": float(values.min()),
        "max": float(values.max()),
        "mean": float(values.mean()),
        "median": float(values.median()),
        "p95": float(values.quantile(0.95)),
    }


def compare_m5_datasets(
    mt5_csv: Path,
    tick_csv: Path,
    out_dir: Path,
    start: str,
    end: str,
) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)

    mt5_df = _read_csv_detect(mt5_csv)
    tick_df = _read_csv_detect(tick_csv)

    mt5_df, mt5_meta = _prepare_mt5_dataframe(mt5_df)
    tick_df, tick_meta = _prepare_tick_dataframe(tick_df)

    mt5_filtered = _filter_range(mt5_df, start, end)
    tick_filtered = _filter_range(tick_df, start, end)

    mt5_ts = pd.Index(mt5_filtered["timestamp"])
    tick_ts = pd.Index(tick_filtered["timestamp"])

    overlap_index = mt5_ts.intersection(tick_ts)
    missing_in_mt5 = tick_ts.difference(mt5_ts)
    missing_in_tick = mt5_ts.difference(tick_ts)

    overlap = mt5_filtered.merge(
        tick_filtered,
        on="timestamp",
        how="inner",
        suffixes=("_mt5", "_tick"),
    )

    if overlap.empty:
        raise SystemExit("No overlapping timestamps found between datasets after filtering.")

    pip = PIP_SIZE_GBPUSD
    for col in ("open", "high", "low", "close"):
        overlap[f"diff_{col}_pips"] = (overlap[f"{col}_mt5"] - overlap[f"{col}_tick"]) / pip
        overlap[f"abs_diff_{col}_pips"] = overlap[f"diff_{col}_pips"].abs()

    overlap["range_pips_mt5"] = (overlap["high_mt5"] - overlap["low_mt5"]) / pip
    overlap["range_pips_tick"] = (overlap["high_tick"] - overlap["low_tick"]) / pip
    overlap["diff_range_pips"] = overlap["range_pips_mt5"] - overlap["range_pips_tick"]
    overlap["abs_diff_range_pips"] = overlap["diff_range_pips"].abs()

    overlap["max_abs_diff_pips"] = overlap[
        ["abs_diff_high_pips", "abs_diff_low_pips", "abs_diff_close_pips"]
    ].max(axis=1)

    thresholds = [0.2, 0.5, 1.0]
    summary = {
        "input": {
            "mt5_csv": str(mt5_csv),
            "tick_csv": str(tick_csv),
            "start": start,
            "end": end,
        },
        "counts": {
            "mt5_total": int(len(mt5_filtered)),
            "tick_total": int(len(tick_filtered)),
            "overlap": int(len(overlap_index)),
            "missing_in_mt5": int(len(missing_in_mt5)),
            "missing_in_tick": int(len(missing_in_tick)),
        },
        "meta": {
            "mt5": mt5_meta,
            "tick": tick_meta,
        },
        "diff_thresholds": {
            "high": _diff_thresholds(overlap["abs_diff_high_pips"], thresholds),
            "low": _diff_thresholds(overlap["abs_diff_low_pips"], thresholds),
            "close": _diff_thresholds(overlap["abs_diff_close_pips"], thresholds),
        },
        "range_stats": {
            "mt5": _range_stats(overlap["range_pips_mt5"]),
            "tick": _range_stats(overlap["range_pips_tick"]),
            "diff": _range_stats(overlap["diff_range_pips"]),
            "abs_diff": _range_stats(overlap["abs_diff_range_pips"]),
        },
        "diff_stats": {
            "open_abs": _range_stats(overlap["abs_diff_open_pips"]),
            "high_abs": _range_stats(overlap["abs_diff_high_pips"]),
            "low_abs": _range_stats(overlap["abs_diff_low_pips"]),
            "close_abs": _range_stats(overlap["abs_diff_close_pips"]),
        },
    }

    outliers = (
        overlap.sort_values("max_abs_diff_pips", ascending=False)
        .head(50)[
            [
                "timestamp",
                "diff_high_pips",
                "diff_low_pips",
                "diff_close_pips",
                "max_abs_diff_pips",
            ]
        ]
        .copy()
    )
    outliers["timestamp"] = outliers["timestamp"].astype(str)
    summary["top_outliers"] = outliers.to_dict(orient="records")

    overlap_out = overlap[
        [
            "timestamp",
            "open_mt5",
            "high_mt5",
            "low_mt5",
            "close_mt5",
            "open_tick",
            "high_tick",
            "low_tick",
            "close_tick",
            "diff_open_pips",
            "diff_high_pips",
            "diff_low_pips",
            "diff_close_pips",
            "abs_diff_open_pips",
            "abs_diff_high_pips",
            "abs_diff_low_pips",
            "abs_diff_close_pips",
            "range_pips_mt5",
            "range_pips_tick",
            "diff_range_pips",
            "abs_diff_range_pips",
            "max_abs_diff_pips",
        ]
    ].copy()

    overlap_csv = out_dir / "overlap_diffs.csv"
    overlap_out.to_csv(overlap_csv, index=False)

    summary_json = out_dir / "summary.json"
    summary_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    summary_txt = out_dir / "summary.txt"
    summary_txt.write_text(_format_summary(summary), encoding="utf-8")

    return summary


def _format_summary(summary: dict) -> str:
    counts = summary["counts"]
    thresholds = summary["diff_thresholds"]
    range_stats = summary["range_stats"]
    diff_stats = summary["diff_stats"]

    lines = []
    lines.append("M5 Dataset Comparison Summary")
    lines.append("=============================")
    lines.append(f"MT5 bars: {counts['mt5_total']}")
    lines.append(f"Tick bars: {counts['tick_total']}")
    lines.append(f"Overlap bars: {counts['overlap']}")
    lines.append(f"Missing in MT5: {counts['missing_in_mt5']}")
    lines.append(f"Missing in Tick: {counts['missing_in_tick']}")
    lines.append("")
    lines.append("Thresholds (percent of overlap bars):")
    for key in ("high", "low", "close"):
        t = thresholds[key]
        lines.append(
            f"  {key}: >0.2p {t['pct_gt_0.2']:.2f}% | >0.5p {t['pct_gt_0.5']:.2f}% | >1.0p {t['pct_gt_1.0']:.2f}%"
        )
    lines.append("")
    lines.append("Range stats (pips):")
    lines.append(f"  MT5 range mean: {range_stats['mt5']['mean']:.4f}")
    lines.append(f"  Tick range mean: {range_stats['tick']['mean']:.4f}")
    lines.append(f"  Range diff mean: {range_stats['diff']['mean']:.4f}")
    lines.append(f"  Range abs diff p95: {range_stats['abs_diff']['p95']:.4f}")
    lines.append("")
    lines.append("Abs diff stats (pips):")
    lines.append(f"  Open mean: {diff_stats['open_abs']['mean']:.4f}")
    lines.append(f"  High mean: {diff_stats['high_abs']['mean']:.4f}")
    lines.append(f"  Low mean: {diff_stats['low_abs']['mean']:.4f}")
    lines.append(f"  Close mean: {diff_stats['close_abs']['mean']:.4f}")
    lines.append("")
    lines.append("Top outliers (max(|dh|,|dl|,|dc|) pips):")
    for row in summary.get("top_outliers", []):
        lines.append(
            f"  {row['timestamp']}: dh={row['diff_high_pips']:.4f} "
            f"dl={row['diff_low_pips']:.4f} dc={row['diff_close_pips']:.4f} "
            f"max={row['max_abs_diff_pips']:.4f}"
        )
    return "\n".join(lines).strip() + "\n"


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Compare two M5 datasets for a given date range.")
    parser.add_argument("--mt5_csv", required=True, help="Path to MT5-exported M5 CSV.")
    parser.add_argument("--tick_csv", required=True, help="Path to tick-built M5 CSV.")
    parser.add_argument("--out_dir", default=str(DEFAULT_OUT_DIR), help="Output directory.")
    parser.add_argument("--start", default="2025-01-02", help="Start date (YYYY-MM-DD).")
    parser.add_argument("--end", default="2025-12-31", help="End date (YYYY-MM-DD).")
    return parser.parse_args()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    args = _parse_args()
    compare_m5_datasets(
        mt5_csv=Path(args.mt5_csv),
        tick_csv=Path(args.tick_csv),
        out_dir=Path(args.out_dir),
        start=args.start,
        end=args.end,
    )
    logging.info("Comparison saved to %s", args.out_dir)


if __name__ == "__main__":
    main()

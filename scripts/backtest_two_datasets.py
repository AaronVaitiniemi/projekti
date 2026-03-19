"""Run backtests for two datasets and produce a comparison report."""

from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

sys.path.append(os.path.dirname(__file__))
from convert_mt5_export_to_standard import convert_mt5_export_to_standard
from extract_year_slice import extract_year_slice


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Backtest two datasets and compare results.")
    parser.add_argument("--mt5_csv", required=True, help="MT5-exported M5 CSV.")
    parser.add_argument("--tick_csv", required=True, help="Tick-built M5 CSV (full).")
    parser.add_argument("--symbol", default="GBPUSD", help="Symbol to backtest.")
    parser.add_argument("--strategy", default="v13", help="Strategy to run (default: v13).")
    parser.add_argument("--spread_add_pips", type=float, default=4.0, help="Spread add in pips.")
    parser.add_argument("--max_trades_per_day", type=int, default=2, help="Max trades per day.")
    parser.add_argument("--out_dir", default="out/compare_gbpusd_2025", help="Output directory.")
    parser.add_argument("--start", default="2025-01-02", help="Start date (YYYY-MM-DD).")
    parser.add_argument("--end", default="2025-12-31", help="End date (YYYY-MM-DD).")
    return parser.parse_args()


def _run_backtest(
    dataset_path: Path,
    symbol: str,
    strategy: str,
    spread_add_pips: float,
    max_trades_per_day: int,
) -> Path:
    cmd = [
        sys.executable,
        str(Path(__file__).resolve().parent / "run_backtest.py"),
        "--dataset_path",
        str(dataset_path),
        "--symbol",
        symbol,
        "--strategy",
        strategy,
        "--spread_add_pips",
        str(spread_add_pips),
        "--max_trades_per_day",
        str(max_trades_per_day),
    ]
    logging.info("Running backtest: %s", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)

    output_path = None
    for line in result.stdout.splitlines():
        if line.startswith("Saved trades to:"):
            output_path = line.split("Saved trades to:", 1)[1].strip()

    if not output_path:
        raise RuntimeError("Could not determine trades CSV path from run_backtest output.")

    return Path(output_path)


def _stats_from_trades_csv(csv_path: Path) -> dict:
    df = pd.read_csv(csv_path)
    if df.empty:
        return {
            "trades": 0,
            "winrate": 0.0,
            "avg_r": 0.0,
            "pf": 0.0,
            "max_dd_r": 0.0,
            "date_range": None,
        }

    df["result_r"] = pd.to_numeric(df["result_r"], errors="coerce").fillna(0.0)
    df["entry_time"] = pd.to_datetime(df["entry_time"], errors="coerce")
    df = df.sort_values("entry_time")

    wins = df[df["result_r"] > 0]["result_r"]
    losses = df[df["result_r"] < 0]["result_r"]
    total_r = df["result_r"].sum()
    avg_r = df["result_r"].mean()
    winrate = float((df["result_r"] > 0).mean()) * 100.0
    pf = float(wins.sum() / abs(losses.sum())) if not losses.empty else float("inf") if not wins.empty else 0.0

    eq = df["result_r"].cumsum()
    peak = eq.cummax()
    max_dd_r = float((eq - peak).min()) if not eq.empty else 0.0

    dates = pd.to_datetime(df["date"], errors="coerce")
    date_range = None
    if dates.notna().any():
        date_range = {
            "start": dates.min().date().isoformat(),
            "end": dates.max().date().isoformat(),
        }

    return {
        "trades": int(len(df)),
        "winrate": float(winrate),
        "avg_r": float(avg_r),
        "pf": float(pf),
        "max_dd_r": float(max_dd_r),
        "date_range": date_range,
    }


def _format_backtest_report(summary: dict) -> str:
    lines = []
    lines.append("Backtest Comparison Summary")
    lines.append("===========================")
    lines.append(f"Generated: {datetime.utcnow().isoformat()}Z")
    lines.append("")
    for label in ("mt5", "tick"):
        stats = summary["results"][label]["stats"]
        lines.append(f"{label.upper()} dataset:")
        lines.append(f"  Trades: {stats['trades']}")
        lines.append(f"  Winrate: {stats['winrate']:.2f}%")
        lines.append(f"  Avg R: {stats['avg_r']:.4f}")
        lines.append(f"  PF: {stats['pf']:.4f}")
        lines.append(f"  Max DD (R): {stats['max_dd_r']:.4f}")
        dr = stats.get("date_range")
        if dr:
            lines.append(f"  Date range: {dr['start']} to {dr['end']}")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    args = _parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    mt5_csv = Path(args.mt5_csv)
    tick_csv = Path(args.tick_csv)
    tick_slice = out_dir / f"{tick_csv.stem}_{args.start}_to_{args.end}.csv"
    mt5_standard = out_dir / f"{mt5_csv.stem}_standard.csv"

    if not mt5_standard.exists():
        logging.info("Converting MT5 export to standard schema: %s", mt5_standard)
        convert_mt5_export_to_standard(mt5_csv, mt5_standard)
    else:
        logging.info("Using existing MT5 standard file: %s", mt5_standard)

    if not tick_slice.exists():
        logging.info("Creating tick slice: %s", tick_slice)
        extract_year_slice(tick_csv, tick_slice, args.start, args.end)
    else:
        logging.info("Using existing tick slice: %s", tick_slice)

    mt5_trades = _run_backtest(
        dataset_path=mt5_standard,
        symbol=args.symbol,
        strategy=args.strategy,
        spread_add_pips=args.spread_add_pips,
        max_trades_per_day=args.max_trades_per_day,
    )
    tick_trades = _run_backtest(
        dataset_path=tick_slice,
        symbol=args.symbol,
        strategy=args.strategy,
        spread_add_pips=args.spread_add_pips,
        max_trades_per_day=args.max_trades_per_day,
    )

    summary = {
        "input": {
            "mt5_csv": str(mt5_csv),
            "tick_csv": str(tick_csv),
            "tick_slice": str(tick_slice),
            "symbol": args.symbol,
            "strategy": args.strategy,
            "spread_add_pips": args.spread_add_pips,
            "max_trades_per_day": args.max_trades_per_day,
        },
        "results": {
            "mt5": {"trades_csv": str(mt5_trades), "stats": _stats_from_trades_csv(mt5_trades)},
            "tick": {"trades_csv": str(tick_trades), "stats": _stats_from_trades_csv(tick_trades)},
        },
    }

    json_path = out_dir / "backtest_comparison.json"
    json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    txt_path = out_dir / "backtest_comparison.txt"
    txt_path.write_text(_format_backtest_report(summary), encoding="utf-8")

    logging.info("Backtest comparison saved to %s", out_dir)


if __name__ == "__main__":
    main()

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT))

import argparse
from pathlib import Path
from typing import Iterable

import pandas as pd

from src.backtester import _to_result
    
from src.strategy_h1_trend_sweep_reclaim_v13_bplus import generate_trades_for_day_v13
from src.trading_types import BarRecord
from src.data_service import group_bars_by_london_date, load_bars


ROOT = Path(__file__).resolve().parents[1]


def iter_completed_days(grouped: dict) -> Iterable[tuple]:
    days = sorted(grouped.keys())
    for d in days:
        day_bars = grouped[d]
        if day_bars:
            yield d, day_bars

def compute_daily_regime_stats(grouped: dict, cfg: dict):
    pip_size = cfg["PIP_SIZE"]
    atr_period = int(cfg.get("H1_ATR_PERIOD", 14))

    days = sorted(grouped.keys())

    daily_tr_pips = []
    adr20_pips = []
    atr_pips = []

    tr_history = []

    prev_close = None

    for day in days:
        day_bars = grouped[day]
        if not day_bars:
            daily_tr_pips.append(None)
            adr20_pips.append(None)
            atr_pips.append(None)
            continue

        day_high = max(b.high for b in day_bars)
        day_low = min(b.low for b in day_bars)

        # Wilder-style daily true range using previous day's close
        if prev_close is None:
            tr = day_high - day_low
        else:
            tr = max(
                day_high - day_low,
                abs(day_high - prev_close),
                abs(day_low - prev_close),
            )

        tr_pips = tr / pip_size
        tr_history.append(tr_pips)

        daily_tr_pips.append(tr_pips)

        adr_window = tr_history[-20:]
        adr20_pips.append(sum(adr_window) / len(adr_window))

        atr_window = tr_history[-atr_period:]
        atr_pips.append(sum(atr_window) / len(atr_window))

        prev_close = day_bars[-1].close

    return daily_tr_pips, adr20_pips, atr_pips

def streaming_backtest_symbol(
    bars: list[BarRecord],
    cfg: dict,
) -> tuple[list[dict], str, str]:
    grouped = group_bars_by_london_date(bars)
    all_days = sorted(grouped.keys())
    daily_tr_pips, adr20_pips, atr_pips = compute_daily_regime_stats(grouped, cfg)

    results: list[dict] = []
    traded_entry_times: set = set()

    start_date = None
    end_date = None
    

    for i, day in enumerate(all_days):
        if i % 100 == 0:
            print(f"Processed {i}/{len(all_days)} days...")

        day_candles = grouped[day]
        if not day_candles:
            continue

        if start_date is None:
            start_date = str(day)
        end_date = str(day)

        trade_taken_today = False

        for bar_idx in range(len(day_candles)):
            if trade_taken_today:
                break

            current_slice = day_candles[: bar_idx + 1]
            if len(current_slice) < 2:
                continue

            trades = generate_trades_for_day_v13(
                current_slice,
                levels={},
                cfg=cfg,
                daily_state=None,
            )

            if not trades:
                continue

            trade = trades[0]

            # hard one-trade-per-day guard
            key = (day, trade.direction)
            if key in traded_entry_times:
                continue

            traded_entry_times.add(key)

            result = _to_result(day, trade, day_candles, cfg)
            results.append(result)
            trade_taken_today = True

    
    return results, start_date, end_date


def save_results(results: list[dict], out_csv: Path) -> None:
    df = pd.DataFrame(results)
    if not df.empty:
        df = df.sort_values("entry_time")
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_csv, index=False)
    print(f"Saved: {out_csv}")


def summarize(results: list[dict], start_date: str, end_date: str) -> None:
    df = pd.DataFrame(results)
    if df.empty:
        print("No trades.")
        return

    r = df["result_r"].astype(float)
    eq = r.cumsum()
    max_dd = float((eq - eq.cummax()).min())

    wins = r[r > 0]
    losses = r[r < 0]

    pf = float(wins.sum() / abs(losses.sum())) if len(losses) else float("inf")

    print("\n==============================")
    print("=== STREAMING B+ RESULT ===")
    print("==============================")
    print(f"Date range: {start_date} -> {end_date}")
    print(f"Total trades: {len(df)}")
    print(f"Winrate: {(r.gt(0).mean() * 100):.2f}%")
    print(f"Avg R: {r.mean():.4f}")
    print(f"Profit factor: {pf:.2f}")
    print(f"Max drawdown (R): {abs(max_dd):.4f}")


def dataset_path_for_symbol(symbol: str, dataset: str) -> Path:
    return ROOT / "data" / f"{symbol}_{dataset}.csv"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--dataset", default="M5_full")
    parser.add_argument("--tp_r", type=float, default=1.8)
    parser.add_argument("--spread_add_pips", type=float, default=4.0)
    parser.add_argument("--min_sl_pips", type=float, default=6.0)
    parser.add_argument("--max_sl_pips", type=float, default=35.0)
    parser.add_argument("--sl_buffer_pips", type=float, default=0.2)
    parser.add_argument("--ema_slope_lookback_h1", type=int, default=12)
    parser.add_argument("--cooldown_h1_bars", type=int, default=1)
    parser.add_argument("--max_signal_age_minutes", type=int, default=12)
    args = parser.parse_args()

    csv_path = ROOT / "data" / f"{args.symbol}_{args.dataset}.csv"
    bars = load_bars(csv_path)

    cfg = {
        "SYMBOL": args.symbol,
        "PIP_SIZE": 0.01 if args.symbol.endswith("JPY") else 0.0001,
        "TP_R": args.tp_r,
        "SPREAD_ADD_PIPS": args.spread_add_pips,
        "MIN_SL_PIPS": args.min_sl_pips,
        "MAX_SL_PIPS": args.max_sl_pips,
        "SL_BUFFER_PIPS": args.sl_buffer_pips,
        "EMA_SLOPE_LOOKBACK_H1": args.ema_slope_lookback_h1,
        "COOLDOWN_H1_BARS": args.cooldown_h1_bars,
        "MAX_SIGNAL_AGE_MINUTES": args.max_signal_age_minutes,
        "MAX_TRADES_PER_DAY": 1,
        "H1_EMA_PERIOD": 50,
        "H1_ATR_PERIOD": 14,
        "MIN_MINUTES_BEFORE_TIME_EXIT": 60,
        "M5_LOOKBACK_BARS": 96,
        "SWEEP_BUFFER_PIPS": 0.2,
        "MAX_ENTRY_DELAY_BARS": 12,
        "MIN_TREND_DIST_ATR": 0.2,
    }

    results, start_date, end_date = streaming_backtest_symbol(bars, cfg)

    out_csv = ROOT / "out" / f"trades_STREAMING_BPLUS_{args.symbol}.csv"
    save_results(results, out_csv)
    summarize(results, start_date, end_date)


if __name__ == "__main__":
    main()
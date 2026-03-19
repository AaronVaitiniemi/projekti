from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Callable, Iterable

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))


@dataclass(frozen=True)
class TradeResult:
    day: date
    side: str
    entry_time: datetime
    entry_price: float
    stop_price: float
    target_price: float
    exit_time: datetime
    exit_price: float
    exit_reason: str
    result_r: float


VariantRunner = Callable[[Path], list[TradeResult]]


def _get_variant_runner(variant: str) -> VariantRunner:
    if variant in {"baseline", "structured_v2"}:
        try:
            from scripts import run_ce_structured_v2 as mod
        except Exception as exc:
            raise RuntimeError(
                "structured_v2 not available. Implement in scripts/run_ce_structured_v2.py."
            ) from exc
        return mod.run_backtest
    if variant == "structured_v4":
        try:
            from scripts import run_ce_structured_v4_filtered as mod
        except Exception as exc:
            raise RuntimeError(
                "structured_v4 not available. Implement in scripts/run_ce_structured_v4_filtered.py."
            ) from exc
        return mod.run_backtest
    if variant == "structured_v5":
        try:
            from scripts import run_ce_structured_v5_pullback_continuation as mod
        except Exception as exc:
            raise RuntimeError(
                "structured_v5 not implemented. Implement in scripts/run_ce_structured_v5_pullback_continuation.py."
            ) from exc

        def _run(dataset_path: Path) -> list[TradeResult]:
            return mod.run_backtest(dataset_path, use_tp1_partial=False)

        return _run
    raise ValueError(f"Unknown variant: {variant}")


def _resolve_dataset_path(dataset: str, symbol: str) -> Path:
    dataset_path = Path("data") / f"{symbol}_M5_{dataset}.csv"
    if not dataset_path.exists():
        raise FileNotFoundError(f"Dataset not found: {dataset_path}")
    return dataset_path


def _max_drawdown(results: list[TradeResult]) -> float:
    equity = 0.0
    peak = 0.0
    max_dd = 0.0
    for trade in results:
        equity += trade.result_r
        if equity > peak:
            peak = equity
        dd = peak - equity
        if dd > max_dd:
            max_dd = dd
    return max_dd


def _profit_factor(results: list[TradeResult]) -> float | None:
    gains = sum(tr.result_r for tr in results if tr.result_r > 0)
    losses = sum(-tr.result_r for tr in results if tr.result_r < 0)
    if losses <= 0:
        return None
    return gains / losses


def _winrate(results: list[TradeResult]) -> float:
    if not results:
        return 0.0
    wins = sum(1 for tr in results if tr.result_r > 0)
    return (wins / len(results)) * 100.0


def _avg_r(results: list[TradeResult]) -> float:
    if not results:
        return 0.0
    return sum(tr.result_r for tr in results) / len(results)


def _date_range(results: list[TradeResult]) -> tuple[date | None, date | None]:
    if not results:
        return None, None
    dates = [tr.entry_time.date() for tr in results]
    return min(dates), max(dates)


def _write_trades_csv(results: Iterable[TradeResult], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    import csv

    with output_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "date",
                "side",
                "entry_time",
                "entry_price",
                "stop_price",
                "target_price",
                "exit_time",
                "exit_price",
                "exit_reason",
                "result_r",
            ],
        )
        writer.writeheader()
        for row in results:
            writer.writerow(
                {
                    "date": row.day.isoformat(),
                    "side": row.side,
                    "entry_time": row.entry_time.isoformat(),
                    "entry_price": f"{row.entry_price:.5f}",
                    "stop_price": f"{row.stop_price:.5f}",
                    "target_price": f"{row.target_price:.5f}",
                    "exit_time": row.exit_time.isoformat(),
                    "exit_price": f"{row.exit_price:.5f}",
                    "exit_reason": row.exit_reason,
                    "result_r": f"{row.result_r:.5f}",
                }
            )


def _print_summary(results: list[TradeResult]) -> None:
    trades = len(results)
    winrate = _winrate(results)
    avg_r = _avg_r(results)
    pf = _profit_factor(results)
    max_dd = _max_drawdown(results)
    start_date, end_date = _date_range(results)

    print(f"Trades: {trades}")
    print(f"Winrate: {winrate:.2f}%")
    print(f"Avg R: {avg_r:.4f}")
    print(f"Profit Factor: {pf:.3f}" if pf is not None else "Profit Factor: n/a")
    print(f"Max DD (R): {max_dd:.2f}")
    if start_date is None or end_date is None:
        print("Date range: n/a")
    else:
        print(f"Date range: {start_date.isoformat()} to {end_date.isoformat()}")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run CE structured strategy backtests")
    parser.add_argument("--dataset", choices=["dev", "full"], default="full")
    parser.add_argument(
        "--variant",
        choices=["baseline", "structured_v2", "structured_v4", "structured_v5"],
        default="structured_v2",
    )
    parser.add_argument("--symbol", default="EURUSD")
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    dataset_path = _resolve_dataset_path(args.dataset, args.symbol.upper())

    paths_csv = Path("out") / "ce_paths_full.csv"
    if paths_csv.exists():
        print(f"Found CE paths export: {paths_csv}")
    else:
        print("CE paths export not found; continuing without.")

    runner = _get_variant_runner(args.variant)
    results = runner(dataset_path)

    output_path = Path("out") / f"trades_ce_{args.dataset}_{args.variant}.csv"
    _write_trades_csv(results, output_path)
    print(f"Saved trades: {output_path}")
    _print_summary(results)


if __name__ == "__main__":
    main()

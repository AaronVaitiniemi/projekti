from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from .backtester import TradeResult


@dataclass(frozen=True)
class Metrics:
    trades: int
    winrate: float
    avg_r: float
    profit_factor: float
    max_drawdown_r: float
    ambiguous_count: int
    ambiguous_pct: float


def calc_profit_factor(results: list[TradeResult]) -> float:
    gross_win = sum(item.result_r for item in results if item.result_r > 0)
    gross_loss = -sum(item.result_r for item in results if item.result_r < 0)
    if gross_loss == 0:
        return float("inf") if gross_win > 0 else 0.0
    return gross_win / gross_loss


def calc_max_drawdown_r(results: list[TradeResult]) -> float:
    equity = 0.0
    peak = 0.0
    max_dd = 0.0
    for item in sorted(results, key=lambda x: x.entry_time):
        equity += item.result_r
        if equity > peak:
            peak = equity
        drawdown = peak - equity
        if drawdown > max_dd:
            max_dd = drawdown
    return max_dd


def _compute_metrics(results: list[TradeResult]) -> Metrics:
    trades = len(results)
    if trades == 0:
        return Metrics(
            trades=0,
            winrate=0.0,
            avg_r=0.0,
            profit_factor=0.0,
            max_drawdown_r=0.0,
            ambiguous_count=0,
            ambiguous_pct=0.0,
        )

    wins = sum(1 for item in results if item.result_r > 0)
    ambiguous_count = sum(1 for item in results if item.exit_reason == "ambiguous")
    return Metrics(
        trades=trades,
        winrate=(wins / trades) * 100.0,
        avg_r=sum(item.result_r for item in results) / trades,
        profit_factor=calc_profit_factor(results),
        max_drawdown_r=calc_max_drawdown_r(results),
        ambiguous_count=ambiguous_count,
        ambiguous_pct=(ambiguous_count / trades) * 100.0,
    )


def _fmt_pf(value: float) -> str:
    if value == float("inf"):
        return "inf"
    return f"{value:.2f}"


def print_report(
    results: list[TradeResult],
    start_date: date | None,
    end_date: date | None,
    spread_add_pips: float = 0.0,
) -> None:
    metrics = _compute_metrics(results)
    date_range = "n/a" if start_date is None or end_date is None else f"{start_date.isoformat()} -> {end_date.isoformat()}"

    print(f"Date range: {date_range}")
    print(f"Total trades: {metrics.trades}")
    print(f"Winrate: {metrics.winrate:.2f}%")
    print(f"Avg R: {metrics.avg_r:.4f}")
    print(f"Profit factor: {_fmt_pf(metrics.profit_factor)}")
    print(f"Max drawdown (R): {metrics.max_drawdown_r:.4f}")
    print(f"Ambiguous: {metrics.ambiguous_count} ({metrics.ambiguous_pct:.2f}%)")
    print(f"Spread add (pips): {spread_add_pips:.2f}")

    by_year: dict[int, list[TradeResult]] = defaultdict(list)
    by_month: dict[str, list[TradeResult]] = defaultdict(list)
    for item in results:
        by_year[item.date.year].append(item)
        by_month[f"{item.date.year:04d}-{item.date.month:02d}"].append(item)

    print("\nYear | Trades | Winrate | Avg R | PF | MaxDD")
    for year in sorted(by_year.keys()):
        year_metrics = _compute_metrics(by_year[year])
        print(
            f"{year} | {year_metrics.trades} | {year_metrics.winrate:.2f}% | "
            f"{year_metrics.avg_r:.4f} | {_fmt_pf(year_metrics.profit_factor)} | {year_metrics.max_drawdown_r:.4f}"
        )

    print("\nMonth | Trades | Winrate | Avg R | PF | MaxDD (R)")
    for month in sorted(by_month.keys()):
        month_metrics = _compute_metrics(by_month[month])
        print(
            f"{month} | {month_metrics.trades} | {month_metrics.winrate:.2f}% | "
            f"{month_metrics.avg_r:.4f} | {_fmt_pf(month_metrics.profit_factor)} | {month_metrics.max_drawdown_r:.4f}"
        )

    buckets = [
        (15.0, 18.0),
        (18.0, 20.0),
        (20.0, 22.0),
        (22.0, 24.0),
        (24.0, 26.0),
        (26.0, 28.0),
        (28.0, 30.0),
        (30.0, 35.0),
        (35.0, float("inf")),
    ]

    print("\nAsia Range (pips) | Trades | Avg R | PF | Winrate")
    for lower, upper in buckets:
        label = f"[{lower:g},{upper:g})" if upper != float("inf") else f"[{lower:g},inf)"
        bucket_results = [
            item
            for item in results
            if item.as_range_pips >= lower and (item.as_range_pips < upper or upper == float("inf"))
        ]
        bucket_metrics = _compute_metrics(bucket_results)
        print(
            f"{label} | {bucket_metrics.trades} | {bucket_metrics.avg_r:.4f} | "
            f"{_fmt_pf(bucket_metrics.profit_factor)} | {bucket_metrics.winrate:.2f}%"
        )

    minutes_buckets = [
    (0, 30),
    (30, 60),
    (60, 120),
    ]


    print("\nMinutes From Trade Start | Trades | Avg R | PF | Winrate")
    for lower, upper in minutes_buckets:
        label = f"[{lower},{upper})"
        bucket_results = [
        item for item in results if item.minutes_from_trade_start >= lower and item.minutes_from_trade_start < upper
    ]

        bucket_metrics = _compute_metrics(bucket_results)
        print(
            f"{label} | {bucket_metrics.trades} | {bucket_metrics.avg_r:.4f} | "
            f"{_fmt_pf(bucket_metrics.profit_factor)} | {bucket_metrics.winrate:.2f}%"
        )

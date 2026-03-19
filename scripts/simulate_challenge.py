from __future__ import annotations

import argparse
import csv
import random
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from statistics import mean, median
from typing import Iterable, Sequence

import pandas as pd


@dataclass(frozen=True)
class TradeSample:
    entry_time: datetime
    result_r: float
    strategy: str | None = None



@dataclass(frozen=True)
class SimulationOutcome:
    outcome: str
    reason: str
    equity: float


def load_trades_from_csv(path: Path, strategy_col: str = "strategy") -> list[TradeSample]:
    if not path.exists():
        raise SystemExit(f"ERROR: CSV not found: {path}")

    trades: list[TradeSample] = []
    with path.open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise SystemExit("ERROR: CSV is missing headers")
        if "entry_time" not in reader.fieldnames or "result_r" not in reader.fieldnames:
            raise SystemExit("ERROR: CSV must contain 'entry_time' and 'result_r' columns")
        has_strategy = strategy_col in reader.fieldnames

        for row in reader:
            entry_time = row.get("entry_time")
            result_r = row.get("result_r")
            if not entry_time or result_r is None:
                continue
            strategy = row.get(strategy_col) if has_strategy else None
            trades.append(
                TradeSample(
                    entry_time=datetime.fromisoformat(entry_time),
                    result_r=float(result_r),
                    strategy=strategy,
                )
            )

    return trades


def load_trades_in_order(path: Path, strategy_col: str = "strategy") -> list[TradeSample]:
    if not path.exists():
        raise SystemExit(f"ERROR: CSV not found: {path}")

    df = pd.read_csv(path)
    if "entry_time" not in df.columns or "result_r" not in df.columns:
        raise SystemExit("ERROR: CSV must contain 'entry_time' and 'result_r' columns")

    df["entry_time"] = pd.to_datetime(df["entry_time"], utc=True, errors="coerce")
    df = df.dropna(subset=["entry_time", "result_r"]).sort_values("entry_time")
    has_strategy = strategy_col in df.columns

    trades: list[TradeSample] = []
    for row in df.itertuples(index=False):
        entry_time = getattr(row, "entry_time")
        result_r = getattr(row, "result_r")
        strategy = getattr(row, strategy_col) if has_strategy else None
        trades.append(
            TradeSample(
                entry_time=entry_time.to_pydatetime(),
                result_r=float(result_r),
                strategy=strategy,
            )
        )
    return trades

def _iter_days(trades: Sequence[TradeSample]) -> Iterable[tuple[date, TradeSample]]:
    for trade in trades:
        yield trade.entry_time.date(), trade


def simulate_trades(
    trades: Sequence[TradeSample],
    *,
    risk_per_trade: float,
    risk_A: float | None = None,
    risk_B: float | None = None,
    daily_loss_limit: float,
    max_loss: float,
    profit_target: float,
    r_shift: float = 0.0,
    debug: bool = False,
) -> SimulationOutcome:
    equity = 0.0
    day_pnl = 0.0
    current_day: date | None = None

    for trade_day, trade in _iter_days(trades):
        if current_day != trade_day:
            current_day = trade_day
            day_pnl = 0.0

        adjusted_r = trade.result_r + r_shift
        risk = _risk_for_trade(trade.strategy, risk_per_trade, risk_A, risk_B)
        pnl = adjusted_r * risk
        day_pnl += pnl
        equity += pnl

        if debug:
            print(
                f"{trade_day.isoformat()} pnl={pnl:.4f} "
                f"day_pnl={day_pnl:.4f} equity={equity:.4f}"
            )

        if day_pnl <= -daily_loss_limit:
            return SimulationOutcome("FAIL", "daily_loss", equity)
        if equity <= -max_loss:
            return SimulationOutcome("FAIL", "total_loss", equity)
        if equity >= profit_target:
            return SimulationOutcome("PASS", "profit_target", equity)

    return SimulationOutcome("NO_RESULT", "no_trigger", equity)


def _build_trade_sequence(start_day: date, results_r: Sequence[float]) -> list[TradeSample]:
    trades: list[TradeSample] = []
    start_time = datetime.combine(start_day, time(8, 0))
    for idx, r_value in enumerate(results_r):
        trades.append(TradeSample(entry_time=start_time + timedelta(minutes=5 * idx), result_r=float(r_value)))
    return trades


def _simulate_sequence(
    trades: Sequence[TradeSample],
    *,
    risk_per_trade: float,
    daily_loss_limit: float,
    max_loss: float,
    profit_target: float,
    r_shift: float = 0.0,
    debug: bool = False,
) -> SimulationOutcome:
    return simulate_trades(
        trades,
        risk_per_trade=risk_per_trade,
        daily_loss_limit=daily_loss_limit,
        max_loss=max_loss,
        profit_target=profit_target,
        r_shift=r_shift,
        debug=debug,
    )


def run_self_tests(debug: bool = False) -> None:
    day1 = date(2026, 1, 2)
    day2 = date(2026, 1, 3)

    trades_case_one = (
        _build_trade_sequence(day1, [-1, -1, 0.5])
        + _build_trade_sequence(day2, [-1, -1, -1])
    )
    print("Self-test 1 expected: FAIL (daily_loss on day 2)")
    outcome = _simulate_sequence(
        trades_case_one,
        risk_per_trade=0.02,
        daily_loss_limit=0.05,
        max_loss=0.10,
        profit_target=0.08,
        debug=debug,
    )
    print(f"Self-test 1 result: {outcome.outcome} ({outcome.reason})")

    trades_case_two = (
        _build_trade_sequence(day1, [-1, -1, -1])
        + _build_trade_sequence(day2, [-1, -1, -1])
    )
    print("Self-test 2 expected: FAIL (total_loss after day 2)")
    outcome = _simulate_sequence(
        trades_case_two,
        risk_per_trade=0.01,
        daily_loss_limit=0.05,
        max_loss=0.05,
        profit_target=0.08,
        debug=debug,
    )
    print(f"Self-test 2 result: {outcome.outcome} ({outcome.reason})")

    trades_case_three = [
        TradeSample(entry_time=datetime(2026, 1, 4, 8, 0), result_r=-1.0, strategy="A"),
        TradeSample(entry_time=datetime(2026, 1, 4, 8, 5), result_r=-1.0, strategy="B"),
    ]
    print("Self-test 3 expected: NO_RESULT (equity -0.03)")
    outcome = simulate_trades(
        trades_case_three,
        risk_per_trade=0.005,
        risk_A=0.01,
        risk_B=0.02,
        daily_loss_limit=1.0,
        max_loss=1.0,
        profit_target=1.0,
        debug=debug,
    )
    print(f"Self-test 3 result: {outcome.outcome} ({outcome.reason})")
    if abs(outcome.equity - (-0.03)) > 1e-9:
        raise SystemExit("Self-test 3 failed: weighted risk equity mismatch")

    trades_case_four = [(date(2026, 1, 5), -1.0, "A"), (date(2026, 1, 5), -1.0, "B")]
    outcome = simulate_once(
        0.005,
        profit_target=1.0,
        max_loss=1.0,
        daily_loss_limit=0.025,
        r_shift=0.0,
        max_days=10,
        rng=random.Random(0),
        mode="shuffle_trades",
        trades=trades_case_four,
        days={},
        risk_A=0.01,
        risk_B=0.02,
    )
    print("Self-test 4 expected: FAIL (daily_loss, shuffle_trades)")
    print(f"Self-test 4 result: {outcome['outcome']} ({outcome['reason']})")
    if outcome["reason"] != "daily_loss":
        raise SystemExit("Self-test 4 failed: expected daily_loss")

    outcome = simulate_once(
        0.005,
        profit_target=1.0,
        max_loss=1.0,
        daily_loss_limit=0.025,
        r_shift=0.0,
        max_days=10,
        rng=random.Random(1),
        mode="resample_days",
        trades=[],
        days={date(2026, 1, 5): [(-1.0, "A"), (-1.0, "B")]},
        risk_A=0.01,
        risk_B=0.02,
    )
    print("Self-test 5 expected: FAIL (daily_loss, resample_days)")
    print(f"Self-test 5 result: {outcome['outcome']} ({outcome['reason']})")
    if outcome["reason"] != "daily_loss":
        raise SystemExit("Self-test 5 failed: expected daily_loss")


def load_trade_data_from_csv(
    path: Path, strategy_col: str = "strategy"
) -> tuple[list[tuple[date, float, str | None]], dict[date, list[tuple[float, str | None]]]]:
    if not path.exists():
        raise SystemExit(f"ERROR: CSV not found: {path}")

    trades: list[tuple[date, float, str | None]] = []
    days: dict[date, list[tuple[float, str | None]]] = {}

    with path.open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise SystemExit("ERROR: CSV is missing headers")
        if "entry_time" not in reader.fieldnames or "result_r" not in reader.fieldnames:
            raise SystemExit("ERROR: CSV must contain 'entry_time' and 'result_r' columns")
        has_strategy = strategy_col in reader.fieldnames

        for row in reader:
            entry_time = row.get("entry_time")
            result_r = row.get("result_r")
            if not entry_time or result_r is None:
                continue
            dt = datetime.fromisoformat(entry_time)
            day = dt.date()
            r_value = float(result_r)
            strategy = row.get(strategy_col) if has_strategy else None
            trades.append((day, r_value, strategy))
            days.setdefault(day, []).append((r_value, strategy))

    return trades, days


def _update_drawdown(equity: float, peak: float, max_drawdown: float) -> tuple[float, float]:
    if equity > peak:
        peak = equity
    drawdown = peak - equity
    if drawdown > max_drawdown:
        max_drawdown = drawdown
    return peak, max_drawdown


def _risk_for_trade(
    strategy: str | None,
    risk_per_trade: float,
    risk_A: float | None,
    risk_B: float | None,
) -> float:
    if strategy == "A" and risk_A is not None:
        return risk_A
    if strategy == "B" and risk_B is not None:
        return risk_B
    return risk_per_trade


def _unpack_trade_entry(entry: tuple) -> tuple[date, float, str | None]:
    if len(entry) == 3:
        trade_day, result_r, strategy = entry
        return trade_day, float(result_r), strategy
    if len(entry) == 2:
        trade_day, result_r = entry
        return trade_day, float(result_r), None
    raise ValueError(f"Invalid trade tuple length: {len(entry)}")


def _unpack_day_entry(entry: float | tuple) -> tuple[float, str | None]:
    if isinstance(entry, tuple):
        if len(entry) == 2:
            result_r, strategy = entry
            return float(result_r), strategy
        raise ValueError(f"Invalid day entry tuple length: {len(entry)}")
    return float(entry), None


def simulate_once(
    risk_per_trade: float,
    profit_target: float,
    max_loss: float,
    daily_loss_limit: float,
    r_shift: float,
    max_days: int,
    rng: random.Random,
    mode: str,
    trades: Sequence[tuple],
    days: dict[date, list],
    risk_A: float | None = None,
    risk_B: float | None = None,
) -> dict:
    equity = 0.0
    day_pnl = 0.0
    trades_used = 0
    days_used = 0
    current_day: date | None = None
    peak = 0.0
    max_drawdown = 0.0

    def check_limits() -> dict | None:
        nonlocal peak, max_drawdown
        peak, max_drawdown = _update_drawdown(equity, peak, max_drawdown)
        if day_pnl <= -daily_loss_limit:
            return {
                "outcome": "FAIL",
                "reason": "daily_loss",
                "trades_used": trades_used,
                "days_used": days_used,
                "max_drawdown": max_drawdown,
            }
        if equity <= -max_loss:
            return {
                "outcome": "FAIL",
                "reason": "total_loss",
                "trades_used": trades_used,
                "days_used": days_used,
                "max_drawdown": max_drawdown,
            }
        if equity >= profit_target:
            return {
                "outcome": "PASS",
                "reason": "profit_target",
                "trades_used": trades_used,
                "days_used": days_used,
                "max_drawdown": max_drawdown,
            }
        return None

    if mode == "shuffle_trades":
        if not trades:
            return {
                "outcome": "FAIL",
                "reason": "time_limit",
                "trades_used": 0,
                "days_used": 0,
                "max_drawdown": 0.0,
            }
        shuffled = list(trades)
        rng.shuffle(shuffled)
        for entry in shuffled:
            trade_day, result_r, strategy = _unpack_trade_entry(entry)
            if current_day != trade_day:
                current_day = trade_day
                day_pnl = 0.0
                days_used += 1
                if days_used > max_days:
                    return {
                        "outcome": "FAIL",
                        "reason": "time_limit",
                        "trades_used": trades_used,
                        "days_used": days_used,
                        "max_drawdown": max_drawdown,
                    }

            adjusted_r = result_r + r_shift
            risk = _risk_for_trade(strategy, risk_per_trade, risk_A, risk_B)
            pnl = adjusted_r * risk
            day_pnl += pnl
            equity += pnl
            trades_used += 1

            outcome = check_limits()
            if outcome:
                return outcome

        peak, max_drawdown = _update_drawdown(equity, peak, max_drawdown)
        return {
            "outcome": "FAIL",
            "reason": "time_limit",
            "trades_used": trades_used,
            "days_used": days_used,
            "max_drawdown": max_drawdown,
        }

    if mode == "in_order":
        if not trades:
            return {
                "outcome": "FAIL",
                "reason": "time_limit",
                "trades_used": 0,
                "days_used": 0,
                "max_drawdown": 0.0,
            }
        for entry in trades:
            trade_day, result_r, strategy = _unpack_trade_entry(entry)
            if current_day != trade_day:
                current_day = trade_day
                day_pnl = 0.0
                days_used += 1
                if days_used > max_days:
                    return {
                        "outcome": "FAIL",
                        "reason": "time_limit",
                        "trades_used": trades_used,
                        "days_used": days_used,
                        "max_drawdown": max_drawdown,
                    }

            adjusted_r = result_r + r_shift
            risk = _risk_for_trade(strategy, risk_per_trade, risk_A, risk_B)
            pnl = adjusted_r * risk
            day_pnl += pnl
            equity += pnl
            trades_used += 1

            outcome = check_limits()
            if outcome:
                return outcome

        peak, max_drawdown = _update_drawdown(equity, peak, max_drawdown)
        return {
            "outcome": "FAIL",
            "reason": "time_limit",
            "trades_used": trades_used,
            "days_used": days_used,
            "max_drawdown": max_drawdown,
        }

    if mode == "resample_days":
        if not days:
            return {
                "outcome": "FAIL",
                "reason": "time_limit",
                "trades_used": 0,
                "days_used": 0,
                "max_drawdown": 0.0,
            }
        day_keys = list(days.keys())
        while True:
            day = rng.choice(day_keys)
            current_day = day
            day_pnl = 0.0
            days_used += 1
            if days_used > max_days:
                peak, max_drawdown = _update_drawdown(equity, peak, max_drawdown)
                return {
                    "outcome": "FAIL",
                    "reason": "time_limit",
                    "trades_used": trades_used,
                    "days_used": days_used,
                    "max_drawdown": max_drawdown,
                }

            for entry in days[day]:
                result_r, strategy = _unpack_day_entry(entry)
                adjusted_r = result_r + r_shift
                risk = _risk_for_trade(strategy, risk_per_trade, risk_A, risk_B)
                pnl = adjusted_r * risk
                day_pnl += pnl
                equity += pnl
                trades_used += 1

                outcome = check_limits()
                if outcome:
                    return outcome

    raise ValueError(f"Unknown mode: {mode}")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Simulate challenge rules over trade results.")
    parser.add_argument("--csv", type=str, default=None, help="CSV with entry_time and result_r columns")
    parser.add_argument("--risk_per_trade", type=float, default=0.01)
    parser.add_argument("--daily_loss_limit", type=float, default=0.05)
    parser.add_argument("--max_loss", type=float, default=0.10)
    parser.add_argument("--profit_target", type=float, default=0.08)
    parser.add_argument("--r_shift", type=float, default=0.0)
    parser.add_argument("--seed", type=int, default=123)
    parser.add_argument("--n_sims", type=int, default=5000)
    parser.add_argument("--max_days", type=int, default=1000)
    parser.add_argument(
        "--mode",
        choices=["shuffle_trades", "resample_days", "in_order"],
        default="in_order",
    )
    parser.add_argument("--first_n", type=int, default=0)
    parser.add_argument("--skip_first", type=int, default=0)
    parser.add_argument("--debug", action="store_true")
    parser.add_argument("--self_test", action="store_true")
    parser.add_argument("--risk_A", type=float, default=None)
    parser.add_argument("--risk_B", type=float, default=None)
    parser.add_argument("--strategy_col", type=str, default="strategy")

    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    rng = random.Random(args.seed)

    if args.self_test:
        run_self_tests(debug=args.debug)
        return

    if not args.csv:
        raise SystemExit("ERROR: --csv is required unless --self_test is set")

    if args.first_n > 0:
        if args.mode == "in_order":
            trades = load_trades_in_order(Path(args.csv), args.strategy_col)
        else:
            trades = load_trades_from_csv(Path(args.csv), args.strategy_col)
        if args.skip_first > 0:
            trades = trades[args.skip_first :]
        trades = trades[: args.first_n]
        outcome = simulate_trades(
            trades,
            risk_per_trade=args.risk_per_trade,
            risk_A=args.risk_A,
            risk_B=args.risk_B,
            daily_loss_limit=args.daily_loss_limit,
            max_loss=args.max_loss,
            profit_target=args.profit_target,
            r_shift=args.r_shift,
            debug=args.debug,
        )
        print(f"Result: {outcome.outcome} ({outcome.reason})")
        return

    if args.mode == "in_order":
        ordered_trades = load_trades_in_order(Path(args.csv), args.strategy_col)
        if args.skip_first > 0:
            ordered_trades = ordered_trades[args.skip_first :]
        trades = [(t.entry_time.date(), t.result_r, t.strategy) for t in ordered_trades]
        days = {}
    else:
        trades, days = load_trade_data_from_csv(Path(args.csv), args.strategy_col)
    results = [
        simulate_once(
            args.risk_per_trade,
            args.profit_target,
            args.max_loss,
            args.daily_loss_limit,
            args.r_shift,
            args.max_days,
            rng,
            args.mode,
            trades,
            days,
            risk_A=args.risk_A,
            risk_B=args.risk_B,
        )
        for _ in range(args.n_sims)
    ]

    pass_results = [res for res in results if res["outcome"] == "PASS"]
    fail_results = [res for res in results if res["outcome"] == "FAIL"]
    pass_rate = len(pass_results) / args.n_sims if args.n_sims else 0.0
    fail_rate = len(fail_results) / args.n_sims if args.n_sims else 0.0

    fail_reason_counts: dict[str, int] = {}
    for res in fail_results:
        fail_reason_counts[res["reason"]] = fail_reason_counts.get(res["reason"], 0) + 1

    avg_drawdown = mean(res["max_drawdown"] for res in results) if results else 0.0
    avg_trades_pass = mean(res["trades_used"] for res in pass_results) if pass_results else 0.0
    median_days_pass = median(res["days_used"] for res in pass_results) if pass_results else 0.0

    print(f"pass_rate={pass_rate:.4f} fail_rate={fail_rate:.4f}")
    if fail_reason_counts:
        breakdown = " ".join(
            f"{reason}={count / args.n_sims:.4f}" for reason, count in sorted(fail_reason_counts.items())
        )
        print(f"fail_reasons {breakdown}")
    if pass_results:
        print(f"avg_trades_pass={avg_trades_pass:.2f} median_days_pass={median_days_pass:.2f}")
    print(f"avg_max_drawdown={avg_drawdown:.4f}")


if __name__ == "__main__":
    main()

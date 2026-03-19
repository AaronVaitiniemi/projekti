from datetime import date, datetime, time, timedelta

import random

from scripts.simulate_challenge import (
    TradeSample,
    load_trade_data_from_csv,
    load_trades_from_csv,
    simulate_once,
    simulate_trades,
)


def _build_trades(day: date, results_r: list[float]) -> list[TradeSample]:
    start_time = datetime.combine(day, time(8, 0))
    return [
        TradeSample(entry_time=start_time + timedelta(minutes=5 * idx), result_r=value)
        for idx, value in enumerate(results_r)
    ]


def test_simulate_challenge_fails_daily_on_day_two():
    day1 = date(2026, 1, 2)
    day2 = date(2026, 1, 3)
    trades = _build_trades(day1, [-1, -1, 0.5]) + _build_trades(day2, [-1, -1, -1])

    outcome = simulate_trades(
        trades,
        risk_per_trade=0.02,
        daily_loss_limit=0.05,
        max_loss=0.10,
        profit_target=0.08,
        r_shift=0.0,
    )

    assert outcome.outcome == "FAIL"
    assert outcome.reason == "daily_loss"


def test_simulate_challenge_fails_total_after_day_two():
    day1 = date(2026, 1, 2)
    day2 = date(2026, 1, 3)
    trades = _build_trades(day1, [-1, -1, -1]) + _build_trades(day2, [-1, -1, -1])

    outcome = simulate_trades(
        trades,
        risk_per_trade=0.01,
        daily_loss_limit=0.05,
        max_loss=0.05,
        profit_target=0.08,
        r_shift=0.0,
    )

    assert outcome.outcome == "FAIL"
    assert outcome.reason == "total_loss"


def test_load_trades_from_csv_parses_entry_time(tmp_path):
    csv_path = tmp_path / "trades.csv"
    csv_path.write_text(
        "entry_time,result_r\n2016-02-18T08:50:00+00:00,-1\n",
        encoding="utf-8",
    )

    trades = load_trades_from_csv(csv_path)

    assert trades[0].entry_time.date() == date(2016, 2, 18)


def test_load_trades_from_csv_preserves_order(tmp_path):
    csv_path = tmp_path / "trades.csv"
    csv_path.write_text(
        "entry_time,result_r\n"
        "2016-02-18T08:50:00+00:00,-1\n"
        "2016-02-18T08:55:00+00:00,1\n"
        "2016-02-18T09:00:00+00:00,-1\n",
        encoding="utf-8",
    )

    trades = load_trades_from_csv(csv_path)

    assert [trade.result_r for trade in trades] == [-1.0, 1.0, -1.0]


def test_load_trade_data_from_csv_builds_day_blocks(tmp_path):
    csv_path = tmp_path / "trades.csv"
    csv_path.write_text(
        "entry_time,result_r\n"
        "2016-02-18T08:50:00+00:00,-1\n"
        "2016-02-18T09:00:00+00:00,0.5\n"
        "2016-02-19T08:50:00+00:00,-1\n",
        encoding="utf-8",
    )

    trades, days = load_trade_data_from_csv(csv_path)

    assert trades == [
        (date(2016, 2, 18), -1.0, None),
        (date(2016, 2, 18), 0.5, None),
        (date(2016, 2, 19), -1.0, None),
    ]
    assert days == {
        date(2016, 2, 18): [(-1.0, None), (0.5, None)],
        date(2016, 2, 19): [(-1.0, None)],
    }


def test_simulate_once_resample_days_daily_loss():
    day = date(2026, 1, 2)
    trades = [(day, -1.0), (day, -1.0)]
    days = {day: [-1.0, -1.0]}

    outcome = simulate_once(
        risk_per_trade=0.03,
        profit_target=1.0,
        max_loss=1.0,
        daily_loss_limit=0.05,
        r_shift=0.0,
        max_days=10,
        rng=random.Random(1),
        mode="resample_days",
        trades=trades,
        days=days,
    )

    assert outcome["outcome"] == "FAIL"
    assert outcome["reason"] == "daily_loss"
    assert outcome["days_used"] == 1


def test_simulate_once_time_limit_when_no_trigger():
    day = date(2026, 1, 2)
    trades = [(day, 0.1)]
    days = {day: [0.1]}

    outcome = simulate_once(
        risk_per_trade=0.01,
        profit_target=1.0,
        max_loss=1.0,
        daily_loss_limit=1.0,
        r_shift=0.0,
        max_days=1,
        rng=random.Random(2),
        mode="resample_days",
        trades=trades,
        days=days,
    )

    assert outcome["outcome"] == "FAIL"
    assert outcome["reason"] == "time_limit"

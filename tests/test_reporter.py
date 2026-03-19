from dataclasses import replace
from datetime import date, datetime

from pytest import approx

from src.backtester import TradeResult
from src.reporter import calc_max_drawdown_r, calc_profit_factor, print_report


def make_result(result_r: float, trade_date: date | None = None) -> TradeResult:
    trade_date = trade_date or date(2025, 11, 10)
    return TradeResult(
        date=trade_date,
        side="long",
        entry_time=datetime.combine(trade_date, datetime.min.time()).replace(hour=7),
        entry_price=1.1000,
        sl=1.0990,
        tp=1.1010,
        exit_time=datetime.combine(trade_date, datetime.min.time()).replace(hour=7, minute=5),
        exit_price=1.1000,
        exit_reason="tp" if result_r > 0 else "sl",
        result_r=result_r,
        as_range_pips=20.0,
        sweep_size_pips=3.0,
        reclaim_bars=1,
        minutes_from_trade_start=5,
    )


def test_calc_profit_factor():
    results = [make_result(1.0), make_result(-0.5), make_result(2.0)]
    assert calc_profit_factor(results) == approx(6.0)


def test_calc_max_drawdown_r():
    results = [
        make_result(1.0),
        make_result(-0.5),
        make_result(-1.0),
        make_result(2.0),
        make_result(-3.0),
    ]
    assert calc_max_drawdown_r(results) == approx(3.0)


def test_print_report_includes_monthly_breakdown(capsys):
    results = [
        make_result(1.0, date(2025, 11, 10)),
        make_result(-0.5, date(2025, 11, 12)),
        make_result(2.0, date(2025, 12, 1)),
    ]

    print_report(results, date(2025, 11, 10), date(2025, 12, 1))

    output = capsys.readouterr().out
    year_header = "Year | Trades | Winrate | Avg R | PF | MaxDD"
    month_header = "Month | Trades | Winrate | Avg R | PF | MaxDD (R)"
    assert year_header in output
    assert month_header in output
    assert "Spread add (pips): 0.00" in output
    assert output.index(month_header) > output.index(year_header)
    assert "2025-11 | 2 | 50.00% |" in output
    assert "2025-12 | 1 | 100.00% |" in output


def test_print_report_includes_spread_add_value(capsys):
    results = [make_result(1.0, date(2025, 11, 10))]

    print_report(results, date(2025, 11, 10), date(2025, 11, 10), spread_add_pips=1.5)

    output = capsys.readouterr().out
    assert "Spread add (pips): 1.50" in output


def test_print_report_includes_asia_range_buckets(capsys):
    results = [
        make_result(1.0, date(2025, 11, 10)),
        make_result(-1.0, date(2025, 11, 11)),
    ]
    results[0] = replace(results[0], as_range_pips=20.5)
    results[1] = replace(results[1], as_range_pips=22.5)

    print_report(results, date(2025, 11, 10), date(2025, 11, 11))

    output = capsys.readouterr().out
    assert "Asia Range (pips) | Trades | Avg R | PF | Winrate" in output
    assert "[20,22) | 1 | 1.0000 | inf | 100.00%" in output
    assert "[22,24) | 1 | -1.0000 | 0.00 | 0.00%" in output


def test_print_report_includes_minutes_from_open_buckets(capsys):
    results = [
        make_result(1.0, date(2025, 11, 10)),
        make_result(-1.0, date(2025, 11, 11)),
    ]
    results[0] = replace(results[0], minutes_from_trade_start=15)
    results[1] = replace(results[1], minutes_from_trade_start=75)

    print_report(results, date(2025, 11, 10), date(2025, 11, 11))

    output = capsys.readouterr().out
    assert "Minutes From Trade Start | Trades | Avg R | PF | Winrate" in output
    assert "[0,30) | 1 | 1.0000 | inf | 100.00%" in output
    assert "[60,120) | 1 | -1.0000 | 0.00 | 0.00%" in output


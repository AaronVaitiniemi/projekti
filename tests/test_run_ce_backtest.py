from datetime import datetime
from types import SimpleNamespace

from scripts import run_ce_backtest as ce


def test_date_range_empty() -> None:
    start, end = ce._date_range([])
    assert start is None
    assert end is None


def test_profit_factor_basic() -> None:
    results = [
        SimpleNamespace(result_r=1.0, entry_time=datetime(2024, 1, 1)),
        SimpleNamespace(result_r=-0.5, entry_time=datetime(2024, 1, 2)),
        SimpleNamespace(result_r=0.5, entry_time=datetime(2024, 1, 3)),
    ]
    pf = ce._profit_factor(results)
    assert pf == 3.0


def test_date_range_non_empty() -> None:
    results = [
        SimpleNamespace(result_r=0.0, entry_time=datetime(2024, 1, 5)),
        SimpleNamespace(result_r=0.0, entry_time=datetime(2024, 1, 1)),
    ]
    start, end = ce._date_range(results)
    assert start.isoformat() == "2024-01-01"
    assert end.isoformat() == "2024-01-05"

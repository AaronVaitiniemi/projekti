from datetime import date, datetime

from scripts.run_backtest import _build_cfg, _date_range, _output_symbol, _parse_args, _split_walk_forward
from src.backtester import TradeResult


def make_result(day: date) -> TradeResult:
    return TradeResult(
        date=day,
        side="long",
        entry_time=datetime.combine(day, datetime.min.time()).replace(hour=7),
        entry_price=1.1000,
        sl=1.0990,
        tp=1.1010,
        exit_time=datetime.combine(day, datetime.min.time()).replace(hour=7, minute=5),
        exit_price=1.1010,
        exit_reason="tp",
        result_r=1.0,
        as_range_pips=20.0,
        sweep_size_pips=3.0,
        reclaim_bars=1,
        minutes_from_trade_start=5,
    )


def test_date_range_empty():
    assert _date_range([]) == (None, None)


def test_date_range_non_empty():
    results = [make_result(date(2016, 8, 1)), make_result(date(2016, 1, 3))]
    assert _date_range(results) == (date(2016, 1, 3), date(2016, 8, 1))


def test_split_walk_forward_uses_2016_06_01_boundary():
    split = date(2016, 6, 1)
    results = [
        make_result(date(2016, 5, 31)),
        make_result(date(2016, 6, 1)),
        make_result(date(2016, 9, 1)),
    ]

    jan_to_may, jun_onward = _split_walk_forward(results, split)

    assert [item.date for item in jan_to_may] == [date(2016, 5, 31)]
    assert [item.date for item in jun_onward] == [date(2016, 6, 1), date(2016, 9, 1)]


def test_build_cfg_includes_env_values(monkeypatch):
    monkeypatch.setenv("AS_RANGE_MIN_PIPS", "21")
    monkeypatch.setenv("AS_RANGE_MAX_PIPS", "29")

    cfg = _build_cfg(1.25)

    assert cfg["AS_RANGE_MIN_PIPS"] == "21"
    assert cfg["AS_RANGE_MAX_PIPS"] == "29"
    assert float(cfg["spread_add_pips"]) == 1.25


def test_build_cfg_includes_vol_ratio_min():
    cfg = _build_cfg(0.5, vol_ratio_min=0.85)

    assert cfg["VOL_RATIO_MIN"] == "0.85"


def test_build_cfg_includes_k_asia_atr():
    cfg = _build_cfg(0.5, k_asia_atr=0.55)

    assert cfg["K_ASIA_ATR"] == "0.55"


def test_output_symbol_defaults_to_usdjpy_dataset():
    assert _output_symbol("usdjpy", None) == "USDJPY"


def test_output_symbol_defaults_to_eurusd_other_dataset():
    assert _output_symbol("dev", None) == "EURUSD"


def test_output_symbol_uppercases_override():
    assert _output_symbol("full", "xauusd") == "XAUUSD"


def test_parse_args_accepts_v9(monkeypatch):
    monkeypatch.setattr("sys.argv", ["run_backtest.py", "--strategy", "v9"])
    args = _parse_args()
    assert args.strategy == "v9"


def test_parse_args_accepts_v10(monkeypatch):
    monkeypatch.setattr("sys.argv", ["run_backtest.py", "--strategy", "v10"])
    args = _parse_args()
    assert args.strategy == "v10"


def test_parse_args_accepts_v11(monkeypatch):
    monkeypatch.setattr("sys.argv", ["run_backtest.py", "--strategy", "v11"])
    args = _parse_args()
    assert args.strategy == "v11"

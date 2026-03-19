from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from live.news_filter import NewsConfig, NewsFilter
from live.news_provider import NewsProvider
from live.rules import LiveRules
from live.state_store import LiveState


def _config() -> dict:
    return {
        "limits": {
            "max_spread_pips": {"default": 2.0, "JPY": 2.5},
            "max_1_trade_per_symbol_per_day": True,
            "daily_loss_cap_pct": 0.05,
            "absolute_dd_cap_pct": 0.10,
            "breach_buffer_pct": 0.002,
        }
    }


def _rules() -> LiveRules:
    cfg = NewsConfig(False, 2, 2, True, "out_live/news_cache.json")
    provider = NewsProvider(Path("out_live/news_cache.json"))
    return LiveRules(_config(), NewsFilter(cfg, provider))


def test_trade_limit_blocks_second_trade() -> None:
    rules = _rules()
    state = LiveState(
        day_key="2026-02-15", traded_today_by_symbol={"EURUSD": "2026-02-15T08:00:00Z"}
    )
    decision = rules.evaluate_trade_limit(state, "EURUSD")
    assert decision.allowed is False


def test_daily_loss_buffer_blocks() -> None:
    rules = _rules()
    state = LiveState(
        initial_balance=10000.0,
        day_start_balance=10000.0,
        day_start_equity=10000.0,
        day_key="2026-02-15",
        traded_symbols={},
    )
    decision = rules.evaluate_daily_limits(state, equity=9500.0)
    assert decision.allowed is False
    assert "daily_loss_cap" in decision.reason


def test_update_day_state_sets_day_key() -> None:
    rules = _rules()
    state = LiveState()
    ts = datetime(2026, 2, 15, 12, 0, tzinfo=timezone.utc)
    rules.update_day_state(state, equity=10000.0, balance=10000.0, ts=ts)
    assert state.day_key is not None

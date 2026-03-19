"""Safety rule gates for live trading."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from live.news_filter import NewsFilter
from live.state_store import LiveState

HELSINKI_TZ = ZoneInfo("Europe/Helsinki")


@dataclass(frozen=True)
class RuleDecision:
    allowed: bool
    reason: str
    daily_dd_pct: float | None = None
    abs_dd_pct: float | None = None


class LiveRules:
    def __init__(self, config: dict, news_filter: NewsFilter) -> None:
        self._config = config
        self._news_filter = news_filter

    def day_key(self, ts: datetime) -> str:
        return ts.astimezone(HELSINKI_TZ).date().isoformat()

    def update_day_state(self, state: LiveState, equity: float, balance: float, ts: datetime) -> None:
        day_key = self.day_key(ts)
        if state.day_key != day_key:
            state.day_key = day_key
            state.day_start_equity = equity
            state.day_start_balance = balance
            state.traded_symbols = {}
            state.traded_today_by_symbol = {}

        if state.initial_balance is None:
            state.initial_balance = balance

    def _daily_threshold(self, state: LiveState) -> float | None:
        if state.day_start_equity is None or state.day_start_balance is None:
            return None
        base = max(state.day_start_equity, state.day_start_balance)
        pct = float(self._config["limits"]["daily_loss_cap_pct"])
        return base * (1 - pct)

    def _absolute_threshold(self, state: LiveState) -> float | None:
        if state.initial_balance is None:
            return None
        pct = float(self._config["limits"]["absolute_dd_cap_pct"])
        return state.initial_balance * (1 - pct)

    def evaluate_news(self, ts: datetime, symbol: str, mode: str) -> RuleDecision:
        blocked, reason = self._news_filter.is_news_blocked(ts, symbol, mode)
        if blocked:
            return RuleDecision(False, reason)
        return RuleDecision(True, "ok")

    def evaluate_daily_limits(self, state: LiveState, equity: float) -> RuleDecision:
        daily_threshold = self._daily_threshold(state)
        absolute_threshold = self._absolute_threshold(state)
        buffer_pct = float(self._config["limits"]["breach_buffer_pct"])

        daily_dd_pct = None
        abs_dd_pct = None
        if state.day_start_equity is not None and state.day_start_balance is not None:
            base = max(state.day_start_equity, state.day_start_balance)
            daily_dd_pct = (equity - base) / base if base > 0 else 0.0
        if state.initial_balance is not None:
            abs_dd_pct = (equity - state.initial_balance) / state.initial_balance

        if daily_threshold is not None:
            if equity <= daily_threshold:
                return RuleDecision(False, "daily_loss_cap_breached", daily_dd_pct, abs_dd_pct)
            buffer_level = daily_threshold * (1 + buffer_pct)
            if equity <= buffer_level:
                return RuleDecision(False, "daily_loss_cap_buffer", daily_dd_pct, abs_dd_pct)

        if absolute_threshold is not None:
            if equity <= absolute_threshold:
                return RuleDecision(False, "absolute_loss_cap_breached", daily_dd_pct, abs_dd_pct)
            buffer_level = absolute_threshold * (1 + buffer_pct)
            if equity <= buffer_level:
                return RuleDecision(False, "absolute_loss_cap_buffer", daily_dd_pct, abs_dd_pct)

        return RuleDecision(True, "ok", daily_dd_pct, abs_dd_pct)

    def evaluate_trade_limit(self, state: LiveState, symbol: str) -> RuleDecision:
        if not bool(self._config["limits"]["max_1_trade_per_symbol_per_day"]):
            return RuleDecision(True, "ok")
        traded = state.traded_today_by_symbol or state.traded_symbols or {}
        if symbol in traded:
            return RuleDecision(False, "already_traded_today")
        return RuleDecision(True, "ok")

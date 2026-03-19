"""Live MT5 automation runner for the AB portfolio."""

from __future__ import annotations

import argparse
from statistics import mode
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from common.notify import send_telegram

import yaml

import subprocess

from live import rules
from src.data_service import group_bars_by_london_date
from src.sessions import TRADE_WINDOW, candles_in_window
from src.strategy_asian_london_v7 import _cfg_int, generate_trades_for_day as generate_trades_for_day_v7
from src.strategy_v8_breakout import generate_trades_for_day_v8

from src.trading_types import Trade

from live.data_feed import Mt5DataFeed
from live.execution import ExecutionEngine
from live.levels_daily_state import build_day_context
from live.logger import CsvLogConfig, CsvLogger, get_logger
from live.mt5_bridge import Mt5Bridge, Mt5Connection
from live.news_filter import NewsConfig, NewsFilter
from live.news_provider import NewsProvider
from live.risk import RiskCalculator, pip_size_for_symbol, LotSizingResult
from live.rules import LiveRules, RuleDecision
from live.state_store import JsonStateStore, LiveState

import json
from src.strategy_h1_trend_sweep_reclaim_v13_bplus import (
    generate_trades_for_day_v13,
    v13_last_diag,
)


try:
    import MetaTrader5 as mt5  # type: ignore
except ImportError:  # pragma: no cover - runtime dependency
    mt5 = None


def _mt5_const(name: str, fallback: int) -> int:
    if mt5 is None:
        return fallback
    return int(getattr(mt5, name, fallback))


def _load_config(config_path: Path) -> dict:
    return yaml.safe_load(config_path.read_text(encoding="utf-8"))


def _strategy_cfg(pip_size: float, symbol: str, cfg: dict) -> dict:
    strategy_cfg = {"PIP_SIZE": pip_size, "SYMBOL": symbol}
    for key in (
        "M5_LOOKBACK_BARS",
        "SWEEP_BUFFER_PIPS",
        "MAX_ENTRY_DELAY_BARS",
        "MIN_MINUTES_BEFORE_TIME_EXIT",
        "EMA_SLOPE_LOOKBACK_H1",
        "MIN_TREND_DIST_ATR",
        "COOLDOWN_H1_BARS",
        "H1_EMA_PERIOD",
        "H1_ATR_PERIOD",
        "TP_R",
        "MIN_SL_PIPS",
        "MAX_SL_PIPS",
        "SL_BUFFER_PIPS",
        "MAX_TRADES_PER_DAY",
    ):
        if key in cfg:
            strategy_cfg[key] = cfg[key]
    return strategy_cfg


@dataclass
class PortfolioState:
    current_day: date | None = None
    trades_today: int = 0
    consec_losses: int = 0
    equity_day_start: float | None = None
    halted_for_day: bool = False
    last_deal_time: datetime | None = None

    ipc_down_since: datetime | None = None
    ipc_last_alert: datetime | None = None

# Manual verification:
# - Run with --dry-run and confirm portfolio_block logs when limits are exceeded.
# - Simulate daily stop by setting equity_day_start above current equity and ensure new trades are blocked.
# - Advance UTC day (or adjust PORTFOLIO_RESET_HOUR_UTC) to verify reset of trades_today/consec_losses.
def _portfolio_setting(cfg: dict, key: str, default: float | int) -> float | int:
    if key in cfg:
        return cfg[key]
    portfolio_cfg = cfg.get("portfolio") or {}
    if key in portfolio_cfg:
        return portfolio_cfg[key]
    return default


def _portfolio_day_key(now_utc: datetime, reset_hour: int) -> date:
    return (now_utc - timedelta(hours=reset_hour)).date()


def _reset_portfolio_if_needed(
    portfolio_state: PortfolioState,
    now_utc: datetime,
    equity: float | None,
    reset_hour: int,
) -> None:
    day_key = _portfolio_day_key(now_utc, reset_hour)
    if portfolio_state.current_day != day_key:
        portfolio_state.current_day = day_key
        portfolio_state.trades_today = 0
        portfolio_state.consec_losses = 0
        portfolio_state.halted_for_day = False
        portfolio_state.equity_day_start = equity
        portfolio_state.last_deal_time = now_utc


def _update_consecutive_losses(
    portfolio_state: PortfolioState,
    bridge: Mt5Bridge,
    now_utc: datetime,
    logger,
) -> None:
    start = portfolio_state.last_deal_time
    if start is None:
        portfolio_state.last_deal_time = now_utc
        return

    deals = bridge.history_deals_get(start, now_utc)
    if not deals:
        portfolio_state.last_deal_time = now_utc
        return

    entry_out = _mt5_const("DEAL_ENTRY_OUT", 1)
    ordered = sorted(deals, key=lambda d: getattr(d, "time", 0))
    for deal in ordered:
        if getattr(deal, "entry", None) != entry_out:
            continue
        profit = getattr(deal, "profit", None)
        if profit is None:
            continue
        if float(profit) < 0:
            portfolio_state.consec_losses += 1
        else:
            portfolio_state.consec_losses = 0

    last_time = getattr(ordered[-1], "time", None)
    if last_time is not None:
        portfolio_state.last_deal_time = datetime.fromtimestamp(last_time, tz=timezone.utc)
    else:
        portfolio_state.last_deal_time = now_utc


def _open_positions_count(bridge: Mt5Bridge) -> int:
    positions = bridge.positions_get()
    if not positions:
        return 0
    return len(positions)


def _has_open_position_for_symbol_magic(bridge: Mt5Bridge, symbol: str, magic: int) -> bool:
    positions = bridge.positions_get()
    if not positions:
        return False
    for position in positions:
        if str(getattr(position, "symbol", "")).upper() != symbol.upper():
            continue
        if int(getattr(position, "magic", -1)) != int(magic):
            continue
        # position volume > 0 implies open
        volume = getattr(position, "volume", None)
        if volume is None or float(volume) > 0:
            return True
    return False


def _minutes_to_time_exit(entry_time: datetime) -> float:
    candidate_ts = entry_time if entry_time.tzinfo else entry_time.replace(tzinfo=timezone.utc)
    forced_exit = datetime(
        candidate_ts.year,
        candidate_ts.month,
        candidate_ts.day,
        23,
        55,
        tzinfo=timezone.utc,
    )
    return max(0.0, (forced_exit - candidate_ts).total_seconds() / 60.0)


def _fmt(value: float | None, decimals: int) -> str:
    if value is None:
        return "NA"
    return f"{value:.{decimals}f}"


def _meta_string(context, pip_size: float) -> str:
    if context is None:
        return "london_date=NA;as_range_pips=NA;atr_pips=NA"
    as_high = context.levels.get("AS_high")
    as_low = context.levels.get("AS_low")
    as_range_pips = None
    if as_high is not None and as_low is not None and pip_size > 0:
        as_range_pips = (as_high - as_low) / pip_size
    atr_pips = context.daily_state.get("atr_pips") if context.daily_state else None
    london_date = context.trade_date.isoformat()
    return (
        f"london_date={london_date};"
        f"as_range_pips={_fmt(as_range_pips, 2)};"
        f"atr_pips={_fmt(atr_pips, 2)}"
    )


def _diag_v7(context, pip_size: float) -> str:
    if context is None:
        return "no_asia_range"
    as_high = context.levels.get("AS_high")
    as_low = context.levels.get("AS_low")
    if as_high is None or as_low is None:
        return "no_asia_range"
    as_range_pips = (as_high - as_low) / pip_size if pip_size > 0 else 0.0
    if as_range_pips < 20.0 or as_range_pips >= 30.0:
        return "as_range_filter"
    london_bars = candles_in_window(context.day_candles, TRADE_WINDOW)
    if not london_bars:
        return "outside_window"
    sweep_buffer = 2.0 * pip_size
    has_sweep = any(bar.low <= as_low - sweep_buffer for bar in london_bars) or any(
        bar.high >= as_high + sweep_buffer for bar in london_bars
    )
    if not has_sweep:
        return "no_sweep"
    has_reclaim = any(bar.close > as_low for bar in london_bars) or any(
        bar.close < as_high for bar in london_bars
    )
    if not has_reclaim:
        return "no_reclaim"
    return "no_signal"


def _diag_v8(context, pip_size: float) -> str:
    if context is None:
        return "no_asia_range"
    as_high = context.levels.get("AS_high")
    as_low = context.levels.get("AS_low")
    if as_high is None or as_low is None:
        return "no_asia_range"
    as_range_pips = (as_high - as_low) / pip_size if pip_size > 0 else 0.0
    if as_range_pips < 10.0 or as_range_pips > 22.0:
        return "as_range_filter"
    atr_pips = context.daily_state.get("atr_pips") if context.daily_state else None
    if atr_pips is None:
        return "atr_missing"
    if as_range_pips > 0.55 * float(atr_pips):
        return "asia_range_too_large"
    london_bars = candles_in_window(context.day_candles, TRADE_WINDOW)
    if not london_bars:
        return "outside_window"
    breakout_pips = 1.5 * pip_size
    long_level = as_high + breakout_pips
    short_level = as_low - breakout_pips
    has_breakout = any(bar.high >= long_level or bar.low <= short_level for bar in london_bars)
    if not has_breakout:
        return "no_breakout"
    return "no_signal"


def _trade_to_intent(symbol: str, trade: Trade, strategy: str) -> dict:
    side = "BUY" if trade.direction.lower() == "long" else "SELL"
    return {
        "symbol": symbol,
        "strategy": strategy,
        "side": side,
        "entry_ref": trade.entry_price,
        "sl": trade.stop_price,
        "tp": trade.target_price,
    }


def _valid_geometry(intent: dict) -> bool:
    entry = intent.get("entry_ref")
    sl = intent.get("sl")
    tp = intent.get("tp")
    side = intent.get("side")
    if entry is None or sl is None or tp is None or side is None:
        return False
    if side == "BUY":
        return sl < entry < tp
    return tp < entry < sl


def _entry_deviation_pips(entry_ref: float, entry_exec: float, pip_size: float) -> float:
    if pip_size <= 0:
        return 0.0
    return abs(entry_exec - entry_ref) / pip_size


def _max_entry_deviation_pips(cfg: dict, symbol: str) -> float:
    limits = cfg.get("limits", {})
    thresholds = limits.get("max_entry_deviation_pips", {"default": 2.0, "JPY": 3.0})
    key = "JPY" if symbol.endswith("JPY") else "default"
    return float(thresholds.get(key, 2.0))


def _select_trade(
    trades_a: list[Trade],
    trades_b: list[Trade],
    blocked_a: str,
    blocked_b: str,
) -> tuple[str | None, Trade | None]:
    if trades_a and blocked_a == "ok":
        return "A", trades_a[0]
    if trades_b and blocked_b == "ok":
        return "B", trades_b[0]
    return None, None


def _log_decision_rows(
    csv_logger: CsvLogger,
    now_utc: datetime,
    symbol: str,
    *,
    spread_pips: float | None,
    equity: float | None,
    daily_decision,
    diag_a: str,
    diag_b: str,
    meta_a: str,
    meta_b: str,
    blocked_a: str | None = None,
    blocked_b: str | None = None,
    trades_a: list[Trade] | None = None,
    trades_b: list[Trade] | None = None,
    state: LiveState | None = None,
) -> None:
    trades_a = trades_a or []
    trades_b = trades_b or []
    for strategy_name, trade, diag, blocked_reason, meta in [
        ("A", trades_a[0] if trades_a else None, diag_a, blocked_a or "no_signal", meta_a),
        ("B", trades_b[0] if trades_b else None, diag_b, blocked_b or "no_signal", meta_b),
    ]:
        signal = "signal" if trade else "none"
        decision_row = {
            "timestamp": now_utc.isoformat(),
            "symbol": symbol,
            "strategy": strategy_name,
            "signal": signal,
            "blocked_reason": blocked_reason,
            "spread_pips": "" if spread_pips is None else f"{spread_pips:.2f}",
            "equity": "" if equity is None else f"{equity:.2f}",
            "daily_dd_pct": ""
            if daily_decision is None or daily_decision.daily_dd_pct is None
            else f"{daily_decision.daily_dd_pct:.4f}",
            "abs_dd_pct": ""
            if daily_decision is None or daily_decision.abs_dd_pct is None
            else f"{daily_decision.abs_dd_pct:.4f}",
            "diag": diag,
            "meta": meta,
        }
        csv_logger.log_decision(decision_row)
        if state is not None:
            state.last_decision = decision_row


def _is_new_bar(latest_bar_time: datetime, last_seen: datetime | None) -> bool:
    if last_seen is None:
        return True
    return latest_bar_time > last_seen


def _is_bar_complete(bar_time: datetime, timeframe_minutes: int, now_utc: datetime) -> bool:
    return bar_time + timedelta(minutes=timeframe_minutes) <= now_utc


def _timeframe_minutes(value: str) -> int:
    mapping = {
        "M1": 1,
        "M5": 5,
        "M15": 15,
        "M30": 30,
        "H1": 60,
    }
    value = value.upper()
    if value not in mapping:
        return 5
    return mapping[value]

def _run_schtasks(task_name: str, logger) -> bool:
    try:
        # /Run triggers the scheduled task immediately
        subprocess.run(
            ["schtasks", "/Run", "/TN", task_name],
            check=True,
            capture_output=True,
            text=True,
        )
        logger.warning("Triggered scheduled task: %s", task_name)
        return True
    except Exception as e:
        logger.error("Failed to run schtasks for %s: %s", task_name, e)
        return False

def _evaluate_symbol(
    *,
    symbol: str,
    cfg: dict,
    state: LiveState,
    bridge: Mt5Bridge,
    data_feed: Mt5DataFeed,
    rules: LiveRules,
    news_filter: NewsFilter,
    csv_logger: CsvLogger,
    logger,
    mode: str,
    dry_run: bool,
    last_bar_time: dict[str, datetime],
    portfolio_state: PortfolioState,
) -> None:
    pip_size = pip_size_for_symbol(symbol)
    now_utc = bridge.server_time_utc()
    
    def _handle_ipc_down() -> None:
        # Attempt to start MT5 via Task Scheduler (rate-limited)
        mt5_cfg = cfg.get("mt5", {}) if isinstance(cfg, dict) else {}
        task_name = str(mt5_cfg.get("start_task_name", "")).strip()
        cooldown = int(mt5_cfg.get("start_cooldown_seconds", 60))

        # Only try to start MT5 once per cooldown window
        if task_name:
            last = portfolio_state.ipc_last_alert  # reuse timing to rate-limit the action
            if last is None or (now_utc - last).total_seconds() >= cooldown:
                _run_schtasks(task_name, logger)
                
        # Start or continue outage timer
        if portfolio_state.ipc_down_since is None:
            portfolio_state.ipc_down_since = now_utc

        # Alert at most once per 10 minutes
        if (
            portfolio_state.ipc_last_alert is None
            or (now_utc - portfolio_state.ipc_last_alert).total_seconds() >= 600
        ):
            send_telegram(
                "MT5 IPC DOWN (-10004). Waiting up to 2 minutes, then bot will restart.",
                key="ipc_down",
                min_seconds=600,
            )
            portfolio_state.ipc_last_alert = now_utc

        # If outage lasts >= 2 minutes, exit so Task Scheduler restarts the bot
        if (now_utc - portfolio_state.ipc_down_since).total_seconds() >= 120:
            raise SystemExit(2)
        
    meta_base = _meta_string(None, pip_size)
    meta_a = meta_base
    meta_b = meta_base
    
    diag_a = "insufficient_bars"
    diag_b = "insufficient_bars"
    strategy_b = str(cfg.get("strategy_b", "v8")).lower()
    diag_b_prefix = "v13_" if strategy_b == "v13" else ""
    if diag_b_prefix:
        diag_b = f"{diag_b_prefix}{diag_b}"
    status_a = "no_signal"
    status_b = "no_signal"

    if not bridge.symbol_select(symbol):
        logger.error(
            "Failed to select symbol %s (1st try). last_error=%s",
            symbol, mt5.last_error()
        )
        
        err = mt5.last_error()
        if err and err[0] == -10004:
            _handle_ipc_down()
            return

        # Hard recovery attempt
        bridge.shutdown()
        bridge.ensure_connected()

        # Retry after reconnect
        if not bridge.symbol_select(symbol):
            logger.error(
                "Failed to select symbol %s (after reconnect). last_error=%s",
                symbol, mt5.last_error()
            )
            
            err = mt5.last_error()
            if err and err[0] == -10004:
                _handle_ipc_down()
                return
            
            _log_decision_rows(
                csv_logger,
                now_utc,
                symbol,
                spread_pips=None,
                equity=None,
                daily_decision=None,
                diag_a="symbol_unavailable",
                diag_b="symbol_unavailable",
                meta_a=meta_base,
                meta_b=meta_base,
            )
            logger.info(
                "Cycle %s spread=NA as_range_pips=NA atr_pips=NA diagA=%s diagB=%s strategy_b=%s trades_a=%d trades_b=%d",
                symbol,
                "symbol_unavailable",
                "symbol_unavailable",
                strategy_b,
                0,
                0,
            )
            return

    # if we get here, symbol is selected OK -> continue normal flow

    portfolio_state.ipc_down_since = None
    portfolio_state.ipc_last_alert = None
    
    lookback_days = 30
    start = now_utc - timedelta(days=lookback_days)

    bars = data_feed.fetch_bars(symbol, cfg["timeframe"], start, now_utc)

    # 2) If bars are insufficient, try one reconnect + warmup retry
    if not bars or len(bars) < 10:
        logger.warning(
            "insufficient_bars %s; last_error=%s -> reconnect+retry", 
            symbol, mt5.last_error()
        )

        bridge.shutdown()
        bridge.ensure_connected()
        bridge.symbol_select(symbol)

        # Retry fetch after reconnect (same window)
        bars = data_feed.fetch_bars(symbol, cfg["timeframe"], start, now_utc)

        if not bars or len(bars) < 10:
            _log_decision_rows(
                csv_logger,
                now_utc,
                symbol,
                spread_pips=None,
                equity=None,
                daily_decision=None,
                diag_a="insufficient_bars",
                diag_b="insufficient_bars",
                meta_a=meta_base,
                meta_b=meta_base,
            )
            logger.info(
                "Cycle %s spread=NA as_range_pips=NA atr_pips=NA diagA=%s diagB=%s strategy_b=%s trades_a=%d trades_b=%d",
                symbol,
                "insufficient_bars",
                "insufficient_bars",
                strategy_b,
                0,
                0,
            )
            return
        
    tf_minutes = _timeframe_minutes(cfg["timeframe"])
    if bars and not _is_bar_complete(bars[-1].timestamp, tf_minutes, now_utc):
        bars = bars[:-1]
    if not bars or len(bars) < 10:
        _log_decision_rows(
            csv_logger, now_utc, symbol,
            spread_pips=None, equity=None, daily_decision=None,
            diag_a="insufficient_bars", diag_b="insufficient_bars",
            meta_a=meta_base, meta_b=meta_base,
        )
        return
        

    latest_bar_time = bars[-1].timestamp
    if cfg["loop"]["evaluate_on_new_m5_close"]:
        prev = last_bar_time.get(symbol)

        # If prev is somehow ahead of latest (poisoned state), reset
        if prev is not None and prev > latest_bar_time:
            logger.warning(
                "last_bar_time poisoned for %s: prev=%s > latest=%s. Resetting.",
                symbol, prev, latest_bar_time
            )
            prev = None
            last_bar_time[symbol] = None

        # If bars are stale (common after weekend/MT5 restart), reset
        if (now_utc - latest_bar_time).total_seconds() > 60 * 30:  # 30 min
            logger.warning(
                "Stale bars for %s: latest=%s now=%s. Resetting last_bar_time.",
                symbol, latest_bar_time, now_utc
            )
            prev = None
            last_bar_time[symbol] = None

        if not _is_new_bar(latest_bar_time, prev):
            return
        last_bar_time[symbol] = latest_bar_time

    grouped = group_bars_by_london_date(bars)
    trade_date = max(grouped.keys())
    context = build_day_context(
        bars,
        trade_date,
        pip_size=pip_size,
    )
    if context is None:
        meta_base = _meta_string(None, pip_size)
        diag_a = "no_asia_range"
        diag_b = "no_asia_range"
    else:
        meta_base = _meta_string(context, pip_size)
        diag_a = _diag_v7(context, pip_size)
        diag_b = _diag_v8(context, pip_size)
        
    meta_a = meta_base
    meta_b = meta_base

    strategy_cfg = _strategy_cfg(pip_size, symbol, cfg)
    account_info = bridge.account_info()
    if account_info is None:
        _log_decision_rows(
            csv_logger,
            now_utc,
            symbol,
            spread_pips=None,
            equity=None,
            daily_decision=None,
            diag_a="account_unavailable",
            diag_b="account_unavailable",
            meta_a=meta_base,
            meta_b=meta_base,
        )
        logger.info(
            "Cycle %s spread=NA as_range_pips=NA atr_pips=NA diagA=%s diagB=%s strategy_b=%s trades_a=%d trades_b=%d",
            symbol,
            "account_unavailable",
            "account_unavailable",
            strategy_b,
            0,
            0,
        )
        return
    equity = float(account_info.equity)
    balance = float(account_info.balance)
    rules.update_day_state(state, equity, balance, now_utc)

    reset_hour = int(_portfolio_setting(cfg, "PORTFOLIO_RESET_HOUR_UTC", 0))
    _reset_portfolio_if_needed(portfolio_state, now_utc, equity, reset_hour)
    _update_consecutive_losses(portfolio_state, bridge, now_utc, logger)

    open_positions = _open_positions_count(bridge)
    max_open_trades = int(_portfolio_setting(cfg, "PORTFOLIO_MAX_OPEN_TRADES", 1))
    max_trades_per_day = int(_portfolio_setting(cfg, "PORTFOLIO_MAX_TRADES_PER_DAY", 3))
    daily_stop_pct = float(_portfolio_setting(cfg, "PORTFOLIO_DAILY_STOP_PCT", 0.02))
    _raw_max_consec_losses = _portfolio_setting(cfg, "PORTFOLIO_MAX_CONSEC_LOSSES", 2)
    max_consec_losses = int(_raw_max_consec_losses) if _raw_max_consec_losses is not None else 0
    consec_loss_limit_enabled = max_consec_losses > 0

    dd_pct = 0.0
    if portfolio_state.equity_day_start and portfolio_state.equity_day_start > 0:
        dd_pct = max(
            0.0,
            (portfolio_state.equity_day_start - equity) / portfolio_state.equity_day_start,
        )
        if dd_pct >= daily_stop_pct:
            portfolio_state.halted_for_day = True

    if consec_loss_limit_enabled and portfolio_state.consec_losses >= max_consec_losses:
        portfolio_state.halted_for_day = True

    daily_decision = rules.evaluate_daily_limits(state, equity)
    if not daily_decision.allowed:
        logger.warning("Trading paused: %s", daily_decision.reason)
        send_telegram(f"RISK BLOCK: {daily_decision.reason}", key="dd_block", min_seconds=300)



    logger.info(
        "TRADED_TODAY_CHECK symbol=%s traded_today_by_symbol=%s",
        symbol,
        state.traded_today_by_symbol,
    )
    trade_limit_decision = rules.evaluate_trade_limit(state, symbol)
    logger.info(
        "TRADE_LIMIT_DECISION symbol=%s allowed=%s reason=%s",
        symbol,
        trade_limit_decision.allowed,
        trade_limit_decision.reason,
    )
    if not trade_limit_decision.allowed:
        logger.info("Trade limit reached for %s", symbol)

    spread_pips = data_feed.latest_tick_spread_pips(symbol, pip_size)
    max_spread = cfg["limits"]["max_spread_pips"]["JPY" if symbol.endswith("JPY") else "default"]
    news_decision = RuleDecision(True, "news_ok")
    if daily_decision.allowed and trade_limit_decision.allowed:
        if spread_pips is not None and spread_pips <= max_spread:
            news_decision = rules.evaluate_news(now_utc, symbol, mode)

    enabled = cfg.get("enable_strategies", {"A": True, "B": True})
    enable_a = bool(enabled.get("A", True))
    enable_b = bool(enabled.get("B", True))

    trades_a: list[Trade] = []
    trades_b: list[Trade] = []
    if context is not None:
        if enable_a:
            trades_a = generate_trades_for_day_v7(
                context.day_candles,
                context.levels,
                strategy_cfg,
                daily_state=context.daily_state,
            )
        if enable_b:
            if strategy_b == "v13":
                trades_b = generate_trades_for_day_v13(
                    context.day_candles,
                    context.levels,
                    strategy_cfg,
                    daily_state=context.daily_state,
                    history_bars=bars,
                )
        elif context.daily_state.get("atr_pips") is not None:
            trades_b = generate_trades_for_day_v8(
                context.day_candles,
                context.levels,
                strategy_cfg,
                daily_state=context.daily_state,
            )
        if trades_a:
            diag_a = "signal_generated"
            status_a = "signal"
        if trades_b:
            diag_b = f"{diag_b_prefix}signal_generated"
            status_b = "signal"
        elif strategy_b == "v13":
            if diag_b == "signal_generated":
                diag_b = "v13_signal_generated"
            else:
                diag_b = f"{diag_b_prefix}{diag_b}"

    def _blocked_reason(trade: Trade | None) -> str:
        if trade is None:
            return "no_signal"
        if open_positions >= max_open_trades:
            return "portfolio_open_limit"
        if portfolio_state.trades_today >= max_trades_per_day:
            return "portfolio_trade_cap"
        if portfolio_state.halted_for_day:
            if dd_pct >= daily_stop_pct:
                return "portfolio_daily_stop"
            if consec_loss_limit_enabled and portfolio_state.consec_losses >= max_consec_losses:
                return "portfolio_consec_losses"
            return "portfolio_daily_stop"
        if daily_decision.allowed is False:
            return daily_decision.reason
        if trade_limit_decision.allowed is False:
            return trade_limit_decision.reason
        if spread_pips is None:
            return "spread_unavailable"
        if spread_pips > max_spread:
            return "spread_too_high"
        if news_decision.allowed is False:
            return news_decision.reason
        return "ok"

    blocked_a = _blocked_reason(trades_a[0] if trades_a else None)
    blocked_b = _blocked_reason(trades_b[0] if trades_b else None)
    if enable_a and blocked_a == "ok" and trades_b:
        blocked_b = "priority_A"
    if strategy_b == "v13" and trades_b:
        # Unit-style sanity check: avoid stacking v13 positions on the same symbol/magic.
        if _has_open_position_for_symbol_magic(bridge, symbol, int(cfg.get("magic", 0))):
            blocked_b = "open_position_exists"

    def _gate_diag(strategy: str) -> str:
        if not bars or len(bars) < 10:
            return "insufficient_bars"
        if context is None:
            return "no_asia_range"
        if strategy == "B" and strategy_b == "v8" and context.daily_state.get("atr_pips") is None:
            return "atr_missing"
        if spread_pips is not None and spread_pips > max_spread:
            return "spread_too_high"
        if news_decision.allowed is False:
            return news_decision.reason
        if trade_limit_decision.allowed is False:
            return "already_traded_today"
        if daily_decision.allowed is False:
            if "absolute" in daily_decision.reason:
                return "abs_dd_guard"
            return "daily_loss_guard"
        return "no_signal"

    if trades_a and blocked_a == "ok":
        diag_a = "signal_generated"
        status_a = "signal"
    elif blocked_a not in ("ok", "no_signal"):
        status_a = "blocked"
        diag_a = _gate_diag("A")
    else:
        status_a = "no_signal"
        diag_a = _gate_diag("A")

    if trades_b and blocked_b == "ok":
        diag_b = f"{diag_b_prefix}signal_generated"
        status_b = "signal"
    elif blocked_b not in ("ok", "no_signal"):
        status_b = "blocked"
        if blocked_b == "priority_A":
            diag_b = f"{diag_b_prefix}priority_A"
        elif blocked_b == "open_position_exists":
            diag_b = "open_position_exists"
        else:
            diag_b = _gate_diag("B")
            if diag_b_prefix:
                diag_b = f"{diag_b_prefix}{diag_b}"
    else:
        status_b = "no_signal"
        diag_b = _gate_diag("B")
        if diag_b_prefix:
            diag_b = f"{diag_b_prefix}{diag_b}"
            
    # If v13 produced no trade AND gates are OK (diag ends up no_signal),
    # replace diag/meta with v13's last_reason/last_meta so decisions.csv explains why.
    if strategy_b == "v13" and not trades_b:
        # _gate_diag returns "no_signal" when gates are OK
        if diag_b in ("v13_no_signal", "no_signal"):
            reason, rmeta = v13_last_diag(symbol)
            if reason:
                diag_b = reason if reason.startswith("v13_") else f"v13_{reason}"
            if rmeta is not None:
                meta_b = (meta_b + ";" if meta_b else "") + "v13_meta=" + json.dumps(rmeta, default=str)

    def _signal_meta(trade: Trade | None, sizing: LotSizingResult | None) -> str:
        if trade is None or trade.stop_price is None:
            return meta_base
        sl_pips = abs(trade.entry_price - trade.stop_price) / pip_size if pip_size > 0 else 0.0
        return (
            f"entry_ref={_fmt(trade.entry_price, 5)};"
            f"sl={_fmt(trade.stop_price, 5)};"
            f"tp={_fmt(trade.target_price, 5)};"
            f"sl_pips={_fmt(sl_pips, 2)};"
            f"lots={_fmt(sizing.lots, 2) if sizing is not None else 'NA'};"
            f"pip_value_per_lot={_fmt(sizing.pip_value_per_lot, 6) if sizing is not None else 'NA'};"
            f"tick_value={_fmt(sizing.tick_value, 6) if sizing is not None else 'NA'};"
            f"tick_size={_fmt(sizing.tick_size, 6) if sizing is not None else 'NA'};"
            f"volume_step={_fmt(sizing.volume_step, 4) if sizing is not None else 'NA'};"
            f"computed_lots_raw={_fmt(sizing.raw_lots, 6) if sizing is not None else 'NA'}"
        )

    symbol_info = bridge.symbol_info(symbol)
    tick = bridge.symbol_info_tick(symbol)
    sizing_a = None
    sizing_b = None
    if symbol_info is not None and tick is not None:
        if trades_a:
            side_a = "BUY" if trades_a[0].direction.lower() == "long" else "SELL"
            calc_a = RiskCalculator(symbol_info, tick, cfg["risk"][mode]["A"], pip_size)
            sizing_a = calc_a.compute_lots(
                equity, trades_a[0].entry_price, trades_a[0].stop_price, symbol=symbol, side=side_a
            )
        if trades_b:
            side_b = "BUY" if trades_b[0].direction.lower() == "long" else "SELL"
            
            # right before calc_b = ...
            if "risk_symbol" in cfg:
                b_risk = float(cfg["risk_symbol"][mode][symbol])
            else:
                b_risk = float(cfg["risk"][mode]["B"])

            calc_b = RiskCalculator(symbol_info, tick, b_risk, pip_size)

            sizing_b = calc_b.compute_lots(
                equity, trades_b[0].entry_price, trades_b[0].stop_price, symbol=symbol, side=side_b
            )

    # Only override meta when a signal is generated.
    if diag_a == "signal_generated":
        meta_a = _signal_meta(trades_a[0], sizing_a)

    if "signal_generated" in diag_b:
        meta_b = _signal_meta(trades_b[0], sizing_b)
        
    _log_decision_rows(
        csv_logger,
        now_utc,
        symbol,
        spread_pips=spread_pips,
        equity=equity,
        daily_decision=daily_decision,
        diag_a=diag_a,
        diag_b=diag_b,
        meta_a=meta_a,
        meta_b=meta_b,
        blocked_a=blocked_a,
        blocked_b=blocked_b,
        trades_a=trades_a,
        trades_b=trades_b,
        state=state,
    )

    logger.info(
        "Cycle %s ts=%s spread=%s equity=%s daily_dd=%s abs_dd=%s "
        "A:%s diag=%s as_range_pips=%s atr_pips=%s "
        "B:%s diag=%s as_range_pips=%s atr_pips=%s "
        "strategy_b=%s trades_a=%d trades_b=%d",
        symbol,
        now_utc.isoformat(),
        "NA" if spread_pips is None else f"{spread_pips:.2f}",
        "NA" if equity is None else f"{equity:.2f}",
        "NA" if daily_decision.daily_dd_pct is None else f"{daily_decision.daily_dd_pct:.4f}",
        "NA" if daily_decision.abs_dd_pct is None else f"{daily_decision.abs_dd_pct:.4f}",
        status_a,
        diag_a,
        "NA" if context is None else _fmt((context.levels["AS_high"] - context.levels["AS_low"]) / pip_size, 2),
        "NA" if context is None else _fmt(context.daily_state.get("atr_pips"), 2),
        status_b,
        diag_b,
        "NA" if context is None else _fmt((context.levels["AS_high"] - context.levels["AS_low"]) / pip_size, 2),
        "NA" if context is None else _fmt(context.daily_state.get("atr_pips"), 2),
        strategy_b,
        len(trades_a),
        len(trades_b),
    )

    strategy_pick, trade_pick = _select_trade(trades_a, trades_b, blocked_a, blocked_b)
    if trade_pick is None:
        return

    if open_positions >= max_open_trades:
        logger.info(
            "portfolio_block reason=portfolio_open_limit equity=%.2f equity_day_start=%s dd_pct=%.4f "
            "trades_today=%d consec_losses=%d open_positions=%d",
            equity,
            "NA" if portfolio_state.equity_day_start is None else f"{portfolio_state.equity_day_start:.2f}",
            dd_pct,
            portfolio_state.trades_today,
            portfolio_state.consec_losses,
            open_positions,
        )
        return
    if portfolio_state.trades_today >= max_trades_per_day:
        logger.info(
            "portfolio_block reason=portfolio_trade_cap equity=%.2f equity_day_start=%s dd_pct=%.4f "
            "trades_today=%d consec_losses=%d open_positions=%d",
            equity,
            "NA" if portfolio_state.equity_day_start is None else f"{portfolio_state.equity_day_start:.2f}",
            dd_pct,
            portfolio_state.trades_today,
            portfolio_state.consec_losses,
            open_positions,
        )
        return
    if portfolio_state.halted_for_day:
        reason = "portfolio_daily_stop"
        if consec_loss_limit_enabled and portfolio_state.consec_losses >= max_consec_losses:
            reason = "portfolio_consec_losses"
        logger.info(
            "portfolio_block reason=%s equity=%.2f equity_day_start=%s dd_pct=%.4f "
            "trades_today=%d consec_losses=%d open_positions=%d",
            reason,
            equity,
            "NA" if portfolio_state.equity_day_start is None else f"{portfolio_state.equity_day_start:.2f}",
            dd_pct,
            portfolio_state.trades_today,
            portfolio_state.consec_losses,
            open_positions,
        )
        return

    if strategy_pick == "B" and strategy_b == "v13":
        min_minutes = int(cfg.get("MIN_MINUTES_BEFORE_TIME_EXIT", 60))
        minutes_left = _minutes_to_time_exit(trade_pick.entry_time)
        if minutes_left < min_minutes:
            logger.info(
                "portfolio_block reason=time_exit_guard equity=%.2f equity_day_start=%s dd_pct=%.4f "
                "trades_today=%d consec_losses=%d open_positions=%d",
                equity,
                "NA" if portfolio_state.equity_day_start is None else f"{portfolio_state.equity_day_start:.2f}",
                dd_pct,
                portfolio_state.trades_today,
                portfolio_state.consec_losses,
                open_positions,
            )
            return

    if daily_decision.allowed is False:
        return
    if trade_limit_decision.allowed is False:
        return
    if spread_pips is None or spread_pips > max_spread:
        return
    if news_decision.allowed is False:
        return

    intent = _trade_to_intent(symbol, trade_pick, strategy_pick)
    if "risk_symbol" in cfg:
        risk_pct = float(cfg["risk_symbol"][mode][symbol])
    else:
        risk_pct = float(cfg["risk"][mode][strategy_pick])


    if intent["sl"] is None or intent.get("entry_ref") is None:
        return

    if not _valid_geometry(intent):
        logger.info(
            "Invalid geometry blocked %s %s entry=%s sl=%s tp=%s",
            symbol,
            intent["side"],
            intent.get("entry_ref"),
            intent.get("sl"),
            intent.get("tp"),
        )
        if blocked_a == "ok" and trades_a:
            blocked_a = "invalid_geometry"
        if blocked_b == "ok" and trades_b:
            blocked_b = "invalid_geometry"
        diag_a = "invalid_geometry" if strategy_pick == "A" else diag_a
        diag_b = "invalid_geometry" if strategy_pick == "B" else diag_b
        meta_a = (
            f"entry_ref={_fmt(intent.get('entry_ref'), 5)};sl={_fmt(intent.get('sl'), 5)};tp={_fmt(intent.get('tp'), 5)};side={intent.get('side')}"
            if strategy_pick == "A"
            else meta_a
        )
        meta_b = (
            f"entry_ref={_fmt(intent.get('entry_ref'), 5)};sl={_fmt(intent.get('sl'), 5)};tp={_fmt(intent.get('tp'), 5)};side={intent.get('side')}"
            if strategy_pick == "B"
            else meta_b
        )
        _log_decision_rows(
            csv_logger,
            now_utc,
            symbol,
            spread_pips=spread_pips,
            equity=equity,
            daily_decision=daily_decision,
            diag_a=diag_a,
            diag_b=diag_b,
            meta_a=meta_a,
            meta_b=meta_b,
            blocked_a=blocked_a,
            blocked_b=blocked_b,
            trades_a=trades_a,
            trades_b=trades_b,
            state=state,
        )
        return

    entry_exec = float(tick.ask) if intent["side"] == "BUY" else float(tick.bid)
    deviation_pips = _entry_deviation_pips(intent["entry_ref"], entry_exec, pip_size)
    max_dev = _max_entry_deviation_pips(cfg, symbol)
    if deviation_pips > max_dev:
        logger.info(
            "Entry deviation blocked %s %s entry_ref=%s entry_exec=%s deviation_pips=%.2f max=%.2f",
            symbol,
            intent["side"],
            intent.get("entry_ref"),
            entry_exec,
            deviation_pips,
            max_dev,
        )
        if blocked_a == "ok" and trades_a:
            blocked_a = "entry_deviation_too_large"
        if blocked_b == "ok" and trades_b:
            blocked_b = "entry_deviation_too_large"
        diag_a = "entry_deviation_too_large" if strategy_pick == "A" else diag_a
        diag_b = "entry_deviation_too_large" if strategy_pick == "B" else diag_b
        meta_str = (
            f"entry_ref={_fmt(intent.get('entry_ref'), 5)};"
            f"entry_exec={_fmt(entry_exec, 5)};"
            f"deviation_pips={_fmt(deviation_pips, 2)}"
        )
        meta_a = meta_str if strategy_pick == "A" else meta_a
        meta_b = meta_str if strategy_pick == "B" else meta_b
        _log_decision_rows(
            csv_logger,
            now_utc,
            symbol,
            spread_pips=spread_pips,
            equity=equity,
            daily_decision=daily_decision,
            diag_a=diag_a,
            diag_b=diag_b,
            meta_a=meta_a,
            meta_b=meta_b,
            blocked_a=blocked_a,
            blocked_b=blocked_b,
            trades_a=trades_a,
            trades_b=trades_b,
            state=state,
        )
        return

    entry_price_for_sizing = intent.get("entry_ref")

    calculator = RiskCalculator(symbol_info, tick, risk_pct, pip_size)
    sizing = calculator.compute_lots(
        equity, entry_price_for_sizing, intent["sl"], symbol=symbol, side=intent["side"]
    )
    if sizing is None:
        logger.info("Sizing rejected for %s", symbol)
        return

    order_type = (
        _mt5_const("ORDER_TYPE_BUY", 0) if intent["side"] == "BUY" else _mt5_const("ORDER_TYPE_SELL", 1)
    )
    price = entry_exec
    request = {
        "action": _mt5_const("TRADE_ACTION_DEAL", 1),
        "symbol": symbol,
        "volume": sizing.lots,
        "type": order_type,
        "price": price,
        "sl": intent["sl"],
        "tp": intent["tp"],
        "deviation": int(cfg["execution"]["deviation_points"]),
        "magic": int(cfg["magic"]),
        "comment": f"AB_{strategy_pick}",
        "type_time": _mt5_const("ORDER_TIME_GTC", 0),
        "type_filling": _mt5_const("ORDER_FILLING_FOK", 0),
    }

    if dry_run:
        trade_row = {
            "timestamp": now_utc.isoformat(),
            "symbol": symbol,
            "strategy": strategy_pick,
            "side": intent["side"],
            "entry": f"{intent['entry_ref']:.5f}",
            "entry_exec": f"{price:.5f}",
            "sl": f"{intent['sl']:.5f}",
            "tp": f"{intent['tp']:.5f}",
            "lots": f"{sizing.lots:.2f}",
            "retcode": "DRY_RUN",
            "retmsg": "dry-run",
        }
        csv_logger.log_trade(trade_row)
        state.last_order = trade_row
        state.mark_trade(symbol, now_utc)
        portfolio_state.trades_today += 1
        state_store = JsonStateStore(Path(__file__).resolve().parents[1] / cfg["out_dir"] / "state.json")
        state_store.save(state)
        return

    executor = ExecutionEngine(
        bridge,
        max_retries=int(cfg["execution"]["max_retries"]),
        retry_seconds=float(cfg["execution"]["retry_seconds"]),
    )
    result = executor.send(request)
    trade_row = {
        "timestamp": now_utc.isoformat(),
        "symbol": symbol,
        "strategy": strategy_pick,
        "side": intent["side"],
        "entry": f"{intent['entry_ref']:.5f}",
        "entry_exec": f"{price:.5f}",
        "sl": f"{intent['sl']:.5f}",
        "tp": f"{intent['tp']:.5f}",
        "lots": f"{sizing.lots:.2f}",
        "retcode": result.retcode if result.retcode is not None else "",
        "retmsg": result.retmsg,
    }
    
    state.last_order = trade_row

    logger.info(
        "MARK_TRADE_CANDIDATE symbol=%s retcode=%s retmsg=%s before=%s",
        symbol,
        result.retcode,
        result.retmsg,
        state.traded_today_by_symbol,
    )

    if result.retcode == 10009:
        csv_logger.log_trade(trade_row)
        state.mark_trade(symbol, now_utc)
        logger.info(
            "MARK_TRADE_DONE symbol=%s after=%s",
            symbol,
            state.traded_today_by_symbol,
        )

        send_telegram(
            f"TRADE OPEN: {symbol} {intent['side']} lots={sizing.lots:.2f} sl={intent['sl']} tp={intent['tp']} strategy={strategy_pick}",
            key=f"open_{symbol}",
            min_seconds=10,
        )

        portfolio_state.trades_today += 1

        state_store = JsonStateStore(Path(__file__).resolve().parents[1] / cfg["out_dir"] / "state.json")
        state_store.save(state)

    elif result.retcode == 10027:
        logger.error("AutoTrading disabled by client. Halting trading until restart.")
        send_telegram(
            "CRITICAL: AutoTrading disabled by client (retcode 10027). Bot halted.",
            key="autotrade_off",
            min_seconds=300,
        )
        portfolio_state.halted_for_day = True

        state_store = JsonStateStore(Path(__file__).resolve().parents[1] / cfg["out_dir"] / "state.json")
        state_store.save(state)

    else:
        logger.error(
            "Order failed for %s: retcode=%s retmsg=%s",
            symbol,
            result.retcode,
            result.retmsg,
        )

def load_symbols_traded_today_from_mt5(bridge) -> dict[str, str]:
    now_utc = datetime.now(tz=timezone.utc)
    start_utc = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)

    traded: dict[str, str] = {}
    deals = bridge.history_deals_get(start_utc, now_utc) or []

    for deal in deals:
        symbol = getattr(deal, "symbol", None)
        ts = getattr(deal, "time", None)
        entry = getattr(deal, "entry", None)

        if not symbol or ts is None:
            continue

        # count only entry deals, not exits
        if entry not in (0, 1):
            continue

        deal_ts = datetime.fromtimestamp(ts, tz=timezone.utc)
        traded[str(symbol)] = deal_ts.isoformat()

    return traded


def main() -> None:
    parser = argparse.ArgumentParser(description="Run live MT5 AB portfolio.")
    parser.add_argument("--config", default=str(Path("live") / "config.yaml"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    base_dir = Path(__file__).resolve().parents[1]
    cfg = _load_config(base_dir / args.config)

    log_path = base_dir / cfg["out_dir"] / "logs" / "live.log"
    logger = get_logger(log_path)

    state_store = JsonStateStore(base_dir / cfg["out_dir"] / "state.json")
    state = state_store.load()

  
    
    news_cfg = NewsConfig(
        enabled=bool(cfg["news"]["enabled"]),
        block_minutes_before=int(cfg["news"]["block_minutes_before"]),
        block_minutes_after=int(cfg["news"]["block_minutes_after"]),
        high_impact_only=bool(cfg["news"]["high_impact_only"]),
        cache_path=str(cfg["news"].get("cache_path", "out_live/news_cache.json")),
        api_key=cfg["news"].get("api_key"),
    )
    provider_name = cfg["news"].get("provider", "tradingeconomics")
    news_provider = NewsProvider(
        base_dir / news_cfg.cache_path, api_key=news_cfg.api_key, provider=provider_name
    )
    news_filter = NewsFilter(news_cfg, news_provider)
    cache, fresh = news_provider.ensure_cache(datetime.now(tz=timezone.utc))
    if cache is None or not fresh:
        logger.info("News cache unavailable or stale on startup.")

    rules = LiveRules(cfg, news_filter)
    mt5_cfg = cfg.get("mt5") or {}
    mt5_path = mt5_cfg.get("path")
    bridge = Mt5Bridge(Mt5Connection(path=mt5_path))
    if not bridge.ensure_connected():
        logger.error("Failed to connect to MT5.")
        return
        
    today_traded = load_symbols_traded_today_from_mt5(bridge)
    print(today_traded)
    logger.info("MT5 traded_today_by_symbol loaded: %s", today_traded)
    
    state.traded_today_by_symbol = today_traded
    state_store.save(state)

    data_feed = Mt5DataFeed(bridge)
    csv_logger = CsvLogger(
        CsvLogConfig(
            decisions_path=base_dir / cfg["out_dir"] / "decisions.csv",
            trades_path=base_dir / cfg["out_dir"] / "trades.csv",
        )
    )

    last_bar_time: dict[str, datetime] = {}
    mode = str(cfg["mode"]).lower()
    portfolio_state = PortfolioState()


    logger.info("Starting live runner in %s mode. dry_run=%s", mode, args.dry_run)
    instance_name = cfg.get("instance_name", "TB1")
    dry_run = bool(args.dry_run)

    logger.info("Starting live runner in %s mode. dry_run=%s", mode, dry_run)
    send_telegram(f"[{instance_name}] Live bot started. mode={mode} dry_run={dry_run}")


    strategy_pick = str(cfg.get("strategy_pick", "A")).lower()
    strategy_b = str(cfg.get("strategy_b", "v8")).lower()
    logger.info(
        "Starting live runner mode=%s symbols=%s strategy_pick=%s strategy_b=%s dry_run=%s",
        mode,
        cfg.get("symbols"),
        strategy_pick,
        strategy_b,
        args.dry_run,
    )

    try:
        last_heartbeat_ts = 0  # <-- add this line before loop
        while True:
            now_utc = datetime.now(tz=timezone.utc)

            # Heartbeat every ~5 minutes
            if int(now_utc.timestamp()) - last_heartbeat_ts >= 300:
                logger.info("Heartbeat alive ts=%s", now_utc.isoformat())
                last_heartbeat_ts = int(now_utc.timestamp())
                                   
            for symbol in cfg["symbols"]:
                
                    
                _evaluate_symbol(
                    symbol=symbol,
                    cfg=cfg,
                    state=state,
                    bridge=bridge,
                    data_feed=data_feed,
                    rules=rules,
                    news_filter=news_filter,
                    csv_logger=csv_logger,
                    logger=logger,
                    mode=mode,
                    dry_run=args.dry_run,
                    last_bar_time=last_bar_time,
                    portfolio_state=portfolio_state,
                )
            state_store.save(state)
            time.sleep(float(cfg["loop"]["poll_seconds"]))

    except KeyboardInterrupt:
        logger.info("Live runner stopped.")
        send_telegram("Live bot stopped (KeyboardInterrupt).", key="stop", min_seconds=30)

    except Exception as e:
        send_telegram(f"CRASH:\n{type(e).__name__}: {e}", key="crash", min_seconds=60)
        raise

    finally:
        bridge.shutdown()




if __name__ == "__main__":
    main()

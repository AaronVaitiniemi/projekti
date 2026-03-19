from __future__ import annotations

import os
from datetime import datetime, timedelta
from typing import Sequence

from .pip_utils import pip_size_for_symbol
from .sessions import TRADE_WINDOW, candles_in_window
from .timeframes import floor_to_hour
from .trading_types import BarRecord, Trade


def _pip_size(cfg: dict[str, str], symbol: str | None = None) -> float:
    if "PIP_SIZE" in cfg:
        return float(cfg["PIP_SIZE"])
    sym = symbol or str(cfg.get("SYMBOL", os.environ.get("SYMBOL", ""))).upper()
    return pip_size_for_symbol(sym)


def _cfg_float(cfg: dict, key: str, default: float) -> float:
    value = cfg.get(key, default)
    return float(value)


def _cfg_int(cfg: dict, key: str, default: int) -> int:
    value = cfg.get(key, default)
    return int(value)


def _cfg_optional_float(cfg: dict, key: str) -> float | None:
    if key not in cfg:
        return None
    value = cfg.get(key)
    if value is None:
        return None
    return float(value)


def _level(levels: dict, *keys: str) -> float:
    for key in keys:
        if key in levels:
            return float(levels[key])
    raise KeyError(f"Missing level: {keys}")


def _median(values: Sequence[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(float(v) for v in values)
    mid = len(ordered) // 2
    if len(ordered) % 2 == 1:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def _minutes_from_trade_start(entry_time: datetime) -> int:
    trade_start = datetime.combine(entry_time.date(), TRADE_WINDOW.start, entry_time.tzinfo)
    return int((entry_time - trade_start).total_seconds() // 60)


def _htf_allows_entry(direction: str, entry_time: datetime, cfg: dict) -> bool:
    if not bool(cfg.get("HTF_FILTER")):
        return True
    h1_map = cfg.get("H1_BIAS_MAP") or {}
    current_hour = floor_to_hour(entry_time)
    # Use previous completed H1 bar to avoid lookahead.
    prev_hour = current_hour - timedelta(hours=1)
    bias = h1_map.get(prev_hour)
    if not bias:
        return False
    h1_close, h1_ema = bias
    if h1_ema is None:
        return False
    buffer_pips = float(cfg.get("HTF_BUFFER_PIPS", 2.0))
    pip = _pip_size(cfg)
    buffer = buffer_pips * pip
    mode = str(cfg.get("HTF_MODE", "veto")).lower()
    bullish = h1_close > (h1_ema + buffer)
    bearish = h1_close < (h1_ema - buffer)

    if mode == "gate":
        if direction == "long":
            return bullish
        return bearish

    if bullish and direction == "short":
        return False
    if bearish and direction == "long":
        return False
    return True


def _adaptive_sl_pips(as_range_pips: float, atr_pips: float | None, cfg: dict) -> float:
    min_sl_pips = _cfg_float(cfg, "MIN_SL_PIPS", 2.0)
    max_sl_pips = _cfg_float(cfg, "MAX_SL_PIPS", 20.0)
    k_asia = _cfg_float(cfg, "K_ASIA", 0.5)
    k_atr = _cfg_float(cfg, "K_ATR", 1.0)
    atr_value = atr_pips or 0.0
    sl_pips = max(min_sl_pips, k_asia * as_range_pips, k_atr * atr_value)
    return min(sl_pips, max_sl_pips)


def _volatility_regime(
    daily_state: dict | None,
    cfg: dict,
) -> tuple[int | None, float | None]:
    if not daily_state:
        return None, None

    adr20_pips = daily_state.get("adr20_pips")
    atr_pips = daily_state.get("atr_pips")
    lookback = max(3, _cfg_int(cfg, "VOL_REGIME_LOOKBACK_DAYS", 60))

    if adr20_pips is not None:
        basis_value = float(adr20_pips)
        history = daily_state.get("adr20_history_pips") or []
    else:
        basis_value = float(atr_pips) if atr_pips is not None else None
        history = daily_state.get("atr_history_pips") or []

    if basis_value is None:
        return None, None

    values = [float(v) for v in history][-lookback:]
    if len(values) < 3:
        return None, basis_value

    values.sort()
    lower_idx = int(len(values) / 3)
    upper_idx = int(2 * len(values) / 3)
    lower = values[lower_idx]
    upper = values[upper_idx]

    if basis_value <= lower:
        return 0, basis_value
    if basis_value >= upper:
        return 2, basis_value
    return 1, basis_value


def _volatility_ratio(daily_state: dict | None, cfg: dict) -> float | None:
    if not daily_state:
        return None

    adr20_pips = daily_state.get("adr20_pips")
    atr_pips = daily_state.get("atr_pips")
    lookback = max(3, _cfg_int(cfg, "VOL_REGIME_LOOKBACK_DAYS", 60))

    if adr20_pips is not None:
        basis_value = float(adr20_pips)
        history = daily_state.get("adr20_history_pips") or []
    else:
        basis_value = float(atr_pips) if atr_pips is not None else None
        history = daily_state.get("atr_history_pips") or []

    if basis_value is None:
        return None

    values = [float(v) for v in history][-lookback:]
    median = _median(values)
    if median is None or median <= 0:
        return None
    return basis_value / median


def _build_trade(
    *,
    direction: str,
    entry_bar: BarRecord,
    as_high: float,
    as_low: float,
    as_range_pips: float,
    reclaim_bars: int,
    sweep_extreme: float,
    sl_pips: float,
    atr_pips: float | None,
    vol_regime: int | None,
    vol_basis: float | None,
    vol_ratio: float | None,
    cfg: dict[str, str],
) -> Trade | None:
    pip = _pip_size(cfg)
    tp_r = float(cfg.get("TP_R", 1.0))
    tp_mode = str(cfg.get("TP_MODE", "R")).upper()
    if sl_pips <= 0:
        return None

    if direction == "long":
        stop_price = entry_bar.open - (sl_pips * pip)
        sweep_size_pips = (as_low - sweep_extreme) / pip
        if tp_mode == "AS_LEVEL":
            target_price = as_high
        else:
            target_price = entry_bar.open + (tp_r * sl_pips * pip)
    else:
        stop_price = entry_bar.open + (sl_pips * pip)
        sweep_size_pips = (sweep_extreme - as_high) / pip
        if tp_mode == "AS_LEVEL":
            target_price = as_low
        else:
            target_price = entry_bar.open - (tp_r * sl_pips * pip)

    minutes_from_open = _minutes_from_trade_start(entry_bar.timestamp)
    meta: dict[str, float | int] = {
        "as_range_pips": as_range_pips,
        "sweep_size_pips": sweep_size_pips,
        "reclaim_bars": reclaim_bars,
        "minutes_from_trade_start": minutes_from_open,
        "sl_pips": sl_pips,
        "tp_r": tp_r,
    }
    if atr_pips is not None:
        meta["atr_pips"] = float(atr_pips)
    if vol_regime is not None:
        meta["volatility_regime"] = vol_regime
    if vol_basis is not None:
        meta["volatility_basis_pips"] = float(vol_basis)
    if vol_ratio is not None:
        meta["volatility_ratio"] = float(vol_ratio)

    return Trade(
        direction=direction,
        entry_time=entry_bar.timestamp,
        entry_price=entry_bar.open,
        stop_price=stop_price,
        target_price=target_price,
        meta=meta,
    )


def generate_trades_for_day(
    day_candles: Sequence[BarRecord],
    levels: dict,
    cfg: dict,
    daily_state: dict | None = None,
) -> list[Trade]:
    if not day_candles:
        return []

    daily_loss_limit_r = _cfg_optional_float(cfg, "DAILY_LOSS_LIMIT_R")
    realized_r = daily_state.get("realized_r") if daily_state else None
    if (
        daily_loss_limit_r is not None
        and realized_r is not None
        and realized_r <= -daily_loss_limit_r
    ):
        return []

    as_high = _level(levels, "AS_high", "as_high")
    as_low = _level(levels, "AS_low", "as_low")
    pip = _pip_size(cfg)
    as_range_pips = (as_high - as_low) / pip
    range_min = _cfg_float(cfg, "AS_RANGE_MIN_PIPS", 20.0)
    range_max = _cfg_float(cfg, "AS_RANGE_MAX_PIPS", 30.0)
    range_epsilon = 1e-9
    if (as_range_pips + range_epsilon) < range_min or as_range_pips >= range_max:
        return []

    prior_day_range_max = _cfg_optional_float(cfg, "PRIOR_DAY_RANGE_MAX_PIPS")
    prior_day_tr_pips = daily_state.get("prior_day_tr_pips") if daily_state else None
    if (
        prior_day_range_max is not None
        and prior_day_tr_pips is not None
        and float(prior_day_tr_pips) > prior_day_range_max
    ):
        return []

    atr_pips = daily_state.get("atr_pips") if daily_state else None
    sl_pips = _adaptive_sl_pips(as_range_pips, atr_pips, cfg)
    vol_regime, vol_basis = _volatility_regime(daily_state, cfg)
    vol_ratio = _volatility_ratio(daily_state, cfg)
    allowed = cfg.get("VOL_ALLOWED_REGIMES")
    if allowed is not None and vol_regime is not None:
        if vol_regime not in allowed:
            return []
    vol_ratio_min = _cfg_optional_float(cfg, "VOL_RATIO_MIN")
    if vol_ratio_min is not None:
        if vol_ratio is None or vol_ratio < vol_ratio_min:
            return []

    reclaim_exact = _cfg_int(cfg, "RECLAIM_EXACT_BARS", 0)
    reclaim_min = _cfg_int(cfg, "RECLAIM_MIN_BARS", 0)
    sweep_min = _cfg_float(cfg, "SWEEP_MIN_PIPS", 0.0)
    sweep_max = _cfg_float(cfg, "SWEEP_MAX_PIPS", 0.0)
    min_entry_minutes = _cfg_int(cfg, "MIN_ENTRY_MINUTES_FROM_TRADE_START", 30)
    sweep_buffer_pips = _cfg_float(cfg, "SWEEP_BUFFER_PIPS", 2.0)
    reclaim_max_bars = _cfg_int(cfg, "RECLAIM_MAX_BARS", 3)
    max_trades = max(1, _cfg_int(cfg, "MAX_TRADES_PER_DAY", 1))

    london_bars = candles_in_window(day_candles, TRADE_WINDOW)
    trades: list[Trade] = []

    def entry_is_allowed(entry_bar: BarRecord) -> bool:
        return _minutes_from_trade_start(entry_bar.timestamp) >= min_entry_minutes

    def reclaim_ok(n: int) -> bool:
        if reclaim_exact > 0:
            return n == reclaim_exact
        if reclaim_min > 0:
            return n >= reclaim_min
        return True

    def sweep_ok(sweep_size_pips: float) -> bool:
        if sweep_min > 0 and sweep_size_pips < sweep_min:
            return False
        if sweep_max > 0 and sweep_size_pips >= sweep_max:
            return False
        return True

    def scan_direction(direction: str) -> Trade | None:
        pending = False
        sweep_idx = -1
        sweep_extreme = 0.0

        for i, bar in enumerate(london_bars):
            if not pending:
                if direction == "long":
                    if bar.low <= as_low - (sweep_buffer_pips * pip):
                        pending = True
                        sweep_idx = i
                        sweep_extreme = bar.low
                        if bar.close > as_low:
                            reclaim_bars = 1
                            if not reclaim_ok(reclaim_bars):
                                pending = False
                                continue
                            sweep_size_pips = (as_low - sweep_extreme) / pip
                            if not sweep_ok(sweep_size_pips):
                                pending = False
                                continue
                            entry_idx = i + 1
                            if entry_idx < len(london_bars):
                                entry_bar = london_bars[entry_idx]
                                if entry_is_allowed(entry_bar):
                                    if not _htf_allows_entry(direction, entry_bar.timestamp, cfg):
                                        pending = False
                                        continue
                                    return _build_trade(
                                        direction=direction,
                                        entry_bar=entry_bar,
                                        as_high=as_high,
                                        as_low=as_low,
                                        as_range_pips=as_range_pips,
                                        reclaim_bars=reclaim_bars,
                                        sweep_extreme=sweep_extreme,
                                        sl_pips=sl_pips,
                                        atr_pips=atr_pips,
                                        vol_regime=vol_regime,
                                        vol_basis=vol_basis,
                                        vol_ratio=vol_ratio,
                                        cfg=cfg,
                                    )
                                pending = False
                                continue
                            return None
                else:
                    if bar.high >= as_high + (sweep_buffer_pips * pip):
                        pending = True
                        sweep_idx = i
                        sweep_extreme = bar.high
                        if bar.close < as_high:
                            reclaim_bars = 1
                            if not reclaim_ok(reclaim_bars):
                                pending = False
                                continue
                            sweep_size_pips = (sweep_extreme - as_high) / pip
                            if not sweep_ok(sweep_size_pips):
                                pending = False
                                continue
                            entry_idx = i + 1
                            if entry_idx < len(london_bars):
                                entry_bar = london_bars[entry_idx]
                                if entry_is_allowed(entry_bar):
                                    if not _htf_allows_entry(direction, entry_bar.timestamp, cfg):
                                        pending = False
                                        continue
                                    return _build_trade(
                                        direction=direction,
                                        entry_bar=entry_bar,
                                        as_high=as_high,
                                        as_low=as_low,
                                        as_range_pips=as_range_pips,
                                        reclaim_bars=reclaim_bars,
                                        sweep_extreme=sweep_extreme,
                                        sl_pips=sl_pips,
                                        atr_pips=atr_pips,
                                        vol_regime=vol_regime,
                                        vol_basis=vol_basis,
                                        vol_ratio=vol_ratio,
                                        cfg=cfg,
                                    )
                                pending = False
                                continue
                            return None
                continue

            if direction == "long":
                if bar.low < sweep_extreme:
                    sweep_extreme = bar.low
                bars_since = i - sweep_idx + 1
                if bar.close > as_low:
                    if bars_since <= reclaim_max_bars:
                        if not reclaim_ok(bars_since):
                            pending = False
                            continue
                        sweep_size_pips = (as_low - sweep_extreme) / pip
                        if not sweep_ok(sweep_size_pips):
                            pending = False
                            continue
                        entry_idx = i + 1
                        if entry_idx < len(london_bars):
                            entry_bar = london_bars[entry_idx]
                            if entry_is_allowed(entry_bar):
                                if not _htf_allows_entry(direction, entry_bar.timestamp, cfg):
                                    pending = False
                                    continue
                                return _build_trade(
                                    direction=direction,
                                    entry_bar=entry_bar,
                                    as_high=as_high,
                                    as_low=as_low,
                                    as_range_pips=as_range_pips,
                                    reclaim_bars=bars_since,
                                    sweep_extreme=sweep_extreme,
                                    sl_pips=sl_pips,
                                    atr_pips=atr_pips,
                                    vol_regime=vol_regime,
                                    vol_basis=vol_basis,
                                    vol_ratio=vol_ratio,
                                    cfg=cfg,
                                )
                            pending = False
                            continue
                        return None
                    pending = False
                elif bars_since >= reclaim_max_bars:
                    pending = False
            else:
                if bar.high > sweep_extreme:
                    sweep_extreme = bar.high
                bars_since = i - sweep_idx + 1
                if bar.close < as_high:
                    if bars_since <= reclaim_max_bars:
                        if not reclaim_ok(bars_since):
                            pending = False
                            continue
                        sweep_size_pips = (sweep_extreme - as_high) / pip
                        if not sweep_ok(sweep_size_pips):
                            pending = False
                            continue
                        entry_idx = i + 1
                        if entry_idx < len(london_bars):
                            entry_bar = london_bars[entry_idx]
                            if entry_is_allowed(entry_bar):
                                if not _htf_allows_entry(direction, entry_bar.timestamp, cfg):
                                    pending = False
                                    continue
                                return _build_trade(
                                    direction=direction,
                                    entry_bar=entry_bar,
                                    as_high=as_high,
                                    as_low=as_low,
                                    as_range_pips=as_range_pips,
                                    reclaim_bars=bars_since,
                                    sweep_extreme=sweep_extreme,
                                    sl_pips=sl_pips,
                                    atr_pips=atr_pips,
                                    vol_regime=vol_regime,
                                    vol_basis=vol_basis,
                                    vol_ratio=vol_ratio,
                                    cfg=cfg,
                                )
                            pending = False
                            continue
                        return None
                    pending = False
                elif bars_since >= reclaim_max_bars:
                    pending = False

        return None

    for direction in ("long", "short"):
        if len(trades) >= max_trades:
            break
        trade = scan_direction(direction)
        if trade:
            trades.append(trade)

    return sorted(trades, key=lambda trade: trade.entry_time)[:max_trades]

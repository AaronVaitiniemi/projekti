from __future__ import annotations

import argparse
import os
import re
from datetime import date
from pathlib import Path

from src.backtester import TradeResult, backtest_dataset, write_trades_csv
from src.data_service import load_bars
from src.pip_utils import pip_size_for_symbol
from src.reporter import print_report
from src.strategy_asian_london_v1 import generate_trades_for_day as generate_trades_v1
from src.strategy_asian_london_v2 import generate_trades_for_day as generate_trades_v2
from src.strategy_asian_london_v3_breakout import generate_trades_for_day as generate_trades_v3
from src.strategy_london_momentum_pullback_v4 import generate_trades_for_day as generate_trades_v4
from src.strategy_micro_range_fade_v5 import generate_trades_for_day as generate_trades_v5
from src.strategy_london_ny_v6 import generate_trades_for_day as generate_trades_v6
from src.strategy_asian_london_v7 import generate_trades_for_day as generate_trades_v7
from src.strategy_v8_breakout import generate_trades_for_day_v8
from src.strategy_london_continuation_v9 import generate_trades_for_day_v9
from src.strategy_ny_momentum_pullback_v10 import generate_trades_for_day_v10
from src.strategy_vol_regime_expansion_v11 import generate_trades_for_day_v11
from src.strategy_h1_trend_pullback_v12 import generate_trades_for_day_v12
from src.strategy_h1_trend_sweep_reclaim_v13 import generate_trades_for_day_v13

from src.strategy_h1_trend_sweep_reclaim_v13_bplus import generate_trades_for_day_v13 as generate_trades_for_day_v13_bplus

from src.timeframes import aggregate_m5_to_h1, build_h1_bias_map, ema

from collections import defaultdict

def _ym_key(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"

def _stats_from_results(results: list[TradeResult]) -> dict[str, float]:
    # assumes TradeResult.result_r exists (it does in your project)
    rs = [t.result_r for t in results]
    if not rs:
        return {"trades": 0, "winrate": 0.0, "avg_r": 0.0, "total_r": 0.0, "pf": 0.0, "max_dd_r": 0.0}

    wins = [r for r in rs if r > 0]
    losses = [r for r in rs if r < 0]

    total_r = sum(rs)
    avg_r = total_r / len(rs)
    winrate = len(wins) / len(rs)

    win_sum = sum(wins)
    loss_sum = abs(sum(losses)) if losses else 0.0
    pf = (win_sum / loss_sum) if loss_sum > 0 else float("inf")

    # max drawdown in R
    eq = 0.0
    peak = 0.0
    max_dd = 0.0
    for r in rs:
        eq += r
        if eq > peak:
            peak = eq
        dd = eq - peak
        if dd < max_dd:
            max_dd = dd

    return {
        "trades": len(rs),
        "winrate": winrate,
        "avg_r": avg_r,
        "total_r": total_r,
        "pf": pf,
        "max_dd_r": max_dd,
    }

def _print_yearly_monthly_tables(results: list[TradeResult]) -> None:
    by_year: dict[int, list[TradeResult]] = defaultdict(list)
    by_month: dict[str, list[TradeResult]] = defaultdict(list)

    for t in results:
        by_year[t.date.year].append(t)
        by_month[_ym_key(t.date)].append(t)

    # Yearly
    print("\n=== Yearly (combined) ===")
    print("Year | Trades | Winrate | Avg R | PF | MaxDD (R) | Total R")
    for y in sorted(by_year):
        s = _stats_from_results(by_year[y])
        print(
            f"{y} | {int(s['trades'])} | {s['winrate']*100:6.2f}% | {s['avg_r']: .4f} | {s['pf']: .2f} | {s['max_dd_r']: .2f} | {s['total_r']: .2f}"
        )

    # Monthly
    print("\n=== Monthly (combined) ===")
    print("Month | Trades | Winrate | Avg R | PF | MaxDD (R) | Total R")
    for m in sorted(by_month):
        s = _stats_from_results(by_month[m])
        print(
            f"{m} | {int(s['trades'])} | {s['winrate']*100:6.2f}% | {s['avg_r']: .4f} | {s['pf']: .2f} | {s['max_dd_r']: .2f} | {s['total_r']: .2f}"
        )


DATASET_PATHS = {
    # Backward-compatible aliases (keep these working)
    "gbp": Path("data") / "GBPUSD_M5_full_clean.csv",
}


def _looks_like_symbol(value: str) -> bool:
    return bool(re.fullmatch(r"[A-Z]{6}", value))


def resolve_dataset_path(dataset: str, symbol: str | None) -> Path:
    raw = (dataset or "").strip()
    if not raw:
        raise SystemExit("Dataset is required. Provide a file path, 'dev'/'full' with --symbol, or a symbol name.")

    candidate = Path(raw).expanduser()
    if candidate.is_file():
        return candidate

    ds = raw.lower()
    if ds in DATASET_PATHS:
        p = DATASET_PATHS[ds]
        if not p.exists():
            raise SystemExit(f"Dataset file not found: {p}")
        return p

    if ds in ("dev", "full"):
        if not symbol or not symbol.strip():
            raise SystemExit("Dataset 'dev'/'full' requires --symbol (e.g. --dataset full --symbol EURJPY).")
        sym = symbol.strip().upper()
        p = Path("data") / f"{sym}_M5_{ds}.csv"
        if not p.exists():
            raise SystemExit(f"Dataset file not found: {p}")
        return p

    sym = raw.upper()
    if _looks_like_symbol(sym):
        p = Path("data") / f"{sym}_M5_full.csv"
        if not p.exists():
            raise SystemExit(f"Dataset file not found: {p}")
        return p

    raise SystemExit(
        "Unknown dataset. Provide a file path, 'dev'/'full' with --symbol, a symbol like EURJPY, or 'gbp'."
    )




def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Asian/London backtest")
    parser.add_argument(
        "--dataset",
        default="dev",
        help="Dataset key, symbol, or file path (e.g. dev/full + --symbol, EURJPY, or data/custom.csv).",
    )
    parser.add_argument(
        "--dataset_path",
        default=None,
        help="Explicit dataset file path (overrides --dataset when provided).",
    )
    parser.add_argument("--spread_add_pips", type=float, default=0.0)
    parser.add_argument("--walk_forward", action="store_true")
    parser.add_argument(
        "--strategy",
        choices=["v1", "v2", "v3", "v4", "v5", "v6", "v7", "v8", "v9", "v10", "v11", "v12", "v13", "v13_bplus"],

        default="v1",
    )
    parser.add_argument(
        "--symbols",
        type=str,
        default=None,
        help="Comma-separated symbols, e.g. EURUSD,GBPUSD,USDJPY. Runs as a portfolio and prints combined stats.",
    )

    parser.add_argument("--reclaim_exact_bars", type=int, default=0)
    parser.add_argument("--reclaim_min_bars", type=int, default=0)
    parser.add_argument("--sweep_min_pips", type=float, default=0.0)
    parser.add_argument("--sweep_max_pips", type=float, default=0.0)
    parser.add_argument(
        "--as_range_min_pips",
        type=float,
        default=10.0,
        help="Minimum Asia session range in pips (default: 10.0)",
    )

    parser.add_argument(
        "--as_range_max_pips",
        type=float,
        default=22.0,
        help="Maximum Asia session range in pips (default: 22.0)",
    )
    parser.add_argument("--prior_day_range_max_pips", type=float, default=120.0)
    parser.add_argument(
        "--symbol",
        type=str,
        default=None,
        help="Optional symbol override (e.g. EURUSD, GBPUSD, XAUUSD). Uses data/{SYMBOL}_M5_{dataset}.csv",
    )
    parser.add_argument("--breakout_pips", type=float, default=1.5)
    parser.add_argument("--hold_bars", type=int, default=2)
    parser.add_argument("--sl_buffer_pips", type=float, default=0.5)
    parser.add_argument("--tp_r", type=float, default=1.8)
    parser.add_argument("--tp_mode", type=str, default="R")
    parser.add_argument("--htf_filter", action="store_true", default=False)
    parser.add_argument("--htf_ema_period", type=int, default=50)
    parser.add_argument("--htf_buffer_pips", type=float, default=2.0)
    parser.add_argument("--htf_mode", choices=["gate", "veto"], default="veto")
    parser.add_argument("--impulse_min_pips", type=float, default=5.0)
    parser.add_argument("--impulse_body_min_frac", type=float, default=0.6)
    parser.add_argument("--max_pullback_bars", type=int, default=3)
    parser.add_argument("--pullback_frac", type=float, default=0.5)
    parser.add_argument("--entry_confirm_bars", type=int, default=1)
    parser.add_argument("--micro_lookback_bars", type=int, default=3)
    parser.add_argument("--micro_range_min_pips", type=float, default=2.0)
    parser.add_argument("--micro_range_max_pips", type=float, default=10.0)
    parser.add_argument("--sweep_pips", type=float, default=1.0)
    parser.add_argument("--micro_reclaim_bars", type=int, default=2)
    parser.add_argument("--cooldown_bars", type=int, default=0)
    parser.add_argument("--max_trades_per_day", type=int, default=1)
    parser.add_argument("--min_sl_pips", type=float, default=8.0)
    parser.add_argument("--max_sl_pips", type=float, default=35.0)
    parser.add_argument("--k_asia", type=float, default=0.6)
    parser.add_argument("--k_asia_atr", type=float, default=0.55)
    parser.add_argument("--k_atr", type=float, default=0.8)
    parser.add_argument("--atr_lookback_days", type=int, default=None)
    parser.add_argument("--vol_regime_lookback_days", type=int, default=None)
    parser.add_argument("--daily_loss_limit_r", type=float, default=3.0)
    parser.add_argument("--vol_allowed_regimes", type=str, default=None)
    parser.add_argument("--vol_ratio_min", type=float, default=None)
    parser.add_argument(
        "--m5_lookback_bars",
        type=int,
        default=None,
        help="v13 only: M5 lookback bars for sweep/reclaim window",
    )
    parser.add_argument(
        "--sweep_buffer_pips",
        type=float,
        default=None,
        help="v13 only: sweep buffer in pips",
    )
    parser.add_argument(
        "--max_entry_delay_bars",
        type=int,
        default=None,
        help="v13 only: max bars between sweep and reclaim",
    )
    parser.add_argument(
        "--min_minutes_before_time_exit",
        type=int,
        default=None,
        help="v13 only: minimum minutes before 23:55 UTC time exit",
    )
    parser.add_argument(
        "--ema_slope_lookback_h1",
        type=int,
        default=None,
        help="v13 only: EMA slope lookback (H1)",
    )
    parser.add_argument(
        "--min_trend_dist_atr",
        type=float,
        default=None,
        help="v13 only: minimum trend distance in ATRs",
    )
    parser.add_argument(
        "--cooldown_h1_bars",
        type=int,
        default=None,
        help="v13 only: cooldown in H1 bars after trade",
    )


    return parser.parse_args()


def _date_range(results: list[TradeResult]) -> tuple[date | None, date | None]:
    if not results:
        return None, None
    all_days = sorted(item.date for item in results)
    return all_days[0], all_days[-1]


def _split_walk_forward(
    results: list[TradeResult],
    split_day: date,
) -> tuple[list[TradeResult], list[TradeResult]]:
    jan_to_may = [item for item in results if item.date < split_day]
    jun_onward = [item for item in results if item.date >= split_day]
    return jan_to_may, jun_onward


def _output_symbol(dataset: str, symbol: str | None) -> str:
    if symbol:
        return symbol.upper()
    if dataset.lower() == "usdjpy":
        return "USDJPY"
    sym = dataset.strip().upper()
    if _looks_like_symbol(sym):
        return sym
    return "EURUSD"


SYMBOL_PIP_SIZE = {
    "EURUSD": 0.0001,
    "GBPUSD": 0.0001,
    "AUDUSD": 0.0001,
    "NZDUSD": 0.0001,
    "USDCAD": 0.0001,

    "USDJPY": 0.01,
    "EURJPY": 0.01,
    "GBPJPY": 0.01,

    "EURGBP": 0.0001,
    "EURAUD": 0.0001,
    "EURNZD": 0.0001,
    "EURCHF": 0.0001,

    "XAUUSD": 0.1,  # keep as-is for now
}


def _build_cfg(
    spread_add_pips: float,
    as_range_min_pips: float | None = None,
    as_range_max_pips: float | None = None,
    prior_day_range_max_pips: float | None = None,
    reclaim_exact_bars: int | None = None,
    reclaim_min_bars: int | None = None,
    sweep_min_pips: float | None = None,
    sweep_max_pips: float | None = None, 
    symbol: str | None = None,
    breakout_pips: float | None = None,
    hold_bars: int | None = None,
    sl_buffer_pips: float | None = None,
    tp_r: float | None = None,
    tp_mode: str | None = None,
    impulse_min_pips: float | None = None,
    impulse_body_min_frac: float | None = None,
    max_pullback_bars: int | None = None,
    pullback_frac: float | None = None,
    entry_confirm_bars: int | None = None,
    micro_lookback_bars: int | None = None,
    micro_range_min_pips: float | None = None,
    micro_range_max_pips: float | None = None,
    sweep_pips: float | None = None,
    micro_reclaim_bars: int | None = None,
    cooldown_bars: int | None = None,
    max_trades_per_day: int | None = None,
    min_sl_pips: float | None = None,
    max_sl_pips: float | None = None,
    k_asia: float | None = None,
    k_asia_atr: float | None = None,
    k_atr: float | None = None,
    atr_lookback_days: int | None = None,
    vol_regime_lookback_days: int | None = None,
    daily_loss_limit_r: float | None = None,
    vol_ratio_min: float | None = None,
    ) -> dict[str, str]:
    cfg: dict[str, str] = dict(os.environ)
    
    sym = (symbol or "EURUSD").upper()
    cfg["SYMBOL"] = sym
    cfg["PIP_SIZE"] = str(pip_size_for_symbol(sym))
    
    if as_range_min_pips is None:
        cfg.setdefault("AS_RANGE_MIN_PIPS", "20.0")
    else:
        cfg["AS_RANGE_MIN_PIPS"] = str(as_range_min_pips)

    if as_range_max_pips is None:
        cfg.setdefault("AS_RANGE_MAX_PIPS", "30.0")
    else:
        cfg["AS_RANGE_MAX_PIPS"] = str(as_range_max_pips)

    if prior_day_range_max_pips is not None:
        cfg["PRIOR_DAY_RANGE_MAX_PIPS"] = str(prior_day_range_max_pips)

    if reclaim_exact_bars is not None:
        cfg["RECLAIM_EXACT_BARS"] = str(reclaim_exact_bars)

    if reclaim_min_bars is not None:
        cfg["RECLAIM_MIN_BARS"] = str(reclaim_min_bars)

    if sweep_min_pips is not None:
        cfg["SWEEP_MIN_PIPS"] = str(sweep_min_pips)

    if sweep_max_pips is not None:
        cfg["SWEEP_MAX_PIPS"] = str(sweep_max_pips)

    if breakout_pips is not None:
        cfg["BREAKOUT_PIPS"] = str(breakout_pips)

    if hold_bars is not None:
        cfg["HOLD_BARS"] = str(hold_bars)

    if sl_buffer_pips is not None:
        cfg["SL_BUFFER_PIPS"] = str(sl_buffer_pips)

    if tp_r is not None:
        cfg["TP_R"] = str(tp_r)
    if tp_mode is not None:
        cfg["TP_MODE"] = str(tp_mode)

    if impulse_min_pips is not None:
        cfg["IMPULSE_MIN_PIPS"] = str(impulse_min_pips)

    if impulse_body_min_frac is not None:
        cfg["IMPULSE_BODY_MIN_FRAC"] = str(impulse_body_min_frac)

    if max_pullback_bars is not None:
        cfg["MAX_PULLBACK_BARS"] = str(max_pullback_bars)

    if pullback_frac is not None:
        cfg["PULLBACK_FRAC"] = str(pullback_frac)

    if entry_confirm_bars is not None:
        cfg["ENTRY_CONFIRM_BARS"] = str(entry_confirm_bars)

    if micro_lookback_bars is not None:
        cfg["MICRO_LOOKBACK_BARS"] = str(micro_lookback_bars)

    if micro_range_min_pips is not None:
        cfg["MICRO_RANGE_MIN_PIPS"] = str(micro_range_min_pips)

    if micro_range_max_pips is not None:
        cfg["MICRO_RANGE_MAX_PIPS"] = str(micro_range_max_pips)

    if sweep_pips is not None:
        cfg["SWEEP_PIPS"] = str(sweep_pips)

    if micro_reclaim_bars is not None:
        cfg["MICRO_RECLAIM_BARS"] = str(micro_reclaim_bars)

    if cooldown_bars is not None:
        cfg["COOLDOWN_BARS"] = str(cooldown_bars)

    if max_trades_per_day is not None:
        cfg["MAX_TRADES_PER_DAY"] = str(max_trades_per_day)

    if min_sl_pips is not None:
        cfg["MIN_SL_PIPS"] = str(min_sl_pips)

    if max_sl_pips is not None:
        cfg["MAX_SL_PIPS"] = str(max_sl_pips)

    if k_asia is not None:
        cfg["K_ASIA"] = str(k_asia)

    if k_asia_atr is not None:
        cfg["K_ASIA_ATR"] = str(k_asia_atr)

    if k_atr is not None:
        cfg["K_ATR"] = str(k_atr)

    if atr_lookback_days is not None:
        cfg["ATR_LOOKBACK_DAYS"] = str(atr_lookback_days)

    if vol_regime_lookback_days is not None:
        cfg["VOL_REGIME_LOOKBACK_DAYS"] = str(vol_regime_lookback_days)

    if daily_loss_limit_r is not None:
        cfg["DAILY_LOSS_LIMIT_R"] = str(daily_loss_limit_r)
    if vol_ratio_min is not None:
        cfg["VOL_RATIO_MIN"] = str(vol_ratio_min)
        
    


    cfg["SPREAD_ADD_PIPS"] = str(spread_add_pips)
    cfg["spread_add_pips"] = str(spread_add_pips)

    return cfg





def main() -> None:
    args = _parse_args()
    if args.dataset_path and args.symbols:
        raise SystemExit("--dataset_path is not supported with --symbols.")
    dataset_name = args.dataset_path or args.dataset
    dataset_label = Path(args.dataset_path).stem if args.dataset_path else dataset_name
    
    symbols = None
    if args.symbols:
        symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]

   

    trade_generator = {
        "v1": generate_trades_v1,
        "v2": generate_trades_v2,
        "v3": generate_trades_v3,
        "v4": generate_trades_v4,
        "v5": generate_trades_v5,
        "v6": generate_trades_v6,
        "v7": generate_trades_v7,
        "v8": generate_trades_for_day_v8,
        "v9": generate_trades_for_day_v9,
        "v10": generate_trades_for_day_v10,
        "v11": generate_trades_for_day_v11,
        "v12": generate_trades_for_day_v12,
        "v13": generate_trades_for_day_v13,
        "v13_bplus": generate_trades_for_day_v13_bplus,
    }[args.strategy]
    sym_for_cfg = args.symbol or ("USDJPY" if args.dataset == "usdjpy" else "EURUSD")
    v7_only = args.strategy == "v7"
    v8_only = args.strategy == "v8"
    v9_only = args.strategy == "v9"
    v12_only = args.strategy == "v12"
    v13_only = args.strategy in ("v13", "v13_bplus")

    cfg = _build_cfg(
        args.spread_add_pips,
        args.as_range_min_pips,
        args.as_range_max_pips,
        args.prior_day_range_max_pips if v7_only else None,
        args.reclaim_exact_bars,
        args.reclaim_min_bars,
        args.sweep_min_pips,
        args.sweep_max_pips,
        symbol=sym_for_cfg,
        breakout_pips=args.breakout_pips,
        hold_bars=args.hold_bars,
        sl_buffer_pips=args.sl_buffer_pips,
        tp_r=args.tp_r,
        tp_mode=args.tp_mode if v7_only else None,
        impulse_min_pips=args.impulse_min_pips,
        impulse_body_min_frac=args.impulse_body_min_frac,
        max_pullback_bars=args.max_pullback_bars,
        pullback_frac=args.pullback_frac,
        entry_confirm_bars=args.entry_confirm_bars,
        micro_lookback_bars=args.micro_lookback_bars,
        micro_range_min_pips=args.micro_range_min_pips,
        micro_range_max_pips=args.micro_range_max_pips,
        sweep_pips=args.sweep_pips,
        micro_reclaim_bars=args.micro_reclaim_bars,
        cooldown_bars=args.cooldown_bars,
        max_trades_per_day=args.max_trades_per_day,
        min_sl_pips=args.min_sl_pips if (v7_only or v8_only or v9_only or v12_only or v13_only) else None,
        max_sl_pips=args.max_sl_pips if (v7_only or v8_only or v9_only or v12_only or v13_only) else None,
        k_asia=args.k_asia if v7_only else None,
        k_asia_atr=args.k_asia_atr if v8_only else None,
        k_atr=args.k_atr if v7_only else None,
        atr_lookback_days=args.atr_lookback_days if (v7_only or v8_only) else None,
        vol_regime_lookback_days=args.vol_regime_lookback_days if v7_only else None,
        daily_loss_limit_r=args.daily_loss_limit_r if v7_only else None,
        vol_ratio_min=args.vol_ratio_min if v7_only else None,
    )
    if args.vol_allowed_regimes is not None:
        regimes = [int(part.strip()) for part in args.vol_allowed_regimes.split(",") if part.strip() != ""]
        cfg["VOL_ALLOWED_REGIMES"] = regimes
    if args.m5_lookback_bars is not None:
        cfg["M5_LOOKBACK_BARS"] = str(args.m5_lookback_bars)
    if args.sweep_buffer_pips is not None:
        cfg["SWEEP_BUFFER_PIPS"] = str(args.sweep_buffer_pips)
    if args.max_entry_delay_bars is not None:
        cfg["MAX_ENTRY_DELAY_BARS"] = str(args.max_entry_delay_bars)
    if args.min_minutes_before_time_exit is not None:
        cfg["MIN_MINUTES_BEFORE_TIME_EXIT"] = str(args.min_minutes_before_time_exit)
    if args.ema_slope_lookback_h1 is not None:
        cfg["EMA_SLOPE_LOOKBACK_H1"] = str(args.ema_slope_lookback_h1)
    if args.min_trend_dist_atr is not None:
        cfg["MIN_TREND_DIST_ATR"] = str(args.min_trend_dist_atr)
    if args.cooldown_h1_bars is not None:
        cfg["COOLDOWN_H1_BARS"] = str(args.cooldown_h1_bars)

    dataset_path = None
    if not symbols:
        dataset_path = resolve_dataset_path(dataset_name, args.symbol)

    bars = None
    if dataset_path is not None and (args.htf_filter or v12_only):
        bars = load_bars(dataset_path)

    if args.htf_filter:
        cfg["HTF_FILTER"] = True
        cfg["HTF_EMA_PERIOD"] = args.htf_ema_period
        cfg["HTF_BUFFER_PIPS"] = args.htf_buffer_pips
        cfg["HTF_MODE"] = args.htf_mode
        cfg["H1_BIAS_MAP"] = build_h1_bias_map(bars, args.htf_ema_period)
    else:
        cfg["HTF_FILTER"] = False
        cfg["HTF_EMA_PERIOD"] = args.htf_ema_period
        cfg["HTF_BUFFER_PIPS"] = args.htf_buffer_pips
        cfg["HTF_MODE"] = args.htf_mode
    if v12_only:
        if bars is None:
            bars = load_bars(dataset_path)
        ema_period = int(cfg.get("H1_EMA_PERIOD", "200"))
        h1_bars = aggregate_m5_to_h1(bars)
        h1_ema = ema([bar.close for bar in h1_bars], ema_period)
        h1_index = {bar.timestamp: idx for idx, bar in enumerate(h1_bars)}
        cfg["H1_BARS"] = h1_bars
        cfg["H1_EMA_VALUES"] = h1_ema
        cfg["H1_INDEX"] = h1_index

        # =========================
    # Portfolio mode (multi-symbol)
    # =========================
    if symbols:
        combined: list[TradeResult] = []

        for sym in symbols:
            dataset_path = resolve_dataset_path(dataset_name, sym)

            # IMPORTANT: we rebuild cfg per symbol (same as your single run, but symbol changes)
            sym_for_cfg = sym

            v7_only = args.strategy == "v7"
            v8_only = args.strategy == "v8"
            v9_only = args.strategy == "v9"
            v12_only = args.strategy == "v12"
            v13_only = args.strategy in ("v13", "v13_bplus")


            cfg = _build_cfg(
                args.spread_add_pips,
                args.as_range_min_pips,
                args.as_range_max_pips,
                args.prior_day_range_max_pips if v7_only else None,
                args.reclaim_exact_bars,
                args.reclaim_min_bars,
                args.sweep_min_pips,
                args.sweep_max_pips,
                symbol=sym_for_cfg,
                breakout_pips=args.breakout_pips,
                hold_bars=args.hold_bars,
                sl_buffer_pips=args.sl_buffer_pips,
                tp_r=args.tp_r,
                tp_mode=args.tp_mode if v7_only else None,
                impulse_min_pips=args.impulse_min_pips,
                impulse_body_min_frac=args.impulse_body_min_frac,
                max_pullback_bars=args.max_pullback_bars,
                pullback_frac=args.pullback_frac,
                entry_confirm_bars=args.entry_confirm_bars,
                micro_lookback_bars=args.micro_lookback_bars,
                micro_range_min_pips=args.micro_range_min_pips,
                micro_range_max_pips=args.micro_range_max_pips,
                sweep_pips=args.sweep_pips,
                micro_reclaim_bars=args.micro_reclaim_bars,
                cooldown_bars=args.cooldown_bars,
                max_trades_per_day=args.max_trades_per_day,
                min_sl_pips=args.min_sl_pips if (v7_only or v8_only or v9_only or v12_only or v13_only) else None,
                max_sl_pips=args.max_sl_pips if (v7_only or v8_only or v9_only or v12_only or v13_only) else None,
                k_asia=args.k_asia if v7_only else None,
                k_asia_atr=args.k_asia_atr if v8_only else None,
                k_atr=args.k_atr if v7_only else None,
                atr_lookback_days=args.atr_lookback_days if (v7_only or v8_only) else None,
                vol_regime_lookback_days=args.vol_regime_lookback_days if v7_only else None,
                daily_loss_limit_r=args.daily_loss_limit_r if v7_only else None,
                vol_ratio_min=args.vol_ratio_min if v7_only else None,
            )

            # keep your extra v13 args support
            if args.vol_allowed_regimes is not None:
                regimes = [int(part.strip()) for part in args.vol_allowed_regimes.split(",") if part.strip() != ""]
                cfg["VOL_ALLOWED_REGIMES"] = regimes
            if args.m5_lookback_bars is not None:
                cfg["M5_LOOKBACK_BARS"] = str(args.m5_lookback_bars)
            if args.sweep_buffer_pips is not None:
                cfg["SWEEP_BUFFER_PIPS"] = str(args.sweep_buffer_pips)
            if args.max_entry_delay_bars is not None:
                cfg["MAX_ENTRY_DELAY_BARS"] = str(args.max_entry_delay_bars)
            if args.min_minutes_before_time_exit is not None:
                cfg["MIN_MINUTES_BEFORE_TIME_EXIT"] = str(args.min_minutes_before_time_exit)
            if args.ema_slope_lookback_h1 is not None:
                cfg["EMA_SLOPE_LOOKBACK_H1"] = str(args.ema_slope_lookback_h1)
            if args.min_trend_dist_atr is not None:
                cfg["MIN_TREND_DIST_ATR"] = str(args.min_trend_dist_atr)
            if args.cooldown_h1_bars is not None:
                cfg["COOLDOWN_H1_BARS"] = str(args.cooldown_h1_bars)

            # v12 uses bars/h1 stuff
            bars = None
            if args.htf_filter or v12_only:
                bars = load_bars(dataset_path)

            if args.htf_filter:
                cfg["HTF_FILTER"] = True
                cfg["HTF_EMA_PERIOD"] = args.htf_ema_period
                cfg["HTF_BUFFER_PIPS"] = args.htf_buffer_pips
                cfg["HTF_MODE"] = args.htf_mode
                cfg["H1_BIAS_MAP"] = build_h1_bias_map(bars, args.htf_ema_period)
            else:
                cfg["HTF_FILTER"] = False
                cfg["HTF_EMA_PERIOD"] = args.htf_ema_period
                cfg["HTF_BUFFER_PIPS"] = args.htf_buffer_pips
                cfg["HTF_MODE"] = args.htf_mode

            if v12_only:
                if bars is None:
                    bars = load_bars(dataset_path)
                ema_period = int(cfg.get("H1_EMA_PERIOD", "200"))
                h1_bars = aggregate_m5_to_h1(bars)
                h1_ema = ema([bar.close for bar in h1_bars], ema_period)
                h1_index = {bar.timestamp: idx for idx, bar in enumerate(h1_bars)}
                cfg["H1_BARS"] = h1_bars
                cfg["H1_EMA_VALUES"] = h1_ema
                cfg["H1_INDEX"] = h1_index

            results, start_date, end_date = backtest_dataset(dataset_path, cfg, trade_generator=trade_generator)

            print(f"\n=== {sym} ===")
            print_report(results, start_date, end_date, spread_add_pips=args.spread_add_pips)

            combined.extend(results)

        comb_start, comb_end = _date_range(combined)
        print("\n==============================")
        print("=== PORTFOLIO (COMBINED) ===")
        print("==============================")
        print_report(combined, comb_start, comb_end, spread_add_pips=args.spread_add_pips)
        _print_yearly_monthly_tables(combined)

        outname = f"trades_PORTFOLIO_{'-'.join(symbols)}_{dataset_name}_{args.strategy}.csv"
        outpath = Path("out") / outname
        write_trades_csv(combined, outpath)
        print(f"\nSaved combined portfolio trades to: {outpath}")
        return


    results, start_date, end_date = backtest_dataset(dataset_path, cfg, trade_generator=trade_generator)
    if args.walk_forward:
        split_day = date(2022, 1, 1)
        jan_to_may, jun_to_sep = _split_walk_forward(results, split_day)

        train_start, train_end = _date_range(jan_to_may)
        test_start, test_end = _date_range(jun_to_sep)

        print(f"Walk-forward split date: {split_day.isoformat()}")

        print("\n=== Jan-May (train) ===")
        print_report(jan_to_may, train_start, train_end, spread_add_pips=args.spread_add_pips)
        print("\n=== Jun-Sep (test) ===")
        print_report(jun_to_sep, test_start, test_end, spread_add_pips=args.spread_add_pips)
        return

    sym = (args.symbol or ("USDJPY" if args.dataset == "usdjpy" else "EURUSD")).upper()
    name_parts = [f"trades_{sym}", dataset_label, args.strategy]
    if args.tp_r is not None:
        name_parts.append(f"tpr{args.tp_r}")
    if args.spread_add_pips:
        name_parts.append(f"spr{args.spread_add_pips}")
    if args.strategy == "v7":
        if args.prior_day_range_max_pips is not None:
            name_parts.append(f"pdr{args.prior_day_range_max_pips}")
        if args.min_sl_pips is not None:
            name_parts.append(f"minsl{args.min_sl_pips}")
        if args.max_sl_pips is not None:
            name_parts.append(f"maxsl{args.max_sl_pips}")
        if args.k_asia is not None:
            name_parts.append(f"kasia{args.k_asia}")
        if args.k_atr is not None:
            name_parts.append(f"katr{args.k_atr}")
        if args.daily_loss_limit_r is not None:
            name_parts.append(f"dll{args.daily_loss_limit_r}")
        if args.tp_mode:
            name_parts.append(f"tpm{args.tp_mode}")
        if args.htf_filter:
            name_parts.append(f"htf1_ema{args.htf_ema_period}_{args.htf_mode}_buf{args.htf_buffer_pips}")
        if args.vol_allowed_regimes:
            tag = args.vol_allowed_regimes.replace(",", "")
            name_parts.append(f"vol{tag}")
        if args.vol_ratio_min is not None:
            name_parts.append(f"vr{args.vol_ratio_min}")
    if args.strategy == "v8":
        if args.min_sl_pips is not None:
            name_parts.append(f"minsl{args.min_sl_pips}")
        if args.max_sl_pips is not None:
            name_parts.append(f"maxsl{args.max_sl_pips}")
        if args.k_asia_atr is not None:
            name_parts.append(f"kasiaatr{args.k_asia_atr}")

    base_name = "_".join(str(part).replace(".", "p") for part in name_parts)
    output_path = Path("out") / f"{base_name}.csv"
    if output_path.exists():
        idx = 2
        while True:
            candidate = output_path.with_name(f"{base_name}_run{idx}.csv")
            if not candidate.exists():
                output_path = candidate
                break
            idx += 1

    write_trades_csv(results, output_path)
    print(f"Saved trades to: {output_path}")
    print_report(results, start_date, end_date, spread_add_pips=args.spread_add_pips)


if __name__ == "__main__":
    main()

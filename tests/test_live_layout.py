from __future__ import annotations

from pathlib import Path


def test_live_layout_exists() -> None:
    base_dir = Path(__file__).resolve().parents[1]
    required = [
        base_dir / "live" / "config.yaml",
        base_dir / "live" / "run_live.py",
        base_dir / "live" / "mt5_bridge.py",
        base_dir / "live" / "data_feed.py",
        base_dir / "live" / "execution.py",
        base_dir / "live" / "levels_daily_state.py",
        base_dir / "live" / "risk.py",
        base_dir / "live" / "rules.py",
        base_dir / "live" / "news_filter.py",
        base_dir / "live" / "state_store.py",
        base_dir / "live" / "logger.py",
        base_dir / "live" / "README.md",
        base_dir / "strategies" / "strategy_a.py",
        base_dir / "strategies" / "strategy_b.py",
        base_dir / "common" / "timezones.py",
        base_dir / "common" / "pip_utils.py",
        base_dir / "common" / "models.py",
        base_dir / "out_live" / "logs",
        base_dir / "out_live" / "trades.csv",
        base_dir / "out_live" / "decisions.csv",
        base_dir / "out_live" / "state.json",
    ]
    missing = [path for path in required if not path.exists()]
    assert not missing, f"Missing paths: {missing}"


def test_live_csv_headers() -> None:
    base_dir = Path(__file__).resolve().parents[1]
    trades_header = (base_dir / "out_live" / "trades.csv").read_text(encoding="utf-8").splitlines()[0]
    decisions_header = (
        base_dir / "out_live" / "decisions.csv"
    ).read_text(encoding="utf-8").splitlines()[0]
    assert trades_header == "timestamp,symbol,strategy,side,entry,entry_exec,sl,tp,lots,retcode,retmsg"
    assert (
        decisions_header
        == "timestamp,symbol,strategy,signal,blocked_reason,spread_pips,equity,daily_dd_pct,abs_dd_pct,diag,meta"
    )

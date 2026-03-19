"""Sanity check for live trading layout."""

from __future__ import annotations

import sys
from pathlib import Path


def _missing_paths(base_dir: Path) -> list[Path]:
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
    return [path for path in required if not path.exists()]


def main() -> int:
    base_dir = Path(__file__).resolve().parents[1]
    missing = _missing_paths(base_dir)
    if missing:
        print("Missing live layout paths:")
        for path in missing:
            print(f"- {path.relative_to(base_dir)}")
        return 1
    print("Live layout sanity check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Sanity check for live MT5 configuration and layout."""

from __future__ import annotations

import sys
from pathlib import Path

import yaml


def main() -> int:
    base_dir = Path(__file__).resolve().parents[1]
    config_path = base_dir / "live" / "config.yaml"
    if not config_path.exists():
        print("Missing live/config.yaml")
        return 1

    cfg = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    required = [
        "mode",
        "symbols",
        "timeframe",
        "magic",
        "risk",
        "limits",
        "news",
        "execution",
        "loop",
        "out_dir",
    ]
    missing = [key for key in required if key not in cfg]
    if missing:
        print(f"Missing config keys: {missing}")
        return 1

    print("Live MT5 sanity check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

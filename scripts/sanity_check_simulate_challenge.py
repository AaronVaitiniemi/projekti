"""Sanity check for simulate_challenge self-tests."""

from __future__ import annotations

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from scripts.simulate_challenge import run_self_tests


def main() -> None:
    run_self_tests()


if __name__ == "__main__":
    main()

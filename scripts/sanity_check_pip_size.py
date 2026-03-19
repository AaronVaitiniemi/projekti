"""Sanity check for pip size lookup across symbols."""

from __future__ import annotations

from src.pip_utils import pip_size_for_symbol


def main() -> None:
    symbols = ["EURUSD", "USDJPY", "XAUUSD", "XAGUSD"]
    for symbol in symbols:
        print(f"{symbol}: {pip_size_for_symbol(symbol)}")


if __name__ == "__main__":
    main()

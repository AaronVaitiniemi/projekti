from __future__ import annotations

import sys

from scripts.run_backtest import _output_symbol


def main() -> int:
    failures: list[str] = []

    if _output_symbol("usdjpy", None) != "USDJPY":
        failures.append("Expected dataset usdjpy to default to USDJPY.")

    if _output_symbol("dev", None) != "EURUSD":
        failures.append("Expected default dataset to use EURUSD.")

    if _output_symbol("full", "xauusd") != "XAUUSD":
        failures.append("Expected symbol override to be uppercased.")

    if failures:
        for message in failures:
            print(message, file=sys.stderr)
        return 2

    print("Output symbol defaults OK.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

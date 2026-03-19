"""Sanity check for v13 open-position guard in live runner."""

from __future__ import annotations


class _DummyPosition:
    def __init__(self, symbol: str, magic: int, volume: float | None) -> None:
        self.symbol = symbol
        self.magic = magic
        self.volume = volume


class _DummyBridge:
    def __init__(self, positions: list[_DummyPosition]) -> None:
        self._positions = positions

    def positions_get(self) -> list[_DummyPosition]:
        return list(self._positions)


def main() -> int:
    from live.run_live import _has_open_position_for_symbol_magic

    bridge = _DummyBridge(
        [
            _DummyPosition("EURUSD", 101, 0.1),
            _DummyPosition("GBPUSD", 202, 0.2),
        ]
    )
    if not _has_open_position_for_symbol_magic(bridge, "EURUSD", 101):
        raise AssertionError("Expected open position for EURUSD/101.")
    if _has_open_position_for_symbol_magic(bridge, "EURUSD", 999):
        raise AssertionError("Did not expect open position for EURUSD/999.")
    if _has_open_position_for_symbol_magic(bridge, "USDJPY", 101):
        raise AssertionError("Did not expect open position for USDJPY/101.")
    print("Sanity check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

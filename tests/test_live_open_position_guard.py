from __future__ import annotations

from live.run_live import _has_open_position_for_symbol_magic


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


def test_has_open_position_returns_false_when_empty() -> None:
    bridge = _DummyBridge([])
    assert _has_open_position_for_symbol_magic(bridge, "EURUSD", 101) is False


def test_has_open_position_requires_symbol_and_magic_match() -> None:
    bridge = _DummyBridge(
        [
            _DummyPosition("EURUSD", 101, 0.1),
            _DummyPosition("GBPUSD", 101, 0.2),
        ]
    )
    assert _has_open_position_for_symbol_magic(bridge, "EURUSD", 101) is True
    assert _has_open_position_for_symbol_magic(bridge, "GBPUSD", 202) is False


def test_has_open_position_ignores_zero_volume() -> None:
    bridge = _DummyBridge([_DummyPosition("EURUSD", 101, 0.0)])
    assert _has_open_position_for_symbol_magic(bridge, "EURUSD", 101) is False


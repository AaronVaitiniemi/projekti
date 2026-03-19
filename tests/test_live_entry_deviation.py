from __future__ import annotations

import pytest

from live.run_live import _entry_deviation_pips, _max_entry_deviation_pips


def test_entry_deviation_pips() -> None:
    assert _entry_deviation_pips(1.2000, 1.2002, 0.0001) == pytest.approx(2.0)


def test_max_entry_deviation_pips() -> None:
    cfg = {"limits": {"max_entry_deviation_pips": {"default": 2.0, "JPY": 3.0}}}
    assert _max_entry_deviation_pips(cfg, "GBPUSD") == 2.0
    assert _max_entry_deviation_pips(cfg, "USDJPY") == 3.0

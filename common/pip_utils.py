"""Pip utility helpers."""

from __future__ import annotations


def pip_size_for_symbol(symbol: str, default: float = 0.0001) -> float:
    if symbol.upper().endswith("JPY"):
        return 0.01
    return default

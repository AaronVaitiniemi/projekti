from __future__ import annotations


def pip_size_for_symbol(symbol: str) -> float:
    """Deterministic pip size from symbol conventions (no price inference)."""
    s = (symbol or "").upper()

    # Metals commonly quoted to 0.01
    if s.startswith("XAU") or s.startswith("XAG"):
        return 0.01

    # JPY FX pairs
    if s.endswith("JPY") and len(s) >= 6:
        return 0.01

    # Default FX pairs
    return 0.0001

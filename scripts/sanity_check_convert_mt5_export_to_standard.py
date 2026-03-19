"""Sanity check for MT5 export conversion."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from scripts.convert_mt5_export_to_standard import convert_mt5_export_to_standard


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        in_path = tmp_path / "mt5.tsv"
        out_path = tmp_path / "standard.csv"

        rows = [
            "<DATE>\t<TIME>\t<OPEN>\t<HIGH>\t<LOW>\t<CLOSE>\t<TICKVOL>\t<VOL>\t<SPREAD>",
            "2025.01.02\t00:00:00\t1.2500\t1.2510\t1.2490\t1.2505\t100\t0\t12",
        ]
        in_path.write_text("\n".join(rows), encoding="utf-8")

        convert_mt5_export_to_standard(in_path, out_path)
        df = pd.read_csv(out_path)

        assert "timestamp" in df.columns
        assert "bid_open" in df.columns
        assert "ask_close" in df.columns
        assert "spread_mean" in df.columns
        assert "tick_volume" in df.columns

    print("Sanity checks passed for MT5 export conversion.")


if __name__ == "__main__":
    main()

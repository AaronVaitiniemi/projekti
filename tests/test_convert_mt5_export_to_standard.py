from __future__ import annotations

from pathlib import Path

import pandas as pd

from scripts.convert_mt5_export_to_standard import convert_mt5_export_to_standard


def test_convert_mt5_export_to_standard(tmp_path: Path) -> None:
    in_path = tmp_path / "mt5.tsv"
    out_path = tmp_path / "standard.csv"

    rows = [
        "<DATE>\t<TIME>\t<OPEN>\t<HIGH>\t<LOW>\t<CLOSE>\t<TICKVOL>\t<VOL>\t<SPREAD>",
        "2025.01.02\t00:00:00\t1.2500\t1.2510\t1.2490\t1.2505\t100\t0\t12",
        "2025.01.02\t00:05:00\t1.2505\t1.2515\t1.2500\t1.2510\t110\t0\t15",
    ]
    in_path.write_text("\n".join(rows), encoding="utf-8")

    count = convert_mt5_export_to_standard(in_path, out_path)
    assert count == 2

    df = pd.read_csv(out_path)
    assert list(df.columns) == [
        "timestamp",
        "bid_open",
        "bid_high",
        "bid_low",
        "bid_close",
        "ask_open",
        "ask_high",
        "ask_low",
        "ask_close",
        "spread_mean",
        "tick_volume",
    ]

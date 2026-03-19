"""Sanity check for run_backtest dataset path resolution."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from scripts.run_backtest import resolve_dataset_path


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        data_dir = tmp_path / "data"
        data_dir.mkdir(parents=True, exist_ok=True)

        (data_dir / "EURJPY_M5_full.csv").write_text("header\n", encoding="utf-8")
        (data_dir / "EURJPY_M5_dev.csv").write_text("header\n", encoding="utf-8")
        (data_dir / "USDJPY_M5_full.csv").write_text("header\n", encoding="utf-8")
        (data_dir / "GBPUSD_M5_full_clean.csv").write_text("header\n", encoding="utf-8")

        explicit_file = tmp_path / "custom_dataset.csv"
        explicit_file.write_text("header\n", encoding="utf-8")

        original_cwd = Path.cwd()
        os.chdir(tmp_path)
        try:
            assert resolve_dataset_path(str(explicit_file), None).resolve() == explicit_file.resolve()
            assert resolve_dataset_path("full", "eurjpy").resolve() == (data_dir / "EURJPY_M5_full.csv").resolve()
            assert resolve_dataset_path("dev", "EURJPY").resolve() == (data_dir / "EURJPY_M5_dev.csv").resolve()
            assert resolve_dataset_path("eurjpy", None).resolve() == (data_dir / "EURJPY_M5_full.csv").resolve()
            assert resolve_dataset_path("gbp", None).resolve() == (data_dir / "GBPUSD_M5_full_clean.csv").resolve()
        finally:
            os.chdir(original_cwd)

    print("Sanity checks passed for run_backtest dataset path resolution.")


if __name__ == "__main__":
    main()

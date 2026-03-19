from __future__ import annotations

from pathlib import Path

import pytest

from scripts.run_backtest import resolve_dataset_path


def _write_data_file(base: Path, name: str) -> Path:
    path = base / "data" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("header\n", encoding="utf-8")
    return path


def test_resolve_dataset_path_uses_existing_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    explicit = tmp_path / "custom.csv"
    explicit.write_text("header\n", encoding="utf-8")

    monkeypatch.chdir(tmp_path)
    assert resolve_dataset_path(str(explicit), None).resolve() == explicit.resolve()


def test_resolve_dataset_path_full_requires_symbol(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_data_file(tmp_path, "EURJPY_M5_full.csv")

    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit, match="requires --symbol"):
        resolve_dataset_path("full", None)


def test_resolve_dataset_path_full_with_symbol(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    expected = _write_data_file(tmp_path, "EURJPY_M5_full.csv")

    monkeypatch.chdir(tmp_path)
    assert resolve_dataset_path("full", "eurjpy").resolve() == expected.resolve()


def test_resolve_dataset_path_dev_with_symbol(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    expected = _write_data_file(tmp_path, "EURJPY_M5_dev.csv")

    monkeypatch.chdir(tmp_path)
    assert resolve_dataset_path("dev", "EURJPY").resolve() == expected.resolve()


def test_resolve_dataset_path_symbol_dataset(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    expected = _write_data_file(tmp_path, "USDJPY_M5_full.csv")

    monkeypatch.chdir(tmp_path)
    assert resolve_dataset_path("usdjpy", None).resolve() == expected.resolve()


def test_resolve_dataset_path_gbp_alias(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    expected = _write_data_file(tmp_path, "GBPUSD_M5_full_clean.csv")

    monkeypatch.chdir(tmp_path)
    assert resolve_dataset_path("gbp", None).resolve() == expected.resolve()


def test_resolve_dataset_path_unknown_dataset_errors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit, match="Unknown dataset"):
        resolve_dataset_path("mystery", None)

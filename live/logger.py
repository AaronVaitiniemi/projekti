"""Logging utilities for live trading."""

from __future__ import annotations

import csv
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


def get_logger(log_path: Path) -> logging.Logger:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("tb1.live")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    return logger


@dataclass(frozen=True)
class CsvLogConfig:
    decisions_path: Path
    trades_path: Path


class CsvLogger:
    decision_fields = [
        "timestamp",
        "symbol",
        "strategy",
        "signal",
        "blocked_reason",
        "spread_pips",
        "equity",
        "daily_dd_pct",
        "abs_dd_pct",
        "diag",
        "meta",
    ]
    trade_fields = [
        "timestamp",
        "symbol",
        "strategy",
        "side",
        "entry",
        "entry_exec",
        "sl",
        "tp",
        "lots",
        "retcode",
        "retmsg",
    ]

    def __init__(self, config: CsvLogConfig) -> None:
        self._config = config
        self._ensure_headers()

    def _ensure_headers(self) -> None:
        self._config.decisions_path.parent.mkdir(parents=True, exist_ok=True)
        self._config.trades_path.parent.mkdir(parents=True, exist_ok=True)
        if not self._config.decisions_path.exists():
            self._write_header(self._config.decisions_path, self.decision_fields)
        if not self._config.trades_path.exists():
            self._write_header(self._config.trades_path, self.trade_fields)

    def _write_header(self, path: Path, fields: Iterable[str]) -> None:
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(fields))
            writer.writeheader()

    def log_decision(self, row: dict[str, object]) -> None:
        self._append_row(self._config.decisions_path, self.decision_fields, row)

    def log_trade(self, row: dict[str, object]) -> None:
        self._append_row(self._config.trades_path, self.trade_fields, row)

    def _append_row(self, path: Path, fields: list[str], row: dict[str, object]) -> None:
        with path.open("a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writerow({field: row.get(field, "") for field in fields})

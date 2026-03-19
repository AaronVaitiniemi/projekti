"""Execution utilities for live trading."""

from __future__ import annotations

import time
from dataclasses import dataclass

from live.mt5_bridge import Mt5Bridge


@dataclass(frozen=True)
class ExecutionResult:
    retcode: int | None
    retmsg: str


class ExecutionEngine:
    def __init__(self, bridge: Mt5Bridge, max_retries: int, retry_seconds: float) -> None:
        self._bridge = bridge
        self._max_retries = int(max_retries)
        self._retry_seconds = float(retry_seconds)

    def send(self, request: dict) -> ExecutionResult:
        last_result = None
        for _ in range(self._max_retries):
            last_result = self._bridge.order_send(request)
            if last_result and getattr(last_result, "retcode", None) == 10009:
                break
            time.sleep(self._retry_seconds)
        retcode = None if last_result is None else getattr(last_result, "retcode", None)
        retmsg = "" if last_result is None else getattr(last_result, "comment", "")
        return ExecutionResult(retcode=retcode, retmsg=retmsg)

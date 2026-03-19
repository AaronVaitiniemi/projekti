"""MetaTrader 5 bridge wrapper."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import logging
import time

logger = logging.getLogger(__name__)
DEFAULT_MT5_PATH = r"C:\Program Files\MetaTrader 5\terminal64.exe"

try:
    import MetaTrader5 as mt5  # type: ignore
except ImportError:  # pragma: no cover - handled at runtime for live usage
    mt5 = None


@dataclass(frozen=True)
class Mt5Connection:
    path: str | None = DEFAULT_MT5_PATH
    login: int | None = None
    password: str | None = None
    server: str | None = None


class Mt5Bridge:
    def __init__(self, connection: Mt5Connection) -> None:
        if mt5 is None:
            raise RuntimeError("MetaTrader5 package is not installed.")
        self._connection = connection
        self._connected = False

    @property
    def name(self) -> str:
        return "mt5"

    def connect(self) -> bool:
        if mt5 is None:
            return False

        kwargs = {"path": self._connection.path or DEFAULT_MT5_PATH}
        if self._connection.login:
            kwargs["login"] = int(self._connection.login)
        if self._connection.password:
            kwargs["password"] = self._connection.password
        if self._connection.server:
            kwargs["server"] = self._connection.server

        ok = mt5.initialize(**kwargs)
        self._connected = bool(ok)

        ti = mt5.terminal_info()
        ai = mt5.account_info()
        logger.info(
            "MT5 init ok=%s last_error=%s connected=%s path=%s data_path=%s server=%s login=%s",
            ok,
            mt5.last_error(),
            ti.connected if ti else None,
            ti.path if ti else None,
            ti.data_path if ti else None,
            ai.server if ai else None,
            ai.login if ai else None,
        )
        return self._connected
    

    def shutdown(self) -> None:
        if mt5 is None:
            return
        mt5.shutdown()
        self._connected = False

    def ensure_connected(self) -> bool:
        if mt5 is None:
            return False
        ti = mt5.terminal_info()
        if self._connected and ti and ti.connected:
            return True
        return self.connect()

    def account_info(self):
        return mt5.account_info()

    def symbol_info(self, symbol: str):
        return mt5.symbol_info(symbol)

    def symbol_select(self, symbol: str, retries: int = 10, sleep: float = 0.2) -> bool:
        for _ in range(retries):
            self.ensure_connected()  # <-- add this
            if mt5.symbol_select(symbol, True) and mt5.symbol_info(symbol):
                return True
            time.sleep(sleep)
        return False

    def symbol_info_tick(self, symbol: str):
        return mt5.symbol_info_tick(symbol)

    def copy_rates_from_pos(self, symbol: str, timeframe: int, start_pos: int, count: int):
        return mt5.copy_rates_from_pos(symbol, timeframe, start_pos, count)

    def copy_rates_range(self, symbol: str, timeframe: int, start: datetime, end: datetime):
        return mt5.copy_rates_range(symbol, timeframe, start, end)

    def order_send(self, request: dict):
        return mt5.order_send(request)

    def server_time_utc(self) -> datetime:
        tick = mt5.symbol_info_tick("EURUSD")
        if tick and getattr(tick, "time", None):
            return datetime.fromtimestamp(tick.time, tz=timezone.utc)
        return datetime.now(tz=timezone.utc)

    def positions_get(self, **kwargs):
        return mt5.positions_get(**kwargs)

    def orders_get(self, **kwargs):
        return mt5.orders_get(**kwargs)

    def history_deals_get(self, start: datetime, end: datetime):
        return mt5.history_deals_get(start, end)


def timeframe_from_str(value: str) -> int:
    if mt5 is None:
        raise RuntimeError("MetaTrader5 package is not installed.")
    value = value.upper()
    mapping = {
        "M1": mt5.TIMEFRAME_M1,
        "M5": mt5.TIMEFRAME_M5,
        "M15": mt5.TIMEFRAME_M15,
        "M30": mt5.TIMEFRAME_M30,
        "H1": mt5.TIMEFRAME_H1,
        "H4": mt5.TIMEFRAME_H4,
        "D1": mt5.TIMEFRAME_D1,
    }
    if value not in mapping:
        raise ValueError(f"Unsupported timeframe: {value}")
    return mapping[value]
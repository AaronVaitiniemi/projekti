from __future__ import annotations

from datetime import datetime, timezone

import numpy as np

from live.data_feed import Mt5DataFeed


class DummyBridge:
    def ensure_connected(self) -> bool:
        return True

    def copy_rates_range(self, symbol, timeframe, start, end):
        dtype = [
            ("time", "i8"),
            ("open", "f8"),
            ("high", "f8"),
            ("low", "f8"),
            ("close", "f8"),
            ("tick_volume", "i8"),
            ("spread", "i8"),
            ("real_volume", "i8"),
        ]
        data = np.array(
            [
                (
                    1700000000,
                    1.1000,
                    1.1010,
                    1.0990,
                    1.1005,
                    123,
                    15,
                    456,
                )
            ],
            dtype=dtype,
        )
        return data


def test_mt5_data_feed_handles_numpy_structured_rows() -> None:
    feed = Mt5DataFeed(DummyBridge())
    bars = feed.fetch_bars(
        symbol="EURUSD",
        timeframe="M5",
        start=datetime(2023, 1, 1, tzinfo=timezone.utc),
        end=datetime(2023, 1, 2, tzinfo=timezone.utc),
    )
    assert len(bars) == 1
    bar = bars[0]
    assert bar.timestamp == datetime.fromtimestamp(1700000000, tz=timezone.utc)
    assert bar.open == 1.1000
    assert bar.high == 1.1010
    assert bar.low == 1.0990
    assert bar.close == 1.1005
    assert bar.tick_volume == 123
    assert bar.spread == 15
    assert bar.volume == 456

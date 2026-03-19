from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional, Iterable

import csv


TICKS_PATH = Path(r"C:\Users\aaron\Documents\GitHub\TB1\data\EURUSD_201602101900_202602121202.csv")
OUT_PATH = Path(r"C:\Users\aaron\Documents\GitHub\TB1\data\EURUSD_M5_full_mt5_20160210_20251231.csv")

END_AT = datetime(2025, 12, 31, 23, 59, 59, tzinfo=timezone.utc)

OUT_COLUMNS = [
    "timestamp",
    "bid_open","bid_high","bid_low","bid_close",
    "ask_open","ask_high","ask_low","ask_close",
    "mid_open","mid_high","mid_low","mid_close",
    "spread_mean","spread_min","spread_max",
    "tick_volume",
]


def parse_dt(date_s: str, time_s: str) -> Optional[datetime]:
    # date: YYYY.MM.DD
    # time: HH:MM:SS[.mmm or .ffffff]
    try:
        dt = datetime.strptime(f"{date_s} {time_s}", "%Y.%m.%d %H:%M:%S.%f")
    except ValueError:
        try:
            dt = datetime.strptime(f"{date_s} {time_s}", "%Y.%m.%d %H:%M:%S")
        except ValueError:
            return None
    return dt.replace(tzinfo=timezone.utc)


def floor_5min(dt: datetime) -> datetime:
    # dt is timezone-aware
    minute = (dt.minute // 5) * 5
    return dt.replace(minute=minute, second=0, microsecond=0)


def try_float(x: str) -> Optional[float]:
    if x is None:
        return None
    s = x.strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def parse_line(line: str) -> Optional[tuple[datetime, float, float]]:
    """
    Returns (dt, bid, ask) if possible.
    If bid/ask missing but last exists, returns (dt, last, last).
    If only one price exists, returns (dt, price, price).
    """
    line = line.strip()
    if not line or line.startswith("<DATE>"):
        return None

    # Detect format
    if "\t" in line:
        parts = line.split("\t")
    else:
        # Any amount of whitespace
        parts = line.split()

    if len(parts) < 3:
        return None

    date_s = parts[0]
    time_s = parts[1]
    dt = parse_dt(date_s, time_s)
    if dt is None:
        return None

    # We’ll interpret columns in a flexible way:
    # Common MT5 exports:
    #   date time bid ask last volume flags
    #
    # In your early tab-format, bid/ask are empty and last sits in position 4 (0-based index).
    # In later space-format, bid & ask appear right after time.
    #
    # Strategy:
    #   - grab numeric candidates from the remaining fields
    #   - if we can identify bid+ask (2 numbers close together), use them
    #   - otherwise use the first available number as "last"

    nums: list[float] = []
    for tok in parts[2:]:
        v = try_float(tok)
        if v is not None:
            nums.append(v)

    if not nums:
        return None

    # Heuristic:
    # If we have at least 2 numbers and they look like bid/ask (ask >= bid, small spread),
    # treat first two as bid/ask (this matches your 2024 sample).
    if len(nums) >= 2:
        bid0, ask0 = nums[0], nums[1]
        if ask0 >= bid0 and (ask0 - bid0) < 0.01:  # spread sanity (EURUSD)
            return (dt, bid0, ask0)

    # Otherwise treat the first number as last price and mirror it
    p = nums[0]
    return (dt, p, p)


@dataclass
class BarAgg:
    bar_time: datetime
    bid_open: float
    bid_high: float
    bid_low: float
    bid_close: float
    ask_open: float
    ask_high: float
    ask_low: float
    ask_close: float
    spread_sum: float
    spread_min: float
    spread_max: float
    ticks: int

    @classmethod
    def start(cls, bar_time: datetime, bid: float, ask: float) -> "BarAgg":
        sp = ask - bid
        return cls(
            bar_time=bar_time,
            bid_open=bid, bid_high=bid, bid_low=bid, bid_close=bid,
            ask_open=ask, ask_high=ask, ask_low=ask, ask_close=ask,
            spread_sum=sp,
            spread_min=sp,
            spread_max=sp,
            ticks=1
        )

    def update(self, bid: float, ask: float) -> None:
        self.bid_high = max(self.bid_high, bid)
        self.bid_low = min(self.bid_low, bid)
        self.bid_close = bid

        self.ask_high = max(self.ask_high, ask)
        self.ask_low = min(self.ask_low, ask)
        self.ask_close = ask

        sp = ask - bid
        self.spread_sum += sp
        self.spread_min = min(self.spread_min, sp)
        self.spread_max = max(self.spread_max, sp)

        self.ticks += 1

    def to_row(self) -> dict:
        mid_open = (self.bid_open + self.ask_open) / 2
        mid_high = (self.bid_high + self.ask_high) / 2
        mid_low  = (self.bid_low  + self.ask_low) / 2
        mid_close= (self.bid_close+ self.ask_close) / 2

        spread_mean = self.spread_sum / max(self.ticks, 1)

        return {
            "timestamp": self.bar_time.strftime("%Y-%m-%d %H:%M:%S+0000"),
            "bid_open": self.bid_open,
            "bid_high": self.bid_high,
            "bid_low": self.bid_low,
            "bid_close": self.bid_close,
            "ask_open": self.ask_open,
            "ask_high": self.ask_high,
            "ask_low": self.ask_low,
            "ask_close": self.ask_close,
            "mid_open": mid_open,
            "mid_high": mid_high,
            "mid_low": mid_low,
            "mid_close": mid_close,
            "spread_mean": spread_mean,
            "spread_min": self.spread_min,
            "spread_max": self.spread_max,
            "tick_volume": float(self.ticks),
        }


def main() -> None:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    if OUT_PATH.exists():
        OUT_PATH.unlink()

    # Write header
    with OUT_PATH.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=OUT_COLUMNS)
        w.writeheader()

    cur: Optional[BarAgg] = None
    wrote = 0

    with TICKS_PATH.open("r", encoding="utf-8", errors="ignore") as f, OUT_PATH.open("a", newline="", encoding="utf-8") as out:
        w = csv.DictWriter(out, fieldnames=OUT_COLUMNS)

        for line in f:
            parsed = parse_line(line)
            if parsed is None:
                continue

            dt, bid, ask = parsed
            if dt > END_AT:
                break

            bt = floor_5min(dt)

            if cur is None:
                cur = BarAgg.start(bt, bid, ask)
                continue

            if bt == cur.bar_time:
                cur.update(bid, ask)
                continue

            # New bar: flush previous
            w.writerow(cur.to_row())
            wrote += 1

            # Start next
            cur = BarAgg.start(bt, bid, ask)

            if wrote and wrote % 200000 == 0:
                print("Bars written:", wrote, "| last:", bt)

        # Flush last bar
        if cur is not None:
            w.writerow(cur.to_row())
            wrote += 1

    print("DONE. Bars written:", wrote)
    print("Output:", OUT_PATH)


if __name__ == "__main__":
    main()

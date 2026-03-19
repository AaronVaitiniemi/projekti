from dataclasses import dataclass
from datetime import datetime

@dataclass(frozen=True)
class TradeIntent:
    symbol: str
    strategy: str   # "A" or "B"
    side: str       # "BUY" or "SELL"
    entry_price: float
    sl_price: float
    tp_price: float
    reason: str
    timestamp: datetime

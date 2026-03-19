import asyncio
from datetime import datetime
from tick_vault import download_range, reload_config

def month_starts(start_year=2016, end_year=2026):
    d = datetime(start_year, 1, 1)
    while d < datetime(end_year, 1, 1):
        # next month
        if d.month == 12:
            nxt = datetime(d.year + 1, 1, 1)
        else:
            nxt = datetime(d.year, d.month + 1, 1)
        yield d, nxt
        d = nxt

async def main():
    reload_config(
        base_directory="./tick_vault_data",
        worker_per_proxy=1,
        fetch_max_retry_attempts=10,
        fetch_base_retry_delay=8.0, # was 4.0
        fetch_max_retry_delay=180.0, # was 60.0
    )

    for s, e in month_starts(2016, 2026):
        print(f"\n=== EURUSD {s.date()} → {e.date()} ===")
        await download_range("EURUSD", s, e)

if __name__ == "__main__":
    asyncio.run(main())

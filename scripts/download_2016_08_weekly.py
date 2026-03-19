import asyncio
from datetime import datetime, timedelta
from tick_vault import download_range, reload_config

async def main():
    reload_config(
        base_directory="./tick_vault_data",
        worker_per_proxy=1,
        fetch_max_retry_attempts=10,
        fetch_base_retry_delay=8.0,
        fetch_max_retry_delay=180.0,
    )

    start = datetime(2016, 8, 1)
    end = datetime(2016, 9, 1)

    d = start
    while d < end:
        nxt = min(d + timedelta(days=7), end)
        print(f"\n=== EURUSD {d.date()} → {nxt.date()} ===")
        await download_range("EURUSD", d, nxt)
        d = nxt

if __name__ == "__main__":
    asyncio.run(main())

import asyncio
from datetime import datetime
from tick_vault import download_range, reload_config

async def main():
    reload_config(
        base_directory="./tickvault_store",
        worker_per_proxy=1,
        fetch_max_retry_attempts=10,
        fetch_base_retry_delay=4.0,
        fetch_max_retry_delay=120.0,
    )

    # tight window around the stuck date
    await download_range("EURUSD", datetime(2016, 6, 6), datetime(2016, 6, 7))

if __name__ == "__main__":
    asyncio.run(main())

import asyncio
from datetime import datetime
from tick_vault import download_range, reload_config

async def main():
    reload_config(base_directory="./tick_vault_data",
        worker_per_proxy=1,            # IMPORTANT: slows concurrent requests
        fetch_max_retry_attempts=10,   # more retries
        fetch_base_retry_delay=2.0,    # longer backoff
        fetch_max_retry_delay=60.0,    # cap backoff
        )

    # Quarter ranges from 2016-01-01 to 2026-01-01
    ranges = [
        (datetime(2016,1,1), datetime(2016,4,1)),
        (datetime(2016,4,1), datetime(2016,7,1)),
        (datetime(2016,7,1), datetime(2016,10,1)),
        (datetime(2016,10,1), datetime(2017,1,1)),

        (datetime(2017,1,1), datetime(2017,4,1)),
        (datetime(2017,4,1), datetime(2017,7,1)),
        (datetime(2017,7,1), datetime(2017,10,1)),
        (datetime(2017,10,1), datetime(2018,1,1)),

        (datetime(2018,1,1), datetime(2018,4,1)),
        (datetime(2018,4,1), datetime(2018,7,1)),
        (datetime(2018,7,1), datetime(2018,10,1)),
        (datetime(2018,10,1), datetime(2019,1,1)),

        (datetime(2019,1,1), datetime(2019,4,1)),
        (datetime(2019,4,1), datetime(2019,7,1)),
        (datetime(2019,7,1), datetime(2019,10,1)),
        (datetime(2019,10,1), datetime(2020,1,1)),

        (datetime(2020,1,1), datetime(2020,4,1)),
        (datetime(2020,4,1), datetime(2020,7,1)),
        (datetime(2020,7,1), datetime(2020,10,1)),
        (datetime(2020,10,1), datetime(2021,1,1)),

        (datetime(2021,1,1), datetime(2021,4,1)),
        (datetime(2021,4,1), datetime(2021,7,1)),
        (datetime(2021,7,1), datetime(2021,10,1)),
        (datetime(2021,10,1), datetime(2022,1,1)),

        (datetime(2022,1,1), datetime(2022,4,1)),
        (datetime(2022,4,1), datetime(2022,7,1)),
        (datetime(2022,7,1), datetime(2022,10,1)),
        (datetime(2022,10,1), datetime(2023,1,1)),

        (datetime(2023,1,1), datetime(2023,4,1)),
        (datetime(2023,4,1), datetime(2023,7,1)),
        (datetime(2023,7,1), datetime(2023,10,1)),
        (datetime(2023,10,1), datetime(2024,1,1)),

        (datetime(2024,1,1), datetime(2024,4,1)),
        (datetime(2024,4,1), datetime(2024,7,1)),
        (datetime(2024,7,1), datetime(2024,10,1)),
        (datetime(2024,10,1), datetime(2025,1,1)),

        (datetime(2025,1,1), datetime(2025,4,1)),
        (datetime(2025,4,1), datetime(2025,7,1)),
        (datetime(2025,7,1), datetime(2025,10,1)),
        (datetime(2025,10,1), datetime(2026,1,1)),
    ]

    for start, end in ranges:
        print(f"\n=== EURUSD {start.date()} → {end.date()} ===")
        await download_range(symbol="EURUSD", start=start, end=end)

if __name__ == "__main__":
    asyncio.run(main())

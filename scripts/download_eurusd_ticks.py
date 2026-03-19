import asyncio
from datetime import datetime
from tick_vault import download_range, reload_config

async def main():
    reload_config(base_directory="./tickvault_store")

    ranges = [
        
        (datetime(2017, 1, 1), datetime(2018, 1, 1)),
        
        (datetime(2019, 1, 1), datetime(2020, 1, 1)),
        (datetime(2020, 1, 1), datetime(2021, 1, 1)),
        (datetime(2021, 1, 1), datetime(2022, 1, 1)),
        (datetime(2022, 1, 1), datetime(2023, 1, 1)),
        (datetime(2023, 1, 1), datetime(2024, 1, 1)),
        (datetime(2024, 1, 1), datetime(2025, 1, 1)),
        (datetime(2025, 1, 1), datetime(2026, 1, 1)),
    ]

    for start, end in ranges:
        print(f"\n=== Downloading EURUSD {start.date()} → {end.date()} ===")
        await download_range(symbol="EURUSD", start=start, end=end)

if __name__ == "__main__":
    asyncio.run(main())

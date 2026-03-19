from datetime import date

from src.data_service import group_bars_by_date, load_bars


def test_load_bars_sorts_by_timestamp(tmp_path):
    sample = """<DATE>\t<TIME>\t<OPEN>\t<HIGH>\t<LOW>\t<CLOSE>\t<TICKVOL>\t<VOL>\t<SPREAD>\n2025.11.10\t00:05:00\t1.1005\t1.1010\t1.1000\t1.1008\t10\t0\t12\n2025.11.10\t00:00:00\t1.1000\t1.1007\t1.0996\t1.1001\t8\t0\t12\n2025.11.11\t00:00:00\t1.1010\t1.1020\t1.1005\t1.1018\t9\t0\t13\n"""
    path = tmp_path / "sample.tsv"
    path.write_text(sample, encoding="utf-8")

    bars = load_bars(path)

    assert len(bars) == 3
    assert bars[0].timestamp < bars[1].timestamp

    grouped = group_bars_by_date(bars)
    assert set(grouped.keys()) == {date(2025, 11, 10), date(2025, 11, 11)}
    assert len(grouped[date(2025, 11, 10)]) == 2


def test_load_bars_filters_invalid_prices(tmp_path, capsys):
    sample = (
        "timestamp,bid_open,bid_high,bid_low,bid_close,ask_open,ask_high,ask_low,ask_close,"
        "mid_open,mid_high,mid_low,mid_close,spread_mean,tick_volume\n"
        "2016-02-10 19:00:00+0000,1.12222,1.12358,1.12192,1.12331,1.12222,1.12358,1.12192,1.12331,"
        "1.12222,1.12358,1.12192,1.12331,0.00002,2507\n"
        "2016-02-10 19:05:00+0000,0.0,1.12413,1.12276,1.12293,1.12321,1.12420,1.12276,1.12293,"
        "1.12321,1.124165,1.12276,1.12293,0.00002,2484\n"
        "2016-02-10 19:10:00+0000,1.12282,1.12421,1.12275,1.12413,1.12282,1.12422,1.12275,1.12420,"
        "1.12282,1.124215,1.12275,1.124165,0.00002,2284\n"
    )
    path = tmp_path / "sample.csv"
    path.write_text(sample, encoding="utf-8")

    bars = load_bars(path)

    assert len(bars) == 2
    out = capsys.readouterr().out
    assert "Filtered 1 invalid price rows (<=0)" in out

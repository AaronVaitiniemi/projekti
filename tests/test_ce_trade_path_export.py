from scripts import ce_trade_path_export as export


def test_comp_pct_adr_quartile_labels() -> None:
    assert export._comp_pct_adr_quartile(0.10, 0.20, 0.50, 0.80) == "Q1"
    assert export._comp_pct_adr_quartile(0.35, 0.20, 0.50, 0.80) == "Q2"
    assert export._comp_pct_adr_quartile(0.70, 0.20, 0.50, 0.80) == "Q3"
    assert export._comp_pct_adr_quartile(0.90, 0.20, 0.50, 0.80) == "Q4"


def test_hit_first_flags_plus_first() -> None:
    hit_plus, hit_minus = export._hit_first_flags({"1r": 5, "neg1r": 10})
    assert hit_plus is True
    assert hit_minus is False


def test_hit_first_flags_minus_first() -> None:
    hit_plus, hit_minus = export._hit_first_flags({"1r": 12, "neg1r": 3})
    assert hit_plus is False
    assert hit_minus is True


def test_hit_first_flags_plus_only() -> None:
    hit_plus, hit_minus = export._hit_first_flags({"1r": 8, "neg1r": None})
    assert hit_plus is True
    assert hit_minus is False


def test_hit_first_flags_none_or_tie() -> None:
    hit_plus, hit_minus = export._hit_first_flags({"1r": None, "neg1r": None})
    assert hit_plus is False
    assert hit_minus is False

    hit_plus, hit_minus = export._hit_first_flags({"1r": 5, "neg1r": 5})
    assert hit_plus is False
    assert hit_minus is False


def test_is_dominant_side() -> None:
    assert export._is_dominant_side("long", "up") is True
    assert export._is_dominant_side("short", "down") is True
    assert export._is_dominant_side("long", "down") is False
    assert export._is_dominant_side("short", "up") is False


def test_empty_row_sets_date() -> None:
    from datetime import date

    fieldnames = ["date", "comp_pct_adr", "skip_reason"]
    row = export._empty_row(fieldnames, date(2024, 1, 2))
    assert row["date"] == "2024-01-02"
    assert row["comp_pct_adr"] == ""
    assert row["skip_reason"] == ""

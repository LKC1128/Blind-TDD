from datetime import datetime, timezone
import pytest
from solution import next_run, parse_cron


def test_parse_basic_and_sunday_normalization():
    p = parse_cron("*/15 9-17/2 1,15 1-3 5-7")
    assert p["minute"] == {0, 15, 30, 45}
    assert p["hour"] == {9, 11, 13, 15, 17}
    assert p["day_of_month"] == {1, 15}
    assert p["month"] == {1, 2, 3}
    assert p["day_of_week"] == {0, 5, 6}
    assert p["dom_wild"] is False
    assert p["dow_wild"] is False


def test_parse_wild_flags_are_literal_star_only():
    p1 = parse_cron("0 0 * * *")
    assert p1["dom_wild"] is True and p1["dow_wild"] is True
    p2 = parse_cron("0 0 */1 * 0-6")
    assert p2["dom_wild"] is False and p2["dow_wild"] is False
    assert p2["day_of_month"] == set(range(1, 32))
    assert p2["day_of_week"] == {0, 1, 2, 3, 4, 5, 6}


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "* * * *",
        "* * * * * *",
        "60 * * * *",
        "* 24 * * *",
        "* * 0 * *",
        "* * 32 * *",
        "* * * 0 *",
        "* * * 13 *",
        "* * * * 8",
        "*/0 * * * *",
        "*/-1 * * * *",
        "5/10 * * * *",
        "10-5 * * * *",
        "1,,2 * * * *",
        ",1 * * * *",
        "0 0 * JAN *",
        "0 0 * * MON",
        "+1 * * * *",
    ],
)
def test_parse_invalid_raises(bad):
    with pytest.raises(ValueError):
        parse_cron(bad)


def test_next_run_strictly_after_and_tz_preserved():
    tz = timezone.utc
    # Exact match at 10:00:00 -> must advance to 10:15:00
    assert next_run("*/15 * * * *", datetime(2026, 5, 1, 10, 0, 0, tzinfo=tz)) == datetime(
        2026, 5, 1, 10, 15, 0, tzinfo=tz
    )
    # Seconds > 0 at 10:00:30 -> next minute is 10:01:00
    assert next_run("* * * * *", datetime(2026, 5, 1, 10, 0, 30, tzinfo=tz)) == datetime(
        2026, 5, 1, 10, 1, 0, tzinfo=tz
    )


def test_next_run_vixie_dom_dow_or_semantics():
    # 2026-06-01 is Monday (dow=1). Expression: 15th of month OR Monday at 09:00.
    # Starting 2026-06-01 08:00 -> matches Monday 2026-06-01 09:00 (even though day != 15)
    assert next_run("0 9 15 * 1", datetime(2026, 6, 1, 8, 0)) == datetime(2026, 6, 1, 9, 0)
    # Starting 2026-06-09 (Tue) -> next match is Monday 2026-06-15 (both), try Wed 2026-06-10 with dom=12 OR Mon(1):
    # Should hit Friday 2026-06-12 (dom=12) before Monday 2026-06-15!
    assert next_run("0 9 12 * 1", datetime(2026, 6, 10, 0, 0)) == datetime(2026, 6, 12, 9, 0)


def test_next_run_sunday_as_7():
    # 2026-06-06 is Saturday -> Sunday is 2026-06-07
    assert next_run("30 8 * * 7", datetime(2026, 6, 6, 12, 0)) == datetime(2026, 6, 7, 8, 30)


def test_next_run_leap_year_and_century_skip():
    assert next_run("0 0 29 2 *", datetime(2024, 2, 29, 0, 0)) == datetime(2028, 2, 29, 0, 0)
    # 2100 is NOT a leap year; must jump 8 years to 2104-02-29!
    assert next_run("0 0 29 2 *", datetime(2096, 2, 29, 0, 0)) == datetime(2104, 2, 29, 0, 0)


def test_next_run_month_end_rollover():
    # 31st of month after Jan 31 -> skips Feb -> lands on Mar 31
    assert next_run("0 12 31 * *", datetime(2026, 1, 31, 12, 0)) == datetime(2026, 3, 31, 12, 0)


@pytest.mark.parametrize("impossible", ["0 0 31 2 *", "0 0 30 2 *", "0 0 31 4 *", "0 0 31 6,9,11 *"])
def test_next_run_impossible_dates_raise_fast(impossible):
    with pytest.raises(ValueError):
        next_run(impossible, datetime(2026, 1, 1, 0, 0))


def test_next_run_non_datetime_raises_type_error():
    with pytest.raises(TypeError):
        next_run("* * * * *", "2026-01-01")  # type: ignore[arg-type]

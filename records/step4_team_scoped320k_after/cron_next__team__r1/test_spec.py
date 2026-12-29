"""Comprehensive test suite for parse_cron and next_run per SPEC.md."""

from __future__ import annotations

from datetime import datetime, timezone, timedelta
import pytest

from solution import parse_cron, next_run


def test_parse_cron_basic():
    # Basic cron expression
    res = parse_cron("0 12 * * 1-5")
    assert res["minute"] == {0}
    assert res["hour"] == {12}
    assert res["day_of_month"] == set(range(1, 32))
    assert res["month"] == set(range(1, 13))
    assert res["day_of_week"] == {1, 2, 3, 4, 5}
    assert res["dom_wild"] is True
    assert res["dow_wild"] is False


def test_parse_cron_whitespace():
    # Leading and trailing whitespace allowed
    res = parse_cron("   15   3   */2   1,6,7   *   ")
    assert res["minute"] == {15}
    assert res["hour"] == {3}
    assert res["day_of_month"] == {1, 3, 5, 7, 9, 11, 13, 15, 17, 19, 21, 23, 25, 27, 29, 31}
    assert res["month"] == {1, 6, 7}
    assert res["day_of_week"] == {1, 6, 0}  # 7 normalized to 0
    assert res["dom_wild"] is False
    assert res["dow_wild"] is True


def test_parse_cron_dow_normalization():
    res = parse_cron("* * * * 0,7")
    assert res["day_of_week"] == {0}
    assert res["dow_wild"] is False


def test_parse_cron_syntax_elements():
    # Testing single, range, step, range with step, wildcard
    res = parse_cron("0-10/3 5,10-12 */10 1-3 0-7")
    assert res["minute"] == {0, 3, 6, 9}
    assert res["hour"] == {5, 10, 11, 12}
    assert res["day_of_month"] == {1, 11, 21, 31}
    assert res["month"] == {1, 2, 3}
    assert res["day_of_week"] == {0, 1, 2, 3, 4, 5, 6}
    assert res["dom_wild"] is False
    assert res["dow_wild"] is False


def test_parse_cron_invalid_field_counts():
    with pytest.raises(ValueError):
        parse_cron("* * * *")
    with pytest.raises(ValueError):
        parse_cron("* * * * * *")
    with pytest.raises(ValueError):
        parse_cron("")
    with pytest.raises(ValueError):
        parse_cron("   ")


def test_parse_cron_out_of_bounds():
    # Minute 0..59
    with pytest.raises(ValueError):
        parse_cron("-1 * * * *")
    with pytest.raises(ValueError):
        parse_cron("60 * * * *")

    # Hour 0..23
    with pytest.raises(ValueError):
        parse_cron("* 24 * * *")

    # Day of month 1..31
    with pytest.raises(ValueError):
        parse_cron("* * 0 * *")
    with pytest.raises(ValueError):
        parse_cron("* * 32 * *")

    # Month 1..12
    with pytest.raises(ValueError):
        parse_cron("* * * 0 *")
    with pytest.raises(ValueError):
        parse_cron("* * * 13 *")

    # Day of week 0..7
    with pytest.raises(ValueError):
        parse_cron("* * * * -1")
    with pytest.raises(ValueError):
        parse_cron("* * * * 8")


def test_parse_cron_invalid_syntax():
    # Named months/days
    with pytest.raises(ValueError):
        parse_cron("* * * JAN *")
    with pytest.raises(ValueError):
        parse_cron("* * * * MON")

    # Step must be positive integer >= 1
    with pytest.raises(ValueError):
        parse_cron("*/0 * * * *")
    with pytest.raises(ValueError):
        parse_cron("*/-2 * * * *")
    with pytest.raises(ValueError):
        parse_cron("*/abc * * * *")

    # Single-value step like 5/10 (without - or *)
    with pytest.raises(ValueError):
        parse_cron("5/2 * * * *")

    # Reversed ranges
    with pytest.raises(ValueError):
        parse_cron("10-5 * * * *")
    with pytest.raises(ValueError):
        parse_cron("* * * * 6-0")  # 6-0 is reversed (since 0 is Sunday=7 or 0, but range is syntax-checked)
    with pytest.raises(ValueError):
        parse_cron("* * * * 7-1")  # 7 normalizes to 0, but string is 7-1 -> 0-1, wait, does 7-1 parse as 0-1 or is 7-1 literal? Wait, 7-1 -> 7 to 1, since 7>1 it's reversed.

    # Non-integer tokens, signs (+1, -1), empty items
    with pytest.raises(ValueError):
        parse_cron("+1 * * * *")
    with pytest.raises(ValueError):
        parse_cron("1,,2 * * * *")
    with pytest.raises(ValueError):
        parse_cron(",1 * * * *")
    with pytest.raises(ValueError):
        parse_cron("1, * * * *")
    with pytest.raises(ValueError):
        parse_cron("abc * * * *")
    with pytest.raises(ValueError):
        parse_cron("1.5 * * * *")


def test_parse_cron_dom_dow_wild_flags():
    # Exact "*" vs "*/1" vs range
    r1 = parse_cron("* * * * *")
    assert r1["dom_wild"] is True
    assert r1["dow_wild"] is True

    r2 = parse_cron("* * */1 * */1")
    assert r2["dom_wild"] is False
    assert r2["dow_wild"] is False

    r3 = parse_cron("* * 1-31 * 0-6")
    assert r3["dom_wild"] is False
    assert r3["dow_wild"] is False


def test_next_run_basic():
    # Every minute at hour 12
    # Expression: 0 12 * * *
    after = datetime(2023, 1, 1, 11, 30, 45)
    nxt = next_run("0 12 * * *", after)
    assert nxt == datetime(2023, 1, 1, 12, 0)


def test_next_run_type_error():
    with pytest.raises(TypeError):
        next_run("0 12 * * *", "2023-01-01 11:30:00")  # type: ignore


def test_next_run_tzinfo_preservation():
    tz = timezone(timedelta(hours=2))
    after = datetime(2023, 6, 15, 10, 0, 0, tzinfo=tz)
    nxt = next_run("30 14 * * *", after)
    assert nxt.tzinfo == tz
    assert nxt == datetime(2023, 6, 15, 14, 30, tzinfo=tz)


def test_next_run_dom_dow_combination_rules():
    # Rule 1: Both dom_wild and dow_wild are False -> match if dt.day in day_of_month OR cron_dow in day_of_week
    # E.g. day 15 OR Monday (dow=1)
    # Let's test with specific dates
    expr = "0 0 15 * 1"
    # 2023-01-15 is Sunday (dow=0). 15 is in day_of_month (15), so it matches!
    after = datetime(2023, 1, 14, 0, 0)
    nxt = next_run(expr, after)
    assert nxt == datetime(2023, 1, 15, 0, 0)

    # Rule 2: dom_wild=True, dow_wild=False -> match iff cron_dow in day_of_week
    expr_dow = "0 0 * * 1"  # Every Monday
    after = datetime(2023, 1, 1, 0, 0)  # Sunday Jan 1, 2023
    nxt = next_run(expr_dow, after)
    assert nxt == datetime(2023, 1, 2, 0, 0)  # Monday Jan 2, 2023

    # Rule 3: dom_wild=False, dow_wild=True -> match iff dt.day in day_of_month
    expr_dom = "0 0 10 * *"  # 10th of every month
    after = datetime(2023, 1, 1, 0, 0)
    nxt = next_run(expr_dom, after)
    assert nxt == datetime(2023, 1, 10, 0, 0)


def test_next_run_leap_years():
    # 2024 is leap year. Feb 29 exists.
    expr = "0 0 29 2 *"
    after = datetime(2023, 1, 1, 0, 0)
    nxt = next_run(expr, after)
    assert nxt == datetime(2024, 2, 29, 0, 0)

    # 2100 is NOT a leap year. 0 0 29 2 * after 2096-02-29 should skip 2100 and land on 2104-02-29.
    after_2096 = datetime(2096, 2, 29, 0, 0)
    nxt_2104 = next_run(expr, after_2096)
    assert nxt_2104 == datetime(2104, 2, 29, 0, 0)


def test_next_run_impossible_dates_raises_value_error():
    # February 31 or February 30 never exist
    with pytest.raises(ValueError):
        next_run("0 0 31 2 *", datetime(2023, 1, 1, 0, 0))
    with pytest.raises(ValueError):
        next_run("0 0 30 2 *", datetime(2023, 1, 1, 0, 0))
    with pytest.raises(ValueError):
        next_run("0 0 31 4 *", datetime(2023, 1, 1, 0, 0))

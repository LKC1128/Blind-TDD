"""Comprehensive pytest test suite for cron_next per SPEC.md."""

from datetime import datetime, timezone, timedelta
import pytest

from solution import parse_cron, next_run


@pytest.mark.parametrize(
    "expr, expected_dict",
    [
        (
            "* * * * *",
            {
                "minute": set(range(60)),
                "hour": set(range(24)),
                "day_of_month": set(range(1, 32)),
                "month": set(range(1, 13)),
                "day_of_week": set(range(7)),
                "dom_wild": True,
                "dow_wild": True,
            },
        ),
        (
            "0 12 1,15 1-6 0-7",
            {
                "minute": {0},
                "hour": {12},
                "day_of_month": {1, 15},
                "month": {1, 2, 3, 4, 5, 6},
                "day_of_week": {0, 1, 2, 3, 4, 5, 6},  # 7 normalized to 0
                "dom_wild": False,
                "dow_wild": False,
            },
        ),
        (
            "*/15 0-23/2 * * 1-5/2",
            {
                "minute": {0, 15, 30, 45},
                "hour": {0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22},
                "day_of_month": set(range(1, 32)),
                "month": set(range(1, 13)),
                "day_of_week": {1, 3, 5},
                "dom_wild": True,
                "dow_wild": False,
            },
        ),
        (
            "5-7 * * * 5-7",
            {
                "minute": {5, 6, 7},
                "hour": set(range(24)),
                "day_of_month": set(range(1, 32)),
                "month": set(range(1, 13)),
                "day_of_week": {5, 6, 0},  # 7 normalized to 0
                "dom_wild": True,
                "dow_wild": False,  # "5-7" is not literally "*"
            },
        ),
    ],
)
def test_parse_cron_valid(expr, expected_dict):
    res = parse_cron(expr)
    assert res == expected_dict
    assert isinstance(res["minute"], set)
    assert isinstance(res["hour"], set)
    assert isinstance(res["day_of_month"], set)
    assert isinstance(res["month"], set)
    assert isinstance(res["day_of_week"], set)
    assert isinstance(res["dom_wild"], bool)
    assert isinstance(res["dow_wild"], bool)


@pytest.mark.parametrize(
    "expr",
    [
        "",
        "   ",
        "* * * *",
        "* * * * * *",
        "60 * * * *",
        "-1 * * * *",
        "* 24 * * *",
        "* * 0 * *",
        "* * 32 * *",
        "* * * 0 *",
        "* * * 13 *",
        "* * * * -1",
        "* * * * 8",
        "JAN * * * *",
        "* * * * MON",
        "*/0 * * * *",
        "*/-2 * * * *",
        "5/10 * * * *",
        "10-5 * * * *",
        "6-0 * * * *",
        "1,,2 * * * *",
        ",1 * * * *",
        "1, * * * *",
        "1-5-2 * * * *",
        "abc * * * *",
        "1+1 * * * *",
        "-1 * * * *",
    ],
)
def test_parse_cron_invalid(expr):
    with pytest.raises(ValueError):
        parse_cron(expr)


@pytest.mark.parametrize(
    "expr, after, expected",
    [
        (
            "*/15 * * * *",
            datetime(2023, 1, 1, 12, 0, 0),
            datetime(2023, 1, 1, 12, 15, 0),
        ),
        (
            "0 0 29 2 *",
            datetime(2020, 1, 1, 0, 0, 0),
            datetime(2024, 2, 29, 0, 0, 0),
        ),
        (
            "0 0 29 2 *",
            datetime(2021, 1, 1, 0, 0, 0),
            datetime(2024, 2, 29, 0, 0, 0),
        ),
        (
            "* * * * *",
            datetime(2023, 1, 1, 12, 0, 0, tzinfo=timezone.utc),
            datetime(2023, 1, 1, 12, 0, 1, tzinfo=timezone.utc),
        ),
    ],
)
def test_next_run_valid(expr, after, expected):
    res = next_run(expr, after=after)
    assert res == expected
    if after.tzinfo is not None:
        assert res.tzinfo == after.tzinfo


def test_next_run_impossible_dates():
    # February 30th is impossible, should skip to March or next valid date
    # E.g. day_of_month = 30 in February
    res = next_run("0 0 30 2 *", after=datetime(2023, 1, 1))
    assert res.month != 2 or res.day != 30


def test_next_run_dom_dow_rules():
    # Cron behavior with both dom and dow specified (Union vs Intersection per standard/SPEC)
    # SPEC.md: "If both day_of_month and day_of_week are restricted (i.e. neither is wildcard), a day matches if EITHER day_of_month OR day_of_week matches."
    res = next_run("0 0 1 1 5", after=datetime(2023, 1, 1))
    # Jan 1 2023 was Sunday (dow 0), dom 1. If union, Jan 1 matches.
    assert res == datetime(2023, 1, 1, 0, 0, 0)


def test_next_run_type_error():
    with pytest.raises(TypeError):
        next_run("* * * * *", after="2023-01-01")

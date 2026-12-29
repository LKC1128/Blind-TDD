"""Implement 5-field Vixie Cron parser and next_run per SPEC.md."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any


def parse_cron(expr: str) -> dict[str, Any]:
    if not isinstance(expr, str):
        raise ValueError("Cron expression must be a string")
    fields = expr.split()
    if len(fields) != 5:
        raise ValueError(f"Expected 5 fields, got {len(fields)}")

    min_max_bounds = [
        (0, 59),  # minute
        (0, 23),  # hour
        (1, 31),  # day_of_month
        (1, 12),  # month
        (0, 7),   # day_of_week
    ]

    parsed_sets: list[set[int]] = []
    
    dom_wild = (fields[2] == "*")
    dow_wild = (fields[4] == "*")

    for i, field in enumerate(fields):
        f_min, f_max = min_max_bounds[i]
        values = set()
        items = field.split(",")
        if any(not item for item in items):
            raise ValueError("Empty item in cron field")

        for item in items:
            step = 1
            if "/" in item:
                parts = item.split("/")
                if len(parts) != 2:
                    raise ValueError(f"Invalid step syntax in '{item}'")
                base, step_str = parts
                if not step_str.isdigit():
                    raise ValueError(f"Invalid step value '{step_str}'")
                step = int(step_str)
                if step < 1:
                    raise ValueError(f"Step must be positive, got {step}")
            else:
                base = item

            if base == "*":
                if "/" in item and base == "*":
                    # */step
                    start, end = f_min, f_max
                else:
                    start, end = f_min, f_max
                for v in range(start, end + 1, step):
                    values.add(v)
            elif "-" in base:
                # A-B or A-B/step
                # Check single-value step restriction: e.g. "5/2" without - or * is invalid.
                # If "/" was in item, base has no "/", so base is A-B.
                range_parts = base.split("-")
                if len(range_parts) != 2:
                    raise ValueError(f"Invalid range in '{base}'")
                a_str, b_str = range_parts
                if not (a_str.isdigit() and b_str.isdigit()):
                    raise ValueError(f"Non-integer in range '{base}'")
                if a_str.startswith("+") or b_str.startswith("+"):
                    raise ValueError("Signs not allowed")
                a, b = int(a_str), int(b_str)
                if not (f_min <= a <= f_max and f_min <= b <= f_max):
                    raise ValueError(f"Out of bounds in range '{base}'")
                if a > b:
                    raise ValueError(f"Reversed range '{base}'")
                for v in range(a, b + 1, step):
                    values.add(v)
            else:
                # single value or single-value with step (which is invalid if step != 1 or if / was present)
                if "/" in item:
                    # Single-value step like 5/10 without - or *
                    raise ValueError(f"Single-value step '{item}' is invalid")
                if not base.isdigit() or base.startswith("+"):
                    raise ValueError(f"Invalid token '{base}'")
                v = int(base)
                if not (f_min <= v <= f_max):
                    raise ValueError(f"Value {v} out of bounds [{f_min}, {f_max}]")
                values.add(v)

        if i == 4:
            # Normalize 7 to 0 for day_of_week
            normalized = set()
            for v in values:
                if v == 7:
                    normalized.add(0)
                else:
                    normalized.add(v)
            parsed_sets.append(normalized)
        else:
            parsed_sets.append(values)

    return {
        "minute": parsed_sets[0],
        "hour": parsed_sets[1],
        "day_of_month": parsed_sets[2],
        "month": parsed_sets[3],
        "day_of_week": parsed_sets[4],
        "dom_wild": dom_wild,
        "dow_wild": dow_wild,
    }


def next_run(expr: str, after: datetime) -> datetime:
    if not isinstance(after, datetime):
        raise TypeError("after must be a datetime instance")

    cron = parse_cron(expr)
    minutes = cron["minute"]
    hours = cron["hour"]
    doms = cron["day_of_month"]
    months = cron["month"]
    dows = cron["day_of_week"]
    dom_wild = cron["dom_wild"]
    dow_wild = cron["dow_wild"]

    # Start search at after.replace(second=0, microsecond=0) + timedelta(minutes=1)
    current = after.replace(second=0, microsecond=0) + timedelta(minutes=1)

    max_limit_date = after + timedelta(days=366 * 8 + 3)

    while current <= max_limit_date:
        # Check month
        if current.month not in months:
            # Advance to first day of next month at 00:00
            if current.month == 12:
                current = datetime(current.year + 1, 1, 1, 0, 0, tzinfo=current.tzinfo)
            else:
                current = datetime(current.year, current.month + 1, 1, 0, 0, tzinfo=current.tzinfo)
            continue

        # Check day / DOM / DOW matching rule
        # Vixie Cron rule:
        # If both dom_wild and dow_wild are False: match if dt.day in doms OR cron_dow in dows
        # If dom_wild is True and dow_wild is False: match iff cron_dow in dows
        # If dom_wild is False and dow_wild is True: match iff dt.day in doms
        # If both are True: every calendar date matches.
        
        cron_dow = (current.weekday() + 1) % 7
        dt_day = current.day

        matched_day = False
        if dom_wild and dow_wild:
            matched_day = True
        elif dom_wild and not dow_wild:
            matched_day = (cron_dow in dows)
        elif not dom_wild and dow_wild:
            matched_day = (dt_day in doms)
        else:
            matched_day = (dt_day in doms) or (cron_dow in dows)

        if not matched_day:
            # Advance to next day 00:00
            current = datetime(current.year, current.month, current.day, 0, 0, tzinfo=current.tzinfo) + timedelta(days=1)
            continue

        # Check hour
        if current.hour not in hours:
            # Advance to next hour 00 minutes
            current = current.replace(minute=0) + timedelta(hours=1)
            # If hour overflowed to next day, continue loop or handle
            continue

        # Check minute
        if current.minute not in minutes:
            # Advance to next minute
            current = current + timedelta(minutes=1)
            continue

        return current

    raise ValueError("No matching date found within 8 years")

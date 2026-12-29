"""Implement 5-field Vixie Cron parser and next_run per SPEC.md."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

FIELD_LIMITS = {
    "minute": (0, 59),
    "hour": (0, 23),
    "day_of_month": (1, 31),
    "month": (1, 12),
    "day_of_week": (0, 7),
}


def parse_cron(expr: str) -> dict[str, Any]:
    if not isinstance(expr, str):
        raise ValueError("Expression must be a string")
    fields = expr.strip().split()
    if len(fields) != 5:
        raise ValueError(f"Expected 5 fields, got {len(fields)}")

    field_names = ["minute", "hour", "day_of_month", "month", "day_of_week"]
    parsed = {}

    for name, raw_val in zip(field_names, fields):
        min_v, max_v = FIELD_LIMITS[name]
        values = set()
        
        # Check for empty items in comma separation
        if not raw_val or ",," in raw_val or raw_val.startswith(",") or raw_val.endswith(","):
            raise ValueError(f"Invalid comma usage in field {name}: {raw_val}")

        parts = raw_val.split(",")
        for part in parts:
            if not part:
                raise ValueError(f"Empty part in field {name}")
            
            # Check for invalid steps like 5/10 (without - or *)
            if "/" in part:
                subparts = part.split("/")
                if len(subparts) != 2:
                    raise ValueError(f"Invalid step syntax in {part}")
                base, step_str = subparts
                if not base or not step_str:
                    raise ValueError(f"Invalid step syntax in {part}")
                try:
                    step = int(step_str)
                except ValueError:
                    raise ValueError(f"Invalid step value: {step_str}")
                if step < 1 or str(step) != step_str.strip(): # check signs/decimals
                    raise ValueError(f"Step must be positive integer >= 1: {step_str}")

                if base == "*":
                    start, end = min_v, max_v
                elif "-" in base:
                    range_parts = base.split("-")
                    if len(range_parts) != 2:
                        raise ValueError(f"Invalid range in {base}")
                    try:
                        start = int(range_parts[0])
                        end = int(range_parts[1])
                    except ValueError:
                        raise ValueError(f"Invalid range integers in {base}")
                    if not (min_v <= start <= end <= max_v):
                        raise ValueError(f"Range out of bounds or reversed: {base}")
                else:
                    raise ValueError(f"Single value step without range or * is invalid: {part}")

                for v in range(start, end + 1, step):
                    if name == "day_of_week" and v == 7:
                        values.add(0)
                    else:
                        values.add(v)
            elif "-" in part:
                range_parts = part.split("-")
                if len(range_parts) != 2:
                    raise ValueError(f"Invalid range syntax: {part}")
                try:
                    start = int(range_parts[0])
                    end = int(range_parts[1])
                except ValueError:
                    raise ValueError(f"Invalid range integers: {part}")
                if not (min_v <= start <= end <= max_v):
                    raise ValueError(f"Range out of bounds or reversed: {part}")
                for v in range(start, end + 1):
                    if name == "day_of_week" and v == 7:
                        values.add(0)
                    else:
                        values.add(v)
            elif part == "*":
                for v in range(min_v, max_v + 1):
                    if name == "day_of_week" and v == 7:
                        values.add(0)
                    else:
                        values.add(v)
            else:
                try:
                    v = int(part)
                except ValueError:
                    raise ValueError(f"Invalid integer token: {part}")
                # Ensure no leading sign or invalid formatting like +1 or 01 if strictly needed, but int() handles +1. Wait, spec says: "Any non-integer token, sign (+1, -1), or out-of-bounds value raises ValueError"
                # Let's check string representation of int for signs or spaces.
                if part.startswith("+") or part.startswith("-"):
                    raise ValueError(f"Signs are not allowed: {part}")
                if not (min_v <= v <= max_v):
                    raise ValueError(f"Value out of bounds for {name}: {v}")
                if name == "day_of_week" and v == 7:
                    values.add(0)
                else:
                    values.add(v)

        parsed[name] = values

    parsed["dom_wild"] = (fields[2] == "*")
    parsed["dow_wild"] = (fields[4] == "*")
    return parsed


def next_run(expr: str, after: datetime) -> datetime:
    if not isinstance(after, datetime):
        raise TypeError("after must be a datetime instance")

    cron = parse_cron(expr)
    
    # Start search at after.replace(second=0, microsecond=0) + timedelta(minutes=1)
    current = after.replace(second=0, microsecond=0) + timedelta(minutes=1)
    
    limit_date = current + timedelta(days=366 * 8 + 3) # ~8 years limit

    minutes = sorted(cron["minute"])
    hours = sorted(cron["hour"])
    days_of_month = cron["day_of_month"]
    months = sorted(cron["month"])
    dow_set = cron["day_of_week"]
    dom_wild = cron["dom_wild"]
    dow_wild = cron["dow_wild"]

    # Quick check if months or days are empty or impossible
    if not months or not minutes or not hours:
        raise ValueError("No matching run time possible")

    # If both DOM and DOW are restrictive, check if any DOM/DOW can ever match in general
    # But more importantly, if month is impossible or empty, or if 8-year check triggers.
    # Let's check specific impossible checks or handle search efficiently.

    # Optimization/Correctness for 8-year limit or impossible dates like Feb 31:
    # If after year exceeds limit_date year or delta > 8 years, raise ValueError.
    
    while current <= limit_date:
        # Check month
        if current.month not in months:
            # Advance to first day of next month
            if current.month == 12:
                current = datetime(current.year + 1, 1, 1, 0, 0, tzinfo=current.tzinfo)
            else:
                current = datetime(current.year, current.month + 1, 1, 0, 0, tzinfo=current.tzinfo)
            continue

        # Check day of month and day of week matching rule
        # Vixie Cron rule:
        # If both dom_wild and dow_wild are False: match if dt.day in day_of_month OR cron_dow in day_of_week
        # If dom_wild is True and dow_wild is False: match if cron_dow in day_of_week
        # If dom_wild is False and dow_wild is True: match if dt.day in day_of_month
        # If both are True: every calendar date matches.
        
        cron_dow = (current.weekday() + 1) % 7
        dom = current.day
        
        matched_date = False
        if not dom_wild and not dow_wild:
            matched_date = (dom in days_of_month) or (cron_dow in dow_set)
        elif dom_wild and not dow_wild:
            matched_date = (cron_dow in dow_set)
        elif not dom_wild and dow_wild:
            matched_date = (dom in days_of_month)
        else:
            matched_date = True

        if not matched_date:
            # Advance by 1 day
            current = datetime(current.year, current.month, current.day, 0, 0, tzinfo=current.tzinfo) + timedelta(days=1)
            continue

        # Check hour
        if current.hour not in hours:
            # Find next valid hour
            valid_hours = [h for h in hours if h >= current.hour]
            if valid_hours:
                next_h = valid_hours[0]
                current = datetime(current.year, current.month, current.day, next_h, 0, tzinfo=current.tzinfo)
            else:
                # Advance to next day
                current = datetime(current.year, current.month, current.day, 0, 0, tzinfo=current.tzinfo) + timedelta(days=1)
            continue

        # Check minute
        if current.minute not in minutes:
            valid_mins = [m for m in minutes if m >= current.minute]
            if valid_mins:
                next_m = valid_mins[0]
                current = datetime(current.year, current.month, current.day, current.hour, next_m, tzinfo=current.tzinfo)
            else:
                # Advance to next hour
                current = datetime(current.year, current.month, current.day, current.hour, 0, tzinfo=current.tzinfo) + timedelta(hours=1)
            continue

        # If we reached here, current matches all criteria!
        if current > after:
            return current

        # Otherwise advance by 1 minute
        current += timedelta(minutes=1)

    raise ValueError("No matching datetime found within 8 years")

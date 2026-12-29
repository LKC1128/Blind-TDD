"""Implement 5-field Vixie Cron parser and next_run per SPEC.md."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
import calendar


FIELD_BOUNDS = {
    "minute": (0, 59),
    "hour": (0, 23),
    "day_of_month": (1, 31),
    "month": (1, 12),
    "day_of_week": (0, 7),
}


def parse_cron(expr: str) -> dict[str, Any]:
    if not isinstance(expr, str):
        raise ValueError("cron expression must be a string")
    fields = expr.strip().split()
    if len(fields) != 5:
        raise ValueError(f"cron expression must have 5 fields, got {len(fields)}")

    field_names = ["minute", "hour", "day_of_month", "month", "day_of_week"]
    parsed = {}
    
    for name, raw_val in zip(field_names, fields):
        min_v, max_v = FIELD_BOUNDS[name]
        values = set()
        
        # Check comma separation and empty items
        if "," in raw_val:
            items = raw_val.split(",")
            for item in items:
                if not item:
                    raise ValueError(f"empty item in cron field '{raw_val}'")
                values.update(_parse_single_item(item, min_v, max_v, name))
        else:
            if not raw_val:
                raise ValueError("empty cron field")
            values.update(_parse_single_item(raw_val, min_v, max_v, name))
            
        if name == "day_of_week":
            # Normalize 7 to 0
            normalized = set()
            for v in values:
                if v == 7:
                    normalized.add(0)
                else:
                    normalized.add(v)
            parsed[name] = normalized
        else:
            parsed[name] = values

    parsed["dom_wild"] = (fields[2] == "*")
    parsed["dow_wild"] = (fields[4] == "*")
    return parsed


def _parse_integer(token: str) -> int:
    # Must be non-negative integer representation without leading signs or spaces
    if not token.isdigit():
        raise ValueError(f"invalid integer token '{token}'")
    # Check for leading signs like + or - or leading zeros that might hide things, though standard isigits handles most.
    # Note: '0' is allowed, '01' is digits but is it allowed? Standard cron allows leading zeros, but let's be careful. Python's int() handles it.
    try:
        val = int(token)
    except ValueError:
        raise ValueError(f"invalid integer token '{token}'")
    return val


def _parse_single_item(item: str, min_v: int, max_v: int, field_name: str) -> set[int]:
    # item could be:
    # *, */step, N, A-B, A-B/step
    # Check for step
    step = 1
    if "/" in item:
        parts = item.split("/")
        if len(parts) != 2:
            raise ValueError(f"invalid step syntax in '{item}'")
        left, step_str = parts
        if not step_str.isdigit():
            raise ValueError(f"invalid step value '{step_str}'")
        step = int(step_str)
        if step < 1:
            raise ValueError(f"step must be positive, got {step}")
        item = left
    else:
        # Check if single value has a slash without step or similar handled by split
        pass

    # Now item can be *, N, A-B
    if item == "*":
        if "/" in item and not step: # handled above
            pass
        # if item was just '5/10', left is '5', which is not '*' or 'A-B' or range.
        # Wait! The spec says: "Single-value step like 5/10 (without - or *) is invalid and must raise ValueError."
        # If item was '5/10', left is '5'. Was it a single value? 
        # Yes, if item before '/' was not '*' and not containing '-', it's a single-value step!
        # Let's check how we parsed it: if '/' was present, we split into left and step_str. 
        # If left is a single number (not '*' and no '-'), then it's a single-value step!
        pass

    # Let's write a precise parser for item:
    if "/" in item:
        # already split, but let's do clean parsing:
        pass

    # Let's re-structure:
    # Handle optional step first by splitting on '/'
    if "/" in item:
        parts = item.split("/")
        if len(parts) != 2 or not parts[0] or not parts[1]:
            raise ValueError(f"invalid syntax in '{item}'")
        base = parts[0]
        step_str = parts[1]
        if not step_str.isdigit():
            raise ValueError(f"invalid step integer '{step_str}'")
        step = int(step_str)
        if step < 1:
            raise ValueError(f"step must be >= 1, got {step}")
    else:
        base = item

    # Now base can be '*', N, or A-B
    if base == "*":
        start = min_v
        end = max_v
    elif "-" in base:
        range_parts = base.split("-")
        if len(range_parts) != 2 or not range_parts[0] or not range_parts[1]:
            raise ValueError(f"invalid range in '{base}'")
        if not range_parts[0].isdigit() or not range_parts[1].isdigit():
            raise ValueError(f"invalid range tokens in '{base}'")
        start = int(range_parts[0])
        end = int(range_parts[1])
        if start > end:
            raise ValueError(f"reversed range '{base}'")
        if not (min_v <= start <= max_v and min_v <= end <= max_v):
            raise ValueError(f"range out of bounds '{base}' for field {field_name}")
    else:
        # Single value N
        # Wait, if '/' was present in the original item (e.g. '5/10'), then base is '5'. 
        # Spec: "Single-value step like 5/10 (without - or *) is invalid and must raise ValueError."
        if "/" in item:
            raise ValueError(f"single-value step '{item}' is invalid")
        if not base.isdigit():
            raise ValueError(f"invalid token '{base}'")
        val = int(base)
        if not (min_v <= val <= max_v):
            raise ValueError(f"value {val} out of bounds for field {field_name}")
        return {val}

    if base == "*":
        if not (min_v <= start <= max_v and min_v <= end <= max_v):
            pass # always true for min_v, max_v

    return set(range(start, end + 1, step))


def next_run(expr: str, after: datetime) -> datetime:
    if not isinstance(after, datetime):
        raise TypeError(f"after must be a datetime, got {type(after)}")

    cron = parse_cron(expr)
    
    # Search starts at after.replace(second=0, microsecond=0) + timedelta(minutes=1)
    current = after.replace(second=0, microsecond=0) + timedelta(minutes=1)
    
    # 8-year limit check. Max search range: 8 years from after.
    # Spec: "If no matching date exists within 8 years of after ..., MUST raise ValueError quickly"
    # Let's define max limit: after + 8 years (or current + 8 years).
    max_limit = after.replace(microsecond=0) + timedelta(days=366 * 8)

    minutes = cron["minute"]
    hours = cron["hour"]
    doms = cron["day_of_month"]
    months = cron["month"]
    dows = cron["day_of_week"]
    dom_wild = cron["dom_wild"]
    dow_wild = cron["dow_wild"]

    # Optimization: if month is not matching, jump months. If day not matching, jump days, etc.
    # Since years can be up to 8 years, we should iterate efficiently.
    
    while current <= max_limit:
        # Check month
        if current.month not in months:
            # Jump to the first day of next month (or next matching month)
            # Find next month in months that is >= current.month in current year or next year
            current = _next_month(current, months)
            if current is None or current > max_limit:
                break
            continue

        # Check day of month and day of week according to Vixie Cron rules
        if not _match_date(current, doms, months, dows, dom_wild, dow_wild):
            # Advance to next day 00:00
            current = (current + timedelta(days=1)).replace(hour=0, minute=0)
            continue

        # Check hour
        if current.hour not in hours:
            # Find next hour in hours
            next_h = _next_in_set(current.hour, hours)
            if next_h is not None and next_h > current.hour:
                current = current.replace(hour=next_h, minute=min(minutes))
            else:
                # Advance to next day 00:00
                current = (current + timedelta(days=1)).replace(hour=0, minute=0)
            continue

        # Check minute
        if current.minute not in minutes:
            next_m = _next_in_set(current.minute, minutes)
            if next_m is not None and next_m > current.minute:
                current = current.replace(minute=next_m)
            else:
                # Advance to next hour min(minutes)
                current = current + timedelta(hours=1)
                current = current.replace(minute=min(minutes))
            continue

        # All fields match!
        return current

    raise ValueError("No matching datetime found within 8 years")


def _next_in_set(val: int, s: set[int]) -> int | None:
    sorted_s = sorted(s)
    for x in sorted_s:
        if x > val:
            return x
    return None


def _next_month(dt: datetime, months: set[int]) -> datetime | None:
    # Find next month >= dt.month in current year or subsequent years (up to 8 years)
    year = dt.year
    month = dt.month
    
    sorted_months = sorted(months)
    
    # Try current year starting from current month + 1
    for m in sorted_months:
        if m >= month:
            # Check if this month exists / is valid in this year
            try:
                candidate = dt.replace(year=year, month=m, day=1, hour=0, minute=0, second=0, microsecond=0)
                if candidate >= dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0):
                    return candidate
            except ValueError:
                pass

    # Try subsequent years
    for y in range(year + 1, year + 10):
        for m in sorted_months:
            try:
                candidate = dt.replace(year=y, month=m, day=1, hour=0, minute=0, second=0, microsecond=0)
                return candidate
            except ValueError:
                pass
    return None


def _match_date(dt: datetime, doms: set[int], months: set[int], dows: set[int], dom_wild: bool, dow_wild: bool) -> bool:
    # Vixie Cron DOM / DOW matching rule:
    # - Let Python's dt.weekday() be 0=Mon..6=Sun; convert to cron DOW via (dt.weekday() + 1) % 7 (0=Sun, 1=Mon, ..., 6=Sat).
    # - If both dom_wild is False and dow_wild is False: the date matches if dt.day in day_of_month OR cron_dow in day_of_week.
    # - If dom_wild is True and dow_wild is False: the date matches iff cron_dow in day_of_week.
    # - If dom_wild is False and dow_wild is True: the date matches iff dt.day in day_of_month.
    # - If both are True: every calendar date matches.

    cron_dow = (dt.weekday() + 1) % 7
    dt_day = dt.day

    if dom_wild and dow_wild:
        return True
    elif not dom_wild and not dow_wild:
        return (dt_day in doms) or (cron_dow in dows)
    elif dom_wild and not dow_wild:
        return cron_dow in dows
    else: # not dom_wild and dow_wild
        return dt_day in doms

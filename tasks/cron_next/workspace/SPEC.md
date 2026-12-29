# Specification: `cron_next`

Implement a pure-Python (stdlib only) 5-field Vixie Cron expression parser and
next-trigger calculator in `solution.py`.

## Public API (in `solution.py`)

### 1. `parse_cron(expr: str) -> dict[str, Any]`
Parse a 5-field cron expression: `minute hour day_of_month month day_of_week`.
- Must be a `str` with exactly 5 whitespace-separated fields (leading/trailing whitespace is allowed). Otherwise raise `ValueError`.
- Allowed integer bounds for each field:
  - `minute`: `0..59`
  - `hour`: `0..23`
  - `day_of_month`: `1..31`
  - `month`: `1..12`
  - `day_of_week`: `0..7`, where **both `0` and `7` represent Sunday**, `1` is Monday, ..., `6` is Saturday. Normalize `7` to `0` in the parsed set (so stored `day_of_week` values are in `0..6`).
- Syntax per field (comma-separated items, no empty items like `1,,2` or `,1`):
  - `*`: all values in `[min, max]`.
  - `*/step`: values `min, min+step, ... <= max`.
  - `N`: single non-negative integer within `[min, max]`.
  - `A-B`: inclusive range from `A` to `B` (`min <= A <= B <= max`).
  - `A-B/step`: values `A, A+step, ... <= B` (`min <= A <= B <= max`).
  - **Strict validation rules** (all violations must raise `ValueError`):
    - No named months/days (e.g. `JAN`, `MON` are invalid).
    - `step` must be a positive integer (`>= 1`). `0` or negative steps raise `ValueError`.
    - Single-value step like `5/10` (without `-` or `*`) is **invalid** and must raise `ValueError`.
    - Reversed range `A > B` (e.g. `10-5` or `6-0`) raises `ValueError`. Note: `5-7` in `day_of_week` IS valid (Friday, Saturday, Sunday -> `{5, 6, 0}` after normalizing `7` to `0`).
    - Any non-integer token, sign (`+1`, `-1`), or out-of-bounds value raises `ValueError`.
- Return a dict with keys:
  - `"minute"`: `set[int]`
  - `"hour"`: `set[int]`
  - `"day_of_month"`: `set[int]`
  - `"month"`: `set[int]`
  - `"day_of_week"`: `set[int]` (values in `0..6`, `0` = Sunday)
  - `"dom_wild"`: `bool` — `True` iff the raw `day_of_month` field string is literally `"*"` (NOTE: `"*/1"` or `"1-31"` is `False`!).
  - `"dow_wild"`: `bool` — `True` iff the raw `day_of_week` field string is literally `"*"` (NOTE: `"*/1"` or `"0-6"` is `False`!).

### 2. `next_run(expr: str, after: datetime) -> datetime`
Return the earliest `datetime` **strictly greater than** `after` (with `second=0, microsecond=0`, preserving `after.tzinfo`) that matches `expr`.
- Search starts at `after.replace(second=0, microsecond=0) + timedelta(minutes=1)`.
- **Vixie Cron DOM / DOW matching rule**:
  - Let Python's `dt.weekday()` be `0=Mon..6=Sun`; convert to cron DOW via `(dt.weekday() + 1) % 7` (`0=Sun, 1=Mon, ..., 6=Sat`).
  - If **both** `dom_wild` is `False` and `dow_wild` is `False`: the date matches if `dt.day in day_of_month` **OR** `cron_dow in day_of_week`.
  - If `dom_wild` is `True` and `dow_wild` is `False`: the date matches iff `cron_dow in day_of_week`.
  - If `dom_wild` is `False` and `dow_wild` is `True`: the date matches iff `dt.day in day_of_month`.
  - If both are `True`: every calendar date matches.
- **Leap years and impossible dates**:
  - Must correctly handle leap years (e.g. `2024` and `2028` are leap years; `2100` is NOT a leap year, so `0 0 29 2 *` after `2096-02-29 00:00` is `2104-02-29 00:00`).
  - If no matching date exists within 8 years of `after` (for example `0 0 31 2 *`, `0 0 30 2 *`, `0 0 31 4 *`), MUST raise `ValueError` quickly (must not hang or brute-force minute-by-minute across 8 years!).
- If `after` is not a `datetime`, raise `TypeError`.

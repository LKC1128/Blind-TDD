"""Implement 5-field Vixie Cron parser and next_run per SPEC.md."""

from __future__ import annotations

from datetime import datetime
from typing import Any


def parse_cron(expr: str) -> dict[str, Any]:
    raise NotImplementedError


def next_run(expr: str, after: datetime) -> datetime:
    raise NotImplementedError

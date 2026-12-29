"""Implement the SemVer 2.0.0 parser, comparator, and range matcher per SPEC.md."""

from __future__ import annotations


def parse_version(raw: str) -> tuple[int, int, int, tuple[int | str, ...], str]:
    raise NotImplementedError


def compare_versions(v1: str, v2: str) -> int:
    raise NotImplementedError


def satisfies(version: str, range_expr: str) -> bool:
    raise NotImplementedError

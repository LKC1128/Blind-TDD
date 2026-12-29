"""Implement the SemVer 2.0.0 parser, comparator, and range matcher per SPEC.md."""

from __future__ import annotations
import re


def parse_version(raw: str) -> tuple[int, int, int, tuple[int | str, ...], str]:
    """Parse a SemVer string of the form MAJOR.MINOR.PATCH[-PRERELEASE][+BUILD]."""
    if not isinstance(raw, str):
        raise ValueError(f"Version must be a string, got {type(raw)}")
    
    # Regular expression for full SemVer parsing
    # MAJOR: non-negative integer with no leading zero (except '0' itself)
    # MINOR, PATCH: non-negative integers with no leading zero (except '0' itself)
    # PRERELEASE: dot-separated identifiers containing [0-9A-Za-z-]
    # BUILD: dot-separated identifiers containing [0-9A-Za-z-]
    
    # We can split by '+' first to handle build metadata
    parts = raw.split("+", 1)
    version_prerelease = parts[0]
    build = parts[1] if len(parts) > 1 else ""
    
    if len(parts) > 2:
        raise ValueError("Multiple build metadata sections not allowed")
    
    if build:
        # validate build identifiers
        build_identifiers = build.split(".")
        for b_id in build_identifiers:
            if not b_id or not all(c.isalnum() or c == '-' for c in b_id):
                raise ValueError(f"Invalid build identifier: {b_id}")

    # Split version and prerelease by '-'
    # Note: Pre-release can contain hyphens, but the first hyphen after MAJOR.MINOR.PATCH separates prerelease.
    # Wait, what if major.minor.patch has numbers or prerelease has hyphens? SemVer prerelease starts after the first hyphen following PATCH.
    # Let's use a regex or find the first hyphen.
    # Actually, let's parse using regex or careful string scanning.
    
    match = re.match(r"^([0-9]+)\.([0-9]+)\.([0-9]+)(?:-(.*))?$", version_prerelease)
    if not match:
        raise ValueError(f"Invalid version format: {raw}")
        
    major_str, minor_str, patch_str, prerelease_str = match.groups()
    
    # Check leading zeros for major, minor, patch
    for s, name in [(major_str, "MAJOR"), (minor_str, "MINOR"), (patch_str, "PATCH")]:
        if len(s) > 1 and s.startswith("0"):
            raise ValueError(f"{name} has leading zeros: {s}")
            
    major = int(major_str)
    minor = int(minor_str)
    patch = int(patch_str)
    
    prerelease: tuple[int | str, ...] = ()
    if prerelease_str is not None:
        if not prerelease_str: # e.g. "1.0.0-"
            raise ValueError("Empty prerelease section")
        pre_ids = prerelease_str.split(".")
        parsed_pre = []
        for p_id in pre_ids:
            if not p_id:
                raise ValueError("Empty pre-release identifier")
            if not all(c.isalnum() or c == '-' for c in p_id):
                raise ValueError(f"Invalid pre-release identifier character in: {p_id}")
            # Check if numeric only
            if p_id.isdigit():
                if len(p_id) > 1 and p_id.startswith("0"):
                    raise ValueError(f"Numeric pre-release identifier has leading zeros: {p_id}")
                parsed_pre.append(int(p_id))
            else:
                parsed_pre.append(p_id)
        prerelease = tuple(parsed_pre)
        
    return (major, minor, patch, prerelease, build)


def compare_versions(v1: str, v2: str) -> int:
    """Return -1 if v1 < v2, 0 if v1 == v2, 1 if v1 > v2 according to SemVer 2.0.0 precedence."""
    parsed1 = parse_version(v1)
    parsed2 = parse_version(v2)
    
    m1, mi1, p1, pre1, _ = parsed1
    m2, mi2, p2, pre2, _ = parsed2
    
    # 1. Compare (MAJOR, MINOR, PATCH) numerically
    if (m1, mi1, p1) != (m2, mi2, p2):
        if (m1, mi1, p1) < (m2, mi2, p2):
            return -1
        else:
            return 1
            
    # 2. Pre-release comparison
    # A version without pre-release has higher precedence than with pre-release
    if not pre1 and pre2:
        return 1
    if pre1 and not pre2:
        return -1
    if not pre1 and not pre2:
        return 0
        
    # Both have pre-release
    # Compare identifiers left-to-right
    for id1, id2 in zip(pre1, pre2):
        t1 = type(id1)
        t2 = type(id2)
        if t1 is int and t2 is int:
            if id1 < id2:
                return -1
            elif id1 > id2:
                return 1
        elif t1 is str and t2 is str:
            if id1 < id2:
                return -1
            elif id1 > id2:
                return 1
        elif t1 is int and t2 is str:
            # numeric always has lower precedence than non-numeric
            return -1
        elif t1 is str and t2 is int:
            return 1
            
    # If all compared identifiers are equal, the one with more pre-release identifiers has higher precedence
    if len(pre1) < len(pre2):
        return -1
    elif len(pre1) > len(pre2):
        return 1
    
    return 0


def _parse_comparator(comp_str: str):
    """Parse a single comparator string into (operator, parsed_version_tuple, raw_version_str)."""
    comp_str = comp_str.strip()
    if not comp_str:
        raise ValueError("Empty comparator")
        
    # Check operators: =, >=, <=, >, <, ^, ~
    op = "="
    target_str = comp_str
    
    if comp_str.startswith(">="):
        op = ">="
        target_str = comp_str[2:].strip()
    elif comp_str.startswith("<="):
        op = "<="
        target_str = comp_str[2:].strip()
    elif comp_str.startswith(">"):
        op = ">"
        target_str = comp_str[1:].strip()
    elif comp_str.startswith("<"):
        op = "<"
        target_str = comp_str[1:].strip()
    elif comp_str.startswith("="):
        op = "="
        target_str = comp_str[1:].strip()
    elif comp_str.startswith("^"):
        op = "^"
        target_str = comp_str[1:].strip()
    elif comp_str.startswith("~"):
        op = "~"
        target_str = comp_str[1:].strip()
    else:
        # Check if starts with a digit or bare version
        if comp_str[0].isdigit():
            op = "="
            target_str = comp_str
        else:
            raise ValueError(f"Invalid comparator: {comp_str}")
            
    # Validate target_str by parsing version
    # Note: range comparators might support partial versions in some npm semver implementations,
    # but let's check SPEC.md to see what is required.
    # SPEC.md says:
    # "Supported comparators ... (e.g. >=1.2.3, ^1.2.3, ~1.2.3, 1.2.3)"
    # Does SPEC.md require partial versions like `^1.2` or `1.2`?
    # Let's check SPEC.md lines 35-46 carefully:
    # "Caret ^X.Y.Z[-pre][+build]"
    # "Tilde ~X.Y.Z[-pre][+build]"
    # It explicitly specifies X.Y.Z. But to be robust, does `parse_version` require 3 components? Yes, `parse_version` expects MAJOR.MINOR.PATCH.
    parsed_target = parse_version(target_str)
    return op, parsed_target, target_str


def _match_single_comparator(version_str: str, op: str, target_parsed, target_raw: str) -> bool:
    """Evaluate whether version matches a single comparator."""
    comp = compare_versions(version_str, target_raw)
    
    if op == "=":
        return comp == 0
    elif op == ">":
        return comp > 0
    elif op == ">=":
        return comp >= 0
    elif op == "<":
        return comp < 0
    elif op == "<=":
        return comp <= 0
    elif op == "^":
        # Caret ^X.Y.Z[-pre][+build]
        # Lower bound: >= X.Y.Z[-pre]
        # Upper bound (exclusive <):
        # If X > 0: < (X+1).0.0-0
        # If X == 0 and Y > 0: < 0.(Y+1).0-0
        # If X == 0 and Y == 0: < 0.0.(Z+1)-0
        major, minor, patch, _, _ = target_parsed
        if compare_versions(version_str, target_raw) < 0:
            return False
            
        if major > 0:
            upper = f"{major + 1}.0.0-0"
        elif minor > 0:
            upper = f"0.{minor + 1}.0-0"
        else:
            upper = f"0.0.{patch + 1}-0"
            
        return compare_versions(version_str, upper) < 0
        
    elif op == "~":
        # Tilde ~X.Y.Z[-pre][+build]
        # Lower bound: >= X.Y.Z[-pre]
        # Upper bound (exclusive <): < X.(Y+1).0-0
        major, minor, _, _, _ = target_parsed
        if compare_versions(version_str, target_raw) < 0:
            return False
        upper = f"{major}.{minor + 1}.0-0"
        return compare_versions(version_str, upper) < 0
        
    return False


def satisfies(version: str, range_expr: str) -> bool:
    """Evaluate whether version satisfies range_expr."""
    if not isinstance(version, str) or not isinstance(range_expr, str):
        raise ValueError("Version and range_expr must be strings")
        
    # Validate version first (raises ValueError if invalid)
    parsed_version = parse_version(version)
    v_major, v_minor, v_patch, v_pre, _ = parsed_version
    
    if not range_expr.strip():
        raise ValueError("Empty range expression")
        
    # Split by || for OR branches
    or_branches = range_expr.split("||")
    
    matched_any = False
    for branch in or_branches:
        branch = branch.strip()
        if not branch:
            raise ValueError("Empty OR branch in range expression")
            
        # Split by whitespace for AND comparators
        comp_strs = branch.split()
        if not comp_strs:
            raise ValueError("Empty comparator set")
            
        branch_matched = True
        has_prerelease_match_criteria = False
        
        for c_str in comp_strs:
            op, target_parsed, target_raw = _parse_comparator(c_str)
            t_major, t_minor, t_patch, t_pre, _ = target_parsed
            
            # Check pre-release matching rule:
            # "If version has a pre-release tag (e.g. 1.2.3-alpha.1), it can ONLY match a comparator set
            # if at least one comparator in that same comparator set has a pre-release tag
            # AND shares the exact same (MAJOR, MINOR, PATCH) tuple as version."
            if v_pre:
                if t_pre and (v_major, v_minor, v_patch) == (t_major, t_minor, t_patch):
                    has_prerelease_match_criteria = True
                    
            if not _match_single_comparator(version, op, target_parsed, target_raw):
                branch_matched = False
                break
                
        if branch_matched:
            if v_pre and not has_prerelease_match_criteria:
                # Pre-release version cannot match this branch because no comparator in this set
                # has a pre-release tag with the same MAJOR.MINOR.PATCH.
                continue
            matched_any = True
            break
            
    return matched_any

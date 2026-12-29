"""Implement the SemVer 2.0.0 parser, comparator, and range matcher per SPEC.md."""

from __future__ import annotations
import re


def parse_version(raw: str) -> tuple[int, int, int, tuple[int | str, ...], str]:
    if not isinstance(raw, str):
        raise ValueError("Version must be a string")
    
    # Split build first (+)
    parts = raw.split("+", 1)
    version_prerelease = parts[0]
    build = parts[1] if len(parts) > 1 else ""
    
    if len(parts) > 2:
        raise ValueError("Invalid build metadata")
    
    if build:
        b_ids = build.split(".")
        for bid in b_ids:
            if not bid or not all(c.isalnum() or c == '-' for c in bid):
                raise ValueError("Invalid build identifier")

    # Split prerelease (-)
    pre_parts = version_prerelease.split("-", 1)
    version_core = pre_parts[0]
    prerelease = pre_parts[1] if len(pre_parts) > 1 else ""
    
    if len(pre_parts) > 2:
        raise ValueError("Invalid prerelease format")
        
    if prerelease:
        p_ids = prerelease.split(".")
        parsed_p_ids = []
        for pid in p_ids:
            if not pid or not all(c.isalnum() or c == '-' for c in pid):
                raise ValueError("Invalid prerelease identifier")
            if pid.isdigit():
                if len(pid) > 1 and pid[0] == '0':
                    raise ValueError("Numeric prerelease identifier cannot have leading zeros")
                parsed_p_ids.append(int(pid))
            else:
                parsed_p_ids.append(pid)
        pre_tuple = tuple(parsed_p_ids)
    else:
        pre_tuple = ()

    # Parse version core MAJOR.MINOR.PATCH
    core_parts = version_core.split(".")
    if len(core_parts) != 3:
        raise ValueError("Version core must be MAJOR.MINOR.PATCH")
        
    major_str, minor_str, patch_str = core_parts
    
    def parse_number(s: str) -> int:
        if not s.isdigit():
            raise ValueError(f"Version component must be digits: {s}")
        if len(s) > 1 and s[0] == '0':
            raise ValueError(f"Version component cannot have leading zeros: {s}")
        if s.startswith('-') or s.startswith('+'):
            raise ValueError(f"Version component cannot have sign: {s}")
        return int(s)

    major = parse_number(major_str)
    minor = parse_number(minor_str)
    patch = parse_number(patch_str)

    return (major, minor, patch, pre_tuple, build)


def compare_versions(v1: str, v2: str) -> int:
    parsed1 = parse_version(v1)
    parsed2 = parse_version(v2)
    
    maj1, min1, pat1, pre1, _ = parsed1
    maj2, min2, pat2, pre2, _ = parsed2
    
    if (maj1, min1, pat1) < (maj2, min2, pat2):
        return -1
    if (maj1, min1, pat1) > (maj2, min2, pat2):
        return 1
        
    if not pre1 and pre2:
        return 1
    if pre1 and not pre2:
        return -1
    if not pre1 and not pre2:
        return 0
        
    for id1, id2 in zip(pre1, pre2):
        t1 = type(id1)
        t2 = type(id2)
        if t1 is int and t2 is int:
            if id1 < id2:
                return -1
            if id1 > id2:
                return 1
        elif t1 is str and t2 is str:
            if id1 < id2:
                return -1
            if id1 > id2:
                return 1
        elif t1 is int and t2 is str:
            return -1
        elif t1 is str and t2 is int:
            return 1
            
    if len(pre1) < len(pre2):
        return -1
    if len(pre1) > len(pre2):
        return 1
        
    return 0


def satisfies(version: str, range_expr: str) -> bool:
    if not isinstance(range_expr, str) or not range_expr.strip():
        raise ValueError("Range expression cannot be empty")
        
    parsed_v = parse_version(version)
    
    or_branches = range_expr.split("||")
    if not or_branches:
        raise ValueError("Empty range expression")
        
    matched_any = False
    for branch in or_branches:
        branch = branch.strip()
        if not branch:
            raise ValueError("Empty OR branch in range expression")
            
        tokens = branch.split()
        if not tokens:
            raise ValueError("Empty comparator set")
            
        comparators = []
        i = 0
        while i < len(tokens):
            token = tokens[i]
            # Check operator prefix
            op = None
            ver_str = None
            for o in ('>=', '<=', '>', '<', '=', '==', '^', '~'):
                if token.startswith(o):
                    op = o
                    ver_str = token[len(o):]
                    break
            if not op:
                # check if next token or default operator =
                if token in ('>=', '<=', '>', '<', '=', '==', '^', '~'):
                    op = token
                    if i + 1 < len(tokens):
                        ver_str = tokens[i + 1]
                        i += 1
                    else:
                        raise ValueError("Missing version after operator")
                else:
                    op = '='
                    ver_str = token
            
            if not ver_str:
                raise ValueError("Missing version in comparator")
                
            comparators.append((op, ver_str))
            i += 1
            
        branch_matched = True
        has_pre_match = False
        
        for op, ver_str in comparators:
            try:
                target_parsed = parse_version(ver_str)
            except Exception as e:
                raise ValueError(f"Invalid version in range: {ver_str}") from e
                
            if op == '^':
                maj, min_, pat, pre, build = target_parsed
                if maj > 0:
                    upper_ver = f"{maj + 1}.0.0-0"
                elif min_ > 0:
                    upper_ver = f"0.{min_ + 1}.0-0"
                else:
                    upper_ver = f"0.0.{pat + 1}-0"
                    
                if not (compare_versions(version, ver_str) >= 0 and compare_versions(version, upper_ver) < 0):
                    branch_matched = False
                    break
            elif op == '~':
                maj, min_, pat, pre, build = target_parsed
                upper_ver = f"{maj}.{min_ + 1}.0-0"
                if not (compare_versions(version, ver_str) >= 0 and compare_versions(version, upper_ver) < 0):
                    branch_matched = False
                    break
            else:
                if op in ('=', '=='):
                    res = compare_versions(version, ver_str) == 0
                elif op == '>':
                    res = compare_versions(version, ver_str) > 0
                elif op == '>=':
                    res = compare_versions(version, ver_str) >= 0
                elif op == '<':
                    res = compare_versions(version, ver_str) < 0
                elif op == '<=':
                    res = compare_versions(version, ver_str) <= 0
                else:
                    raise ValueError(f"Unknown operator: {op}")
                    
                if not res:
                    branch_matched = False
                    break
            
            v_maj, v_min, v_pat, v_pre, _ = parsed_v
            t_maj, t_min, t_pat, t_pre, _ = target_parsed
            if v_pre and (v_maj, v_min, v_pat) == (t_maj, t_min, t_pat):
                # Also check if target comparator has pre-release or if it matches requirement
                # SPEC.md: "if version has a pre-release tag (e.g. 1.2.3-alpha.1), it can ONLY match a comparator set if at least one comparator in that same comparator set has a pre-release tag AND shares the exact same (MAJOR, MINOR, PATCH) tuple as version."
                if t_pre:
                    has_pre_match = True

        if branch_matched:
            if parsed_v[3]:
                if not has_pre_match:
                    branch_matched = False
                    
        if branch_matched:
            matched_any = True
            break
            
    return matched_any

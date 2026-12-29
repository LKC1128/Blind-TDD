"""Implement the SemVer 2.0.0 parser, comparator, and range matcher per SPEC.md."""

from __future__ import annotations
import re

def parse_version(raw: str) -> tuple[int, int, int, tuple[int | str, ...], str]:
    """Parse a SemVer string of the form MAJOR.MINOR.PATCH[-PRERELEASE][+BUILD]."""
    if not isinstance(raw, str):
        raise ValueError(f"Version must be a string, got {type(raw)}")
    
    pattern = r"^([0-9]+)\.([0-9]+)\.([0-9]+)(?:-([0-9A-Za-z.-]+))?(?:\+([0-9A-Za-z.-]+))?$"
    match = re.match(pattern, raw)
    if not match:
        raise ValueError(f"Invalid version format: {raw}")
    
    maj_str, min_str, pat_str, pre_str, build_str = match.groups()
    
    for s in (maj_str, min_str, pat_str):
        if len(s) > 1 and s.startswith('0'):
            raise ValueError(f"Leading zeros not allowed in version numbers: {raw}")
            
    major = int(maj_str)
    minor = int(min_str)
    patch = int(pat_str)
    
    pre_tuple: tuple[int | str, ...] = ()
    if pre_str is not None:
        if not pre_str or pre_str.startswith('.') or pre_str.endswith('.') or '..' in pre_str:
            raise ValueError(f"Invalid pre-release format: {raw}")
        parts = pre_str.split('.')
        parsed_parts = []
        for part in parts:
            if not part:
                raise ValueError(f"Empty pre-release identifier in: {raw}")
            if all(c.isdigit() for c in part):
                if len(part) > 1 and part.startswith('0'):
                    raise ValueError(f"Numeric pre-release identifier cannot have leading zeros: {part}")
                parsed_parts.append(int(part))
            else:
                parsed_parts.append(part)
        pre_tuple = tuple(parsed_parts)
        
    build = ""
    if build_str is not None:
        if not build_str or build_str.startswith('.') or build_str.endswith('.') or '..' in build_str:
            raise ValueError(f"Invalid build metadata format: {raw}")
        for part in build_str.split('.'):
            if not part:
                raise ValueError(f"Empty build metadata identifier in: {raw}")
        build = build_str
        
    return major, minor, patch, pre_tuple, build


def compare_versions(v1: str, v2: str) -> int:
    """Return -1 if v1 < v2, 0 if v1 == v2, 1 if v1 > v2 according to SemVer 2.0.0 precedence."""
    parsed1 = parse_version(v1)
    parsed2 = parse_version(v2)
    
    maj1, min1, pat1, pre1, _ = parsed1
    maj2, min2, pat2, pre2, _ = parsed2
    
    if (maj1, min1, pat1) != (maj2, min2, pat2):
        if (maj1, min1, pat1) < (maj2, min2, pat2):
            return -1
        else:
            return 1
            
    has_pre1 = len(pre1) > 0
    has_pre2 = len(pre2) > 0
    
    if not has_pre1 and not has_pre2:
        return 0
    if not has_pre1 and has_pre2:
        return 1
    if has_pre1 and not has_pre2:
        return -1
        
    for id1, id2 in zip(pre1, pre2):
        t1 = type(id1)
        t2 = type(id2)
        if t1 is int and t2 is int:
            if id1 != id2:
                return -1 if id1 < id2 else 1
        elif t1 is str and t2 is str:
            if id1 != id2:
                return -1 if id1 < id2 else 1
        elif t1 is int and t2 is str:
            return -1
        elif t1 is str and t2 is int:
            return 1
            
    if len(pre1) < len(pre2):
        return -1
    elif len(pre1) > len(pre2):
        return 1
    else:
        return 0


class Comparator:
    def __init__(self, op: str, raw_version: str):
        self.op = op
        self.raw_version = raw_version
        self.parsed = parse_version(raw_version)
        self.major, self.minor, self.patch, self.pre, self.build = self.parsed

    def matches(self, version: str) -> bool:
        v_parsed = parse_version(version)
        cmp = compare_versions(version, self.raw_version)
        
        if self.op in ('=', ''):
            return cmp == 0
        elif self.op == '>':
            return cmp > 0
        elif self.op == '>=':
            return cmp >= 0
        elif self.op == '<':
            return cmp < 0
        elif self.op == '<=':
            return cmp <= 0
        elif self.op == '^':
            if compare_versions(version, self.raw_version) < 0:
                return False
            upper = self._caret_upper()
            return compare_versions(version, upper) < 0
        elif self.op == '~':
            if compare_versions(version, self.raw_version) < 0:
                return False
            upper = f"{self.major}.{self.minor + 1}.0-0"
            return compare_versions(version, upper) < 0
        return False

    def _caret_upper(self) -> str:
        if self.major > 0:
            return f"{self.major + 1}.0.0-0"
        elif self.minor > 0:
            return f"0.{self.minor + 1}.0-0"
        else:
            return f"0.0.{self.patch + 1}-0"


def satisfies(version: str, range_expr: str) -> bool:
    """Evaluate whether version satisfies range_expr."""
    if not isinstance(range_expr, str) or not range_expr.strip():
        raise ValueError("Range expression must be a non-empty string")
        
    v_parsed = parse_version(version)
    v_maj, v_min, v_pat, v_pre, _ = v_parsed
    
    or_branches = range_expr.split("||")
    if not or_branches:
        raise ValueError("Invalid range expression")
        
    has_valid_branch = False
    for branch in or_branches:
        branch_str = branch.strip()
        if not branch_str:
            raise ValueError("Empty OR branch in range expression")
            
        has_valid_branch = True
        comp_strs = branch_str.split()
        if not comp_strs:
            raise ValueError("Empty comparator set in range expression")
            
        comparators: list[Comparator] = []
        for c_str in comp_strs:
            c_str = c_str.strip()
            if not c_str:
                continue
            
            op = ""
            for potential_op in (">=", "<=", ">", "<", "^", "~", "="):
                if c_str.startswith(potential_op):
                    op = potential_op
                    v_part = c_str[len(potential_op):].strip()
                    break
            else:
                v_part = c_str
                
            comparators.append(Comparator(op, v_part))
            
        if not comparators:
            raise ValueError("Empty comparator set")
            
        branch_matches = True
        for comp in comparators:
            if not comp.matches(version):
                branch_matches = False
                break
                
        if branch_matches:
            if len(v_pre) > 0:
                has_matching_pre_comp = False
                for comp in comparators:
                    if len(comp.pre) > 0 and (comp.major, comp.minor, comp.patch) == (v_maj, v_min, v_pat):
                        has_matching_pre_comp = True
                        break
                if not has_matching_pre_comp:
                    continue
                    
            return True
            
    if not has_valid_branch:
        raise ValueError("Invalid range expression")
        
    return False

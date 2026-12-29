"""Implement the SemVer 2.0.0 parser, comparator, and range matcher per SPEC.md."""

from __future__ import annotations
import re


def parse_version(raw: str) -> tuple[int, int, int, tuple[int | str, ...], str]:
    if not isinstance(raw, str):
        raise ValueError("Version must be a string")
    
    # regex for semver: MAJOR.MINOR.PATCH[-PRERELEASE][+BUILD]
    # MAJOR, MINOR, PATCH: non-negative integers with no leading zeros and no leading +/- signs.
    # We can parse rigorously with regex or splitting.
    # Let's inspect parts: split by '+' first (build metadata)
    if not raw:
        raise ValueError("Empty version string")
    
    parts = raw.split("+", 1)
    version_prerelease = parts[0]
    build = parts[1] if len(parts) > 1 else ""
    
    if len(parts) > 2:
        raise ValueError("Multiple build metadata separators")
    
    if build:
        # build: dot-separated non-empty identifiers containing only [0-9A-Za-z-]
        build_identifiers = build.split(".")
        for ident in build_identifiers:
            if not ident or not re.fullmatch(r"[0-9A-Za-z-]+", ident):
                raise ValueError(f"Invalid build identifier: {ident}")
    
    # Now split prerelease
    pre_parts = version_prerelease.split("-", 1)
    version_core = pre_parts[0]
    prerelease_str = pre_parts[1] if len(pre_parts) > 1 else ""
    
    if len(pre_parts) > 2:
        # Wait, can prerelease have multiple '-'? Actually SemVer says first hyphen splits prerelease, but wait!
        # SemVer 2.0.0 item 9: "A pre-release version MAY be denoted by appending a hyphen and a series of dot separated identifiers immediately following the patch version."
        # Wait, if there are multiple hyphens like 1.0.0-alpha-beta, is that valid or does hyphen belong to prerelease?
        # Let's check: 1.0.0-alpha-beta -> pre_parts = ['1.0.0', 'alpha-beta']. Since '-' is allowed in prerelease identifiers, 'alpha-beta' is a valid alphanumeric identifier!
        # Wait, what if there's no prerelease but a build? 1.0.0+build. If no prerelease, split("-", 1) won't trigger unless there's a hyphen before build. But build is separated by '+'.
        # Wait, what if someone wrote 1.0.0-alpha+build?
        # 1.0.0-alpha+build split by '+' gives '1.0.0-alpha' and 'build'.
        # Then '1.0.0-alpha' split by '-' gives '1.0.0' and 'alpha'. Correct!
        pass

    # Let's handle version_core: MAJOR.MINOR.PATCH
    core_parts = version_core.split(".")
    if len(core_parts) != 3:
        raise ValueError(f"Invalid version core: {version_core}")
    
    major_str, minor_str, patch_str = core_parts
    
    def parse_int_component(s: str) -> int:
        if not s.isdigit():
            raise ValueError(f"Invalid numeric component: {s}")
        if len(s) > 1 and s[0] == '0':
            raise ValueError(f"Leading zeros not allowed in numeric component: {s}")
        return int(s)
    
    major = parse_int_component(major_str)
    minor = parse_int_component(minor_str)
    patch = parse_int_component(patch_str)
    
    prerelease_tuple: tuple[int | str, ...] = ()
    if prerelease_str:
        # prerelease identifiers separated by dots
        pre_idents = prerelease_str.split(".")
        parsed_idents = []
        for ident in pre_idents:
            if not ident:
                raise ValueError("Empty pre-release identifier")
            if not re.fullmatch(r"[0-9A-Za-z-]+", ident):
                raise ValueError(f"Invalid pre-release identifier character: {ident}")
            # Check if numeric-only (digits only)
            if ident.isdigit():
                if len(ident) > 1 and ident[0] == '0':
                    raise ValueError(f"Leading zeros not allowed in numeric pre-release identifier: {ident}")
                parsed_idents.append(int(ident))
            else:
                parsed_idents.append(ident)
        prerelease_tuple = tuple(parsed_idents)
        
    return (major, minor, patch, prerelease_tuple, build)


def compare_versions(v1: str, v2: str) -> int:
    t1 = parse_version(v1)
    t2 = parse_version(v2)
    
    maj1, min1, pat1, pre1, _ = t1
    maj2, min2, pat2, pre2, _ = t2
    
    # Compare (MAJOR, MINOR, PATCH) numerically first
    if (maj1, min1, pat1) < (maj2, min2, pat2):
        return -1
    if (maj1, min1, pat1) > (maj2, min2, pat2):
        return 1
        
    # Pre-release comparison
    # A version without pre-release has higher precedence than the same MAJOR.MINOR.PATCH with pre-release
    has_pre1 = len(pre1) > 0
    has_pre2 = len(pre2) > 0
    
    if not has_pre1 and not has_pre2:
        return 0
    if not has_pre1 and has_pre2:
        return 1  # v1 without pre has higher precedence than v2 with pre
    if has_pre1 and not has_pre2:
        return -1 # v1 with pre has lower precedence than v2 without pre
        
    # Both have pre-release
    # Compare identifiers left-to-right
    for id1, id2 in zip(pre1, pre2):
        is_int1 = isinstance(id1, int)
        is_int2 = isinstance(id2, int)
        
        if is_int1 and is_int2:
            if id1 < id2:
                return -1
            elif id1 > id2:
                return 1
        elif not is_int1 and not is_int2:
            if id1 < id2:
                return -1
            elif id1 > id2:
                return 1
        elif is_int1 and not is_int2:
            # numeric identifiers ALWAYS have lower precedence than non-numeric identifiers
            return -1
        elif not is_int1 and is_int2:
            return 1
            
    # If all compared identifiers are equal, the one with more pre-release identifiers has higher precedence
    if len(pre1) < len(pre2):
        return -1
    elif len(pre1) > len(pre2):
        return 1
    else:
        return 0


def satisfies(version: str, range_expr: str) -> bool:
    if not isinstance(range_expr, str) or not range_expr.strip():
        raise ValueError("Range expression cannot be empty")
    
    # Validate version first (raises ValueError if invalid)
    v_parsed = parse_version(version)
    v_maj, v_min, v_pat, v_pre, _ = v_parsed
    
    # range_expr is an OR (||) of one or more comparator sets
    or_branches = range_expr.split("||")
    
    parsed_branches = []
    for branch in or_branches:
        branch = branch.strip()
        if not branch:
            raise ValueError("Empty OR branch in range expression")
        
        # Each comparator set is a whitespace-separated AND of one or more comparators
        # Wait, whitespace-separated: can we split by whitespace?
        # But wait, operators like '>= 1.2.3' have space between operator and version.
        # So we need to tokenize or parse comparators carefully.
        comparators = parse_comparators(branch)
        if not comparators:
            raise ValueError("Empty comparator set")
        parsed_branches.append(comparators)
        
    # Matches if any comparator set matches
    matched_any_branch = False
    
    for comparators in parsed_branches:
        branch_matched = True
        has_pre_comparator = False
        
        for op, target_v_str in comparators:
            target_parsed = parse_version(target_v_str)
            t_maj, t_min, t_pat, t_pre, _ = target_parsed
            
            # Check pre-release matching rule:
            # "If version has a pre-release tag (e.g. 1.2.3-alpha.1), it can ONLY match a comparator set 
            # if at least one comparator in that same comparator set has a pre-release tag 
            # AND shares the exact same (MAJOR, MINOR, PATCH) tuple as version."
            if t_pre and (v_maj, v_min, v_pat) == (t_maj, t_min, t_pat):
                has_pre_comparator = True
                
            # Evaluate comparator
            if not evaluate_comparator(version, op, target_v_str):
                branch_matched = False
                break
                
        if branch_matched:
            # Apply pre-release rule check
            if v_pre:
                if has_pre_comparator:
                    matched_any_branch = True
                    break
                else:
                    # version has pre-release, but no comparator in this set has a pre-release tag matching major.minor.patch
                    continue
            else:
                matched_any_branch = True
                break
                
    return matched_any_branch


def parse_comparators(branch_str: str) -> list[tuple[str, str]]:
    # A branch string contains whitespace-separated comparators.
    # A comparator can be:
    # - >=1.2.3, >= 1.2.3
    # - <=1.2.3, <= 1.2.3
    # - >1.2.3, > 1.2.3
    # - <1.2.3, < 1.2.3
    # - =1.2.3, = 1.2.3, or bare 1.2.3
    # - ^1.2.3, ^ 1.2.3
    # - ~1.2.3, ~ 1.2.3
    # Note that operator and version might be separated by whitespace, or not.
    
    tokens = branch_str.split()
    comparators = []
    i = 0
    while i < len(tokens):
        token = tokens[i]
        op = ""
        version_part = ""
        
        if token.startswith(">="):
            op = ">="
            version_part = token[2:]
        elif token.startswith("<="):
            op = "<="
            version_part = token[2:]
        elif token.startswith(">"):
            op = ">"
            version_part = token[1:]
        elif token.startswith("<"):
            op = "<"
            version_part = token[1:]
        elif token.startswith("="):
            op = "="
            version_part = token[1:]
        elif token.startswith("^"):
            op = "^"
            version_part = token[1:]
        elif token.startswith("~"):
            op = "~"
            version_part = token[1:]
        else:
            # Could be bare version (exact match) or operator separated by space (e.g. '>=', '1.2.3')
            if token in (">=", "<=", ">", "<", "=", "^", "~"):
                op = token
                if i + 1 < len(tokens):
                    i += 1
                    version_part = tokens[i]
                else:
                    raise ValueError(f"Missing version after operator {op}")
            else:
                op = "="
                version_part = token
                
        if not version_part:
            raise ValueError(f"Missing version after operator {op}")
            
        # Validate version part by parsing it (or let parse_version check it)
        # But wait, what if version_part has partial version like 1 or 1.2?
        # Does SPEC support partial versions like 1 or 1.2 or 1.x?
        # Let's check SPEC.md carefully!
        # SPEC.md mentions:
        # - Exact: `=X.Y.Z...` or bare `X.Y.Z...`
        # - Caret `^X.Y.Z[-pre][+build]`
        # - Tilde `~X.Y.Z[-pre][+build]`
        # Does SPEC mention partial versions? Let's check SPEC.md text or search.
        parse_version(version_part) # raises ValueError if invalid full version
        comparators.append((op, version_part))
        i += 1
        
    return comparators


def evaluate_comparator(version: str, op: str, target: str) -> bool:
    # Support for caret, tilde, and standard comparisons
    if op == "=":
        return compare_versions(version, target) == 0
    elif op == ">":
        return compare_versions(version, target) == 1
    elif op == ">=":
        return compare_versions(version, target) >= 0
    elif op == "<":
        return compare_versions(version, target) == -1
    elif op == "<=":
        return compare_versions(version, target) <= 0
    elif op == "^":
        # Caret `^X.Y.Z[-pre][+build]`
        # Lower bound: >= X.Y.Z[-pre]
        # Upper bound (exclusive <):
        # - If X > 0: < (X+1).0.0-0
        # - If X == 0 and Y > 0: < 0.(Y+1).0-0
        # - If X == 0 and Y == 0: < 0.0.(Z+1)-0
        t_maj, t_min, t_pat, t_pre, _ = parse_version(target)
        
        # Check lower bound
        if compare_versions(version, target) < 0:
            return False
            
        # Check upper bound
        if t_maj > 0:
            upper = f"{t_maj + 1}.0.0-0"
        elif t_min > 0:
            upper = f"0.{t_min + 1}.0-0"
        else:
            upper = f"0.0.{t_pat + 1}-0"
            
        return compare_versions(version, upper) == -1
        
    elif op == "~":
        # Tilde `~X.Y.Z[-pre][+build]`
        # Lower bound: >= X.Y.Z[-pre]
        # Upper bound (exclusive <): < X.(Y+1).0-0
        t_maj, t_min, t_pat, t_pre, _ = parse_version(target)
        
        # Check lower bound
        if compare_versions(version, target) < 0:
            return False
            
        upper = f"{t_maj}.{t_min + 1}.0-0"
        return compare_versions(version, upper) == -1
        
    else:
        raise ValueError(f"Unsupported operator: {op}")

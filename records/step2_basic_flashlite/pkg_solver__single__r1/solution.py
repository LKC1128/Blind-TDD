import re

def parse_version(v_str):
    return tuple(int(x) for x in v_str.split('.'))

def compare_versions(v1, v2):
    t1 = parse_version(v1) if isinstance(v1, str) else v1
    t2 = parse_version(v2) if isinstance(v2, str) else v2
    return (t1 > t2) - (t1 < t2)

def increment_version(v_str):
    v = parse_version(v_str)
    # caret requirement (^): 
    # "incrementing the first nonzero component (last component for all zeros) and resetting following components to zero."
    # Wait, what does ^ version mean in semantic versioning (or standard carat spec)?
    # For major.minor.patch (e.g. 1.2.3):
    # First nonzero component is 1 (index 0). Incrementing first nonzero component (1 -> 2) and resetting following components to 0 -> 2.0.0.
    # What about ^0.2.3?
    # First nonzero component is 2 (index 1, since 0 is zero). Incrementing 2 -> 3, resetting following -> 0.3.0.
    # What about ^0.0.3?
    # First nonzero component is 3 (index 2). Incrementing 3 -> 4, resetting following -> 0.0.4.
    # What about ^0.0.0?
    # All zeros: last component (index 2) incremented -> 0.0.1.
    # My previous implementation:
    # `for i, x in enumerate(v): if x != 0: idx = i; break`
    # For `1.2.3`, `x=1` at index 0 is non-zero, so `idx=0`. `new_v[0] += 1` -> `2.0.0`.
    # Wait! In Cargo / semver caret operator (^):
    # ^1.2.3 allows >= 1.2.3 < 2.0.0.
    # ^0.2.3 allows >= 0.2.3 < 0.3.0.
    # ^0.0.3 allows >= 0.0.3 < 0.0.4.
    # SPEC says: "incrementing the first nonzero component (last component for all zeros) and resetting following components to zero."
    # So for `1.2.3`, first nonzero component is `1` (at index 0). Incrementing it gives `2`, and resetting following gives `2.0.0`!
    # Wait, why did my test expect `1.3.0`? Because I mistakenly thought caret meant minor version for 1.x.x, but SPEC explicitly defines it as:
    # "incrementing the first nonzero component (last component for all zeros) and resetting following components to zero."
    # For `1.2.3`, the first nonzero component is `1` (at index 0), so incrementing index 0 gives `2.0.0`.
    # That means my code was correct according to SPEC, and my test `test_increment_version` had the wrong expectation for `1.2.3`! (For `1.2.3`, first nonzero component is 1 at index 0, so 2.0.0 is correct per SPEC).
    # And for `^1.2.0`, upper bound is `2.0.0`, so `1.3.0` is `< 2.0.0`, thus `satisfies_constraint("1.3.0", "^1.2.0")` IS True! That's why my test `assert not satisfies_constraint("1.3.0", "^1.2.0")` failed — because `1.3.0` IS satisfied by `^1.2.0` (since `^1.2.0` goes up to `2.0.0`).
    return v # placeholder for inspection

def satisfies_clause(ver_str, clause):
    clause = clause.strip()
    if clause == "" or clause == "*":
        return True
    
    match = re.match(r'^(==|!=|<=|>=|<|>|\^)(.*)$', clause)
    if not match:
        raise ValueError(f"Invalid clause: {clause}")
    op, v_str = match.groups()
    v_str = v_str.strip()
    
    c = compare_versions(ver_str, v_str)
    
    if op == "==":
        return c == 0
    elif op == "!=":
        return c != 0
    elif op == "<":
        return c < 0
    elif op == "<=":
        return c <= 0
    elif op == ">":
        return c > 0
    elif op == ">=":
        return c >= 0
    elif op == "^":
        upper = increment_version_spec(v_str)
        return c >= 0 and compare_versions(ver_str, upper) < 0
    return False

def increment_version_spec(v_str):
    v = parse_version(v_str)
    idx = -1
    for i, x in enumerate(v):
        if x != 0:
            idx = i
            break
    if idx == -1:
        idx = len(v) - 1
    new_v = list(v)
    new_v[idx] += 1
    for i in range(idx + 1, len(new_v)):
        new_v[i] = 0
    return ".".join(str(x) for x in new_v)

def satisfies_constraint(ver_str, constraint_str):
    if not constraint_str or constraint_str.strip() == "" or constraint_str.strip() == "*":
        return True
    clauses = constraint_str.split(",")
    for clause in clauses:
        if not satisfies_clause(ver_str, clause):
            return False
    return True

def resolve(registry, requirements) -> dict[str, str]:
    reg = {}
    for r_name, versions in registry.items():
        reg[r_name] = {}
        for v, meta in versions.items():
            meta = meta or {}
            requires = meta.get("requires", {}) or {}
            conflicts = meta.get("conflicts", {}) or {}
            provides = meta.get("provides", {}) or {}
            reg[r_name][v] = {
                "requires": requires,
                "conflicts": conflicts,
                "provides": provides,
                "prov_map": provides
            }

    root_reqs = requirements or {}
    initial_pending = []
    for name in sorted(root_reqs.keys()):
        initial_pending.append((name, root_reqs[name]))

    def is_satisfied(name, constraint, selected):
        if name in reg:
            if name in selected:
                v = selected[name]
                if satisfies_constraint(v, constraint):
                    return True
        for n_name, v in selected.items():
            meta = reg[n_name][v]
            if name in meta['prov_map']:
                adv_ver = meta['prov_map'][name]
                if satisfies_constraint(adv_ver, constraint):
                    return True
        return False

    def get_candidates(name, constraint):
        cands = []
        if name in reg:
            for v in reg[name]:
                if satisfies_constraint(v, constraint):
                    cands.append(('real', name, v))
            cands.sort(key=lambda x: parse_version(x[2]), reverse=True)
        else:
            v_cands = []
            for r_name, versions in reg.items():
                for v, meta in versions.items():
                    if name in meta['prov_map']:
                        adv_ver = meta['prov_map'][name]
                        if satisfies_constraint(adv_ver, constraint):
                            v_cands.append((r_name, v, adv_ver))
            v_cands.sort(key=lambda item: (tuple(-x for x in parse_version(item[2])), item[0], tuple(-x for x in parse_version(item[1]))))
            for item in v_cands:
                r_name, v, adv_ver = item
                cands.append(('virtual', r_name, v, adv_ver))
        return cands

    def check_conflicts(selected):
        sel_items = list(selected.items())
        for i in range(len(sel_items)):
            n1, v1 = sel_items[i]
            meta1 = reg[n1][v1]
            for j in range(i + 1, len(sel_items)):
                n2, v2 = sel_items[j]
                meta2 = reg[n2][v2]
                if conflicts_with(n1, v1, meta1, n2, v2, meta2):
                    return True
                if conflicts_with(n2, v2, meta2, n1, v1, meta1):
                    return True
        return False

    def conflicts_with(n1, v1, meta1, n2, v2, meta2):
        for target_name, constraint in meta1['conflicts'].items():
            if target_name == n2:
                if satisfies_constraint(v2, constraint):
                    return True
            if target_name in meta2['prov_map']:
                adv_ver = meta2['prov_map'][target_name]
                if satisfies_constraint(adv_ver, constraint):
                    return True
        return False

    def search(pending, selected):
        if not pending:
            return selected
        
        pending_list = list(pending)
        name, constraint = pending_list[0]
        rest_pending = pending_list[1:]
        
        if is_satisfied(name, constraint, selected):
            res = search(rest_pending, selected)
            if res is not None:
                return res
            return None
        
        cands = get_candidates(name, constraint)
        for cand in cands:
            if cand[0] == 'real':
                _, pkg_name, pkg_ver = cand
            else:
                _, pkg_name, pkg_ver, adv_ver = cand
            
            if pkg_name in selected:
                if selected[pkg_name] != pkg_ver:
                    continue
            
            new_selected = selected.copy()
            new_selected[pkg_name] = pkg_ver
            
            if check_conflicts(new_selected):
                continue
            
            meta = reg[pkg_name][pkg_ver]
            reqs = meta['requires']
            added_reqs = []
            for r_req_name in sorted(reqs.keys()):
                added_reqs.append((r_req_name, reqs[r_req_name]))
            
            new_pending = rest_pending + added_reqs
            
            res = search(new_pending, new_selected)
            if res is not None:
                return res
                
        return None

    result = search(initial_pending, {})
    if result is None:
        raise ValueError("No solution exists")
    
    return dict(result)

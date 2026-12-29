def parse_version(v_str: str) -> tuple[int, int, int]:
    parts = v_str.split('.')
    return (int(parts[0]), int(parts[1]), int(parts[2]))

def caret_upper(v: tuple[int, int, int]) -> tuple[int, int, int]:
    a, b, c = v
    if a != 0:
        return (a + 1, 0, 0)
    elif b != 0:
        return (0, b + 1, 0)
    elif c != 0:
        return (0, 0, c + 1)
    else:
        return (0, 0, 1)

def parse_constraint(constraint_str: str):
    if not constraint_str or constraint_str.strip() == '*':
        return lambda v_str: True
    clauses = []
    for part in constraint_str.split(','):
        part = part.strip()
        if not part or part == '*':
            continue
        op = None
        for candidate_op in ['==', '!=', '<=', '>=', '<', '>', '^']:
            if part.startswith(candidate_op):
                op = candidate_op
                v_str = part[len(candidate_op):].strip()
                break
        if op is None:
            raise ValueError(f"Invalid constraint clause: {part}")
        target_v = parse_version(v_str)
        clauses.append((op, target_v))
        
    def matcher(v_str: str) -> bool:
        v = parse_version(v_str)
        for op, target_v in clauses:
            if op == '==':
                if not (v == target_v): return False
            elif op == '!=':
                if not (v != target_v): return False
            elif op == '<':
                if not (v < target_v): return False
            elif op == '<=':
                if not (v <= target_v): return False
            elif op == '>':
                if not (v > target_v): return False
            elif op == '>=':
                if not (v >= target_v): return False
            elif op == '^':
                upper = caret_upper(target_v)
                if not (target_v <= v < upper): return False
        return True
        
    return matcher

def get_metadata(registry, real_name, version_str):
    meta = registry.get(real_name, {}).get(version_str, {})
    requires = meta.get('requires', {})
    conflicts = meta.get('conflicts', {})
    provides = meta.get('provides', {})
    return requires, conflicts, provides

def is_satisfied(name, constraint_str, selected, registry):
    matcher = parse_constraint(constraint_str)
    if name in registry:
        if name in selected:
            return matcher(selected[name])
        return False
    else:
        for r_name, r_ver in selected.items():
            _, _, provides = get_metadata(registry, r_name, r_ver)
            if name in provides:
                if matcher(provides[name]):
                    return True
        return False

def get_candidates(name, constraint_str, registry):
    matcher = parse_constraint(constraint_str)
    if name in registry:
        matching_versions = [v for v in registry[name] if matcher(v)]
        sorted_versions = sorted(matching_versions, key=parse_version, reverse=True)
        return [(name, v) for v in sorted_versions]
    else:
        candidates = []
        for r_name in registry:
            for r_ver, meta in registry[r_name].items():
                provides = meta.get('provides', {})
                if name in provides:
                    adv_ver = provides[name]
                    if matcher(adv_ver):
                        candidates.append((r_name, r_ver, adv_ver))
        def sort_key(c):
            r_name, r_ver, adv_ver = c
            adv_neg = tuple(-x for x in parse_version(adv_ver))
            r_neg = tuple(-x for x in parse_version(r_ver))
            return (adv_neg, r_name, r_neg)
        candidates.sort(key=sort_key)
        return candidates

def check_conflicts(selected, registry):
    selected_items = list(selected.items())
    n = len(selected_items)
    for i in range(n):
        p1, v1 = selected_items[i]
        _, conflicts1, provides1 = get_metadata(registry, p1, v1)
        for j in range(n):
            if i == j:
                continue
            p2, v2 = selected_items[j]
            _, conflicts2, provides2 = get_metadata(registry, p2, v2)
            
            for t_name, t_constraint in conflicts1.items():
                t_matcher = parse_constraint(t_constraint)
                if t_name == p2:
                    if t_matcher(v2):
                        return False
                if t_name in provides2:
                    if t_matcher(provides2[t_name]):
                        return False
                        
            for t_name, t_constraint in conflicts2.items():
                t_matcher = parse_constraint(t_constraint)
                if t_name == p1:
                    if t_matcher(v1):
                        return False
                if t_name in provides1:
                    if t_matcher(provides1[t_name]):
                        return False
    return True

def resolve(registry, requirements) -> dict[str, str]:
    root_obligations = sorted(requirements.items())
    
    def search(pending, selected):
        if not pending:
            if check_conflicts(selected, registry):
                return selected
            return None
            
        obligation = pending[0]
        rest_pending = pending[1:]
        name, constraint = obligation
        
        if is_satisfied(name, constraint, selected, registry):
            res = search(rest_pending, selected)
            if res is not None:
                return res
            return None
            
        candidates = get_candidates(name, constraint, registry)
        for cand in candidates:
            if len(cand) == 2:
                r_name, r_ver = cand
            else:
                r_name, r_ver, adv_ver = cand
                
            if r_name in selected and selected[r_name] != r_ver:
                continue
                
            new_selected = selected.copy()
            new_selected[r_name] = r_ver
            
            if not check_conflicts(new_selected, registry):
                continue
                
            reqs, _, _ = get_metadata(registry, r_name, r_ver)
            new_reqs = sorted(reqs.items())
            new_pending = rest_pending + new_reqs
            
            res = search(new_pending, new_selected)
            if res is not None:
                return res
                
        return None

    result = search(root_obligations, {})
    if result is None:
        raise ValueError("No solution exists")
    return dict(result)

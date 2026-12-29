import re
from functools import cmp_to_key

def parse_version(v_str):
    parts = list(map(int, v_str.split('.')))
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])

def compare_versions(v1, v2):
    t1 = parse_version(v1) if isinstance(v1, str) else v1
    t2 = parse_version(v2) if isinstance(v2, str) else v2
    if t1 < t2:
        return -1
    elif t1 > t2:
        return 1
    else:
        return 0

def increment_version_caret(v_str):
    parts = parse_version(v_str)
    idx = -1
    for i, p in enumerate(parts):
        if p != 0:
            idx = i
            break
    if idx == -1:
        idx = len(parts) - 1
    new_parts = list(parts)
    new_parts[idx] += 1
    for i in range(idx + 1, len(new_parts)):
        new_parts[i] = 0
    return tuple(new_parts)

def version_satisfies_clause(v_str, clause):
    clause = clause.strip()
    if clause == '' or clause == '*':
        return True
    
    match = re.match(r'^(==|!=|<=|>=|<|>|\^)\s*(.*)$', clause)
    if not match:
        raise ValueError(f"Invalid clause: {clause}")
    
    op = match.group(1)
    target_v_str = match.group(2).strip()
    
    cmp_res = compare_versions(v_str, target_v_str)
    
    if op == '==':
        return cmp_res == 0
    elif op == '!=':
        return cmp_res != 0
    elif op == '<':
        return cmp_res < 0
    elif op == '<=':
        return cmp_res <= 0
    elif op == '>':
        return cmp_res > 0
    elif op == '>=':
        return cmp_res >= 0
    elif op == '^':
        upper_bound = increment_version_caret(target_v_str)
        return compare_versions(v_str, target_v_str) >= 0 and compare_versions(v_str, upper_bound) < 0
    else:
        return False

def version_satisfies_constraint(v_str, constraint_str):
    if not constraint_str or constraint_str.strip() == '' or constraint_str.strip() == '*':
        return True
    clauses = constraint_str.split(',')
    for clause in clauses:
        if not version_satisfies_clause(v_str, clause):
            return False
    return True

def resolve(registry, requirements) -> dict[str, str]:
    reg = {}
    for r_name, versions in registry.items():
        reg[r_name] = {}
        for v_str, meta in versions.items():
            meta = meta or {}
            reqs = meta.get('requires', {}) or {}
            confs = meta.get('conflicts', {}) or {}
            provs = meta.get('provides', {}) or {}
            reg[r_name][v_str] = {
                'requires': reqs,
                'conflicts': confs,
                'provides': provs
            }
            
    def get_virtual_candidates(v_name):
        cands = []
        for r_name, versions in reg.items():
            for r_ver, meta in versions.items():
                provides = meta['provides']
                if v_name in provides:
                    adv_ver = provides[v_name]
                    cands.append((adv_ver, r_name, r_ver))
        
        def cmp(a, b):
            c = compare_versions(b[0], a[0])
            if c != 0:
                return c
            if a[1] < b[1]:
                return -1
            elif a[1] > b[1]:
                return 1
            return compare_versions(b[2], a[2])
        
        cands.sort(key=cmp_to_key(cmp))
        return cands

    def check_conflicts_partial(selected):
        selected_items = list(selected.items())
        provided_by_selected = {}
        for r_name, r_ver in selected_items:
            provs = reg[r_name][r_ver]['provides']
            for v_name, adv_ver in provs.items():
                provided_by_selected.setdefault(v_name, []).append((r_name, adv_ver))
                
        for i in range(len(selected_items)):
            r_name_a, r_ver_a = selected_items[i]
            meta_a = reg[r_name_a][r_ver_a]
            conflicts_a = meta_a['conflicts']
            
            for j in range(len(selected_items)):
                if i == j:
                    continue
                r_name_b, r_ver_b = selected_items[j]
                meta_b = reg[r_name_b][r_ver_b]
                conflicts_b = meta_b['conflicts']
                
                if r_name_b in conflicts_a:
                    if version_satisfies_constraint(r_ver_b, conflicts_a[r_name_b]):
                        return False
                        
                for v_name, constraint in conflicts_a.items():
                    if v_name in provided_by_selected:
                        for prov_name, adv_ver in provided_by_selected[v_name]:
                            if prov_name == r_name_b:
                                if version_satisfies_constraint(adv_ver, constraint):
                                    return False
                                    
                if r_name_a in conflicts_b:
                    if version_satisfies_constraint(r_ver_a, conflicts_b[r_name_a]):
                        return False
                        
                for v_name, constraint in conflicts_b.items():
                    if v_name in provided_by_selected:
                        for prov_name, adv_ver in provided_by_selected[v_name]:
                            if prov_name == r_name_a:
                                if version_satisfies_constraint(adv_ver, constraint):
                                    return False
        return True

    def is_satisfied(name, constraint, selected):
        if name in reg:
            if name in selected:
                return version_satisfies_constraint(selected[name], constraint)
            return False
        else:
            for r_name, r_ver in selected.items():
                provs = reg[r_name][r_ver]['provides']
                if name in provs:
                    if version_satisfies_constraint(provs[name], constraint):
                        return True
            return False

    def get_candidates(name, constraint):
        if name in reg:
            cands = []
            for v_str in reg[name]:
                if version_satisfies_constraint(v_str, constraint):
                    cands.append(v_str)
            cands.sort(key=parse_version, reverse=True)
            return ('real', name, cands)
        else:
            raw_cands = get_virtual_candidates(name)
            cands = []
            for adv_ver, r_name, r_ver in raw_cands:
                if version_satisfies_constraint(adv_ver, constraint):
                    cands.append((r_name, r_ver, adv_ver))
            return ('virtual', name, cands)

    def search(selected, pending):
        if not pending:
            if check_conflicts_partial(selected):
                return selected
            return None
            
        obligation = pending[0]
        rest_pending = pending[1:]
        
        name, constraint = obligation
        
        if is_satisfied(name, constraint, selected):
            return search(selected, rest_pending)
            
        if name in reg and name in selected:
            return None
            
        cand_type, _, cands = get_candidates(name, constraint)
        
        if cand_type == 'real':
            for v_str in cands:
                if name in selected and selected[name] != v_str:
                    continue
                
                new_selected = dict(selected)
                new_selected[name] = v_str
                
                if not check_conflicts_partial(new_selected):
                    continue
                
                reqs_to_add = sorted(reg[name][v_str]['requires'].items())
                new_pending = rest_pending + reqs_to_add
                
                res = search(new_selected, new_pending)
                if res is not None:
                    return res
            return None
        else:
            for r_name, r_ver, adv_ver in cands:
                if r_name in selected and selected[r_name] != r_ver:
                    continue
                    
                new_selected = dict(selected)
                new_selected[r_name] = r_ver
                
                if not check_conflicts_partial(new_selected):
                    continue
                
                reqs_to_add = sorted(reg[r_name][r_ver]['requires'].items())
                new_pending = rest_pending + reqs_to_add
                
                res = search(new_selected, new_pending)
                if res is not None:
                    return res
            return None

    init_pending = sorted(requirements.items())
    result = search({}, init_pending)
    
    if result is None:
        raise ValueError("No solution exists")
        
    return result

import copy

def parse_version(v_str):
    return tuple(int(x) for x in v_str.split('.'))

def version_str(v_tuple):
    return '.'.join(str(x) for x in v_tuple)

def increment_caret_version(v_tuple):
    # incrementing the first nonzero component (last component for all zeros) and resetting following components to zero
    v = list(v_tuple)
    nonzero_idx = -1
    for i, x in enumerate(v):
        if x != 0:
            nonzero_idx = i
            break
    if nonzero_idx == -1:
        nonzero_idx = len(v) - 1
    v[nonzero_idx] += 1
    for i in range(nonzero_idx + 1, len(v)):
        v[i] = 0
    return tuple(v)

def satisfies_clause(ver_tuple, clause):
    clause = clause.strip()
    if clause == "*" or clause == "":
        return True
    
    # Check operators
    op = None
    target_str = clause
    for op_prefix in ["==", "!=", "<=", ">=", "<", ">"]:
        if clause.startswith(op_prefix):
            op = op_prefix
            target_str = clause[len(op_prefix):].strip()
            break
    if op is None:
        # Default to == if no operator
        op = "=="
        target_str = clause.strip()
        
    target_tuple = parse_version(target_str)
    
    if op == "==":
        return ver_tuple == target_tuple
    elif op == "!=":
        return ver_tuple != target_tuple
    elif op == "<":
        return ver_tuple < target_tuple
    elif op == "<=":
        return ver_tuple <= target_tuple
    elif op == ">":
        return ver_tuple > target_tuple
    elif op == ">=":
        return ver_tuple >= target_tuple
    return False

def satisfies_constraint(ver_tuple, constraint_str):
    if not constraint_str:
        return True
    # Caret expansion
    if constraint_str.startswith("^"):
        v_str = constraint_str[1:].strip()
        lower = parse_version(v_str)
        upper = increment_caret_version(lower)
        # ^lower -> >=lower, <upper
        return ver_tuple >= lower and ver_tuple < upper

    clauses = constraint_str.split(",")
    for clause in clauses:
        if not satisfies_clause(ver_tuple, clause):
            return False
    return True

def resolve(registry, requirements):
    # Deepcopy inputs to ensure immutability
    registry = copy.deepcopy(registry)
    requirements = copy.deepcopy(requirements)

    # Normalize requirements and check if missing names raise ValueError upfront or during resolution
    # Check root requirements names exist in registry (either real or virtual)
    all_real_names = set(registry.keys())
    all_virtual_names = set()
    for real_name, versions in registry.items():
        for v_meta in versions.values():
            provides = v_meta.get("provides", {})
            for virt_name in provides.keys():
                all_virtual_names.add(virt_name)

    for req_name in requirements.keys():
        if req_name not in all_real_names and req_name not in all_virtual_names:
            raise ValueError(f"Package {req_name} not found in registry")

    # Build queue of initial obligations
    # "Start empty with root obligations in ascending name order."
    # Each obligation can be represented as (name, constraint)
    initial_obligations = sorted([(name, constraint) for name, constraint in requirements.items()], key=lambda x: x[0])

    # State:
    # selected_real: dict real_name -> version_str
    # selected_virtual: mapping or providers? Wait, "Different virtual requirements may use different providers."
    # Actually, obligations queue contains (name, constraint).
    # When consuming an obligation (name, constraint):
    # Is name real or virtual?
    # If real:
    #   If already selected, check if selected version satisfies constraint. If yes, done. If no, fail (return None).
    #   If not selected, try matching real candidates descending by version.
    # If virtual:
    #   Does any *currently selected* real package provide this virtual name with a version satisfying constraint?
    #   Wait! "A requirement needs one selected real version or one advertised version matching the entire constraint."
    #   If an already selected package provides it satisfying the constraint, does that satisfy the obligation?
    #   Wait, virtual requirement can be satisfied by a provider already in selected_real, OR we can select a provider package!
    #   Let's check: "For virtual names order by descending advertised version, then ascending real name, then descending real version."
    #   If a virtual name is required, we can satisfy it with an already selected provider OR choose a provider candidate.
    #   Wait, how does provider selection work with the search algorithm?
    #   Let's trace carefully:
    #   If name is virtual:
    #     Check all candidate providers (real packages offering this virtual name with version satisfying constraint).
    #     Candidate providers are ordered by: descending advertised version, then ascending real name, then descending real version.
    #     Wait, what about already selected packages that provide it? If an already selected package provides it, it's already in selected_real (or we can consider it). But if we need to select a provider, we pick one of the available provider candidates (or if one is already selected and satisfies it, we can also consider that "already satisfied" or choose). Wait, if a provider is already selected and satisfies it, does it count as already satisfied? Yes, if a selected real package provides the virtual name and its advertised version satisfies the constraint, the obligation is satisfied!
    #     What if no selected package satisfies it? Then we must select a provider from the registry (or try candidates in order). If a candidate provider is already selected with a different version, conflict / already selected. If not selected, we add the provider package as a selection (which recursively adds its requirements), and check if it provides the virtual name with the right advertised version.

    def get_providers(virt_name, constraint):
        providers = [] # list of (advertised_version_tuple, real_name, real_version_tuple)
        for real_name, versions in registry.items():
            for real_ver_str, v_meta in versions.items():
                provides = v_meta.get("provides", {})
                if virt_name in provides:
                    adv_ver_str = provides[virt_name]
                    adv_ver_tuple = parse_version(adv_ver_str)
                    if satisfies_constraint(adv_ver_tuple, constraint):
                        real_ver_tuple = parse_version(real_ver_str)
                        providers.append((adv_ver_tuple, real_name, real_ver_tuple))
        # "For virtual names order by descending advertised version, then ascending real name, then descending real version."
        # adv_ver descending: -adv_ver_tuple
        # real_name ascending: real_name
        # real_ver descending: -real_ver_tuple
        providers.sort(key=lambda p: (-parse_version(registry[p[1]][version_str(p[2])].get("provides", {})[virt_name]) if False else 0, # wait
                                      )
        # Let's sort explicitly:
        # primary: -adv_ver (descending)
        # secondary: real_name (ascending)
        # tertiary: -real_ver (descending)
        providers.sort(key=lambda item: (-parse_version(registry[item[1]][version_str(item[2])].get("provides", {})[virt_name]),
                                       item[1],
                                       -parse_version(version_str(item[2]))))
        return providers

    def get_real_candidates(real_name, constraint):
        if real_name not in registry:
            return []
        versions = registry[real_name]
        candidates = []
        for v_str in versions.keys():
            v_tuple = parse_version(v_str)
            if satisfies_constraint(v_tuple, constraint):
                candidates.append(v_tuple)
        # descending version
        candidates.sort(reverse=True)
        return candidates

    def check_conflicts(selected_real, registry):
        # "Any matching conflict declared by either of two distinct selected packages forbids the pair, including conflicts against advertised versions."
        selected_items = list(selected_real.items()) # [(name, ver_str), ...]
        for i in range(len(selected_items)):
            name1, ver1 = selected_items[i]
            meta1 = registry[name1][ver1]
            conflicts1 = meta1.get("conflicts", {})
            for name2, constraint2 in conflicts1.items():
                # Does name2 match another selected package or an advertised version of a selected package?
                # If name2 is a real package currently selected:
                if name2 in selected_real:
                    ver2 = selected_real[name2]
                    if satisfies_constraint(parse_version(ver2), constraint2):
                        return False
                # If name2 is a virtual package, does any selected package provide name2 with an advertised version satisfying constraint2?
                for n, v in selected_real.items():
                    provides = registry[n][v].get("provides", {})
                    if name2 in provides:
                        adv_v = provides[name2]
                        if satisfies_constraint(parse_version(adv_v), constraint2):
                            return False
            
            # Also check conflicts declared by package 2 against package 1
            # (already covered symmetrically if we check all pairs or both ways)
        
        # Check reverse conflicts from selected packages against each other
        for j in range(len(selected_items)):
            name2, ver2 = selected_items[j]
            meta2 = registry[name2][ver2]
            conflicts2 = meta2.get("conflicts", {})
            for name1, constraint1 in conflicts2.items():
                if name1 in selected_real:
                    ver1 = selected_real[name1]
                    if satisfies_constraint(parse_version(ver1), constraint1):
                        return False
                for n, v in selected_real.items():
                    provides = registry[n][v].get("provides", {})
                    if name1 in provides:
                        adv_v = provides[name1]
                        if satisfies_constraint(parse_version(adv_v), constraint1):
                            return False
        return True

    def search(queue, selected_real):
        if not queue:
            # Validate final conflicts
            if check_conflicts(selected_real, registry):
                return selected_real
            return None

        # Consume the first pending obligation
        # obligation = (name, constraint)
        obligation = queue[0]
        rest_queue = queue[1:]
        name, constraint = obligation

        # Is name real or virtual?
        if name in all_real_names:
            if name in selected_real:
                v_str = selected_real[name]
                if satisfies_constraint(parse_version(v_str), constraint):
                    # Already satisfied
                    res = search(rest_queue, selected_real)
                    if res is not None:
                        return res
                return None
            else:
                candidates = get_real_candidates(name, constraint)
                for v_tuple in candidates:
                    v_str = version_str(v_tuple)
                    new_selected = dict(selected_real)
                    new_selected[name] = v_str
                    
                    # Quick conflict check on current selection? Or defer? Checking early prunes.
                    if not check_conflicts(new_selected, registry):
                        continue

                    meta = registry[name][v_str]
                    requires = meta.get("requires", {})
                    # "For each compatible addition append its requirements in ascending name order to the end of the pending queue."
                    req_list = sorted([(req_name, req_constraint) for req_name, req_constraint in requires.items()], key=lambda x: x[0])
                    new_queue = rest_queue + req_list
                    
                    res = search(new_queue, new_selected)
                    if res is not None:
                        return res
                return None

        elif name in all_virtual_names:
            # Check if any already selected package provides this virtual name satisfying constraint
            # Or consider provider candidates.
            # Wait, can an already selected package satisfy it?
            satisfied_by_existing = False
            for n, v in selected_real.items():
                provides = registry[n][v].get("provides", {})
                if name in provides:
                    adv_v = provides[name]
                    if satisfies_constraint(parse_version(adv_v), constraint):
                        satisfied_by_existing = True
                        break
            
            if satisfied_by_existing:
                res = search(rest_queue, selected_real)
                if res is not None:
                    return res

            # Also try selecting provider candidates
            providers = get_providers(name, constraint)
            for adv_ver_tuple, real_name, real_ver_tuple in providers:
                real_ver_str = version_str(real_ver_tuple)
                
                # If real_name is already selected with a different version, skip
                if real_name in selected_real:
                    if selected_real[real_name] != real_ver_str:
                        continue
                    # If already selected with same version, does it provide the virtual name?
                    provides = registry[real_name][real_ver_str].get("provides", {})
                    if name not in provides or not satisfies_constraint(parse_version(provides[name]), constraint):
                        continue
                    # Already selected and provides it correctly, no new package added, just proceed with rest_queue
                    res = search(rest_queue, selected_real)
                    if res is not None:
                        return res
                else:
                    new_selected = dict(selected_real)
                    new_selected[real_name] = real_ver_str
                    
                    if not check_conflicts(new_selected, registry):
                        continue
                        
                    meta = registry[real_name][real_ver_str]
                    requires = meta.get("requires", {})
                    req_list = sorted([(req_name, req_constraint) for req_name, req_constraint in requires.items()], key=lambda x: x[0])
                    new_queue = rest_queue + req_list
                    
                    res = search(new_queue, new_selected)
                    if res is not None:
                        return res
            return None
        else:
            # Missing name
            return None

    result = search(initial_obligations, {})
    if result is None:
        raise ValueError("No solution exists")
    return result

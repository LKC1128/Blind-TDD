import copy
import re

def parse_version(v_str):
    return tuple(int(x) for x in v_str.split('.'))

def increment_version(v):
    if v == (0, 0, 0):
        return (0, 0, 1)
    res = list(v)
    for i in range(len(res)):
        if res[i] > 0:
            res[i] += 1
            for j in range(i + 1, len(res)):
                res[j] = 0
            break
    return tuple(res)

def satisfies_clause(v, op, target_v):
    if op == '*':
        return True
    elif op == '==':
        return v == target_v
    elif op == '!=':
        return v != target_v
    elif op == '<':
        return v < target_v
    elif op == '<=':
        return v <= target_v
    elif op == '>':
        return v > target_v
    elif op == '>=':
        return v >= target_v
    elif op == '^':
        upper = increment_version(target_v)
        return target_v <= v < upper
    return False

def satisfies_constraint(v, constraint_str):
    if not constraint_str or constraint_str.strip() == '' or constraint_str.strip() == '*':
        return True
    clauses = constraint_str.split(',')
    for clause in clauses:
        clause = clause.strip()
        if not clause or clause == '*':
            continue
        m = re.match(r'^(==|!=|<=|>=|<|>|\^)\s*(.*)$', clause)
        if not m:
            raise ValueError(f"Invalid clause: {clause}")
        op, v_str = m.groups()
        target_v = parse_version(v_str.strip())
        if not satisfies_clause(v, op, target_v):
            return False
    return True

def resolve(registry, requirements) -> dict[str, str]:
    # registry: real_name -> {version_str: metadata}
    # requirements: {name: constraint}

    # Identify real names vs virtual names
    real_names = set(registry.keys())
    
    # Virtual providers: virtual_name -> list of (virt_v_tuple, real_name, real_ver_tuple, real_ver_str)
    virtual_providers = {}
    for real_name, versions in registry.items():
        for ver_str, meta in versions.items():
            if not meta:
                meta = {}
            provides = meta.get("provides", {})
            for virt_name, adv_ver_str in provides.items():
                if virt_name not in virtual_providers:
                    virtual_providers[virt_name] = []
                virt_v = parse_version(adv_ver_str)
                real_v = parse_version(ver_str)
                virtual_providers[virt_name].append((virt_v, real_name, real_v, ver_str))

    for virt_name in virtual_providers:
        # Order: descending advertised version, then ascending real name, then descending real version.
        # virt_v descending: -virt_v[0], -virt_v[1], -virt_v[2]
        # real_name ascending: item[1]
        # real_v descending: -item[2][0], -item[2][1], -item[2][2]
        virtual_providers[virt_name].sort(key=lambda item: (-item[0][0], -item[0][1], -item[0][2], item[1], -item[2][0], -item[2][1], -item[2][2]))

    # Root obligations: ascending name order
    root_obligations = sorted(requirements.items(), key=lambda x: x[0])

    # Helper to check conflicts between selected packages/providers and a candidate package or provider.
    # Conflicts rule:
    # "Any matching conflict declared by either of two distinct selected packages forbids the pair, including conflicts against advertised versions."
    # Wait, what does this mean?
    # Suppose package A (at version V_A) is selected (or being added).
    # It declares `conflicts` mapping names (real or virtual) to constraints.
    # If another package B (at version V_B, real name != A's real name) is selected, and B's real name or any virtual name provided by B matches the conflict constraint, then A and B conflict.
    # Also, if package B provides a virtual name with an advertised version V_adv, and A conflicts with that virtual name with constraint C, and V_adv satisfies C, then A conflicts with B.
    # Similarly, if B declares a conflict against A or a virtual name provided by A, it's symmetric ("declared by either of two distinct selected packages").
    # What about conflicts against root requirements? Root requirements don't declare conflicts (conflicts are in package metadata "conflicts").
    # Let's verify: does a package conflict with itself? "two distinct selected packages". If it's the same package (same real name), you can't have two versions of the same real name anyway ("At most one version per real name may be installed").
    
    def check_conflicts(selected_real, selected_providers, new_real, new_provider_virt=None):
        # selected_real: dict real_name -> version_str
        # selected_providers: list of (virt_name, adv_ver_str, real_name, real_ver_str) or we can derive from selected_real + metadata.
        # Actually, every selected real package version has metadata (requires, conflicts, provides).
        # Let's inspect all currently selected real packages + the new real package being added (or new provider).
        pass

    # Let's write a robust validation function for a state (selected_real):
    def is_valid_selection(selected_real):
        # Check all pairs of distinct selected real packages for mutual conflicts.
        # For each package A (real_name_A, ver_str_A):
        #   meta_A = registry[real_name_A][ver_str_A]
        #   conflicts_A = meta_A.get("conflicts", {})
        #   provides_A = meta_A.get("provides", {})
        # For each other package B (real_name_B, ver_str_B) [real_name_A != real_name_B]:
        #   meta_B = registry[real_name_B][ver_str_B]
        #   conflicts_B = meta_B.get("conflicts", {})
        #   provides_B = meta_B.get("provides", {})
        #   
        # Does A conflict with B?
        # Check conflicts_A against B:
        #   - For target name N in conflicts_A.keys():
        #     constraint_C = conflicts_A[N]
        #     # Does B match N with constraint_C?
        #     # 1. If N == real_name_B: check if ver_str_B satisfies constraint_C.
        #     # 2. If N is a virtual name provided by B (i.e. N in provides_B): check if advertised version B provides for N satisfies constraint_C.
        #   If yes, conflict!
        # Check conflicts_B against A (symmetric):
        #   - For target name N in conflicts_B.keys():
        #     constraint_C = conflicts_B[N]:
        #     # 1. If N == real_name_A: check if ver_str_A satisfies constraint_C.
        #     # 2. If N is a virtual name provided by A (i.e. N in provides_A): check if advertised version A provides for N satisfies constraint_C.
        #   If yes, conflict!
        
        real_items = list(selected_real.items())
        for i in range(len(real_items)):
            r_a, v_a = real_items[i]
            meta_a = registry[r_a].get(v_a, {})
            conf_a = meta_a.get("conflicts", {})
            prov_a = meta_a.get("provides", {})
            for j in range(i + 1, len(real_items)):
                r_b, v_b = real_items[j]
                meta_b = registry[r_b].get(v_b, {})
                conf_b = meta_b.get("conflicts", {})
                prov_b = meta_b.get("provides", {})

                # Check A's conflicts against B
                for target_name, constraint in conf_a.items():
                    if target_name == r_b:
                        if satisfies_constraint(parse_version(v_b), constraint):
                            return False
                    elif target_name in prov_b:
                        if satisfies_constraint(parse_version(prov_b[target_name]), constraint):
                            return False

                # Check B's conflicts against A
                for target_name, constraint in conf_b.items():
                    if target_name == r_a:
                        if satisfies_constraint(parse_version(v_a), constraint):
                            return False
                    elif target_name in prov_a:
                        if satisfies_constraint(parse_version(prov_a[target_name]), constraint):
                            return False
        return True

    # Search function (DFS with backtracking):
    # state:
    # selected_real: dict real_name -> version_str
    # obligations: list of (name, constraint)
    
    def search(selected_real, obligations):
        if not obligations:
            # Check if all selected packages are mutually non-conflicting (should be maintained, but good to check)
            if is_valid_selection(selected_real):
                return selected_real
            return None

        # Consume the first pending obligation
        obs_name, obs_constraint = obligations[0]
        remaining_obs = obligations[1:]

        # Check if already satisfied:
        # "If already satisfied, continue without additions."
        # When is an obligation (obs_name, obs_constraint) already satisfied?
        # 1. If obs_name is in real_names:
        #    - If obs_name is in selected_real:
        #      installed_v = parse_version(selected_real[obs_name])
        #      if satisfies_constraint(installed_v, obs_constraint):
        #          # Already satisfied!
        #          res = search(selected_real, remaining_obs)
        #          if res is not None:
        #              return res
        #      else:
        #          # Conflict with installed version -> branch fails
        #          return None
        # 2. If obs_name is a virtual name (or in virtual_providers, or not in real_names):
        #    - Is there any already selected real package that provides obs_name with an advertised version satisfying obs_constraint?
        #      Let's check all r_name, v_str in selected_real:
        #          meta = registry[r_name].get(v_str, {})
        #          provides = meta.get("provides", {})
        #          if obs_name in provides:
        #              if satisfies_constraint(parse_version(provides[obs_name]), obs_constraint):
        #                  # Already satisfied by an already selected package!
        #                  res = search(selected_real, remaining_obs)
        #                  if res is not None:
        #                      return res

        # If not already satisfied (or even if satisfied, wait! Does DFS try both satisfying via existing and satisfying via new addition if not already satisfied?
        # Wait, "If already satisfied, continue without additions. Otherwise consider matching real candidates...").
        # Note: "If already satisfied, continue without additions." is an imperative step when consuming the first pending obligation.
        # If it IS already satisfied, we do NOT consider candidates/additions; we simply continue with `remaining_obs`.
        # If it is NOT already satisfied, we consider candidates/additions.
        # Wait, what if an obligation *could* be satisfied by an existing selection OR by a new selection?
        # Spec says: "If already satisfied, continue without additions. Otherwise consider matching real candidates..."
        # This is deterministic: if it's already satisfied by current selections, we don't add anything (we don't branch/explore adding another package). That's a key efficiency / resolution rule!
        
        satisfied = False
        if obs_name in real_names:
            if obs_name in selected_real:
                installed_v = parse_version(selected_real[obs_name])
                if satisfies_constraint(installed_v, obs_constraint):
                    satisfied = True
                else:
                    return None # installed version violates constraint
        else:
            # Check virtual providers among selected_real
            for r_name, v_str in selected_real.items():
                meta = registry[r_name].get(v_str, {})
                provides = meta.get("provides", {})
                if obs_name in provides:
                    if satisfies_constraint(parse_version(provides[obs_name]), obs_constraint):
                        satisfied = True
                        break

        if satisfied:
            return search(selected_real, remaining_obs)

        # Otherwise, not already satisfied. Consider candidates.
        if obs_name in real_names:
            # Real candidates: matching real candidates by descending version.
            versions = registry[obs_name]
            # sort versions descending numerically
            sorted_ver_strs = sorted(versions.keys(), key=parse_version, reverse=True)
            for v_str in sorted_ver_strs:
                v = parse_version(v_str)
                if satisfies_constraint(v, obs_constraint):
                    # Try adding this candidate
                    new_selected = dict(selected_real)
                    new_selected[obs_name] = v_str
                    if is_valid_selection(new_selected):
                        meta = versions[v_str]
                        if not meta:
                            meta = {}
                        requires = meta.get("requires", {})
                        # Append its requirements in ascending name order to the end of the pending queue.
                        sorted_reqs = sorted(requires.items(), key=lambda x: x[0])
                        new_obligations = remaining_obs + sorted_reqs
                        
                        res = search(new_selected, new_obligations)
                        if res is not None:
                            return res
            return None # No candidate worked
        else:
            # Virtual name: order by descending advertised version, then ascending real name, then descending real version.
            providers = virtual_providers.get(obs_name, [])
            for virt_v, r_name, real_v, real_v_str in providers:
                if satisfies_constraint(virt_v, obs_constraint):
                    # Trying this provider means ensuring real package r_name is selected at real_v_str.
                    if r_name in selected_real:
                        if selected_real[r_name] != real_v_str:
                            # Conflict: real package already installed at a different version
                            continue
                        else:
                            # Already installed at this version. Adding provider adds no new package selection,
                            # but does it add requirements of r_name?
                            # Wait! If real package r_name is already selected, its requirements were already added when r_name was installed.
                            # So we just continue search with remaining_obs.
                            new_selected = dict(selected_real)
                            if is_valid_selection(new_selected):
                                res = search(new_selected, remaining_obs)
                                if res is not None:
                                    return res
                    else:
                        # Real package not yet selected. Select r_name at real_v_str.
                        new_selected = dict(selected_real)
                        new_selected[r_name] = real_v_str
                        if is_valid_selection(new_selected):
                            meta = registry[r_name].get(real_v_str, {})
                            if not meta:
                                meta = {}
                            requires = meta.get("requires", {})
                            sorted_reqs = sorted(requires.items(), key=lambda x: x[0])
                            new_obligations = remaining_obs + sorted_reqs
                            
                            res = search(new_selected, new_obligations)
                            if res is not None:
                                return res
            return None

    solution = search({}, root_obligations)
    if solution is None:
        raise ValueError("No solution exists")
    return solution

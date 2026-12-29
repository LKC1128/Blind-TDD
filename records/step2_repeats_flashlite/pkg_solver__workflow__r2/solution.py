import re
from collections import defaultdict

def parse_version(v_str):
    """Parse a canonical three-component unsigned decimal version string into a tuple of ints."""
    return tuple(int(x) for x in v_str.split('.'))

def format_version(v_tuple):
    return ".".join(str(x) for x in v_tuple)

def increment_version(v_tuple):
    """
    ^ operator helper:
    Increment the first nonzero component (last component for all zeros) 
    and reset following components to zero.
    """
    if v_tuple == (0, 0, 0):
        return (0, 0, 1) # wait, what is incrementing all zeros? 
        # "incrementing the first nonzero component (last component for all zeros) and resetting following components to zero."
        # For (0,0,0), first nonzero component doesn't exist, so last component is index 2, incrementing gives (0,0,1).
    v = list(v_tuple)
    for i in range(len(v)):
        if v[i] != 0:
            v[i] += 1
            for j in range(i + 1, len(v)):
                v[j] = 0
            return tuple(v)
    # If all zeros:
    v[-1] += 1
    return tuple(v)

def compare_versions(v1, v2):
    if v1 < v2:
        return -1
    elif v1 > v2:
        return 1
    return 0

def satisfies_clause(version_str, clause):
    clause = clause.strip()
    if clause == "*" or clause == "":
        return True
    
    # Operators: ==, !=, <=, >=, <, >, ^
    m = re.match(r'^(==|!=|<=|>=|<|>|\^)\s*(.+)$', clause)
    if not m:
        # Maybe just a version number? Wait, spec says: 
        # "A clause is * or an operator immediately followed by a version."
        # But what if someone writes just a version or something? Spec: "an operator immediately followed by a version".
        # We can handle operators strictly.
        raise ValueError(f"Invalid clause: {clause}")
    
    op, v_target_str = m.groups()
    v = parse_version(version_str)
    t = parse_version(v_target_str)
    
    if op == '==':
        return v == t
    elif op == '!=':
        return v != t
    elif op == '<':
        return v < t
    elif op == '<=':
        return v <= t
    elif op == '>':
        return v > t
    elif op == '>=':
        return v >= t
    elif op == '^':
        # ^ includes its lower bound and excludes the next version obtained by incrementing 
        # the first nonzero component (last component for all zeros) and resetting following components to zero.
        # e.g., ^1.2.3 means >= 1.2.3 and < 2.0.0
        # ^0.2.3 means >= 0.2.3 and < 0.3.0
        # ^0.0.3 means >= 0.0.3 and < 0.0.4
        # ^0.0.0 means >= 0.0.0 and < 0.0.1
        upper = increment_version(t)
        return t <= v < upper
    else:
        return False

def satisfies_constraint(version_str, constraint_str):
    if not constraint_str or not constraint_str.strip():
        return True
    clauses = constraint_str.split(',')
    for clause in clauses:
        if not satisfies_clause(version_str, clause):
            return False
    return True

def resolve(registry, requirements):
    """
    Resolve dependencies and return a fresh mapping from selected real package names to version strings.
    Raise ValueError if no solution exists.
    """
    # registry: real name -> { version_str: metadata_dict }
    # metadata_dict fields: "requires", "conflicts", "provides" (optional, defaulting to empty mappings)
    # requirements: mapping from names (real or virtual) to constraint strings.

    # Pre-index provides: virtual_name -> list of (real_name, real_version, advertised_version)
    # "provides maps virtual names to advertised version strings."
    virtual_providers = defaultdict(list)
    for real_name, versions in registry.items():
        for ver_str, meta in versions.items():
            provides = meta.get("provides", {})
            for virt_name, adv_ver in provides.items():
                virtual_providers[virt_name].append((real_name, ver_str, adv_ver))

    # Sort virtual providers according to search semantics:
    # "For virtual names order by descending advertised version, then ascending real name, then descending real version."
    for virt_name in virtual_providers:
        virtual_providers[virt_name].sort(key=lambda item: (parse_version(item[2]), item[0], parse_version(item[1])), reverse=True)
        # Wait: descending advertised version (reverse=True for adv_ver), ascending real name (reverse=False for real_name), descending real version (reverse=True for real_ver).
        # Python sort doesn't easily do mixed ascending/descending per key unless we negate/invert or use custom keys.
        # Let's write a proper sort key function or multiple passes / cmp_to_key.

    def sort_virtual_providers(providers):
        # providers is a list of (real_name, real_version, adv_ver)
        # We want:
        # 1. descending advertised version (adv_ver)
        # 2. ascending real name (real_name)
        # 3. descending real version (real_ver)
        def key_func(p):
            real_n, real_v, adv_v = p
            # To sort descending for adv_v and real_v, we can invert numeric tuples if we want, or use custom wrapper.
            # Since versions are tuples of ints, we can negate them or use a tuple representation.
            # Wait, real_name is a string (ascending -> normal string).
            return (parse_version(adv_v), real_n, parse_version(real_v))
        
        # Let's sort manually or with custom key:
        # desc adv_v -> highest first (-parse_version(adv_v))
        # asc real_n -> lowest first (real_n)
        # desc real_v -> highest first (-parse_version(real_v))
        return sorted(providers, key=lambda p: (
            tuple(-x for x in parse_version(p[2])),
            p[0],
            tuple(-x for x in parse_version(p[1]))
        ))

    for virt_name in virtual_providers:
        virtual_providers[virt_name] = sort_virtual_providers(virtual_providers[virt_name])

    # Root obligations:
    # "Start empty with root obligations in ascending name order."
    # An obligation is a requirement: (name, constraint_str)
    root_obligations = []
    for name in sorted(requirements.keys()):
        root_obligations.append((name, requirements[name]))

    # We need a depth-first search exploring choices.
    # State consists of:
    # - selected: dict real_name -> version_str
    # - pending_obligations: list of (name, constraint_str)
    # - provided_virtuals: dict virt_name -> set of (real_name, adv_ver) or similar, or tracked via selected packages.
    # Wait, can multiple real packages provide the same virtual name?
    # "Different virtual requirements may use different providers."
    # If a real package is selected, its provides are active.

    def get_active_virtuals(selected):
        # returns dict or mapping of virt_name -> list of (adv_ver, real_name, real_ver) or similar
        # Actually, let's check what virtual providers are active given selected real packages.
        active = defaultdict(list)
        for r_name, r_ver in selected.items():
            meta = registry[r_name].get(r_ver, {})
            provides = meta.get("provides", {})
            for virt_name, adv_ver in provides.items():
                active[virt_name].append((adv_ver, r_name, r_ver))
        return active

    def check_conflicts(selected):
        # Check conflicts between all selected real packages (and advertised versions?).
        # "Any matching conflict declared by either of two distinct selected packages forbids the pair, including conflicts against advertised versions."
        # Wait! How do conflicts work with virtual names or advertised versions or real packages?
        # Let's re-read carefully:
        # "Any matching conflict declared by either of two distinct selected packages forbids the pair, including conflicts against advertised versions."
        # A package declares conflicts: "conflicts" maps names to constraints.
        # The name in conflicts can be a real name or virtual name! (or does it apply to selected real packages and advertised versions providing virtual names?)
        # Let's check: if Package A declares conflict against Package B (real or virtual) with constraint C, does it forbid if B (or an advertised version of virtual B) matches C?
        # Let's check all pairs of selected packages, and also selected packages vs advertised virtual providers (or all available/active packages?).
        # Wait, "Any matching conflict declared by either of two distinct selected packages forbids the pair, including conflicts against advertised versions."
        # Let's break down what entities can conflict or be conflicted:
        # Selected packages: each selected real package has metadata with "conflicts" (mapping name -> constraint).
        # Also, does a selected package conflict with another selected package? Or with an advertised version?
        # "Any matching conflict declared by either of two distinct selected packages forbids the pair, including conflicts against advertised versions."
        # This means: if Package X (selected) declares a conflict against Y, and Y is another selected package (real) OR Y is an advertised provider (virtual version), does it conflict?
        # Wait, let's analyze all candidates / selected items.
        pass

    # Let's do a clean recursive DFS helper:
    # search(pending_obligations, selected)
    # But wait, we need to respect:
    # "Consume the first pending obligation. If already satisfied, continue without additions."
    # "Otherwise consider matching real candidates by descending version."
    # "For virtual names order by descending advertised version, then ascending real name, then descending real version."
    # "For each compatible addition append its requirements in ascending name order to the end of the pending queue."
    # "The first complete valid branch in depth-first order wins."
    # "An unsuccessful branch contributes no selections or obligations."
    # "Only add packages needed by a pending obligation."

    def search(pending, selected):
        if not pending:
            # Check consistency / conflicts across all selected packages
            if validate_conflicts(selected):
                return selected
            return None

        # Consume the first pending obligation
        (name, constraint) = pending[0]
        rest_pending = pending[1:]

        # Is this obligation already satisfied?
        # "A requirement needs one selected real version or one advertised version matching the entire constraint."
        if is_satisfied(name, constraint, selected):
            res = search(rest_pending, selected)
            if res is not None:
                return res
            return None

        # Not already satisfied. We need to find matching candidates for `name`.
        # Is `name` a real name or virtual name or missing?
        # "Names are case sensitive, real and virtual namespaces are disjoint. A missing name has no candidates."
        
        candidates = get_candidates(name, constraint, selected)
        # candidates is a list of candidate items to try in order.
        # For real name: matching versions descending.
        # For virtual name: matching providers ordered by descending advertised version, then ascending real name, then descending real version.

        for cand in candidates:
            # cand can be:
            # - For real name: (real_name, version_str)
            # - For virtual name: provider realization that might require installing a real package, OR using an already selected real package!
            # Wait! If a virtual requirement is satisfied by an already selected real package (or if we select a real package to provide it), how does that work?
            # Wait, if it's already satisfied, `is_satisfied` handles it. If not already satisfied, selecting a provider means installing/selecting that real package (if not already selected).
            # What if the real package is already selected, but its advertised version didn't satisfy the constraint before (or did it?)?
            # Wait, if a real package is already selected and provides the virtual name with an advertised version matching the constraint, `is_satisfied` would have returned True!
            # So if `is_satisfied` returned False, any provider we consider will either be:
            # 1. A real package not yet selected, whose version provides the virtual name matching the constraint.
            # 2. (Can a real package be selected without satisfying the virtual requirement? If it was already selected and didn't provide/match, well, if it now provides/matches, why wasn't it satisfied? If it wasn't selected, selecting it adds it).
            # Wait, what if the requirement is for a real name `R`? Then candidates are versions of `R`. If `R` is already selected with version `V`:
            # Wait! If `R` is already selected with version `V`, does `is_satisfied` return True? Yes, because `V` satisfies constraint for `R`.
            # So `is_satisfied` covers all cases where `name` (real or virtual) is already satisfied by current selections.
            # Therefore, when `is_satisfied` is False, any candidate we pick for `name` will involve selecting a real package (either installing a new one, or if virtual, selecting the provider real package).
            # Wait, can a virtual requirement be satisfied by an already selected real package whose advertised version matches? If so, `is_satisfied` would be True.
            # So selecting a candidate means:
            # - If candidate is real package `R` with version `V`:
            #   Check if `R` is already selected with a different version -> conflict/invalid (at most one version per real name may be installed).
            #   Check conflicts / dependencies.
            # - If candidate is virtual provider (real_name `R`, version `V`, adv_ver):
            #   If `R` is already selected with version `V'`, check if `V' == V`. If `R` is selected with a different version, invalid. If `R` is not selected, select `R` with version `V`.

            new_selected, new_obligations = try_candidate(name, constraint, cand, selected, rest_pending)
            if new_selected is not None:
                res = search(new_obligations, new_selected)
                if res is not None:
                    return res

        return None

    def is_satisfied(name, constraint, selected):
        # Is `name` satisfied by `selected`?
        # Check if real name is in selected and its version satisfies constraint.
        if name in selected:
            ver = selected[name]
            return satisfies_constraint(ver, constraint)
        
        # Check if virtual name is provided by any selected package with an advertised version satisfying constraint.
        active = get_active_virtuals(selected)
        if name in active:
            for adv_ver, r_name, r_ver in active[name]:
                if satisfies_constraint(adv_ver, constraint):
                    return True
        return False

    def get_candidates(name, constraint, selected):
        # Return ordered list of candidates for `name` meeting `constraint`.
        candidates = []
        
        if name in registry:
            # Real name
            # "matching real candidates by descending version."
            versions = sorted(registry[name].keys(), key=parse_version, reverse=True)
            for v_str in versions:
                if satisfies_constraint(v_str, constraint):
                    candidates.append(("real", name, v_str))
        elif name in virtual_providers:
            # Virtual name
            # "For virtual names order by descending advertised version, then ascending real name, then descending real version."
            providers = virtual_providers[name]
            for r_name, r_ver, adv_ver in providers:
                if satisfies_constraint(adv_ver, constraint):
                    candidates.append(("virtual", name, r_name, r_ver, adv_ver))
        
        return candidates

    def try_candidate(req_name, req_constraint, cand, selected, rest_pending):
        # Extract target real package and version to add/check
        if cand[0] == "real":
            _, r_name, r_ver = cand
        else:
            _, virt_name, r_name, r_ver, adv_ver = cand

        # Check if real package `r_name` is already selected with a different version
        if r_name in selected:
            if selected[r_name] != r_ver:
                return None, None
            # If already selected with same version, no new selection needed, but we still need to make sure its requirements are met?
            # Wait, if it's already selected, its requirements were already added when it was first selected.
            # But wait! Does selecting a package add its requirements?
            # "For each compatible addition append its requirements in ascending name order to the end of the pending queue."
            # If `r_name` is already selected (with same version), do we re-add its requirements?
            # Usually, dependency solvers only add requirements upon initial addition, or idempotently. But wait, if it's already selected, is it a "compatible addition"?
            # Wait, if `r_name` is already selected, it's already part of selections. If we don't need to add it anew, `new_selected = selected`. What about requirements?
            # Wait, if `r_name` was already selected, its requirements are already satisfied or in queue.
            # Let's check: if `r_name` in selected and selected[r_name] == r_ver:
            # Can this happen? If `is_satisfied` was False, could `r_name` already be selected?
            # For a real requirement `req_name`, if `r_name` (which is `req_name`) was already selected with `r_ver`, then `is_satisfied` would be True! So `is_satisfied` would have caught it.
            # For a virtual requirement, `r_name` might be already selected (providing another virtual name or something), but not providing this virtual name with the required adv_ver (or not providing it at all). If `r_name` is already selected with a version that *does* provide this virtual name, why didn't `is_satisfied` return True? Because `is_satisfied` checks if *any* active virtual provider matches the constraint. If one did, `is_satisfied` would be True. So if `is_satisfied` is False, no active virtual provider matches the constraint. Thus, if `r_name` is already selected, its current version does NOT provide a matching advertised version. But wait, can `r_name` have multiple versions? At most one version per real name may be installed. So if `r_name` is already selected with version `V'`, and candidate has version `V` (where `V != V'`), `selected[r_name] != r_ver` triggers return None. If `V == V'`, then `r_name`'s version provides this virtual name, so `is_satisfied` would have been True.
            # Therefore, when `is_satisfied` is False, `r_name` is guaranteed NOT to be in `selected` (or if it is, it's invalid/handled).
            pass

        if r_name in selected and selected[r_name] != r_ver:
            return None, None

        # Create new selected dict
        new_selected = dict(selected)
        new_selected[r_name] = r_ver

        # Get requirements of the added package
        meta = registry[r_name].get(r_ver, {})
        pkg_requires = meta.get("requires", {})

        # "For each compatible addition append its requirements in ascending name order to the end of the pending queue."
        # Note: pending queue currently has `rest_pending`. We append `pkg_requires` in ascending name order to the end of `rest_pending`.
        new_pending = list(rest_pending)
        for req_n in sorted(pkg_requires.keys()):
            new_pending.append((req_n, pkg_requires[req_n]))

        return new_selected, new_pending

    def validate_conflicts(selected):
        """
        Check all selected packages against conflicts rules:
        "Any matching conflict declared by either of two distinct selected packages forbids the pair, including conflicts against advertised versions."
        """
        # Let's collect all active entities and their conflict declarations.
        # Selected packages are real packages. Each has declared conflicts (mapping name -> constraint).
        # Also, what about advertised versions of virtual packages? Do virtual providers declare conflicts?
        # Spec: "Metadata fields are optional, defaulting to empty mappings. 'requires' and 'conflicts' map names to constraints, as does the root requirements dictionary. 'provides' maps virtual names to advertised version strings."
        # Metadata dicts belong to real package versions in the registry.
        # So each selected real package version has metadata with "conflicts" (and "requires", "provides").
        # Also, do advertised versions have conflicts? Metadata is per real package version. When a real package version provides a virtual name, does it also declare conflicts? Yes, the metadata of that real package version defines its conflicts.
        # What about "including conflicts against advertised versions"?
        # Let's re-read carefully:
        # "Any matching conflict declared by either of two distinct selected packages forbids the pair, including conflicts against advertised versions."
        # This means:
        # Suppose Package A (selected) declares a conflict against X with constraint C.
        # Does X match another selected real package (with its version)? Or does X match an advertised version of a virtual package provided by another selected package (or any available package / active provider)?
        # Wait! "conflicts against advertised versions" means if A conflicts with virtual name V (or real name X), and an advertised version (or selected package) matches constraint C, is it forbidden?
        # Let's check both cases for X:
        # 1. X is a real package (selected or available? Wait, conflicts declared by *selected* packages. Does it forbid if another *selected* package matches, or any package?).
        # "Any matching conflict declared by either of two distinct selected packages forbids the pair, including conflicts against advertised versions."
        # Let's parse this sentence precisely:
        # - "either of two distinct selected packages": say P1 and P2 are two distinct selected packages.
        # - "conflicts declared by either": P1 declares a conflict against X (matching P2), or P2 declares a conflict against X (matching P1).
        # - "including conflicts against advertised versions": X can be a virtual name whose advertised version (provided by P2, or provided by any package/advertised version) matches the conflict constraint!
        # Wait, if P1 declares a conflict against virtual name V with constraint C, and P2 provides V with advertised version V_adv that satisfies C, does that forbid the pair (P1, P2)? Or does it forbid P1 being selected together with that advertised version / provider?
        # Wait, "forbids the pair" refers to the pair of selected packages (P1 and P2)!
        # Let's check: if P1 conflicts with V (matching P2's advertised version for V), then the pair of selected packages (P1, P2) is forbidden.
        # What if P1 conflicts with real package R (matching P2's version), then the pair (P1, P2) is forbidden.
        # What if a selected package conflicts with an advertised version of a virtual package *not* necessarily provided by another selected package? But wait, if a virtual package is advertised, who provides it? A real package. Is that real package selected?
        # In package resolution, unselected packages aren't part of the solution. But what if a virtual package is advertised by an unselected package? Wait, can unselected packages' advertised versions trigger conflicts with selected packages?
        # "Any matching conflict declared by either of two distinct selected packages forbids the pair, including conflicts against advertised versions."
        # Notice: "two distinct *selected* packages".
        # Between two distinct selected packages P1 and P2:
        # P1 may declare a conflict against some name N with constraint C.
        # Does P2 match (N, C)?
        # P2 matches (N, C) if:
        # - N is real name of P2, and P2's version satisfies C.
        # - OR N is a virtual name provided by P2, and P2's advertised version for N satisfies C.
        # Similarly, P2 may declare a conflict against N with constraint C, and P1 matches (N, C) (either real version of P1 or advertised version provided by P1).
        # If any such conflict matches between any two distinct selected packages P1 and P2, the pair (P1, P2) is forbidden (so the set of selected packages is invalid).
        
        selected_items = list(selected.items()) # list of (r_name, r_ver)
        n_sel = len(selected_items)
        
        for i in range(n_sel):
            r_name_i, r_ver_i = selected_items[i]
            meta_i = registry[r_name_i].get(r_ver_i, {})
            conflicts_i = meta_i.get("conflicts", {})
            
            for j in range(n_sel):
                if i == j:
                    continue
                r_name_j, r_ver_j = selected_items[j]
                meta_j = registry[r_name_j].get(r_ver_j, {})
                
                # Check if package i's conflicts forbid package j
                for c_name, c_constraint in conflicts_i.items():
                    # Does package j match (c_name, c_constraint)?
                    if matches_package(c_name, c_constraint, r_name_j, r_ver_j, registry):
                        return False # Conflict found!
                        
                # Check if package j's conflicts forbid package i
                for c_name, c_constraint in conflicts_j.items():
                    if matches_package(c_name, c_constraint, r_name_i, r_ver_i, registry):
                        return False # Conflict found!

        return True

    def matches_package(c_name, c_constraint, r_name, r_ver, registry):
        # Does package (r_name, r_ver) match conflict name `c_name` and `c_constraint`?
        # 1. If c_name is the real name of the package (`r_name`):
        if c_name == r_name:
            return satisfies_constraint(r_ver, c_constraint)
        
        # 2. If c_name is a virtual name provided by package (`r_name`, `r_ver`):
        meta = registry[r_name].get(r_ver, {})
        provides = meta.get("provides", {})
        if c_name in provides:
            adv_ver = provides[c_name]
            return satisfies_constraint(adv_ver, c_constraint)
            
        return False

    # Run search starting with root obligations and empty selections
    result = search(root_obligations, {})
    if result is None:
        raise ValueError("No solution exists")
    
    # Return a fresh mapping from selected real package names to version strings.
    return dict(result)

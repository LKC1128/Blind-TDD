import re

def parse_version(v_str):
    """Parses a version string into a tuple of integers."""
    return tuple(int(part) for part in v_str.split('.'))

def compare_versions(v1, v2):
    """Compares two version tuples or strings."""
    t1 = v1 if isinstance(v1, tuple) else parse_version(v1)
    t2 = v2 if isinstance(v2, tuple) else parse_version(v2)
    if t1 < t2:
        return -1
    elif t1 > t2:
        return 1
    return 0

def increment_component(v_tuple):
    """
    Computes the upper bound for caret (^) operator:
    'includes its lower bound and excludes the next version obtained by incrementing 
    the first nonzero component (last component for all zeros) and resetting following components to zero.'
    """
    lst = list(v_tuple)
    # Find first nonzero component
    idx = -1
    for i, val in enumerate(lst):
        if val != 0:
            idx = i
            break
    if idx == -1:
        # All zeros: increment last component
        idx = len(lst) - 1
    
    lst[idx] += 1
    for i in range(idx + 1, len(lst)):
        lst[i] = 0
    return tuple(lst)

def satisfies_clause(v_str, clause):
    """Check if version v_str satisfies a single clause."""
    clause = clause.strip()
    if clause == '*' or not clause:
        return True
    
    # Match operators and version
    m = re.match(r'^(==|!=|<=|>=|<|>|\^)\s*(.+)$', clause)
    if not m:
        # maybe just a version without operator? Usually constraints have operators, but let's handle if needed.
        # SPEC says: "An operator immediately followed by a version. Operators == != < <= > >= have their usual meanings. ^ includes..."
        # But what if there is no operator? Treat as == or fail? Let's assume standard operators.
        return False
    
    op, target_v_str = m.groups()
    target_v_str = target_v_str.strip()
    
    v = parse_version(v_str)
    target = parse_version(target_v_str)
    
    comp = compare_versions(v, target)
    
    if op == '==':
        return comp == 0
    elif op == '!=':
        return comp != 0
    elif op == '<':
        return comp < 0
    elif op == '<=':
        return comp <= 0
    elif op == '>':
        return comp > 0
    elif op == '>=':
        return comp >= 0
    elif op == '^':
        # ^ includes its lower bound and excludes the next version obtained by incrementing
        # the first nonzero component and resetting following components to zero.
        # So v >= target and v < upper_bound
        upper = increment_component(target)
        return comp >= 0 and compare_versions(v, upper) < 0
    return False

def satisfies_constraint(v_str, constraint_str):
    """Check if version v_str satisfies a comma-separated constraint string."""
    if not constraint_str or constraint_str.strip() == '*':
        return True
    clauses = constraint_str.split(',')
    for clause in clauses:
        if not satisfies_clause(v_str, clause):
            return False
    return True

def resolve(registry, requirements):
    """
    Resolve dependencies and return a fresh mapping from selected real package names to version strings.
    Raise ValueError if no solution exists.
    """
    # Helper to gather all virtual providers and real package versions.
    # registry: real_name -> {version -> metadata}
    # metadata: {"requires": {...}, "conflicts": {...}, "provides": {...}}
    
    # Let's organize registry and virtual mappings.
    # Virtual names map to list of (advertised_version, real_name, real_version, metadata)
    
    # Pre-calculate virtual providers for quick lookup and sorting:
    # "For virtual names order by descending advertised version, then ascending real name, then descending real version."
    virtual_providers = {} # virtual_name -> list of dicts/tuples
    
    for r_name, versions_dict in registry.items():
        for r_ver, meta in versions_dict.items():
            if not meta:
                meta = {}
            provides = meta.get('provides', {})
            for v_name, v_ver in provides.items():
                if v_name not in virtual_providers:
                    virtual_providers[v_name] = []
                virtual_providers[v_name].append({
                    'v_ver': v_ver,
                    'r_name': r_name,
                    'r_ver': r_ver,
                    'meta': meta
                })
                
    for v_name in virtual_providers:
        virtual_providers[v_name].sort(key=lambda x: (
            parse_version(x['v_ver']),
            x['r_name'],
            parse_version(x['r_ver'])
        ), reverse=True)
        # Wait, sort key tuple:
        # descending advertised version -> negate or reverse? 
        # Python sort ascending by default. To order by descending adv ver, ascending real name, descending real ver:
        # We can custom sort or use keys. Let's do a proper comparator or key wrapper.
        pass

    # Better virtual provider sorting function:
    def sort_virtual_providers(providers_list):
        # order by descending advertised version, then ascending real name, then descending real version.
        # We can sort using a key or cmp_to_key, or since tuples compare element-by-element:
        # (-v_ver_tuple, r_name, -r_ver_tuple)
        def key_func(p):
            return (
                tuple(-x for x in parse_version(p['v_ver'])), # negative for descending
                p['r_name'],                                  # ascending
                tuple(-x for x in parse_version(p['r_ver']))  # negative for descending
            )
        return sorted(providers_list, key=key_func)

    for v_name in virtual_providers:
        virtual_providers[v_name] = sort_virtual_providers(virtual_providers[v_name])

    # Real candidates for each real name:
    # "matching real candidates by descending version"
    real_candidates = {}
    for r_name, versions_dict in registry.items():
        sorted_vers = sorted(versions_dict.keys(), key=parse_version, reverse=True)
        real_candidates[r_name] = sorted_vers

    # Root obligations:
    # "Start empty with root obligations in ascending name order."
    # Obligations are pairs/tuples representing a requirement for a name (real or virtual) with a constraint.
    # "Consumer the first pending obligation. If already satisfied, continue without additions. 
    # Otherwise consider matching real candidates by descending version. For virtual names order by descending advertised version, then ascending real name, then descending real version. 
    # For each compatible addition append its requirements in ascending name order to the end of the pending queue."
    
    initial_obligations = []
    for req_name in sorted(requirements.keys()):
        constraint = requirements[req_name]
        initial_obligations.append((req_name, constraint))

    # We need a backtracking search or DFS finding the first complete valid branch.
    # State per node in DFS:
    # - installed: dict mapping real_name -> version_string
    # - virtual_selected: dict mapping virtual_name -> (advertised_version, real_name, real_version) (if needed for tracking provider)
    # - pending: list of obligations (name, constraint)
    # - active_constraints: dict mapping name (real or virtual?) or tracking satisfaction.
    # Wait, how are obligations checked if already satisfied?
    # "A requirement needs one selected real version or one advertised version matching the entire constraint."
    # If an obligation (name, constraint) is encountered:
    # 1. Check if name is real and currently installed version satisfies constraint.
    # 2. Or check if name is virtual and some provider is currently selected (or can be satisfied) whose advertised version satisfies constraint?
    # Wait! Let's re-read carefully:
    # "A requirement needs one selected real version or one advertised version matching the entire constraint."
    # "Consume the first pending obligation. If already satisfied, continue without additions."
    # If name is real and already installed with version v, does v satisfy constraint? If yes, satisfied!
    # If name is virtual, if a provider for this virtual name is already selected in this branch and its advertised version satisfies constraint, is it satisfied? Or does virtual requirement need a provider?
    # Wait, virtual requirements: "Different virtual requirements may use different providers."
    # If a virtual requirement comes in, does it just need *some* provider (either already selected provider if it matches, or selecting a new provider)?
    # Wait, if a virtual requirement is already satisfied by an *existing* selected provider (or any provider?), let's check:
    # "A requirement needs one selected real version or one advertised version matching the entire constraint."
    # If name is a virtual name, and a provider is already selected whose advertised version matches the constraint, is it satisfied?
    # Wait, what if multiple different virtual requirements require the same virtual name with different constraints?
    # "Different virtual requirements may use different providers." / or they can use the same provider if it matches.
    # But wait, if a virtual name is required, does it require a provider to be active?
    # Let's trace how virtual requirements work in package resolution:
    # When a virtual requirement `v_name: constraint` is processed:
    # If there is already a selected provider for `v_name` (or multiple? Wait, can multiple providers be selected for the same virtual name? "At most one version per real name may be installed", but what about virtual names? Multiple real packages can provide the same virtual name. Can multiple real packages providing the same virtual name be installed simultaneously? Yes, unless they conflict. But does a virtual requirement require a new provider, or is any currently installed/selected provider that matches sufficient? Or does a virtual requirement trigger provider selection if not satisfied?)
    # Let's re-read SPEC very carefully on virtual names and obligations:
    # "A requirement needs one selected real version or one advertised version matching the entire constraint."
    # "Consume the first pending obligation. If already satisfied, continue without additions. Otherwise consider matching real candidates by descending version. For virtual names order by descending advertised version, then ascending real name, then descending real version. For each compatible addition append its requirements in ascending name order to the end of the pending queue."

    # Let's analyze what "addition" means for real vs virtual names:
    # If obligation is for a real name `r_name`:
    # - If `r_name` is already installed with version `v`:
    #   - Does `v` satisfy the constraint? If yes, already satisfied! Continue.
    #   - If `v` does NOT satisfy the constraint, then conflict/failure (or can we upgrade/replace? SPEC says: "At most one version per real name may be installed." If already installed with version v incompatible with requirement, branch fails!).
    # - If `r_name` is NOT installed:
    #   - Consider matching real candidates (versions of `r_name` that satisfy the constraint) by descending version.
    #   - For each compatible addition (installing `r_name` at version `ver`), we branch:
    #     - Install `r_name = ver`
    #     - Add its requirements (`requires` field of metadata) in ascending name order to the end of the pending queue.
    #     - Also check conflicts!

    # What if obligation is for a virtual name `v_name`?
    # - If already satisfied: "A requirement needs one selected real version or one advertised version matching the entire constraint."
    #   - Does any currently selected provider (or installed real package that provides `v_name` with an advertised version matching the constraint) satisfy it?
    #   - Wait, if a real package providing `v_name` is already installed, and its advertised version for `v_name` satisfies the constraint, is the obligation satisfied?
    #   - Yes! "one selected real version or one advertised version matching the entire constraint." If a real package is installed, its provided virtual version is advertised. If it matches the constraint, the requirement is satisfied.
    # - If NOT already satisfied:
    #   - Consider matching providers for `v_name`: providers whose advertised version for `v_name` satisfies the constraint.
    #   - Ordered by: descending advertised version, then ascending real name, then descending real version.
    #   - For each compatible provider (real package `r_name` at version `r_ver` providing `v_name` with `v_ver`):
    #     - To use this provider, we must install `r_name = r_ver` (if not already installed with that version, or if another version of `r_name` is installed -> conflict/fail).
    #     - When we add this provider, we install `r_name = r_ver` and append its requirements in ascending name order to the end of the pending queue.

    # Wait, let's verify what happens if `r_name` is ALREADY installed with a DIFFERENT version when a virtual provider or direct real requirement asks for it.
    # "At most one version per real name may be installed." If `r_name` is already installed with version `v_installed != r_ver`, that provider cannot be used (incompatible addition).
    # If `r_name` is already installed with version `r_ver`, we just use the already installed package (no need to reinstall, and its requirements are already fulfilled or part of the graph? Wait! If `r_name` was already installed earlier, were its requirements already added to the queue? Yes, when it was installed. But wait, what if it was installed without some requirements or its requirements were added? In dependency resolution, once a package is installed, its requirements are part of the dependency graph. But wait, if an already installed package is selected as a virtual provider, its requirements are already satisfied/processed).

    # Let's check conflicts rules:
    # "Any matching conflict declared by either of two distinct selected packages forbids the pair, including conflicts against advertised versions."
    # How do conflicts work?
    # Each package metadata can have a `conflicts` mapping: `conflicts` map names (real or virtual) to constraints.
    # "Any matching conflict declared by either of two distinct selected packages forbids the pair, including conflicts against advertised versions."
    # That means:
    # If Package A (selected real package, or a selected provider for a virtual name? Wait, "two distinct selected packages" - real packages?)
    # declares a conflict against Name B with Constraint B:
    # This conflict matches:
    # - If Name B is a selected real package with version V_B, and V_B satisfies Constraint B.
    # - If Name B is a virtual name (or advertised version)? Wait: "including conflicts against advertised versions."
    # Let's re-read carefully: "Any matching conflict declared by either of two distinct selected packages forbids the pair, including conflicts against advertised versions."
    # What does "conflicts against advertised versions" mean?
    # A package P1 can declare a conflict against a virtual name (or real name) with a constraint. If another package P2 provides that virtual name with an advertised version (or is a real package with a version) that satisfies that constraint, then P1 and P2 conflict!
    # Therefore, whenever we consider installing a package (or selecting a provider), we must check conflicts against:
    # 1. All currently selected real packages (and their versions).
    # 2. All currently advertised versions of virtual names provided by selected packages (or all packages in registry? No, "selected packages" / selected virtual providers).
    # Wait, let's precisely define what packages/entities are "selected" in a state.
    # In a state:
    # - `installed`: dict `r_name -> r_ver`
    # - `virtual_providers_used`: dict `v_name -> list of (r_name, r_ver, v_ver)` or similar (or simply derived from `installed` and registry).
    # Wait, since a real package can provide multiple virtual names (or one), every installed real package has its metadata (including `provides`, `requires`, `conflicts`).
    # Thus, the set of selected packages is simply the set of installed real packages (`installed`).
    # What about conflicts?
    # Package P (real name `p_name`, version `p_ver`) has `conflicts`: `{target_name: constraint_str, ...}`.
    # When does package P conflict with another selected package Q (real name `q_name`, version `q_ver`, with metadata providing virtual names)?
    # A conflict `target_name: constraint_str` declared by P matches Q if:
    # - Case 1: `target_name == q_name`. Then Q's version `q_ver` must satisfy `constraint_str`. If it does, P and Q conflict.
    # - Case 2: `target_name` is a virtual name provided by Q. Q provides `target_name` at version `v_ver`. If `v_ver` satisfies `constraint_str`, P and Q conflict! ("including conflicts against advertised versions").
    # Symmetric check: Does Q declare a conflict against P?
    # Similarly, if Q declares a conflict against `p_name` (satisfied by P's version `p_ver`), or against a virtual name provided by P (satisfied by P's advertised version), then P and Q conflict.
    # Also, what if P conflicts with *itself*? A package cannot conflict with itself ("distinct selected packages").
    # What about conflicts against non-selected packages? "between two distinct selected packages" -> only between selected packages.

    # Let's re-read the conflict rule in SPEC:
    # "Any matching conflict declared by either of two distinct selected packages forbids the pair, including conflicts against advertised versions."
    # This is extremely clear and precise!

    # Let's trace the resolution algorithm (DFS / backtracking):
    # We want "The first complete valid branch in depth-first order wins."
    # Since we need the first complete valid branch in DFS order, a recursive generator or backtracking function that explores branches in order and returns the first success will naturally find it.

    def is_satisfied(obligation_name, constraint, installed, registry):
        """
        Check if an obligation (obligation_name, constraint) is already satisfied by the current state (installed).
        obligation_name can be a real name or a virtual name.
        """
        # 1. Check if obligation_name is an installed real package
        if obligation_name in installed:
            r_ver = installed[obligation_name]
            if satisfies_constraint(r_ver, constraint):
                return True
        
        # 2. Check if obligation_name is a virtual name, and any currently installed package provides it with a matching advertised version
        # Wait, do we check all installed packages that provide obligation_name?
        # "A requirement needs one selected real version or one advertised version matching the entire constraint."
        # If any currently installed package provides obligation_name with an advertised version matching constraint, is it satisfied?
        for r_name, r_ver in installed.items():
            meta = registry.get(r_name, {}).get(r_ver, {})
            provides = meta.get('provides', {})
            if obligation_name in provides:
                v_ver = provides[obligation_name]
                if satisfies_constraint(v_ver, constraint):
                    return True
                    
        return False

    def get_conflicting_pairs(installed, registry):
        """
        Check if any two distinct selected packages in installed conflict with each other.
        Returns True if there is a conflict, False otherwise.
        """
        installed_items = list(installed.items())
        n = len(installed_items)
        for i in range(n):
            r_name_i, r_ver_i = installed_items[i]
            meta_i = registry.get(r_name_i, {}).get(r_ver_i, {})
            conflicts_i = meta_i.get('conflicts', {})
            
            for j in range(i + 1, n):
                r_name_j, r_ver_j = installed_items[j]
                meta_j = registry.get(r_name_j, {}).get(r_ver_j, {})
                conflicts_j = meta_j.get('conflicts', {})
                
                # Check if i conflicts with j
                if conflicts_match(r_name_i, r_ver_i, conflicts_i, r_name_j, r_ver_j, meta_j):
                    return True
                # Check if j conflicts with i
                if conflicts_match(r_name_j, r_ver_j, conflicts_j, r_name_i, r_ver_i, meta_i):
                    return True
        return False

    def conflicts_match(name_a, ver_a, conflicts_a, name_b, ver_b, meta_b):
        """Check if any conflict in conflicts_a (declared by package A) matches package B."""
        for target_name, constraint in conflicts_a.items():
            # Check against real package B
            if target_name == name_b:
                if satisfies_constraint(ver_b, constraint):
                    return True
            # Check against virtual names provided by package B ("including conflicts against advertised versions")
            provides_b = meta_b.get('provides', {})
            if target_name in provides_b:
                v_ver = provides_b[target_name]
                if satisfies_constraint(v_ver, constraint):
                    return True
        return False

    # Let's check how candidates are generated for an obligation (name, constraint):
    # Is `name` real or virtual?
    # How do we know if a name is real or virtual?
    # SPEC: "Names are case sensitive, real and virtual namespaces are disjoint. A missing name has no candidates."
    # A name is real if it is in `registry`.
    # A name is virtual if it appears in `virtual_providers`.
    # What if a name is in neither? Then it has no candidates (0 matching candidates). If an obligation cannot be satisfied and has no candidates, branch fails.

    def get_candidates(name, constraint, registry, virtual_providers, real_candidates):
        """
        Returns a list of candidate additions for an obligation (name, constraint).
        Each candidate addition is a tuple/dict specifying:
        - r_name (real package to install)
        - r_ver (version of real package to install)
        Ordered according to SPEC:
        - For real candidates: descending version.
        - For virtual names: order by descending advertised version, then ascending real name, then descending real version.
        """
        candidates = []
        
        # Check if real name
        if name in registry:
            for r_ver in real_candidates[name]:
                if satisfies_constraint(r_ver, constraint):
                    candidates.append({
                        'r_name': name,
                        'r_ver': r_ver
                    })
        elif name in virtual_providers:
            for p in virtual_providers[name]:
                if satisfies_constraint(p['v_ver'], constraint):
                    candidates.append({
                        'r_name': p['r_name'],
                        'r_ver': p['r_ver']
                    })
        else:
            # Missing name has no candidates
            pass
            
        return candidates

    def dfs(pending, installed, registry, virtual_providers, real_candidates):
        """
        Recursive DFS returning installed dict or None.
        """
        # If pending queue is empty, check if all constraints / conflicts are valid.
        # Wait, conflicts must be checked. Can we check conflicts incrementally or at the end?
        # Checking conflicts incrementally (whenever a package is added) prunes invalid branches early!
        # Let's verify: if at any point `get_conflicting_pairs(installed, registry)` is True, fail immediately.
        if get_conflicting_pairs(installed, registry):
            return None

        if not pending:
            return installed

        # Consume the first pending obligation
        obligation = pending[0]
        rest_pending = pending[1:]
        name, constraint = obligation

        # If already satisfied, continue without additions
        if is_satisfied(name, constraint, installed, registry):
            result = dfs(rest_pending, installed, registry, virtual_providers, real_candidates)
            if result is not None:
                return result
            # If not satisfied via this path (or if this path fails later), can we also try candidates?
            # Wait! SPEC says:
            # "Consume the first pending obligation. If already satisfied, continue without additions. Otherwise consider matching real candidates by descending version. For virtual names order by descending advertised version, then ascending real name, then descending real version."
            # Notice the phrasing: "If already satisfied, continue without additions. Otherwise consider matching real candidates..."
            # This is an "If ... Otherwise ...", meaning if it is already satisfied by current selections, we do NOT consider adding packages for it; we just continue with the rest of the pending queue!
            # If it is NOT already satisfied, we MUST satisfy it by choosing a candidate. (If no candidates or all candidates fail, the branch fails).
            return None

        # Otherwise, get candidates
        candidates = get_candidates(name, constraint, registry, virtual_providers, real_candidates)

        for cand in candidates:
            r_name = cand['r_name']
            r_ver = cand['r_ver']

            # Check if r_name is already installed with a different version
            if r_name in installed:
                if installed[r_name] != r_ver:
                    # Incompatible addition (At most one version per real name may be installed)
                    continue
                else:
                    # Already installed with the exact same version!
                    # Do we need to add its requirements again?
                    # Wait, if it's already installed, its requirements were already processed (or are they already in queue?).
                    # But wait, if an obligation wasn't satisfied previously, but the package is already installed with r_ver, 
                    # wait, if the package is already installed with r_ver, why wasn't `is_satisfied` True?
                    # `is_satisfied` checks if the package version satisfies `constraint`. If `installed[r_name] == r_ver`, and `r_ver` satisfies `constraint`, then `is_satisfied` would have returned True!
                    # So if `is_satisfied` was False, either `r_name` was not installed, or installed with a different version.
                    # Therefore, if `r_name` is already installed with `r_ver`, `is_satisfied` would be True. Thus we only reach here when `r_name` is not installed or installed with another version.
                    pass

            # If r_name is already installed with a different version, we already filtered/continued above.
            # If r_name is not installed:
            new_installed = installed.copy()
            new_installed[r_name] = r_ver

            # "For each compatible addition append its requirements in ascending name order to the end of the pending queue."
            meta = registry.get(r_name, {}).get(r_ver, {})
            requires = meta.get('requires', {})
            
            new_pending = list(rest_pending)
            for req_name in sorted(requires.keys()):
                req_constraint = requires[req_name]
                new_pending.append((req_name, req_constraint))

            result = dfs(new_pending, new_installed, registry, virtual_providers, real_candidates)
            if result is not None:
                return result

        return None

    # Start search
    initial_installed = {}
    solution = dfs(initial_obligations, initial_installed, registry, virtual_providers, real_candidates)
    
    if solution is None:
        raise ValueError("No solution exists")
        
    # Return a fresh mapping from selected real package names to version strings.
    # Leave inputs unchanged.
    return dict(solution)

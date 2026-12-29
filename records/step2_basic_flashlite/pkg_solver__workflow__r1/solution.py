import re

def parse_version(v_str):
    return tuple(int(x) for x in v_str.split('.'))

def increment_version(v_str):
    parts = list(int(x) for x in v_str.split('.'))
    idx = -1
    for i, p in enumerate(parts):
        if p != 0:
            idx = i
            break
    if idx == -1:
        idx = len(parts) - 1
    parts[idx] += 1
    for i in range(idx + 1, len(parts)):
        parts[i] = 0
    return ".".join(str(p) for p in parts)

def match_clause(v_str, op, target_v_str):
    v = parse_version(v_str)
    t = parse_version(target_v_str)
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
        upper_bound = increment_version(target_v_str)
        return v >= t and v < parse_version(upper_bound)
    return False

def match_constraint(v_str, constraint_str):
    if not constraint_str or constraint_str.strip() == '*' or constraint_str.strip() == '':
        return True
    clauses = [c.strip() for c in constraint_str.split(',')]
    for clause in clauses:
        if not clause or clause == '*':
            continue
        m = re.match(r'^(==|!=|<=|>=|<|>|\^)\s*(.*)$', clause)
        if not m:
            return False
        op, target_v = m.groups()
        target_v = target_v.strip()
        if not match_clause(v_str, op, target_v):
            return False
    return True

def resolve(registry, requirements) -> dict[str, str]:
    """
    registry: map real names -> dict of version strings -> metadata dict
    requirements: map names (real or virtual) -> constraint string
    """
    # Helper to gather all real packages and virtual providers in registry
    # Real names: keys of registry
    # Virtual names: collected from "provides" in metadata of any version of any real package.
    # "provides" maps virtual names to advertised version strings.
    
    # Let's precompute registry info:
    # real_packages[real_name] = dict of version -> metadata
    # virtual_providers[virtual_name] = list of tuples: (adv_version, real_name, real_version)
    # Ordered according to search semantics:
    # "For virtual names order by descending advertised version, then ascending real name, then descending real version."
    
    real_packages = {}
    for r_name, versions_dict in registry.items():
        real_packages[r_name] = {}
        for v_str, meta in versions_dict.items():
            if meta is None:
                meta = {}
            real_packages[r_name][v_str] = meta

    # Collect virtual providers
    # virtual_name -> list of (adv_version, real_name, real_version)
    virtual_map = {}
    for r_name, versions_dict in real_packages.items():
        for v_str, meta in versions_dict.items():
            provides = meta.get("provides", {})
            for virt_name, adv_ver in provides.items():
                if virt_name not in virtual_map:
                    virtual_map[virt_name] = []
                virtual_map[virt_name].append((adv_ver, r_name, v_str))

    # Sort virtual providers:
    # "For virtual names order by descending advertised version, then ascending real name, then descending real version."
    # Wait, descending advertised version -> parse_version(adv_ver) descending -> -parse_version(adv_ver)
    # ascending real name -> r_name
    # descending real version -> -parse_version(real_v)
    for virt_name in virtual_map:
        virtual_map[virt_name].sort(key=lambda item: (-parse_version(item[0]), item[1], -parse_version(item[2])))

    # Also real candidates order:
    # "Otherwise consider matching real candidates by descending version."
    # So for a real name, versions sorted descending by version.
    def get_real_candidates(real_name, constraint):
        if real_name not in real_packages:
            return []
        versions = sorted(real_packages[real_name].keys(), key=parse_version, reverse=True)
        return [v for v in versions if match_constraint(v, constraint)]

    def get_virtual_candidates(virt_name, constraint):
        if virt_name not in virtual_map:
            return []
        res = []
        for adv_ver, r_name, r_ver in virtual_map[virt_name]:
            if match_constraint(adv_ver, constraint):
                res.append((adv_ver, r_name, r_ver))
        return res

    # Check validity of a selection state:
    # 1. At most one version per real name may be installed.
    # 2. Conflicts: "Any matching conflict declared by either of two distinct selected packages forbids the pair, including conflicts against advertised versions."
    # Wait! How do conflicts work?
    # Each selected real package version has metadata["conflicts"] which is a dict mapping name -> constraint.
    # Also, what about advertised versions? Do advertised versions have conflicts or requirements?
    # Let's check SPEC.md carefully:
    # "requires" and "conflicts" map names to constraints, as does the root requirements dictionary.
    # "provides" maps virtual names to advertised version strings.
    # "Any matching conflict declared by either of two distinct selected packages forbids the pair, including conflicts against advertised versions."
    # Wait, does an advertised version come from a real package version that provides it? Yes, a virtual provider is a real package version!
    # When a real package version is selected (either directly as a real package, or via its provision of a virtual package, or both),
    # it declares "requires" and "conflicts".
    # Wait, if a virtual package is provided by real package R at version V, does R's "requires" and "conflicts" apply when R is used to satisfy the virtual requirement?
    # Let's re-read carefully:
    # "A requirement needs one selected real version or one advertised version matching the entire constraint. Different virtual requirements may use different providers. Any matching conflict declared by either of two distinct selected packages forbids the pair, including conflicts against advertised versions."
    # Wait! If package A requires virtual package V, and provider of V is real package B at version v_B (which provides V), does B get selected or just advertised?
    # Let's check: "A requirement needs one selected real version or one advertised version matching the entire constraint."
    # Wait, if a requirement is satisfied by an advertised version of virtual name V provided by real package B at version v_B, is real package B considered "selected"?
    # "Return a fresh mapping from selected real package names to version strings."
    # "A requirement needs one selected real version or one advertised version matching the entire constraint."
    # Wait! Can a virtual requirement be satisfied by an advertised version *without* selecting the real package that provides it, unless that real package is also required/selected?
    # Let's re-read: "A requirement needs one selected real version or one advertised version matching the entire constraint."
    # Wait, if a virtual requirement uses an advertised version provided by B at version v_B, does that require B's version v_B to be selected, or does providing it mean B (or v_B) is involved?
    # Wait! Let's re-read SPEC.md sentence by sentence:
    # "A requirement needs one selected real version or one advertised version matching the entire constraint. Different virtual requirements may use different providers. Any matching conflict declared by either of two distinct selected packages forbids the pair, including conflicts against advertised versions. Cycles are allowed if all obligations hold."
    # "Only add packages needed by a pending obligation."
    # When we resolve an obligation for a virtual name `virt` with constraint `c`:
    # We find matching virtual providers `(adv_ver, r_name, r_ver)` in order.
    # For a chosen virtual provider `(adv_ver, r_name, r_ver)`, what happens?
    # Does selecting this virtual provider mean real package `r_name` at version `r_ver` is selected/added, or does it only advertise the virtual version?
    # Wait! "Return a fresh mapping from selected real package names to version strings."
    # If a virtual requirement is satisfied by an advertised version, does the real package providing it get installed/selected?
    # Or is a virtual provider essentially selecting the underlying real package version `r_name = r_ver`?
    # Let's re-read: "For virtual names order by descending advertised version, then ascending real name, then descending real version. For each compatible addition append its requirements in ascending name order to the end of the pending queue."
    # When a virtual candidate `(adv_ver, r_name, r_ver)` is added (selected):
    # Does it add requirements of `r_name` at version `r_ver`? And does `r_name` get added to the selected real packages?
    # Of course! A virtual package is provided by a real package version. To use that provider, that real package version must be selected/used, which brings its requirements and conflicts!
    # Wait, let's re-read: "including conflicts against advertised versions."
    # Why does it say "including conflicts against advertised versions"?
    # Suppose package X is selected, and it conflicts with `foo` (a virtual name or real name). If `foo` is present via an advertised version (or real version), the conflict forbids it!
    # That explains why conflicts can target advertised versions as well as selected real packages.

    # Let's trace the search algorithm precisely as specified:
    # "Resolve ties by the following ordered search semantics. 
    # Start empty with root obligations in ascending name order. 
    # Consume the first pending obligation. If already satisfied, continue without additions. 
    # Otherwise consider matching real candidates by descending version. 
    # For virtual names order by descending advertised version, then ascending real name, then descending real version. 
    # For each compatible addition append its requirements in ascending name order to the end of the pending queue. 
    # The first complete valid branch in depth-first order wins. An unsuccessful branch contributes no selections or obligations. 
    # Only add packages needed by a pending obligation. This preference does not minimize total package count across branches."

    # Let's formalize:
    # What is an obligation?
    # An obligation is a requirement: `(name, constraint_str)`.
    # Root obligations: requirements dict items sorted by name ascending: `sorted(requirements.items())`.
    # Initial queue: `list(sorted(requirements.items()))` (where each element is `(name, constraint)`).
    
    # What does "If already satisfied" mean?
    # An obligation `(name, constraint)` is satisfied if:
    # There is currently a selected real package `name == real_name` with version `v` satisfying `constraint`, OR
    # There is currently an advertised version `adv_ver` for `name == virt_name` satisfying `constraint`.
    # Wait, what if `name` is a real name, but there is an advertised version? Real names don't have advertised versions (real and virtual namespaces are disjoint).
    # What if `name` is a virtual name, but there is a selected real package? Real packages don't provide virtual names unless they are selected as providers. But wait, can a real package satisfy a virtual requirement?
    # "A requirement needs one selected real version or one advertised version matching the entire constraint."
    # Wait! Can a real name satisfy a virtual requirement, or can a virtual name be satisfied by a real package?
    # Wait, real and virtual namespaces are disjoint ("Names are case sensitive, real and virtual namespaces are disjoint").
    # A requirement for a virtual name can be satisfied by an advertised version (provided by some real package version). Can a requirement for a virtual name be satisfied by a real package directly? No, unless that real package advertises the virtual name. But if it advertises it, it's a virtual provider.
    # Conversely, a requirement for a real name needs a selected real version matching the constraint.

    # Let's check what happens when we process an obligation `(name, constraint)`:
    # 1. Is it already satisfied?
    # Check if any currently selected real package (if `name` is real) satisfies `constraint`, 
    # or if any currently advertised version (if `name` is virtual, or if `name` can be matched) satisfies `constraint`.
    # Wait, what if `name` is a real name, but a package `name` is already selected with version `v` satisfying `constraint`? Then it's satisfied.
    # What if `name` is a virtual name, but an advertised version `adv_ver` (provided by some selected or available package? Wait, advertised versions come from providers in the registry, or from selected packages?)
    # Wait! "Different virtual requirements may use different providers."
    # When a virtual requirement `(virt_name, constraint)` is NOT already satisfied, we must choose a provider (a real package version that provides `virt_name` with `adv_ver` matching `constraint`).
    # Selecting that provider means selecting that real package version `(r_name, r_ver)`!
    # Once selected, that real package version `(r_name, r_ver)` is added to our selected packages, and its "requires" and "conflicts" are added as new obligations / constraints.
    # Wait, what about requirements of a package?
    # "For each compatible addition append its requirements in ascending name order to the end of the pending queue."
    # When a real package `r_name` at version `r_ver` is added (either directly for a real obligation, or via a virtual provider):
    # Its `requires` map `reqs` (name -> constraint) has its items sorted in ascending order of name `sorted(reqs.items())`, and appended to the end of the pending queue!
    # Also, its `conflicts` map `confs` (name -> constraint) must be checked against all currently selected packages and advertised versions.
    # Wait, what are all the checks for validity?
    # A state (selection of real packages) is valid if:
    # 1. No two versions of the same real package are selected (at most one version per real name).
    # 2. All selected packages satisfy all active requirements (every requirement ever encountered, or all requirements of selected packages? Wait!).
    # Let's re-read carefully:
    # "Cycles are allowed if all obligations hold."
    # "Only add packages needed by a pending obligation."
    # In depth-first search / backtracking:
    # We maintain:
    # - `selected`: dict mapping real_name -> version string
    # - `pending`: list of obligations `(name, constraint)`
    # Wait, when we consume an obligation `(name, constraint)` from `pending`:
    # If already satisfied, we just continue (pop it, don't add anything).
    # If NOT already satisfied:
    # We must satisfy it by adding a candidate package (either a real package version if `name` is real, or a virtual provider `(adv_ver, r_name, r_ver)` if `name` is virtual).
    # Wait, what if `name` is neither in real_packages nor virtual_map? Then 0 candidates -> branch fails (ValueError / backtrack).
    # For each candidate (tried in order according to search semantics):
    # Check if adding this candidate is compatible with current `selected` state (no conflicts, no version clash for this real package).
    # If compatible:
    #   - Add/update `selected` with this real package version (if it's a real package, or if it's a virtual provider `r_name` at `r_ver`).
    #   - Append its `requires` (sorted ascending by name) to the end of `pending`.
    #   - Recursively continue resolving the next pending obligation.
    # If the branch succeeds, return the result.
    # If all candidates fail, backtrack / try next. If queue is empty and all obligations held, we found a solution!

    # Wait, let's double check: what if an obligation is popped, and it is satisfied, but later another obligation conflicts with it or it gets invalidated?
    # In search semantics:
    # "Consume the first pending obligation. If already satisfied, continue without additions."
    # Since queue is processed front-to-back, once an obligation is satisfied by the state at that moment, we move on. But wait! Can a later addition break an earlier satisfaction?
    # For real packages, once a real package `r_name` is selected with version `v`, can it be changed?
    # In this search algorithm, we build `selected` incrementally. Once a real package `r_name` is selected, its version is fixed for that branch.
    # If a later obligation requires `r_name` with a conflicting constraint, will it be satisfied?
    # Wait! If `r_name` is already selected with version `v`, and a new obligation demands `r_name` with constraint `c` (which `v` does NOT satisfy), what happens?
    # Is the obligation "already satisfied"?
    # "A requirement needs one selected real version or one advertised version matching the entire constraint."
    # If `r_name` is already selected with version `v`, but `v` does not match `constraint`, then the requirement is NOT satisfied!
    # In that case, we cannot just continue without additions — wait! Can we change an already selected package, or does selecting a package fix its version?
    # Let's re-read the SPEC carefully:
    # "Start empty with root obligations in ascending name order. 
    # Consume the first pending obligation. If already satisfied, continue without additions. 
    # Otherwise consider matching real candidates by descending version. 
    # For virtual names order by descending advertised version, then ascending real name, then descending real version. 
    # For each compatible addition append its requirements in ascending name order to the end of the pending queue. 
    # The first complete valid branch in depth-first order wins."

    # This is a standard demand-driven package resolution queue (like pip / pub / cargo / constraint resolution).
    # When an obligation `(name, constraint)` is consumed:
    # Is it satisfied?
    # - If `name` is a real name:
    #   Is `name` already in `selected`? If so, let installed_v = `selected[name]`. Does `match_constraint(installed_v, constraint)` hold?
    #   If yes, it's satisfied! (Continue without additions).
    #   If no (either `name` not in `selected`, or installed_v doesn't match constraint):
    #   Wait, if `name` IS in `selected` but with the wrong version, can we change it, or is the branch invalid / incompatible?
    #   Wait, if `name` is already in `selected` with version `v` that doesn't match `constraint`, can a real package be selected twice with different versions?
    #   "At most one version per real name may be installed."
    #   If `name` is already selected with `v`, we cannot install a different version of `name`. Thus, if `v` doesn't match `constraint`, this branch cannot satisfy the obligation — wait, is that a conflict / failure for this branch, or does it mean we shouldn't have chosen that version earlier?
    #   That's why DFS backtracks! If a choice made earlier leads to an unsatisfied obligation later (because the installed version doesn't match the new constraint), that branch fails and backtracks to try an earlier package version.
    # - What if `name` is a virtual name?
    #   Is there any currently advertised version (from any selected real package, or from *any* available package in the registry?) that matches `constraint`?
    #   Wait! Let's re-read:
    #   "A requirement needs one selected real version or one advertised version matching the entire constraint."
    #   Where do advertised versions come from?
    #   Do advertised versions come from *any* package in the registry, or only from *selected* packages?
    #   Let's re-read carefully:
    #   "A requirement needs one selected real version or one advertised version matching the entire constraint. Different virtual requirements may use different providers. Any matching conflict declared by either of two distinct selected packages forbids the pair, including conflicts against advertised versions."
    #   Wait! If a virtual requirement needs an advertised version, does the provider real package have to be selected when the virtual requirement is satisfied, or does selecting the virtual provider *select* the real package?
    #   Let's trace: when we satisfy a virtual obligation `(virt_name, constraint)`:
    #   We consider matching virtual candidates `(adv_ver, r_name, r_ver)`.
    #   When we choose one such candidate, we are selecting real package `r_name` at version `r_ver` (which provides `virt_name` at `adv_ver`).
    #   So selecting a virtual provider means installing/selecting that real package version `r_name = r_ver`!
    #   Once `r_name` is selected with `r_ver`, it advertises its provided virtual versions (and brings its requires and conflicts).
    #   What if `r_name` is *already* selected with a *different* version? Then we cannot select `r_ver` for `r_name` (at most one version per real name may be installed).
    #   What if `r_name` is already selected with the *same* version `r_ver`? Then `r_name` is already selected, and it already provides `adv_ver` (or provides `virt_name`). Is the virtual obligation already satisfied?
    #   If `r_name` is selected with `r_ver`, and `r_ver` provides `virt_name` with version `adv_ver` matching `constraint`, then yes, the virtual obligation is satisfied!
    #   What if no package is selected yet for `virt_name`, but there are available virtual providers in the registry?
    #   Then we try matching virtual candidates in order: descending advertised version, then ascending real name, then descending real version.
    #   For each candidate `(adv_ver, r_name, r_ver)` that is compatible (i.e. `r_name` is not already selected with a different version, and no conflicts):
    #   We branch: select `r_name = r_ver`, append `r_name`'s requirements to `pending`, and continue.

    # Let's check conflicts:
    # "Any matching conflict declared by either of two distinct selected packages forbids the pair, including conflicts against advertised versions."
    # What are all the potential conflicts?
    # When package A (at version vA) is selected, it declares `conflicts` (map from target name to constraint).
    # What can conflict targets match?
    # 1. Another selected real package (name and version).
    # 2. An advertised version of a virtual package (virtual name and version).
    # Wait, how does a conflict check work?
    # For any selected real package P1 (at v1) with conflicts:
    # It might declare a conflict against package name N with constraint C.
    # This conflict forbids:
    # - Any other selected real package P2 (where P2 == N) whose version v2 matches C.
    # - Any advertised version (where virtual name == N) whose advertised version adv_v matches C (even if the provider package is not selected, or even if it is selected). Wait, "including conflicts against advertised versions".
    # Wait, does a package conflict with itself? "distinct selected packages" -> "either of two distinct selected packages". So a package does not conflict with itself.
    # And what about package P2 conflicting with P1? Conflicts are bidirectional or checked for any pair of selected packages?
    # "Any matching conflict declared by either of two distinct selected packages forbids the pair"
    # That means if P1 conflicts with P2's version, OR P2 conflicts with P1's version, the pair (P1, P2) is forbidden!
    # Also, if P1 conflicts with an advertised version of a virtual package (whether provided by P2 or unselected or whatever), if an advertised version matches the conflict constraint, does it forbid P1? Yes!
    # Wait, let's re-read: "Any matching conflict declared by either of two distinct selected packages forbids the pair, including conflicts against advertised versions."
    # This is crystal clear:
    # For every pair of distinct selected real packages (P1, v1) and (P2, v2):
    # - Check if P1's conflicts forbid (P2, v2) (i.e. name is P2, and v2 matches P1's conflict constraint for P2).
    # - Check if P2's conflicts forbid (P1, v1).
    # Also, for every selected real package (P, v):
    # - Check if P's conflicts forbid any advertised version (virt_name, adv_v) across all available virtual providers in the registry (or advertised versions currently present? Wait: "including conflicts against advertised versions" - does it mean advertised versions of *any* virtual package in the registry that matches the conflict constraint, or advertised versions of packages?).
    # Wait, if a virtual package has an advertised version `adv_v` provided by *some* package in the registry, if a selected package conflicts with that virtual name + constraint, does it forbid that provider? Or does it forbid the advertised version?
    # Since virtual providers are real package versions, conflicting with an advertised version means conflicting with any virtual provider whose advertised version matches the conflict constraint! If that virtual provider is selected (or being considered), it's forbidden.

    # Let's test this understanding and write a robust helper for conflict checking and satisfaction checking.

    def is_satisfied(name, constraint, selected, registry_virtual_map):
        # Is (name, constraint) satisfied by current state?
        # Check if name is real
        if name in real_packages:
            if name in selected:
                v = selected[name]
                return match_constraint(v, constraint)
            return False
        else:
            # Check if name is virtual (or check advertised versions)
            # An advertised version matches if there is any virtual provider for `name` whose advertised version matches `constraint`, AND that provider package is selected with that version (or can any advertised version satisfy it?)
            # Wait! "A requirement needs one selected real version or one advertised version matching the entire constraint."
            # If an advertised version matches the constraint, does the real package providing it have to be selected?
            # Wait, if a virtual requirement is satisfied by an advertised version, does selecting that virtual requirement mean the real package providing it becomes selected?
            # Yes, because to use a virtual provider (which is a real package version), that real package version must be selected!
            # If it's already selected with the correct version, then it's already satisfied. If it's not selected yet, then the obligation is NOT satisfied (it needs to be added via its provider).
            # Wait! Let's re-read: "Consume the first pending obligation. If already satisfied, continue without additions."
            # If `name` is virtual, when is it already satisfied?
            # When there is ALREADY a selected real package version that provides `name` with an advertised version matching `constraint`!
            if name in virtual_map:
                for adv_ver, r_name, r_ver in virtual_map[name]:
                    if match_constraint(adv_ver, constraint):
                        if real_packages.get(r_name, {}).get(r_ver) is not None:
                            if selected.get(r_name) == r_ver:
                                return True
            return False

    def get_conflicting_pairs_or_violations(selected):
        # Returns True if there is a conflict violation among selected packages or against advertised versions.
        # Selected is dict: real_name -> version_str
        selected_items = list(selected.items())
        
        # Check pairwise conflicts between selected packages
        for i in range(len(selected_items)):
            r1, v1 = selected_items[i]
            meta1 = real_packages[r1][v1]
            confs1 = meta1.get("conflicts", {})
            for j in range(len(selected_items)):
                if i == j:
                    continue
                r2, v2 = selected_items[j]
                if r2 in confs1:
                    if match_constraint(v2, confs1[r2]):
                        return True
                # Also check virtual conflicts declared by r1 against virtual names provided by r2?
                # Wait, conflicts can map real names or virtual names!
                # "conflicts" map names to constraints (names can be real or virtual).
                for c_name, c_constraint in confs1.items():
                    if c_name == r2:
                        if match_constraint(v2, c_constraint):
                            return True
                    # If c_name is virtual, does r2 provide c_name with a version matching c_constraint?
                    # Let's check what r2 provides:
                    r2_meta = real_packages[r2][v2]
                    r2_provides = r2_meta.get("provides", {})
                    if c_name in r2_provides:
                        if match_constraint(r2_provides[c_name], c_constraint):
                            return True

        # Check conflicts against advertised versions (even of unselected packages, or all available packages)
        # "Any matching conflict declared by either of two distinct selected packages forbids the pair, including conflicts against advertised versions."
        # If any selected package has a conflict against a virtual name (or real name) matching an advertised version (or available version), does it forbid?
        # Wait, "including conflicts against advertised versions":
        # If selected package P1 conflicts with virtual name V with constraint C, and there exists an advertised version of V (by any provider, selected or not? Or by another package?)
        # Wait, if a virtual package has an advertised version matching C, does it conflict?
        # If that advertised version is provided by another selected package P2, that's already checked above if P2 provides V and matches C.
        # What if the provider of that advertised version is NOT selected, or is selected?
        # Wait, if a virtual package has an advertised version matching C, does a conflict against V forbid the use of that advertised version / provider?
        # If someone tries to select a virtual provider whose advertised version violates a conflict, that provider won't be compatible.
        # But what if a conflict forbids an advertised version generally?
        # Let's check all virtual providers in `virtual_map`:
        for r_name, v_str in selected_items:
            meta = real_packages[r_name][v_str]
            confs = meta.get("conflicts", {})
            for c_name, c_constraint in confs.items():
                # If c_name is a virtual name in virtual_map:
                if c_name in virtual_map:
                    for adv_ver, prov_r_name, prov_r_ver in virtual_map[c_name]:
                        # If this advertised version matches constraint
                        if match_constraint(adv_ver, c_constraint):
                            # Does this conflict forbid the provider (prov_r_name, prov_r_ver)?
                            # If prov_r_name is selected and its version is prov_r_ver (and prov_r_name != r_name), then conflict forbids this pair!
                            # What if prov_r_name is not selected yet? Can it be selected? If a conflict forbids an advertised version, any provider offering that advertised version is forbidden from being selected alongside r_name!
                            if prov_r_name in selected:
                                if selected[prov_r_name] == prov_r_ver and prov_r_name != r_name:
                                    return True
                # Also, what if c_name is a real name, and there is a version of c_name (selected or available)?
                # If c_name is selected with version v_c, checked above. If not selected, does a conflict forbid selecting a real package version?
                # When considering a candidate real package or virtual provider, we can check if it conflicts with already selected packages, or if already selected packages conflict with it.

        return False

    # Let's write the DFS search function:
    # state:
    # - `selected`: dict (real_name -> version)
    # - `pending`: list of obligations `(name, constraint)`
    # - `visited_states` or recursion with path copying (or standard python recursion).
    # Since recursion depth in package resolution is typically small, standard recursion with backtracking or generator is very clean.

    # Wait, let's trace the exact search order requirements:
    # "Resolve ties by the following ordered search semantics. 
    # Start empty with root obligations in ascending name order. 
    # Consume the first pending obligation. If already satisfied, continue without additions. 
    # Otherwise consider matching real candidates by descending version. 
    # For virtual names order by descending advertised version, then ascending real name, then descending real version. 
    # For each compatible addition append its requirements in ascending name order to the end of the pending queue. 
    # The first complete valid branch in depth-first order wins. An unsuccessful branch contributes no selections or obligations. 
    # Only add packages needed by a pending obligation. This preference does not minimize total package count across branches."

    root_obligations = sorted(requirements.items(), key=lambda x: x[0])

    def search(selected, pending):
        # If pending is empty, check if conflicts are valid and return selected
        if not pending:
            if get_conflicting_pairs_or_violations(selected):
                return None
            return selected

        # Consume the first pending obligation
        name, constraint = pending[0]
        rest_pending = pending[1:]

        # If already satisfied, continue without additions
        if is_satisfied(name, constraint, selected, virtual_map):
            # Check conflicts so far? (Good practice to check conflicts along the way or at the end. 
            # Actually, checking conflicts whenever a package is added prunes invalid branches early!)
            if get_conflicting_pairs_or_violations(selected):
                return None
            res = search(selected, rest_pending)
            if res is not None:
                return res
            return None

        # Otherwise, find candidates for `name`
        # Is `name` real or virtual?
        candidates = []
        is_virtual = False
        if name in real_packages:
            # Real candidates: descending version
            real_cands = get_real_candidates(name, constraint)
            candidates = [('real', v, name, v) for v in real_cands]
        elif name in virtual_map:
            is_virtual = True
            virt_cands = get_virtual_candidates(name, constraint)
            # virt_cands are already sorted by: descending advertised version, then ascending real name, then descending real version.
            candidates = [('virtual', adv_ver, r_name, r_ver) for adv_ver, r_name, r_ver in virt_cands]
        else:
            # Missing name has no candidates -> failure
            return None

        # Try each candidate in order
        for cand_type, param1, r_name, r_ver in candidates:
            # Check if adding (r_name, r_ver) is compatible:
            # 1. At most one version per real name may be installed.
            if r_name in selected and selected[r_name] != r_ver:
                continue
            
            # Make new selection state
            new_selected = dict(selected)
            new_selected[r_name] = r_ver

            # Quick check on conflicts for new_selected
            if get_conflicting_pairs_or_violations(new_selected):
                continue

            # Get requirements of (r_name, r_ver)
            meta = real_packages[r_name][r_ver]
            reqs = meta.get("requires", {})
            # "For each compatible addition append its requirements in ascending name order to the end of the pending queue."
            sorted_reqs = sorted(reqs.items(), key=lambda x: x[0])
            
            new_pending = rest_pending + sorted_reqs

            # Recurse
            res = search(new_selected, new_pending)
            if res is not None:
                return res

        return None

    # Run search
    initial_pending = list(root_obligations)
    solution = search({}, initial_pending)

    if solution is None:
        raise ValueError("No solution exists")

    return dict(solution)


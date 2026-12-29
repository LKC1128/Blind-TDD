import difflib

def merge3(base, ours, theirs, *, ours_label="OURS", theirs_label="THEIRS", base_label=None) -> tuple[str, bool]:
    base_lines = base.splitlines(keepends=True)
    ours_lines = ours.splitlines(keepends=True)
    theirs_lines = theirs.splitlines(keepends=True)

    def get_edits(side_lines, side_name):
        matcher = difflib.SequenceMatcher(None, base_lines, side_lines, autojunk=False)
        edits = []
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag != 'equal':
                # tag can be 'replace', 'delete', 'insert'
                # base interval is [i1, i2)
                edits.append({
                    'i': i1,
                    'j': i2,
                    'lines': side_lines[j1:j2],
                    'side': side_name,
                    'is_insertion': (i1 == i2)
                })
        return edits

    edits = get_edits(ours_lines, 'ours') + get_edits(theirs_lines, 'theirs')

    # Define overlap between two edit intervals (or insertion at i==j)
    # "Two nonempty intervals overlap when sharing a base line.
    #  A pure insertion overlaps another insertion at the same position, and overlaps a nonempty edit only strictly inside it.
    #  At a common start an independent insertion goes first."
    def intervals_overlap(e1, e2):
        i1, j1, ins1 = e1['i'], e1['j'], e1['is_insertion']
        i2, j2, ins2 = e2['i'], e2['j'], e2['is_insertion']

        if ins1 and ins2:
            # pure insertion overlaps another insertion at the same position
            return i1 == i2
        elif ins1:
            # pure insertion e1 overlaps nonempty edit e2 only strictly inside it
            # strictly inside means e2.i < i1 < e2.j (since i1 == j1 for insertion)
            return i2 < i1 < j2
        elif ins2:
            # pure insertion e2 overlaps nonempty edit e1 strictly inside it
            return i1 < i2 < j1
        else:
            # two nonempty intervals overlap when sharing a base line.
            # intervals [i1, j1) and [i2, j2) share a base line iff max(i1, i2) < min(j1, j2)
            return max(i1, i2) < min(j1, j2)

    # Group edits by transitive overlap
    n_edits = len(edits)
    parent = list(range(n_edits))
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    def union(i, j):
        root_i = find(i)
        root_j = find(j)
        if root_i != root_j:
            parent[root_i] = root_j

    for i in range(n_edits):
        for j in range(i + 1, n_edits):
            if intervals_overlap(edits[i], edits[j]):
                union(i, j)

    groups_map = {}
    for i in range(n_edits):
        r = find(i)
        groups_map.setdefault(r, []).append(edits[i])

    # Sort groups by smallest enclosing base span (or start position)
    # Each group has a set of edits. What is its base span [group_i, group_j)?
    # For a group, min start across all edits, max end across all edits.
    group_list = []
    for r, group_edits in groups_map.items():
        min_i = min(e['i'] for e in group_edits)
        max_j = max(e['j'] for e in group_edits)
        # Also handle pure insertions at min_i when min_i == max_j
        group_list.append((min_i, max_j, group_edits))

    # Sort groups by base order (min_i, then max_j)
    # "At a common start an independent insertion goes first." -> how are edits/groups ordered at a common start?
    # Let's check: insertions at start i come before nonempty edits starting at i? Or how?
    # Actually, let's sort group_list by (min_i, max_j, has_insertion_first...) or let's check standard git/merge behavior or spec wording.
    # Spec: "At a common start an independent insertion goes first."
    # When sorting edits or sorting within a group or sorting groups. Let's check how edits within group or groups are sorted.
    def group_sort_key(g):
        min_i, max_j, gedits = g
        # If there is an insertion at min_i vs a nonempty edit at min_i, insertion goes first.
        # We can sort edits in group or sort groups.
        # Let's check sorting of edits within group or group ordering.
        has_insertion_at_start = any(e['is_insertion'] and e['i'] == min_i for e in gedits)
        # primary: min_i, secondary: not has_insertion_at_start (True > False, so False comes first! Wait, we want insertion first, so True should come before False -> use negative boolean or 0 for insertion at start, 1 for others).
        return (min_i, 0 if has_insertion_at_start else 1, max_j)

    group_list.sort(key=group_sort_key)

    output_parts = []
    conflict_emitted = False
    last_base_idx = 0

    for min_i, max_j, gedits in group_list:
        # Retain untouched text exactly from last_base_idx to min_i
        if min_i > last_base_idx:
            output_parts.append("".join(base_lines[last_base_idx:min_i]))
            last_base_idx = min_i

        # For each group use its smallest enclosing base span [min_i, max_j) and reconstruct each side over that span, including untouched lines.
        base_span_lines = base_lines[min_i:max_j]

        # Reconstruct ours result and theirs result over span [min_i, max_j)
        # How to apply edits belonging to ours / theirs in this group over base_span_lines?
        # Note: multiple edits in a group might belong to ours and/or theirs.
        # Let's separate ours edits and theirs edits in this group.
        ours_gedits = [e for e in gedits if e['side'] == 'ours']
        theirs_gedits = [e for e in gedits if e['side'] == 'theirs']

        def reconstruct_side(side_edits):
            # Sort edits for this side by base position (i, j)
            # "At a common start an independent insertion goes first."
            def edit_sort_key(e):
                return (e['i'], 0 if e['is_insertion'] else 1, e['j'])
            sorted_se = sorted(side_edits, key=edit_sort_key)

            # Apply edits over base_lines[min_i:max_j]
            # Since base_lines[min_i:max_j] corresponds to index range [min_i, max_j) in base_lines,
            # we can map local index `idx` relative to min_i.
            # Or build line by line.
            result = []
            curr = min_i
            for e in sorted_se:
                e_i, e_j, e_lines = e['i'], e['j'], e['lines']
                if e_i > curr:
                    result.extend(base_lines[curr:e_i])
                    curr = e_i
                elif e_i < curr:
                    # overlapping or already covered? With non-overlapping per side or ordered edits, handle carefully.
                    pass
                result.extend(e_lines)
                if e_j > curr:
                    curr = e_j
            if curr < max_j:
                result.extend(base_lines[curr:max_j])
            return result

        ours_res = reconstruct_side(ours_gedits)
        theirs_res = reconstruct_side(theirs_gedits)

        # Check conditions:
        # "Adopt a unilateral change or identical bilateral result once."
        # Wait, what does "once" mean? Per group! "For each group use its smallest enclosing base span... Adopt a unilateral change or identical bilateral result once." (i.e. for that group).
        # What is a unilateral change?
        # If ours_res == base_span_lines and theirs_res != base_span_lines -> theirs changed, ours didn't (or vice versa).
        # Wait, if only one side changed (unilateral change) OR both sides resulted in identical result (`ours_res == theirs_res`), adopt that result!
        if ours_res == theirs_res:
            output_parts.extend(ours_res)
        elif ours_res == base_span_lines:
            output_parts.extend(theirs_res)
        elif theirs_res == base_span_lines:
            output_parts.extend(ours_res)
        else:
            # Conflict!
            # "Otherwise emit the longest common whole-line prefix of the two results, then a conflict on the remaining parts after removing their longest common whole-line suffix, then that suffix. Even an empty side participates in the conflict."
            conflict_emitted = True

            # Find longest common whole-line prefix of ours_res and theirs_res
            prefix_len = 0
            while prefix_len < len(ours_res) and prefix_len < len(theirs_res) and ours_res[prefix_len] == theirs_res[prefix_len]:
                prefix_len += 1
            prefix = ours_res[:prefix_len]

            rem_ours = ours_res[prefix_len:]
            rem_theirs = theirs_res[prefix_len:]

            # Find longest common whole-line suffix of rem_ours and rem_theirs
            suffix_len = 0
            while suffix_len < len(rem_ours) and suffix_len < len(rem_theirs) and rem_ours[len(rem_ours) - 1 - suffix_len] == rem_theirs[len(rem_theirs) - 1 - suffix_len]:
                suffix_len += 1

            if suffix_len > 0:
                suffix = rem_ours[len(rem_ours) - suffix_len:]
                rem_ours = rem_ours[:len(rem_ours) - suffix_len]
                rem_theirs = rem_theirs[:len(rem_theirs) - suffix_len]
            else:
                suffix = []

            # Emit prefix
            output_parts.extend(prefix)

            # Emit conflict block
            # Conflict format:
            # <<<<<<< ours_label
            # ours payload
            # ||||||| base_label (if base_label is not None)
            # original base span
            # =======
            # theirs payload
            # >>>>>>> theirs_label
            #
        # Rules for marker formatting and newlines:
        # "Each marker ends with LF and starts on a fresh line, adding one LF if preceding output needs it. Never synthesize other line endings."
        # "The base payload is the full span before trimming. Empty payloads contribute no lines."
        # Wait! Does trimming refer to the prefix/suffix removal?
        # "then a conflict on the remaining parts after removing their longest common whole-line suffix, then that suffix."
        # Yes! The payloads inside the conflict are `rem_ours` and `rem_theirs` (the remaining parts after removing prefix and suffix).
        # And base payload is `base_span_lines` (the full span before trimming).
        
            conflict_lines = []
            conflict_lines.append(f"<<<<<<< {ours_label}\n")
            if rem_ours:
                conflict_lines.extend(rem_ours)
            if base_label is not None:
                conflict_lines.append(f"||||||| {base_label}\n")
                if base_span_lines:
                    conflict_lines.extend(base_span_lines)
            conflict_lines.append("=======\n")
            if rem_theirs:
                conflict_lines.extend(rem_theirs)
            conflict_lines.append(f">>>>>>> {theirs_label}\n")

            # Ensure newline between preceding output and first marker if needed
            # "Each marker ends with LF and starts on a fresh line, adding one LF if preceding output needs it. Never synthesize other line endings."
            # If output_parts is not empty and doesn't end with '\n', do we add a LF?
            # Wait, inputs have LF line breaks only ("Inputs are strings with LF line breaks only." "Keep line terminators as part of each line using splitlines(keepends=True).").
            # Every line from splitlines(keepends=True) ends with '\n' (except possibly the last line if no trailing newline, but splitlines keeps line endings).
            # But just to be robust on the requirement:
            # "adding one LF if preceding output needs it" -> if preceding output doesn't end with '\n', prepend '\n' or add a newline.
            
            # Let's format conflict lines properly ensuring correct leading/trailing LFs per line and marker rules.
            # Notice the requirement: "Each marker ends with LF and starts on a fresh line, adding one LF if preceding output needs it."
            # If output_parts ends and doesn't end with '\n', we should add '\n' before starting the first marker (`<<<<<<< ...`).
            if output_parts and not output_parts[-1].endswith('\n'):
                output_parts.append('\n')

            output_parts.extend(conflict_lines)

            # Also after conflict, if suffix follows, does it need a fresh line / LF?
            # Suffix starts right after conflict. Since conflict ends with `>>>>>>> theirs_label\n` (which ends with '\n'), suffix starts on a fresh line naturally.
            output_parts.extend(suffix)

        last_base_idx = max_j

    # Remaining untouched text at the end
    if last_base_idx < len(base_lines):
        output_parts.append("".join(base_lines[last_base_idx:]))

    return "".join(output_parts), conflict_emitted

import difflib

def merge3(base, ours, theirs, *, ours_label="OURS", theirs_label="THEIRS", base_label=None) -> tuple[str, bool]:
    """
    Three-way line merge implementation.
    """
    base_lines = base.splitlines(keepends=True)
    ours_lines = ours.splitlines(keepends=True)
    theirs_lines = theirs.splitlines(keepends=True)

    def get_edits(side_lines):
        matcher = difflib.SequenceMatcher(None, base_lines, side_lines, autojunk=False)
        edits = []
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag != 'equal':
                edits.append((i1, i2, side_lines[j1:j2]))
        return edits

    ours_edits = get_edits(ours_lines)
    theirs_edits = get_edits(theirs_lines)

    all_edits = [(e[0], e[1], e[2], 'ours') for e in ours_edits] + \
                [(e[0], e[1], e[2], 'theirs') for e in theirs_edits]

    # Two nonempty intervals overlap when sharing a base line.
    # A pure insertion (i1 == i2) overlaps another insertion at the same position (i1 == i2 and j1 == j2 in base),
    # and overlaps a nonempty edit only strictly inside it (i1 > start and i1 < end).
    def intervals_overlap(a_start, a_end, b_start, b_end):
        a_empty = (a_start == a_end)
        b_empty = (b_start == b_end)
        if not a_empty and not b_empty:
            return max(a_start, b_start) < min(a_end, b_end)
        elif a_empty and b_empty:
            return a_start == b_start
        elif a_empty and not b_empty:
            # a is empty (insertion at a_start), b is nonempty [b_start, b_end)
            return b_start < a_start < b_end
        else:
            # b is empty, a is nonempty
            return a_start < b_start < a_end

    # Group edits by transitive overlap
    # Build adjacency list
    n = len(all_edits)
    adj = {i: [] for i in range(n)}
    for i in range(n):
        for j in range(i + 1, n):
            ai1, ai2, _, _ = all_edits[i]
            bi1, bi2, _, _ = all_edits[j]
            if intervals_overlap(ai1, ai2, bi1, bi2):
                adj[i].append(j)
                adj[j].append(i)

    visited = [False] * n
    groups = []
    for i in range(n):
        if not visited[i]:
            stack = [i]
            visited[i] = True
            comp = [i]
            while stack:
                curr = stack.pop()
                for neighbor in adj[curr]:
                    if not visited[neighbor]:
                        visited[neighbor] = True
                        stack.append(neighbor)
                        comp.append(neighbor)
            groups.append(comp)

    # Sort groups by base order (smallest start index, then smallest end index, then original order)
    def group_sort_key(comp):
        min_start = min(all_edits[idx][0] for idx in comp)
        min_end = min(all_edits[idx][1] for idx in comp)
        return (min_start, min_end, min(comp))

    groups.sort(key=group_sort_key)

    output_parts = []
    conflict_emitted = False
    last_base_idx = 0

    for comp in groups:
        comp_edits = [all_edits[idx] for idx in comp]
        min_base = min(e[0] for e in comp_edits)
        max_base = max(e[1] for e in comp_edits)

        # Retain untouched text strictly before this group's smallest enclosing base span
        if min_base > last_base_idx:
            output_parts.append("".join(base_lines[last_base_idx:min_base]))
            last_base_idx = min_base

        # Smallest enclosing base span is [min_base, max_base)
        base_span_lines = base_lines[min_base:max_base]

        # Reconstruct each side over that span, including untouched lines.
        # Wait, how are side edits applied over [min_base, max_base)?
        # For each side, collect all edits in this group belonging to that side, sorted by start position.
        # Since edits in a group might overlap or be adjacent, how do we reconstruct?
        # Standard approach: apply non-overlapping or sequential edits, or build text by iterating through base lines and replacements.
        # Let's be precise: a side's text over [min_base, max_base) starts with base_lines[min_base:max_base], but with the side's edits in this group applied.
        # If there are multiple edits for a side in this group, do they conflict or can we apply them?
        # Since they are in the same connected component, they are part of the same conflict/group.
        # To reconstruct a side's version over [min_base, max_base):
        # We can take all base lines from min_base to max_base, and replace edited intervals with their new lines.
        # Note that edits within a single side in the same group cannot overlap unless defined in a certain way, but even if they do or don't, let's see how difflib opcodes or edits work.
        # Actually, let's extract side edits for ours and theirs within this group.
        def reconstruct_side(side_name):
            side_es = sorted([e for e in comp_edits if e[3] == side_name], key=lambda x: (x[0], x[1]))
            # If no edits for this side in this group, the side just has base_lines[min_base:max_base].
            if not side_es:
                return base_lines[min_base:max_base]

            # Reconstruct by stepping through base lines from min_base to max_base
            res = []
            curr_idx = min_base
            for s_start, s_end, s_lines, _ in side_es:
                if s_start > curr_idx:
                    res.extend(base_lines[curr_idx:s_start])
                res.extend(s_lines)
                curr_idx = max(curr_idx, s_end)
            if curr_idx < max_base:
                res.extend(base_lines[curr_idx:max_base])
            return res

        ours_result = reconstruct_side('ours')
        theirs_result = reconstruct_side('theirs')
        base_span_str = "".join(base_span_lines)

        # "Adopt a unilateral change or identical bilateral result once. Otherwise emit..."
        # Wait, what does "adopt a unilateral change or identical bilateral result once" mean?
        # Let's check what identical bilateral result means: ours_result == theirs_result.
        # Unilateral change means: one side equals base_span_lines (no change on that side), while the other side changed (ours_result != base_span_lines or theirs_result != base_span_lines).
        # Wait! If ours == theirs, adopt it (no conflict).
        # If ours == base_span_lines (ours unchanged) and theirs != base_span_lines (theirs changed), adopt theirs.
        # If theirs == base_span_lines (theirs unchanged) and ours != base_span_lines (ours changed), adopt ours.
        # Otherwise (both changed and changed differently, or both changed and neither equals base), emit conflict!
        # Wait, what about "At a common start an independent insertion goes first"? Is that about insertion ordering in edit generation?
        # Wait, what about pure insertions where base span is empty (min_base == max_base)?
        # If min_base == max_base, base_span_lines is [].
        # If ours and theirs insert different things at the same base position (or overlapping), base_span_lines is empty.
        # If ours == theirs (same insertion), adopt it. If one is empty (no insertion) and other inserted, adopt the insertion. If both inserted differently, conflict.
        # Let's verify this logic against "Adopt a unilateral change or identical bilateral result once."

        if ours_result == theirs_result:
            # Identical bilateral result
            output_parts.append("".join(ours_result))
        elif ours_result == base_span_lines:
            # Ours unchanged, adopt theirs (unilateral change by theirs)
            output_parts.append("".join(theirs_result))
        elif theirs_result == base_span_lines:
            # Theirs unchanged, adopt ours (unilateral change by ours)
            output_parts.append("".join(ours_result))
        else:
            # Conflict!
            conflict_emitted = True
            # "emit the longest common whole-line prefix of the two results, then a conflict on the remaining parts after removing their longest common whole-line suffix, then that suffix."
            # Note: whole-line prefix/suffix means splitting/matching lines or line sequences. Since lines are strings with line terminators (or whole lines), comparing line-by-line:
            # Let's find longest common prefix of lines (list of lines).
            lcp_len = 0
            while lcp_len < len(ours_result) and lcp_len < len(theirs_result) and ours_result[lcp_len] == theirs_result[lcp_len]:
                lcp_len += 1
            
            prefix = ours_result[:lcp_len]
            rem_ours = ours_result[lcp_len:]
            rem_theirs = theirs_result[lcp_len:]

            # Find longest common suffix of remaining lines
            lcs_len = 0
            while lcs_len < len(rem_ours) and lcs_len < len(rem_theirs) and rem_ours[len(rem_ours) - 1 - lcs_len] == rem_theirs[len(rem_theirs) - 1 - lcs_len]:
                lcs_len += 1

            if lcs_len > 0:
                suffix = rem_ours[len(rem_ours) - lcs_len:]
                rem_ours = rem_ours[:len(rem_ours) - lcs_len]
                rem_theirs = rem_theirs[:len(rem_theirs) - lcs_len]
            else:
                suffix = []

            # Append prefix
            if prefix:
                output_parts.append("".join(prefix))

            # Build conflict block for remainder and base span
            # Wait! What is the base span for the conflict block?
            # Is it the full base span, or trimmed?
            # Spec: "The base payload is the full span before trimming. Empty payloads contribute no lines."
            # And: "Each conflict consists of the following lines and payloads in order...
            # <<<<<<< ours_label
            # ours payload
            # ||||||| base_label
            # original base span
            # =======
            # theirs payload
            # >>>>>>> theirs_label"
            # Omit the base marker and payload when base_label is None.
            # "Each marker ends with LF and starts on a fresh line, adding one LF if preceding output needs it. Never synthesize other line endings."

            conflict_lines = []
            conflict_lines.append(f"<<<<<<< {ours_label}\n")
            if rem_ours:
                conflict_lines.append("".join(rem_ours))
            if base_label is not None:
                conflict_lines.append(f"||||||| {base_label}\n")
                if base_span_str:
                    conflict_lines.append(base_span_str)
            conflict_lines.append("=======\n")
            if rem_theirs:
                conflict_lines.append("".join(rem_theirs))
            conflict_lines.append(f">>>>>>> {theirs_label}\n")

            output_parts.append("".join(conflict_lines))

            if suffix:
                output_parts.append("".join(suffix))

        last_base_idx = max_base

    # Append remaining untouched text after last group
    if last_base_idx < len(base_lines):
        output_parts.append("".join(base_lines[last_base_idx:]))

    merged_text = "".join(output_parts)
    return merged_text, conflict_emitted

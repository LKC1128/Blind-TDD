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
    all_edits = ours_edits + theirs_edits

    def intervals_overlap(e1, e2):
        i1, i2, _ = e1
        j1, j2, _ = e2
        empty1 = (i1 == i2)
        empty2 = (j1 == j2)

        if not empty1 and not empty2:
            return max(i1, j1) < min(i2, j2)
        elif empty1 and empty2:
            return i1 == j1
        elif empty1 and not empty2:
            return j1 < i1 < j2
        else:
            return i1 < j1 < i2

    n = len(all_edits)
    adj = [[] for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            if intervals_overlap(all_edits[i], all_edits[j]) or intervals_overlap(all_edits[j], all_edits[i]):
                adj[i].append(j)
                adj[j].append(i)

    visited = [False] * n
    groups = []
    for i in range(n):
        if not visited[i]:
            comp = []
            stack = [i]
            visited[i] = True
            while stack:
                curr = stack.pop()
                comp.append(curr)
                for neighbor in adj[curr]:
                    if not visited[neighbor]:
                        visited[neighbor] = True
                        stack.append(neighbor)
            groups.append(comp)

    def group_key(comp):
        min_start = min(all_edits[idx][0] for idx in comp)
        max_end = max(all_edits[idx][1] for idx in comp)
        # Check for pure insertions at min_start: "At a common start an independent insertion goes first."
        # We can use min_start and whether there's an insertion at min_start.
        has_insertion = any(all_edits[idx][0] == all_edits[idx][1] == min_start for idx in comp)
        return (min_start, 0 if has_insertion else 1, max_end)

    groups.sort(key=group_key)

    output_parts = []
    any_conflict = False
    last_base_idx = 0

    for comp in groups:
        comp_edits = [all_edits[idx] for idx in comp]
        min_i = min(e[0] for e in comp_edits)
        max_i = max(e[1] for e in comp_edits)

        if last_base_idx < min_i:
            output_parts.append("".join(base_lines[last_base_idx:min_i]))
            last_base_idx = min_i

        # Reconstruct side over [min_i, max_i)
        # Edits for a side that fall within or overlap [min_i, max_i)
        # Since edits within a side are non-overlapping, we can collect all edits of that side
        # that intersect [min_i, max_i) (or belong to the group / fall within base range).
        # Specifically, any edit of that side whose base interval [e0, e1) intersects [min_i, max_i)
        # (or is contained in it / touches it). Wait, since group is a connected component,
        # what side edits belong to the group or span?
        # Let's filter side edits whose [e0, e1) overlaps with [min_i, max_i) or is inside.
        # Wait, what about pure insertions at min_i or max_i?
        # A pure insertion has e0 == e1. If e0 == min_i or e0 == max_i (or anywhere inside [min_i, max_i]), how does it apply?
        def get_side_reconstruction(side_edits_list):
            # relevant edits: those whose base span [e0, e1) intersects [min_i, max_i).
            # Wait, what does intersection mean for base intervals [e0, e1) and [min_i, max_i)?
            # For non-empty: max(e0, min_i) < min(e1, max_i) or touch? Wait, what about adjacent or empty?
            # Let's be precise: base span [min_i, max_i) corresponds to base_lines[min_i:max_i].
            # We want to replace parts of base_lines[min_i:max_i] according to edits of this side.
            # Which edits of this side apply?
            # Edits whose base interval [e0, e1) is within [min_i, max_i] or overlaps.
            # Since [min_i, max_i) is the smallest enclosing base span of the group, every edit in the group has min_i <= e0 <= e1 <= max_i (or similar).
            # Wait! Is every edit in the group strictly within [min_i, max_i]?
            # By definition, min_i = min(e[0]) and max_i = max(e[1]) across all edits in the group!
            # So every edit in the group has e[0] >= min_i and e[1] <= max_i.
            relevant_side_edits = [e for e in side_edits_list if e[0] >= min_i and e[1] <= max_i and e[0] <= max_i and e[1] >= min_i]
            # Sort relevant side edits by start position e[0], then by end position e[1] (or insertion vs deletion)
            # Since side edits from SequenceMatcher are non-overlapping and sorted by base position, we can apply them from left to right.
            # But wait, what if multiple edits (e.g. ours and theirs, or multiple ours) apply? We are reconstructing ONE side at a time.
            # For OURS side reconstruction, we use ours_edits falling in [min_i, max_i].
            # For THEIRS side reconstruction, we use theirs_edits falling in [min_i, max_i].
            
            # Let's simulate applying edits to base_lines[min_i:max_i].
            # Base snippet:
            orig_snippet = base_lines[min_i:max_i]
            
            # We can construct the result by iterating through base snippet lines or using offsets.
            # Or simpler: construct mapping or build list of chunks.
            # Since edits replace base interval [e0, e1) with replacement lines.
            # Let's sort relevant_side_edits by e0 ascending. (If e0 is equal, insertions / deletions).
            # SequenceMatcher opcodes are already sorted by base position and non-overlapping.
            
            res = []
            curr_idx = min_i
            for e0, e1, elines in sorted(relevant_side_edits, key=lambda x: (x[0], x[1])):
                if e0 > curr_idx:
                    res.extend(base_lines[curr_idx:e0])
                res.extend(elines)
                curr_idx = max(curr_idx, e1)
            if curr_idx < max_i:
                res.extend(base_lines[curr_idx:max_i])
            return res

        ours_rec = get_side_reconstruction(ours_edits)
        theirs_rec = get_side_reconstruction(theirs_edits)
        base_span_lines = base_lines[min_i:max_i]

        # Rule for conflict / adoption:
        # "Adopt a unilateral change or identical bilateral result once. Otherwise emit the longest common whole-line prefix of the two results, then a conflict on the remaining parts after removing their longest common whole-line suffix, then that suffix. Even an empty side participates in the conflict."
        # Wait, what does "Adopt a unilateral change or identical bilateral result once" mean?
        # Let's check cases:
        # Case 1: ours_rec == theirs_rec (identical bilateral result) -> adopt it (emit ours_rec / identical result, no conflict).
        # Case 2: ours_rec == base_span_lines and theirs_rec != base_span_lines -> theirs made a unilateral change -> adopt theirs_rec (no conflict).
        # Case 3: theirs_rec == base_span_lines and ours_rec != base_span_lines -> ours made a unilateral change -> adopt ours_rec (no conflict).
        # Case 4: Both changed differently (and not identical) -> Conflict!
        
        is_identical = (ours_rec == theirs_rec)
        ours_changed = (ours_rec != base_span_lines)
        theirs_changed = (theirs_rec != base_span_lines)

        if is_identical or (ours_changed and not theirs_changed) or (not ours_changed and not theirs_changed):
            # If ours_rec == theirs_rec (identical bilateral result, or both unchanged which is also identical), adopt ours_rec.
            # If only theirs changed (ours == base, theirs != base), adopt theirs_rec.
            # If neither changed (ours == base, theirs == base), adopt base (ours_rec which is base).
            if not ours_changed and theirs_changed:
                adopt_lines = theirs_rec
            else:
                adopt_lines = ours_rec
            output_parts.append("".join(adopt_lines))
        elif ours_changed and not theirs_changed:
            output_parts.append("".join(ours_rec))
        elif not ours_changed and theirs_changed:
            output_parts.append("".join(theirs_rec))
        else:
            # Conflict!
            # "Otherwise emit the longest common whole-line prefix of the two results, then a conflict on the remaining parts after removing their longest common whole-line suffix, then that suffix. Even an empty side participates in the conflict."
            any_conflict = True
            
            # Find longest common whole-line prefix of ours_rec and theirs_rec
            prefix_len = 0
            while prefix_len < len(ours_rec) and prefix_len < len(theirs_rec) and ours_rec[prefix_len] == theirs_rec[prefix_len]:
                prefix_len += 1
            common_prefix = ours_rec[:prefix_len]
            
            rem_ours = ours_rec[prefix_len:]
            rem_theirs = theirs_rec[prefix_len:]
            
            # Find longest common whole-line suffix of rem_ours and rem_theirs
            suffix_len = 0
            while suffix_len < len(rem_ours) and suffix_len < len(rem_theirs) and rem_ours[len(rem_ours) - 1 - suffix_len] == rem_theirs[len(rem_theirs) - 1 - suffix_len]:
                suffix_len += 1
            
            if suffix_len > 0:
                common_suffix = rem_ours[len(rem_ours) - suffix_len:]
                rem_ours = rem_ours[:len(rem_ours) - suffix_len]
                rem_theirs = rem_theirs[:len(rem_theirs) - suffix_len]
            else:
                common_suffix = []

            # Emit common prefix
            if common_prefix:
                output_parts.append("".join(common_prefix))
            
            # Emit conflict on remaining parts (rem_ours and rem_theirs) with base span and labels.
            # Base payload is the full span before trimming (i.e. base_span_lines).
            conflict_str = format_conflict(ours_label, rem_ours, base_label, base_span_lines, theirs_label, rem_theirs)
            output_parts.append(conflict_str)

            # Emit common suffix
            if common_suffix:
                output_parts.append("".join(common_suffix))

        last_base_idx = max_i

    if last_base_idx < len(base_lines):
        output_parts.append("".join(base_lines[last_base_idx:]))

    return "".join(output_parts), any_conflict

def format_conflict(ours_label, ours_payload_lines, base_label, base_payload_lines, theirs_label, theirs_payload_lines):
    """
    Format conflict block according to spec.
    """
    # Rules:
    # Each conflict consists of the following lines and payloads in order. Labels below denote their actual string values.
    #     <<<<<<< ours_label
    #     ours payload
    #     ||||||| base_label
    #     original base span
    #     =======
    #     theirs payload
    #     >>>>>>> theirs_label
    # Omit the base marker and payload when base_label is None. The base payload is the full span before trimming. Empty payloads contribute no lines. Each marker ends with LF and starts on a fresh line, adding one LF if preceding output needs it. Never synthesize other line endings.
    
    lines = []
    lines.append(f"<<<<<<< {ours_label}\n")
    if ours_payload_lines:
        lines.extend(ours_payload_lines)
    
    if base_label is not None:
        lines.append(f"||||||| {base_label}\n")
        if base_payload_lines:
            lines.extend(base_payload_lines)
            
    lines.append("=======\n")
    if theirs_payload_lines:
        lines.extend(theirs_payload_lines)
        
    lines.append(f">>>>>>> {theirs_label}\n")
    
    return "".join(lines)

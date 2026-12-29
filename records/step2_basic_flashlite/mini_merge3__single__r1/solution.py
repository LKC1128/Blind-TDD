import difflib

def merge3(base, ours, theirs, *, ours_label="OURS", theirs_label="THEIRS", base_label=None) -> tuple[str, bool]:
    """
    Three-way line merge implementation according to SPEC.md.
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

    all_edits = []
    for i1, i2, lines in ours_edits:
        all_edits.append(('ours', i1, i2, lines))
    for i1, i2, lines in theirs_edits:
        all_edits.append(('theirs', i1, i2, lines))

    # Define overlap between two edit intervals [i1, i2) and [j1, j2)
    # "Two nonempty intervals overlap when sharing a base line. A pure insertion overlaps another insertion at the same position, and overlaps a nonempty edit only strictly inside it. At a common start an independent insertion goes first."
    def intervals_overlap(e1, e2):
        s1, e1_start, e1_end, _ = e1
        s2, e2_start, e2_end, _ = e2
        
        empty1 = (e1_start == e1_end)
        empty2 = (e2_start == e2_end)
        
        if not empty1 and not empty2:
            # nonempty intervals share a base line if max(start1, start2) < min(end1, end2)
            return max(e1_start, e2_start) < min(e1_end, e2_end)
        elif empty1 and empty2:
            # pure insertions overlap if at the same position
            return e1_start == e2_start
        else:
            # one is empty, one is nonempty
            if empty1:
                # e1 is empty, e2 is nonempty
                # "overlaps a nonempty edit only strictly inside it" -> start2 < e1_start < end2
                return e2_start < e1_start < e2_end
            else:
                # e2 is empty, e1 is nonempty
                return e1_start < e2_start < e1_end

    # Group edits by transitive overlap
    # We can build an adjacency list and find connected components.
    n = len(all_edits)
    adj = {i: [] for i in range(n)}
    for i in range(n):
        for j in range(i + 1, n):
            if intervals_overlap(all_edits[i], all_edits[j]):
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
            # Sort component by start base index, then if empty vs nonempty or insertion order
            # "At a common start an independent insertion goes first."
            # Let's define a sorting key for edits
            def edit_key(idx):
                e = all_edits[idx]
                # e = (side, start, end, lines)
                empty = (e[1] == e[2])
                # If empty, it goes before nonempty at the same start point? Or does insertion go first?
                # "At a common start an independent insertion goes first."
                # So if e[1] == start, empty comes before non-empty.
                return (e[1], 0 if empty else 1, e[2], 0 if e[0] == 'ours' else 1)
            
            comp.sort(key=edit_key)
            groups.append(comp)

    # Sort groups by their smallest enclosing base span (or start base index)
    def group_key(comp):
        min_start = min(all_edits[idx][1] for idx in comp)
        max_end = max(all_edits[idx][2] for idx in comp)
        return (min_start, max_end)

    groups.sort(key=group_key)

    output_parts = []
    conflict_emitted = False
    last_base_idx = 0

    for comp in groups:
        min_start = min(all_edits[idx][1] for idx in comp)
        max_end = max(all_edits[idx][2] for idx in comp)

        # Retain untouched text exactly from last_base_idx to min_start
        if last_base_idx < min_start:
            output_parts.append(''.join(base_lines[last_base_idx:min_start]))
            last_base_idx = min_start

        # Span base text
        base_span_lines = base_lines[min_start:max_end]

        # Reconstruct each side over that span, including untouched lines.
        # Wait, how are side reconstructions built?
        # "For each group use its smallest enclosing base span and reconstruct each side over that span, including untouched lines."
        # Let's trace how edits within the group apply to base_lines[min_start:max_end].
        # Since edits in the group might overlap or cover parts of [min_start, max_end], 
        # let's see howours and theirs reconstruct the span [min_start, max_end].
        # Or even simpler: apply all edits from ours that fall within or overlap [min_start, max_end], 
        # and similarly for theirs. But wait, what if an edit extends outside [min_start, max_end]? 
        # The group's span is already the smallest enclosing base span of all edits in the group. 
        # But wait, what about parts of base within [min_start, max_end] not touched by edits? 
        # They remain untouched.
        
        def reconstruct_side(side_name):
            # Collect edits for this side in this group
            side_edits = [all_edits[idx] for idx in comp if all_edits[idx][0] == side_name]
            # We want to map base range [min_start, max_end] to side lines.
            # Base text from min_start to max_end can be broken down by edits.
            # Or we can track indices in base_lines.
            res = []
            curr = min_start
            # sort side edits by start
            side_edits.sort(key=lambda e: (e[1], e[2]))
            
            for s, e_start, e_end, lines in side_edits:
                if curr < e_start:
                    res.extend(base_lines[curr:e_start])
                res.extend(lines)
                curr = max(curr, e_end)
            if curr < max_end:
                res.extend(base_lines[curr:max_end])
            return res

        ours_res = reconstruct_side('ours')
        theirs_res = reconstruct_side('theirs')

        # Update last_base_idx past max_end
        last_base_idx = max(last_base_idx, max_end)

        # "Adopt a unilateral change or identical bilateral result once. Otherwise emit the longest common whole-line prefix of the two results, then a conflict on the remaining parts after removing their longest common whole-line suffix, then that suffix. Even an empty side participates in the conflict."
        # Wait, what does "Adopt a unilateral change or identical bilateral result once" mean?
        # Let's check:
        # If ours_res == theirs_res: adopt identical bilateral result.
        # If ours matches base span and theirs doesn't (unilateral change by theirs): adopt theirs_res.
        # If theirs matches base span and ours doesn't (unilateral change by ours): adopt ours_res.
        # Wait, what if both changed differently? Then conflict!
        # Let's verify standard 3-way merge conflict detection rules:
        # - If ours_res == base_span and theirs_res == base_span: no change (effectively base_span) -> wait, if neither changed, they wouldn't be in a group unless there's an edit. But group is formed by edits. If an edit is in group, did it change?
        # Wait, let's re-read carefully:
        # "Adopt a unilateral change or identical bilateral result once. Otherwise emit..."
        # Let's check exact conditions:
        # 1. identical bilateral result: ours_res == theirs_res -> adopt ours_res (or theirs_res).
        # 2. unilateral change:
        #    - ours changed (ours_res != base_span) and theirs didn't (theirs_res == base_span) -> adopt ours_res.
        #    - theirs changed (theirs_res != base_span) and ours didn't (ours_res == base_span) -> adopt theirs_res.
        # 3. Otherwise (both changed differently, or both changed to same thing - covered by identical bilateral): conflict!
        
        if ours_res == theirs_res:
            output_parts.extend(ours_res)
        elif ours_res == base_span_lines and theirs_res != base_span_lines:
            output_parts.extend(theirs_res)
        elif theirs_res == base_span_lines and ours_res != base_span_lines:
            output_parts.extend(ours_res)
        else:
            # Conflict!
            conflict_emitted = True
            
            # "emit the longest common whole-line prefix of the two results, then a conflict on the remaining parts after removing their longest common whole-line suffix, then that suffix. Even an empty side participates in the conflict."
            
            # Find longest common whole-line prefix of ours_res and theirs_res
            prefix_len = 0
            while prefix_len < len(ours_res) and prefix_len < len(theirs_res) and ours_res[prefix_len] == theirs_res[prefix_len]:
                prefix_len += 1
            
            common_prefix = ours_res[:prefix_len]
            rem_ours = ours_res[prefix_len:]
            rem_theirs = theirs_res[prefix_len:]
            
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

            output_parts.extend(common_prefix)

            # Construct conflict block for rem_ours and rem_theirs
            # Format:
            # <<<<<<< ours_label
            # ours payload
            # ||||||| base_label  (omitted if base_label is None)
            # original base span (base payload is full span before trimming? Wait! "The base payload is the full span before trimming. Even an empty side participates in the conflict.")
            # =======
            # theirs payload
            # >>>>>>> theirs_label
            
            # Let's check line ending and formatting rules:
            # "Each marker ends with LF and starts on a fresh line, adding one LF if preceding output needs it. Never synthesize other line endings."
            # "Each conflict consists of the following lines and payloads in order. Labels below denote their actual string values."
            # "Omit the base marker and payload when base_label is None. The base payload is the full span before trimming. Empty payloads contribute no lines."
            
            conflict_lines = []
            conflict_lines.append(f"<<<<<<< {ours_label}\n")
            if rem_ours:
                conflict_lines.extend(rem_ours)
            
            if base_label is not None:
                conflict_lines.append(f"||||||| {base_label}\n")
                conflict_lines.extend(base_span_lines)
                
            conflict_lines.append("=======\n")
            if rem_theirs:
                conflict_lines.extend(rem_theirs)
            conflict_lines.append(f">>>>>>> {theirs_label}\n")

            # Ensure proper leading newline if preceding output doesn't end with LF
            # Wait, how do we ensure proper LF?
            # "Each marker ends with LF and starts on a fresh line, adding one LF if preceding output needs it."
            # Let's check output accumulated so far. If `output_parts` (or whatever was last added) does not end with '\n', we need to add '\n' before starting the conflict or markers.
            # But wait, every line in base_lines, ours_lines, theirs_lines has LF line breaks only (per spec: "Inputs are strings with LF line breaks only... Keep line terminators as part of each line using splitlines(keepends=True)").
            # So all lines in `output_parts` already end with '\n' (unless empty or last line lacks LF, but spec says inputs have LF line breaks only).
            # However, just to be robust:
            current_output_str = "".join(output_parts)
            if current_output_str and not current_output_str.endswith('\n'):
                output_parts.append('\n')

            output_parts.extend(conflict_lines)
            output_parts.extend(common_suffix)

    # Append remaining untouched text after last group
    if last_base_idx < len(base_lines):
        output_parts.append(''.join(base_lines[last_base_idx:]))

    merged_text = "".join(output_parts)
    return merged_text, conflict_emitted

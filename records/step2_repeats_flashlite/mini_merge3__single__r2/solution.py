import difflib

def merge3(base, ours, theirs, *, ours_label="OURS", theirs_label="THEIRS", base_label=None) -> tuple[str, bool]:
    base_lines = base.splitlines(keepends=True)
    ours_lines = ours.splitlines(keepends=True)
    theirs_lines = theirs.splitlines(keepends=True)

    def get_edits(side_lines):
        sm = difflib.SequenceMatcher(None, base_lines, side_lines, autojunk=False)
        edits = []
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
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

    def intervals_overlap(e1, e2):
        side1, i1, i2, lines1 = e1
        side2, k1, k2, lines2 = e2
        ne1 = (i1 < i2)
        ne2 = (k1 < k2)

        if ne1 and ne2:
            return max(i1, k1) < min(i2, k2)
        elif not ne1 and not ne2:
            return i1 == k1
        elif not ne1 and ne2:
            return k1 < i1 < k2
        else:
            return i1 < k1 < k2

    n = len(all_edits)
    adj = {i: [] for i in range(n)}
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
            queue = [i]
            visited[i] = True
            while queue:
                curr = queue.pop(0)
                comp.append(curr)
                for nb in adj[curr]:
                    if not visited[nb]:
                        visited[nb] = True
                        queue.append(nb)
            groups.append(comp)

    # Sort groups by base order (smallest start position i1, then end i2, etc.)
    # How to order groups? "Walk groups in base order"
    # Each group has a smallest enclosing base span [start, end).
    group_spans = []
    for g in groups:
        g_edits = [all_edits[idx] for idx in g]
        min_i1 = min(e[1] for e in g_edits)
        max_i2 = max(e[2] for e in g_edits)
        # Also determine sorting key for groups: min_i1, then max_i2
        group_spans.append((min_i1, max_i2, g, g_edits))

    group_spans.sort(key=lambda x: (x[0], x[1]))

    merged_lines = []
    conflict_emitted = False
    last_base_idx = 0

    for min_i1, max_i2, g, g_edits in group_spans:
        # Retain untouched text exactly from last_base_idx up to min_i1
        if min_i1 > last_base_idx:
            merged_lines.extend(base_lines[last_base_idx:min_i1])
        
        # For each group use its smallest enclosing base span [min_i1, max_i2)
        # and reconstruct each side over that span, including untouched lines.
        # Wait, how to reconstruct ours and theirs over base span [min_i1, max_i2)?
        # An edit on a side replaces base interval [i1, i2) with its side lines.
        # Within [min_i1, max_i2), base lines are base_lines[min_i1:max_i2].
        # Edits belonging to 'ours' in this group apply to base_lines[min_i1:max_i2].
        # Edits belonging to 'theirs' in this group apply to base_lines[min_i1:max_i2].
        # Wait! What about order of edits at the same position or overlapping?
        # "At a common start an independent insertion goes first."
        # Let's check how edits within a side (or within a group for a side) should be ordered/applied.
        
        ours_group_edits = [e for e in g_edits if e[0] == 'ours']
        theirs_group_edits = [e for e in g_edits if e[0] == 'theirs']

        def reconstruct_side(side_edits):
            # Sort edits for this side within the span.
            # Edits are specified by base interval [i1, i2) and lines.
            # If multiple edits, how do they combine/apply?
            # Usually sorted by i1, i2. What about insertions at common start?
            # "At a common start an independent insertion goes first."
            # Key for sorting edits: (i1, length_descending or insertion_first?)
            # An insertion has i1 == i2. If an insertion and a non-insertion start at i1, insertion goes first.
            # What about two insertions at the same i1?
            def edit_sort_key(e):
                side, i1, i2, lines = e
                is_insertion = (i1 == i2)
                # If insertion, we want it before non-insertion at same i1.
                # So if i1 is same: insertion (0) vs non-insertion (1).
                # Also among insertions at same i1, or non-insertions?
                return (i1, 0 if is_insertion else 1, i2)

            sorted_edits = sorted(side_edits, key=edit_sort_key)
            
            # Apply edits over base_lines[min_i1:max_i2]
            # Wait, do we apply edits relative to base span [min_i1, max_i2)?
            # Let's trace how standard patch application works, or how git/merge3 does it.
            # Since edits within a group are disjoint or non-conflicting within that side (or if overlapping/adjacent on one side),
            # wait, can one side have multiple edits in a group? Yes.
            # How do we reconstruct the side's text for base span [min_i1, max_i2)?
            # Base text for span is base_lines[min_i1:max_i2].
            # We can track current position in base lines.
            
            result = []
            curr = min_i1
            for side, i1, i2, lines in sorted_edits:
                if i1 > curr:
                    result.extend(base_lines[curr:i1])
                    curr = i1
                elif i1 < curr:
                    # overlapping edits on the same side? Or insertion inside deletion?
                    # If i1 < curr, part of base span already consumed.
                    pass
                # if i1 >= curr:
                if i1 >= curr:
                    # Append side lines
                    result.extend(lines)
                    if i2 > curr:
                        curr = i2
            if curr < max_i2:
                result.extend(base_lines[curr:max_i2])
            return result

        ours_result = reconstruct_side(ours_group_edits)
        theirs_result = reconstruct_side(theirs_group_edits)

        base_span_lines = base_lines[min_i1:max_i2]

        # "Adopt a unilateral change or identical bilateral result once. Otherwise emit the longest common whole-line prefix of the two results, then a conflict on the remaining parts after removing their longest common whole-line suffix, then that suffix. Even an empty side participates in the conflict."
        # Wait! What does "Adopt a unilateral change or identical bilateral result once" mean?
        # Let's check:
        # If ours_result == base_span_lines and theirs_result != base_span_lines: theirs made a change, ours didn't -> adopt theirs (unilateral change by theirs).
        # If theirs_result == base_span_lines and ours_result != base_span_lines: ours made a change, theirs didn't -> adopt ours (unilateral change by ours).
        # If ours_result == theirs_result: identical bilateral result -> adopt that result.
        # Otherwise (both changed differently, or one/both changed and they differ): conflict!
        
        if ours_result == theirs_result:
            merged_lines.extend(ours_result)
        elif ours_result == base_span_lines:
            merged_lines.extend(theirs_result)
        elif theirs_result == base_span_lines:
            merged_lines.extend(ours_result)
        else:
            # Conflict!
            conflict_emitted = True
            
            # "emit the longest common whole-line prefix of the two results, then a conflict on the remaining parts after removing their longest common whole-line suffix, then that suffix. Even an empty side participates in the conflict."
            # Let's find longest common whole-line prefix of ours_result and theirs_result.
            prefix_len = 0
            while prefix_len < len(ours_result) and prefix_len < len(theirs_result) and ours_result[prefix_len] == theirs_result[prefix_len]:
                prefix_len += 1
            
            common_prefix = ours_result[:prefix_len]
            rem_ours = ours_result[prefix_len:]
            rem_theirs = theirs_result[prefix_len:]

            # Longest common whole-line suffix of rem_ours and rem_theirs
            suffix_len = 0
            while suffix_len < len(rem_ours) and suffix_len < len(rem_theirs) and rem_ours[len(rem_ours) - 1 - suffix_len] == rem_theirs[len(rem_theirs) - 1 - suffix_len]:
                suffix_len += 1

            if suffix_len > 0:
                common_suffix = rem_ours[len(rem_ours) - suffix_len:]
                rem_ours = rem_ours[:len(rem_ours) - suffix_len]
                rem_theirs = rem_theirs[:len(rem_theirs) - suffix_len]
            else:
                common_suffix = []

            merged_lines.extend(common_prefix)

            # Build conflict block for rem_ours, base_span_lines, rem_theirs.
            # Conflict format:
            # <<<<<<< ours_label
            # ours payload
            # ||||||| base_label
            # original base span
            # =======
            # theirs payload
            # >>>>>>> theirs_label
            #
            # "Omit the base marker and payload when base_label is None. The base payload is the full span before trimming. Empty payloads contribute no lines. Each marker ends with LF and starts on a fresh line, adding one LF if preceding output needs it. Never synthesize other line endings."

            def ensure_lf(text_lines):
                # Check if text_lines needs trailing LF or if preceding output needs LF.
                # Wait, "Each marker ends with LF and starts on a fresh line, adding one LF if preceding output needs it. Never synthesize other line endings."
                # Every line in input has LF line breaks (or line terminators as part of each line using splitlines(keepends=True)).
                pass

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

            # Format checking / LF handling:
            # "Each marker ends with LF and starts on a fresh line, adding one LF if preceding output needs it. Never synthesize other line endings."
            # Since all lines have keepends=True, every line already ends with LF.
            # But what if the preceding output (e.g. merged_lines) does not end with a newline?
            # Wait! If merged_lines does not end with '\n', do we add one LF?
            # "adding one LF if preceding output needs it" -> if merged_lines is not empty and does not end with '\n', add '\n' before starting a fresh line for the marker.
            # Let's ensure this carefully for every part added.

            def append_with_fresh_line(lines_to_add):
                nonlocal merged_lines
                for line in lines_to_add:
                    if merged_lines and not merged_lines[-1].endswith('\n'):
                        merged_lines.append('\n')
                    merged_lines.append(line)

            append_with_fresh_line(conflict_lines)
            append_with_fresh_line(common_suffix)

        last_base_idx = max_i2

    # Trailing untouched text
    if last_base_idx < len(base_lines):
        merged_lines.extend(base_lines[last_base_idx:])

    return "".join(merged_lines), conflict_emitted

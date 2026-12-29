import difflib

def merge3(base, ours, theirs, *, ours_label="OURS", theirs_label="THEIRS", base_label=None) -> tuple[str, bool]:
    base_lines = base.splitlines(keepends=True)
    ours_lines = ours.splitlines(keepends=True)
    theirs_lines = theirs.splitlines(keepends=True)

    def get_edits(side_lines):
        matcher = difflib.SequenceMatcher(None, base_lines, side_lines, autojunk=False)
        edits = []
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag != 'equal':
                edits.append({
                    'tag': tag,
                    'base_start': i1,
                    'base_end': i2,
                    'side_lines': side_lines[j1:j2],
                    'is_insert': (i1 == i2)
                })
        return edits

    ours_edits = get_edits(ours_lines)
    theirs_edits = get_edits(theirs_lines)

    # Combine all edits with side indicator
    all_edits = []
    for e in ours_edits:
        e_copy = dict(e)
        e_copy['side'] = 'ours'
        all_edits.append(e_copy)
    for e in theirs_edits:
        e_copy = dict(e)
        e_copy['side'] = 'theirs'
        all_edits.append(e_copy)

    # Define overlap between two edit intervals
    # "Two nonempty intervals overlap when sharing a base line. A pure insertion overlaps another insertion at the same position, and overlaps a nonempty edit only strictly inside it. At a common start an independent insertion goes first."
    def edits_overlap(e1, e2):
        s1, e1_end, ins1 = e1['base_start'], e1['base_end'], e1['is_insert']
        s2, e2_end, ins2 = e2['base_start'], e2['base_end'], e2['is_insert']

        if ins1 and ins2:
            return s1 == s2
        if ins1 and not ins2:
            return s2 < s1 < e2_end
        if not ins1 and ins2:
            return s1 < s2 < e1_end
        # both nonempty
        # share a base line: [s1, e1_end) and [s2, e2_end) share a line iff max(s1, s2) < min(e1_end, e2_end)
        return max(s1, s2) < min(e1_end, e2_end)

    # Build adjacency list for transitive closure (connected components)
    n = len(all_edits)
    adj = [[] for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            if edits_overlap(all_edits[i], all_edits[j]):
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
                comp.append(all_edits[curr])
                for neighbor in adj[curr]:
                    if not visited[neighbor]:
                        visited[neighbor] = True
                        stack.append(neighbor)
            groups.append(comp)

    # Sort groups by base position. Smallest enclosing base span.
    # Group sorting: by minimum base_start, then minimum base_end.
    def group_key(group):
        min_s = min(e['base_start'] for e in group)
        max_e = max(e['base_end'] for e in group)
        return (min_s, max_e)

    groups.sort(key=group_key)

    # Helper to ensure line ends with LF or add LF if needed
    # "Each marker ends with LF and starts on a fresh line, adding one LF if preceding output needs it. Never synthesize other line endings."
    # Wait, let's check line ending handling carefully.
    # Inputs have LF line breaks only (or empty). splitlines(keepends=True) preserves whatever line endings were present (LF).
    # If preceding output doesn't end with LF, we need to add LF.

    output_chunks = []
    any_conflict = False

    last_base_idx = 0

    for group in groups:
        min_s = min(e['base_start'] for e in group)
        max_e = max(e['base_end'] for e in group)

        # Retain untouched text exactly from last_base_idx to min_s
        if min_s > last_base_idx:
            untouched = "".join(base_lines[last_base_idx:min_s])
            output_chunks.append(untouched)

        # Smallest enclosing base span for this group is [min_s, max_e).
        # Reconstruct each side over that span, including untouched lines.
        # Wait, how are side reconstructions built?
        # Let's trace how edits within the group apply to base_lines[min_s:max_e].
        # Each side has a set of edits (from ours and theirs) that fall within or overlap this group.
        # Wait, a group may contain edits from ours, theirs, or both.
        # To reconstruct 'ours' for the span [min_s, max_e):
        # We take all ours edits in this group (or sorted/non-overlapping). Wait, since edits in the group might overlap or be independent, how do we apply edits to base slice?
        # Wait! Let's re-read carefully:
        # "For each group use its smallest enclosing base span and reconstruct each side over that span, including untouched lines."
        # Does this mean we take the base lines in [min_s, max_e), and apply all ours edits that belong to that group?
        # Wait, what if ours has multiple non-overlapping or overlapping edits in the group?
        # Let's check standard 3-way merge chunking or diff3 / merge algorithm mechanics.
        # In a group of overlapping edits, what are the exact resulting lines for OURS over base span [min_s, max_e)?
        # Let's check how git / diff3 / standard merge handles chunks.
        # Usually, an edit replaces base interval [i, j) with side lines.
        # Within a group, we have a set of edits for ours (and a set for theirs).
        # Can we apply ours edits to base_lines[min_s:max_e]?
        # Wait, what if ours edits in the group are disjoint or sequential? Or what if there's only one edit, or multiple?
        # Let's check if edits within a group for a single side can overlap. Difflib SequenceMatcher produces non-overlapping edits per side!
        # Ah! `SequenceMatcher` produces strictly non-overlapping opcodes for a single side against base.
        # Therefore, for `ours`, all ours edits in the group are non-overlapping with each other. Similarly for `theirs`, all theirs edits in the group are non-overlapping with each other.
        # So reconstructing `ours` over base span [min_s, max_e):
        # We start with base_lines[min_s:max_e]. But wait, the edits in the group might start at or after min_s and end at or before max_e.
        # Actually, since min_s is the minimum base_start among all edits in the group, and max_e is the maximum base_end among all edits in the group:
        # For a given side (e.g. ours), we take all ours edits whose base interval [i, j) falls within or intersects [min_s, max_e). Since edits are sorted by base position, we can construct the side's replacement for [min_s, max_e) by replacing the base sub-intervals with the edit side_lines.
        # Wait, what about base lines in [min_s, max_e) that are outside the edit intervals for that side? They are untouched base lines and remain part of the reconstructed side!
        # Let's verify this precisely:
        # Base span is base_lines[min_s:max_e].
        # For side (ours or theirs):
        # Gather all edits for this side that overlap with [min_s, max_e) (or rather, since the group spans [min_s, max_e), all edits of this side in the group).
        # Since edits of one side are non-overlapping, we can apply them from left to right to base_lines[min_s:max_e].
        # Wait, what if an edit's base span starts before min_s or ends after max_e? But min_s and max_e are the min start and max end of ALL edits in the group (ours + theirs). Could an individual edit start before min_s? By definition, min_s is the minimum of *all* edits in the group, so at least one edit starts at min_s. Can an edit start *before* min_s? No, because min_s is the minimum start across all edits in the group.
        # Thus, every edit in the group has base_start >= min_s and base_end <= max_e. (Or if multiple edits, they are all contained within [min_s, max_e)).
        # Therefore, reconstructing a side over [min_s, max_e):
        # We can construct it by walking through base_lines[min_s:max_e] (or using the edits).
        # Let's write a robust reconstruction function for a side over [min_s, max_e):
        side_edits_ours = [e for e in group if e['side'] == 'ours']
        side_edits_theirs = [e for e in group if e['side'] == 'theirs']

        def reconstruct_side(side_edits):
            # Sort side_edits by base_start
            sorted_e = sorted(side_edits, key=lambda x: (x['base_start'], x['base_end']))
            result_lines = []
            curr = min_s
            for e in sorted_e:
                # Add untouched base lines between curr and e['base_start']
                if e['base_start'] > curr:
                    result_lines.extend(base_lines[curr:e['base_start']])
                result_lines.extend(e['side_lines'])
                curr = max(curr, e['base_end'])
            if curr < max_e:
                result_lines.extend(base_lines[curr:max_e])
            return result_lines

        ours_res = reconstruct_side(side_edits_ours)
        theirs_res = reconstruct_side(side_edits_theirs)
        base_span_lines = base_lines[min_s:max_e]

        # "Adopt a unilateral change or identical bilateral result once. Otherwise emit the longest common whole-line prefix of the two results, then a conflict on the remaining parts after removing their longest common whole-line suffix, then that suffix. Even an empty side participates in the conflict."
        # Wait, what does "Adopt a unilateral change or identical bilateral result once" mean?
        # Let's analyze:
        # Case 1: Identical bilateral result (ours_res == theirs_res). We adopt it (output ours_res, no conflict).
        # Case 2: Unilateral change:
        # What is a unilateral change?
        # If ours_res == base_span_lines (ours made no change, theirs changed) -> adopt theirs (theirs_res).
        # If theirs_res == base_span_lines (theirs made no change, ours changed) -> adopt ours (ours_res).
        # Wait, what if neither made a change (ours_res == theirs_res == base_span_lines)? That's identical bilateral result (no change), adopt it.
        # Wait, is "unilateral change" defined as: one side is identical to base, while the other side is different?
        # Let's re-read: "Adopt a unilateral change or identical bilateral result once."
        # Yes! If ours_res == base_span_lines, only theirs changed -> adopt theirs_res.
        # If theirs_res == base_span_lines, only ours changed -> adopt ours_res.
        # If ours_res == theirs_res (whether equal to base or both changed identically), adopt ours_res (or theirs_res).
        # Otherwise (both changed differently), it's a conflict!

        if ours_res == theirs_res:
            output_chunks.extend(ours_res)
        elif ours_res == base_span_lines:
            output_chunks.extend(theirs_res)
        elif theirs_res == base_span_lines:
            output_chunks.extend(ours_res)
        else:
            # Conflict!
            any_conflict = True
            # "Otherwise emit the longest common whole-line prefix of the two results, then a conflict on the remaining parts after removing their longest common whole-line suffix, then that suffix. Even an empty side participates in the conflict."
            # Let's find longest common whole-line prefix of ours_res and theirs_res.
            prefix = []
            min_len = min(len(ours_res), len(theirs_res))
            p_idx = 0
            while p_idx < min_len and ours_res[p_idx] == theirs_res[p_idx]:
                prefix.append(ours_res[p_idx])
                p_idx += 1

            rem_ours = ours_res[p_idx:]
            rem_theirs = theirs_res[p_idx:]

            # Longest common whole-line suffix of rem_ours and rem_theirs
            suffix = []
            min_rem_len = min(len(rem_ours), len(rem_theirs))
            s_idx = 0
            while s_idx < min_rem_len and rem_ours[len(rem_ours) - 1 - s_idx] == rem_theirs[len(rem_theirs) - 1 - s_idx]:
                suffix.append(rem_ours[len(rem_ours) - 1 - s_idx])
                s_idx += 1
            suffix.reverse()

            core_ours = rem_ours[:len(rem_ours) - s_idx] if s_idx > 0 else rem_ours
            core_theirs = rem_theirs[:len(rem_theirs) - s_idx] if s_idx > 0 else rem_theirs

            # Output prefix
            output_chunks.extend(prefix)

            # Build conflict block
            # Conflict format:
            # <<<<<<< ours_label
            # ours payload
            # ||||||| base_label  (if base_label is not None)
            # original base span (if base_label is not None)
            # =======
            # theirs payload
            # >>>>>>> theirs_label
            #
            # Rules on payloads and LFs:
            # "The base payload is the full span before trimming. Empty payloads contribute no lines."
            # Wait, "before trimming" - does base payload mean base_span_lines (i.e. base_lines[min_s:max_e])?
            # Yes, "original base span" is base_span_lines.
            # "ours payload" is core_ours. "theirs payload" is core_theirs.
            # "Empty payloads contribute no lines."
            # "Each marker ends with LF and starts on a fresh line, adding one LF if preceding output needs it. Never synthesize other line endings."

            conflict_lines = []

            def ensure_lf(text_or_lines):
                # ensures text or list of lines ends with LF or handles chunk output
                pass

            # Let's helper to format conflict lines properly ensuring fresh lines and LFs.
            # "Each marker ends with LF and starts on a fresh line, adding one LF if preceding output needs it."
            # Let's inspect how output_chunks accumulates text. Each element in output_chunks is a string (line with keepends=True).
            # If the last character of current output does not end with '\n', we must prepend '\n' before starting a fresh line for a marker (or payload).
            # Wait, let's trace carefully.
            
            def add_line(line_str):
                # line_str should end with '\n' (or we ensure it).
                # Check if output_chunks has content and doesn't end with '\n'.
                if output_chunks:
                    last_ch = output_chunks[-1][-1]
                    if last_ch != '\n':
                        output_chunks.append('\n')
                output_chunks.append(line_str)

            # Let's check markers and payloads:
            # Marker 1: `<<<<<<< ` + ours_label + `\n`
            add_line(f"<<<<<<< {ours_label}\n")

            # ours payload
            for line in core_ours:
                add_line(line)

            if base_label is not None:
                add_line(f"||||||| {base_label}\n")
                for line in base_span_lines:
                    add_line(line)

            add_line("=======\n")

            for line in core_theirs:
                add_line(line)

            add_line(f">>>>>>> {theirs_label}\n")

            # Output suffix
            output_chunks.extend(suffix)

        last_base_idx = max_e

    # Append remaining untouched text after the last group
    if last_base_idx < len(base_lines):
        output_chunks.extend(base_lines[last_base_idx:])

    merged_text = "".join(output_chunks)
    return merged_text, any_conflict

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

    combined_edits = []
    for i1, i2, lines in ours_edits:
        combined_edits.append({'side': 'ours', 'i1': i1, 'i2': i2, 'lines': lines})
    for i1, i2, lines in theirs_edits:
        combined_edits.append({'side': 'theirs', 'i1': i1, 'i2': i2, 'lines': lines})

    def intervals_overlap(e1, e2):
        i1, i2 = e1[0], e1[1]
        j1, j2 = e2[0], e2[1]
        empty1 = (i1 == i2)
        empty2 = (j1 == j2)

        if not empty1 and not empty2:
            return max(i1, j1) < min(i2, j2)
        elif empty1 and empty2:
            return i1 == j1
        elif empty1 and not empty2:
            return j1 < i1 < j2
        elif not empty1 and empty2:
            return i1 < j1 < i2
        return False

    n = len(combined_edits)
    adj = {i: [] for i in range(n)}
    for i in range(n):
        for j in range(i + 1, n):
            if intervals_overlap((combined_edits[i]['i1'], combined_edits[i]['i2']),
                                 (combined_edits[j]['i1'], combined_edits[j]['i2'])):
                adj[i].append(j)
                adj[j].append(i)

    visited = [False] * n
    groups = []
    for i in range(n):
        if not visited[i]:
            queue = [i]
            visited[i] = True
            group = [i]
            head = 0
            while head < len(queue):
                curr = queue[head]
                head += 1
                for neighbor in adj[curr]:
                    if not visited[neighbor]:
                        visited[neighbor] = True
                        queue.append(neighbor)
                        group.append(neighbor)
            groups.append(group)

    group_spans = []
    for g in groups:
        min_i = min(combined_edits[idx]['i1'] for idx in g)
        max_i = max(combined_edits[idx]['i2'] for idx in g)
        group_spans.append((min_i, max_i, g))

    group_spans.sort(key=lambda x: (x[0], x[1]))

    output_parts = []
    conflict_emitted = False
    last_base_idx = 0

    for min_i, max_i, g in group_spans:
        if last_base_idx < min_i:
            output_parts.append("".join(base_lines[last_base_idx:min_i]))
        last_base_idx = max(max_i, last_base_idx)

        base_span_lines = base_lines[min_i:max_i]

        ours_group_edits = [combined_edits[idx] for idx in g if combined_edits[idx]['side'] == 'ours']
        theirs_group_edits = [combined_edits[idx] for idx in g if combined_edits[idx]['side'] == 'theirs']

        def build_side_result(group_edits):
            sorted_edits = sorted(group_edits, key=lambda e: (e['i1'], e['i2']), reverse=True)
            res_lines = list(base_span_lines)
            for e in sorted_edits:
                start_rel = e['i1'] - min_i
                end_rel = e['i2'] - min_i
                res_lines[start_rel:end_rel] = e['lines']
            return res_lines

        ours_res = build_side_result(ours_group_edits)
        theirs_res = build_side_result(theirs_group_edits)

        if ours_res == theirs_res:
            output_parts.append("".join(ours_res))
        elif ours_res == base_span_lines and theirs_res != base_span_lines:
            output_parts.append("".join(theirs_res))
        elif theirs_res == base_span_lines and ours_res != base_span_lines:
            output_parts.append("".join(ours_res))
        else:
            conflict_emitted = True
            prefix_len = 0
            while prefix_len < len(ours_res) and prefix_len < len(theirs_res) and ours_res[prefix_len] == theirs_res[prefix_len]:
                prefix_len += 1
            prefix = ours_res[:prefix_len]

            rem_ours = ours_res[prefix_len:]
            rem_theirs = theirs_res[prefix_len:]

            suffix_len = 0
            while suffix_len < len(rem_ours) and suffix_len < len(rem_theirs) and rem_ours[len(rem_ours) - 1 - suffix_len] == rem_theirs[len(rem_theirs) - 1 - suffix_len]:
                suffix_len += 1
            
            if suffix_len > 0:
                suffix = rem_ours[len(rem_ours) - suffix_len:]
                rem_ours = rem_ours[:len(rem_ours) - suffix_len]
                rem_theirs = rem_theirs[:len(rem_theirs) - suffix_len]
            else:
                suffix = []

            if prefix:
                output_parts.append("".join(prefix))

            conflict_lines = []
            conflict_lines.append(f"<<<<<<< {ours_label}\n")
            ours_payload = "".join(rem_ours)
            if ours_payload:
                conflict_lines.append(ours_payload)
            
            if base_label is not None:
                conflict_lines.append(f"||||||| {base_label}\n")
                base_payload = "".join(base_span_lines)
                if base_payload:
                    conflict_lines.append(base_payload)
            
            conflict_lines.append("=======\n")
            theirs_payload = "".join(rem_theirs)
            if theirs_payload:
                conflict_lines.append(theirs_payload)
            
            conflict_lines.append(f">>>>>>> {theirs_label}\n")

            output_parts.append("".join(conflict_lines))

            if suffix:
                output_parts.append("".join(suffix))

    if last_base_idx < len(base_lines):
        output_parts.append("".join(base_lines[last_base_idx:]))

    return "".join(output_parts), conflict_emitted

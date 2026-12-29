import difflib

def merge3(base, ours, theirs, *, ours_label="OURS", theirs_label="THEIRS", base_label=None) -> tuple[str, bool]:
    base_lines = base.splitlines(keepends=True)
    ours_lines = ours.splitlines(keepends=True)
    theirs_lines = theirs.splitlines(keepends=True)

    def get_edits(base_l, side_l):
        sm = difflib.SequenceMatcher(None, base_l, side_l, autojunk=False)
        edits = []
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag != 'equal':
                edits.append({
                    'i1': i1, 'i2': i2,
                    'j1': j1, 'j2': j2,
                    'side_lines': side_l[j1:j2],
                    'is_insertion': (i1 == i2)
                })
        return edits

    ours_edits = get_edits(base_lines, ours_lines)
    theirs_edits = get_edits(base_lines, theirs_lines)

    all_edits = []
    for e in ours_edits:
        e_copy = dict(e)
        e_copy['side'] = 'ours'
        all_edits.append(e_copy)
    for e in theirs_edits:
        e_copy = dict(e)
        e_copy['side'] = 'theirs'
        all_edits.append(e_copy)

    def edits_overlap(a, b):
        i1_a, i2_a = a['i1'], a['i2']
        i1_b, i2_b = b['i1'], b['i2']
        ins_a = a['is_insertion']
        ins_b = b['is_insertion']

        if not ins_a and not ins_b:
            return max(i1_a, i1_b) < min(i2_a, i2_b)
        elif ins_a and ins_b:
            return i1_a == i1_b
        else:
            if ins_a:
                return i1_b < i1_a < i2_b
            else:
                return i1_a < i1_b < i2_a

    n_edits = len(all_edits)
    adj = {i: [] for i in range(n_edits)}
    for i in range(n_edits):
        for j in range(i + 1, n_edits):
            if edits_overlap(all_edits[i], all_edits[j]):
                adj[i].append(j)
                adj[j].append(i)

    visited = [False] * n_edits
    groups = []
    for i in range(n_edits):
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

    group_spans = []
    for g in groups:
        min_i1 = min(all_edits[idx]['i1'] for idx in g)
        max_i2 = max(all_edits[idx]['i2'] for idx in g)
        group_spans.append((min_i1, max_i2, g))

    group_spans.sort(key=lambda x: (x[0], x[1]))

    merged_chunks = []
    conflict_emitted = False
    curr_base = 0

    for min_i1, max_i2, g_indices in group_spans:
        if curr_base < min_i1:
            untouched = "".join(base_lines[curr_base:min_i1])
            merged_chunks.append(untouched)
            curr_base = min_i1

        base_span_lines = base_lines[min_i1:max_i2]

        def reconstruct_side(side_edits, base_l, min_i, max_i):
            span_edits = [e for e in side_edits if max(min_i, e['i1']) < min(max_i, e['i2']) or (e['is_insertion'] and min_i <= e['i1'] <= max_i)]
            span_edits.sort(key=lambda x: (x['i1'], x['i2']))
            
            res_lines = []
            b_cursor = min_i
            for e in span_edits:
                e_i1, e_i2 = e['i1'], e['i2']
                if e_i1 > b_cursor:
                    res_lines.extend(base_l[b_cursor:e_i1])
                    b_cursor = e_i1
                if e_i1 >= b_cursor:
                    res_lines.extend(e['side_lines'])
                    if e_i2 > b_cursor:
                        b_cursor = e_i2
            if b_cursor < max_i:
                res_lines.extend(base_l[b_cursor:max_i])
            return res_lines

        ours_result_lines = reconstruct_side(ours_edits, base_lines, min_i1, max_i2)
        theirs_result_lines = reconstruct_side(theirs_edits, base_lines, min_i1, max_i2)

        if ours_result_lines == theirs_result_lines:
            merged_chunks.append("".join(ours_result_lines))
        elif ours_result_lines == base_span_lines:
            merged_chunks.append("".join(theirs_result_lines))
        elif theirs_result_lines == base_span_lines:
            merged_chunks.append("".join(ours_result_lines))
        else:
            conflict_emitted = True
            
            p_len = 0
            while p_len < len(ours_result_lines) and p_len < len(theirs_result_lines) and ours_result_lines[p_len] == theirs_result_lines[p_len]:
                p_len += 1
            
            prefix = ours_result_lines[:p_len]
            rem_ours = ours_result_lines[p_len:]
            rem_theirs = theirs_result_lines[p_len:]
            
            s_len = 0
            while s_len < len(rem_ours) and s_len < len(rem_theirs) and rem_ours[len(rem_ours) - 1 - s_len] == rem_theirs[len(rem_theirs) - 1 - s_len]:
                s_len += 1
            
            if s_len > 0:
                suffix = rem_ours[len(rem_ours) - s_len:]
                rem_ours = rem_ours[:len(rem_ours) - s_len]
                rem_theirs = rem_theirs[:len(rem_theirs) - s_len]
            else:
                suffix = []
                
            if prefix:
                merged_chunks.append("".join(prefix))
                
            def add_line_with_fresh_line(line_str):
                nonlocal merged_chunks
                current_text = "".join(merged_chunks)
                if current_text and not current_text.endswith('\n'):
                    merged_chunks.append('\n')
                merged_chunks.append(line_str)

            add_line_with_fresh_line(f"<<<<<<< {ours_label}\n")
            if rem_ours:
                merged_chunks.append("".join(rem_ours))
                
            if base_label is not None:
                add_line_with_fresh_line(f"||||||| {base_label}\n")
                if base_span_lines:
                    merged_chunks.append("".join(base_span_lines))
                    
            add_line_with_fresh_line("=======\n")
            if rem_theirs:
                merged_chunks.append("".join(rem_theirs))
                
            add_line_with_fresh_line(f">>>>>>> {theirs_label}\n")
            
            if suffix:
                merged_chunks.append("".join(suffix))

        curr_base = max_i2

    if curr_base < len(base_lines):
        merged_chunks.append("".join(base_lines[curr_base:]))

    return "".join(merged_chunks), conflict_emitted

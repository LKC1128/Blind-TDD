# Three-way line merge

Implement the stub in solution.py with the standard library. Return (merged text, whether any conflict was emitted). Inputs are strings with LF line breaks only. Labels contain no line breaks. Keep line terminators as part of each line using splitlines(keepends=True).

For each side take the non-equal opcodes of difflib.SequenceMatcher(None, base_lines, side_lines, autojunk=False). An edit replaces base interval [i,j) with its side lines. Group edits by transitive overlap. Two nonempty intervals overlap when sharing a base line. A pure insertion overlaps another insertion at the same position, and overlaps a nonempty edit only strictly inside it. At a common start an independent insertion goes first.

Walk groups in base order, retaining untouched text exactly. For each group use its smallest enclosing base span and reconstruct each side over that span, including untouched lines. Adopt a unilateral change or identical bilateral result once. Otherwise emit the longest common whole-line prefix of the two results, then a conflict on the remaining parts after removing their longest common whole-line suffix, then that suffix. Even an empty side participates in the conflict.

Each conflict consists of the following lines and payloads in order. Labels below denote their actual string values.

    <<<<<<< ours_label
    ours payload
    ||||||| base_label
    original base span
    =======
    theirs payload
    >>>>>>> theirs_label

Omit the base marker and payload when base_label is None. The base payload is the full span before trimming. Empty payloads contribute no lines. Each marker ends with LF and starts on a fresh line, adding one LF if preceding output needs it. Never synthesize other line endings.

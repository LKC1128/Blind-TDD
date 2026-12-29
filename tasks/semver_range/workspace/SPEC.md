# Specification: `semver_range`

Implement a pure-Python (stdlib only) Semantic Versioning (SemVer 2.0.0) parser,
comparator, and range matcher in `solution.py`.

## Public API (in `solution.py`)

### 1. `parse_version(raw: str) -> tuple[int, int, int, tuple[int | str, ...], str]`
Parse a SemVer string of the form `MAJOR.MINOR.PATCH[-PRERELEASE][+BUILD]`.
- `MAJOR`, `MINOR`, `PATCH` must be non-negative integers with **no leading zeros** (e.g. `01.2.3` is invalid; `0.0.0` is valid) and no leading `+`/`-` signs.
- No leading/trailing whitespace, no leading `v` prefix.
- Optional `-PRERELEASE`: dot-separated non-empty identifiers containing only `[0-9A-Za-z-]`.
  - Numeric-only identifiers (digits only) must NOT have leading zeros (e.g. `1.0.0-01` is invalid; `1.0.0-0` is valid) and must be returned as `int`.
  - Alphanumeric identifiers (containing at least one letter or `-`) are returned as `str` (leading zeros allowed, e.g. `01a` -> `"01a"`).
  - If absent, return an empty tuple `()`.
- Optional `+BUILD`: dot-separated non-empty identifiers containing only `[0-9A-Za-z-]`. Leading zeros ARE allowed in build metadata. Return the raw build string (without `+`), or `""` if absent.
- Raise `ValueError` on any invalid input (including non-str or empty identifiers like `1.0.0-` or `1.0.0+` or `1.0.0-a..b`).

### 2. `compare_versions(v1: str, v2: str) -> int`
Return `-1` if `v1 < v2`, `0` if `v1 == v2`, `1` if `v1 > v2` according to SemVer 2.0.0 precedence:
- Compare `(MAJOR, MINOR, PATCH)` numerically first.
- A version **without** pre-release has **higher** precedence than the same `MAJOR.MINOR.PATCH` **with** pre-release (e.g. `1.0.0-alpha < 1.0.0`).
- When both have pre-release, compare identifiers left-to-right:
  - Both `int`: compare numerically (`2 < 10`).
  - Both `str`: compare in ASCII lexicographical order (`"alpha" < "beta"`).
  - `int` vs `str`: numeric identifiers ALWAYS have lower precedence than non-numeric identifiers (`1 < "alpha"`).
  - If all compared identifiers are equal, the one with **more** pre-release identifiers has **higher** precedence (`1.0.0-alpha < 1.0.0-alpha.1`).
- Build metadata (`+...`) MUST be ignored in precedence comparisons (`1.0.0+build1 == 1.0.0+build2`).

### 3. `satisfies(version: str, range_expr: str) -> bool`
Evaluate whether `version` satisfies `range_expr`:
- `range_expr` is an OR (`||`) of one or more comparator sets; it matches if **any** comparator set matches.
- Each comparator set is a whitespace-separated AND of one or more comparators; it matches if **all** comparators in the set match.
- Empty `range_expr` or empty OR-branch (e.g. `""` or `">=1.0.0 || "`) must raise `ValueError`.
- Supported comparators (optional whitespace after operator is NOT required, e.g. `>=1.2.3`, `^1.2.3`, `~1.2.3`, `1.2.3`):
  - Exact: `=X.Y.Z...` or bare `X.Y.Z...` (matches when `compare_versions(v, target) == 0`).
  - Comparisons: `>`, `>=`, `<`, `<=` (using `compare_versions`).
  - Caret `^X.Y.Z[-pre][+build]`:
    - Lower bound: `>= X.Y.Z[-pre]`.
    - Upper bound (exclusive `<`):
      - If `X > 0`: `< (X+1).0.0-0` (i.e. `< (X+1).0.0`, and must not match `(X+1).0.0-alpha` either!).
      - If `X == 0` and `Y > 0`: `< 0.(Y+1).0-0`.
      - If `X == 0` and `Y == 0`: `< 0.0.(Z+1)-0`.
  - Tilde `~X.Y.Z[-pre][+build]`:
    - Lower bound: `>= X.Y.Z[-pre]`.
    - Upper bound (exclusive `<`): `< X.(Y+1).0-0`.
- **Pre-release matching rule (npm-style SemVer range rule)**:
  - If `version` has a pre-release tag (e.g. `1.2.3-alpha.1`), it can ONLY match a comparator set if **at least one** comparator in that same comparator set has a pre-release tag **AND** shares the exact same `(MAJOR, MINOR, PATCH)` tuple as `version`.
  - Example: `satisfies("1.2.3-alpha.1", ">=1.0.0 <2.0.0")` -> `False`.
  - Example: `satisfies("1.2.3-alpha.1", ">=1.2.3-alpha.0 <2.0.0")` -> `True`.
  - Example: `satisfies("1.2.4-alpha.1", ">=1.2.3-alpha.0 <2.0.0")` -> `False` (different `MAJOR.MINOR.PATCH`).
- Invalid `version` or invalid `range_expr` must raise `ValueError`.

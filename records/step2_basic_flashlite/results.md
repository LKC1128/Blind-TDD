# Benchmark Results: `step2_basic_flashlite`

- **Model**: `gemini-3.5-flash-lite` (`reasoning_effort=None`)
- **Budget**: `200000` (role_budget=`80000`, timeout=`180.0s`)
- **Tasks**: semver_range, cron_next, mini_sql, mini_merge3, pkg_solver
- **Modes**: single, workflow, team (runs per cell: `1`)

## Per-Task Summary

| Task | Mode | Runs | Conformance Full-Pass | Workflow Success | Avg Case Pass Rate | Avg Tokens | Avg Duration (s) |
| :--- | :--- | ---: | :--- | :--- | ---: | ---: | ---: |
| `semver_range` | `single` | 1 | 0/1 | - | 93.8% | 194319 | 28.4 |
| `semver_range` | `workflow` | 1 | 0/1 | 0/1 | 87.5% | 196419 | 31.2 |
| `semver_range` | `team` | 1 | 0/1 | - | 84.4% | 175858 | 47.6 |
| `cron_next` | `single` | 1 | 1/1 | - | 100.0% | 159245 | 20.6 |
| `cron_next` | `workflow` | 1 | 0/1 | 0/1 | 96.8% | 196939 | 33.9 |
| `cron_next` | `team` | 1 | 0/1 | - | 0.0% | 190977 | 40.5 |
| `mini_sql` | `single` | 1 | 0/1 | - | 35.5% | 176498 | 49.6 |
| `mini_sql` | `workflow` | 1 | 0/1 | 0/1 | 58.1% | 140733 | 42.9 |
| `mini_sql` | `team` | 1 | 0/1 | - | 0.0% | 182787 | 58.6 |
| `mini_merge3` | `single` | 1 | 0/1 | - | 92.6% | 173390 | 21.6 |
| `mini_merge3` | `workflow` | 1 | 1/1 | 1/1 | 100.0% | 78619 | 17.6 |
| `mini_merge3` | `team` | 1 | 0/1 | - | 0.0% | 190332 | 104.2 |
| `pkg_solver` | `single` | 1 | 1/1 | - | 100.0% | 190328 | 38.6 |
| `pkg_solver` | `workflow` | 1 | 0/1 | 0/1 | 69.2% | 145002 | 38.4 |
| `pkg_solver` | `team` | 1 | 1/1 | - | 100.0% | 189026 | 60.2 |

## Aggregate by Mode

| Mode | Total Runs | Conformance Full-Pass Rate | Workflow Success | Mean Case Pass Rate | Mean Tokens | Mean Duration (s) |
| :--- | ---: | :--- | :--- | ---: | ---: | ---: |
| `single` | 5 | 2/5 (40.0%) | - | 84.4% | 178756 | 31.8 |
| `workflow` | 5 | 1/5 (20.0%) | 1/5 | 82.3% | 151542 | 32.8 |
| `team` | 5 | 1/5 (20.0%) | - | 36.9% | 185796 | 62.2 |

## Individual Runs

| Run ID | Task | Mode | Runner Status | Workflow Status | Conformance | Tokens | Duration (s) | Note |
| :--- | :--- | :--- | :--- | :--- | :--- | ---: | ---: | :--- |
| `step2_basic_flashlite/semver_range__single__r1` | `semver_range` | `single` | `stopped` | - | 30/32 (failed) | 194319 | 28.35 | ed before model call: conservative input reservation requires 26112 of 5681 remaining tokens, leaving no output headroom |
| `step2_basic_flashlite/semver_range__workflow__r1` | `semver_range` | `workflow` | `completed` | unconverged | 28/32 (failed) | 196419 | 31.24 | rounds=2 |
| `step2_basic_flashlite/semver_range__team__r1` | `semver_range` | `team` | `stopped` | - | 27/32 (failed) | 175858 | 47.62 | d before model call: conservative input reservation requires 25840 of 24142 remaining tokens, leaving no output headroom |
| `step2_basic_flashlite/cron_next__single__r1` | `cron_next` | `single` | `completed` | - | 31/31 | 159245 | 20.64 |  |
| `step2_basic_flashlite/cron_next__workflow__r1` | `cron_next` | `workflow` | `completed` | unconverged | 30/31 (failed) | 196939 | 33.86 | rounds=2 |
| `step2_basic_flashlite/cron_next__team__r1` | `cron_next` | `team` | `stopped` | - | 0/31 (failed) | 190977 | 40.55 | ed before model call: conservative input reservation requires 18459 of 9023 remaining tokens, leaving no output headroom |
| `step2_basic_flashlite/mini_sql__single__r1` | `mini_sql` | `single` | `stopped` | - | 11/31 (failed) | 176498 | 49.64 | d before model call: conservative input reservation requires 43225 of 23502 remaining tokens, leaving no output headroom |
| `step2_basic_flashlite/mini_sql__workflow__r1` | `mini_sql` | `workflow` | `completed` | unconverged | 18/31 (failed) | 140733 | 42.93 | rounds=1 |
| `step2_basic_flashlite/mini_sql__team__r1` | `mini_sql` | `team` | `stopped` | - | 0/31 (failed) | 182787 | 58.59 | d before model call: conservative input reservation requires 21411 of 17213 remaining tokens, leaving no output headroom |
| `step2_basic_flashlite/mini_merge3__single__r1` | `mini_merge3` | `single` | `stopped` | - | 25/27 (failed) | 173390 | 21.63 | d before model call: conservative input reservation requires 27258 of 26610 remaining tokens, leaving no output headroom |
| `step2_basic_flashlite/mini_merge3__workflow__r1` | `mini_merge3` | `workflow` | `completed` | ok | 27/27 | 78619 | 17.57 | rounds=0 |
| `step2_basic_flashlite/mini_merge3__team__r1` | `mini_merge3` | `team` | `stopped` | - | 0/27 (failed) | 190332 | 104.23 | ed before model call: conservative input reservation requires 16000 of 9668 remaining tokens, leaving no output headroom |
| `step2_basic_flashlite/pkg_solver__single__r1` | `pkg_solver` | `single` | `stopped` | - | 26/26 | 190328 | 38.57 | ed before model call: conservative input reservation requires 32809 of 9672 remaining tokens, leaving no output headroom |
| `step2_basic_flashlite/pkg_solver__workflow__r1` | `pkg_solver` | `workflow` | `completed` | unconverged | 18/26 (failed) | 145002 | 38.39 | rounds=1 |
| `step2_basic_flashlite/pkg_solver__team__r1` | `pkg_solver` | `team` | `stopped` | - | 26/26 | 189026 | 60.24 | d before model call: conservative input reservation requires 24922 of 10974 remaining tokens, leaving no output headroom |

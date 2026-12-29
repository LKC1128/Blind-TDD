# Benchmark Results: `step2_repeats_flashlite`

- **Model**: `gemini-3.5-flash-lite` (`reasoning_effort=None`)
- **Budget**: `200000` (role_budget=`80000`, timeout=`180.0s`)
- **Tasks**: mini_merge3, pkg_solver
- **Modes**: single, workflow, team (runs per cell: `2`)

## Per-Task Summary

| Task | Mode | Runs | Conformance Full-Pass | Workflow Success | Avg Case Pass Rate | Avg Tokens | Avg Duration (s) |
| :--- | :--- | ---: | :--- | :--- | ---: | ---: | ---: |
| `mini_merge3` | `single` | 2 | 1/2 | - | 96.3 ± 5.2% | 186460 ± 4918 | 26.2 ± 1.5 |
| `mini_merge3` | `workflow` | 2 | 0/2 | 2/2 | 88.9 ± 5.2% | 93249 ± 58404 | 21.6 ± 10.2 |
| `mini_merge3` | `team` | 2 | 0/2 | - | 0.0 ± 0.0% | 190912 ± 10042 | 92.5 ± 2.2 |
| `pkg_solver` | `single` | 2 | 2/2 | - | 100.0 ± 0.0% | 175304 ± 4277 | 40.7 ± 1.6 |
| `pkg_solver` | `workflow` | 2 | 1/2 | 1/2 | 84.6 ± 21.8% | 141400 ± 77325 | 32.2 ± 11.1 |
| `pkg_solver` | `team` | 2 | 0/2 | - | 0.0 ± 0.0% | 187030 ± 844 | 57.8 ± 12.5 |

## Aggregate by Mode

| Mode | Total Runs | Conformance Full-Pass Rate | Workflow Success | Mean Case Pass Rate | Mean Tokens | Mean Duration (s) |
| :--- | ---: | :--- | :--- | ---: | ---: | ---: |
| `single` | 4 | 3/4 (75.0%) | - | 98.1% | 180882 | 33.4 |
| `workflow` | 4 | 1/4 (25.0%) | 3/4 | 86.8% | 117324 | 26.9 |
| `team` | 4 | 0/4 (0.0%) | - | 0.0% | 188971 | 75.2 |

## Individual Runs

| Run ID | Task | Mode | Runner Status | Workflow Status | Conformance | Tokens | Duration (s) | Note |
| :--- | :--- | :--- | :--- | :--- | :--- | ---: | ---: | :--- |
| `step2_repeats_flashlite/mini_merge3__single__r1` | `mini_merge3` | `single` | `stopped` | - | 25/27 (failed) | 189937 | 25.14 | d before model call: conservative input reservation requires 26697 of 10063 remaining tokens, leaving no output headroom |
| `step2_repeats_flashlite/mini_merge3__single__r2` | `mini_merge3` | `single` | `completed` | - | 27/27 | 182982 | 27.21 |  |
| `step2_repeats_flashlite/mini_merge3__workflow__r1` | `mini_merge3` | `workflow` | `completed` | ok | 23/27 (failed) | 134547 | 28.75 | rounds=1 |
| `step2_repeats_flashlite/mini_merge3__workflow__r2` | `mini_merge3` | `workflow` | `completed` | ok | 25/27 (failed) | 51951 | 14.39 | rounds=0 |
| `step2_repeats_flashlite/mini_merge3__team__r1` | `mini_merge3` | `team` | `stopped` | - | 0/27 (failed) | 183811 | 90.99 | d before model call: conservative input reservation requires 16599 of 16189 remaining tokens, leaving no output headroom |
| `step2_repeats_flashlite/mini_merge3__team__r2` | `mini_merge3` | `team` | `stopped` | - | 0/27 (failed) | 198012 | 94.11 | ed before model call: conservative input reservation requires 17776 of 1988 remaining tokens, leaving no output headroom |
| `step2_repeats_flashlite/pkg_solver__single__r1` | `pkg_solver` | `single` | `stopped` | - | 26/26 | 178328 | 39.54 | d before model call: conservative input reservation requires 27171 of 21672 remaining tokens, leaving no output headroom |
| `step2_repeats_flashlite/pkg_solver__single__r2` | `pkg_solver` | `single` | `stopped` | - | 26/26 | 172279 | 41.85 | d before model call: conservative input reservation requires 33934 of 27721 remaining tokens, leaving no output headroom |
| `step2_repeats_flashlite/pkg_solver__workflow__r1` | `pkg_solver` | `workflow` | `completed` | ok | 26/26 | 86723 | 24.34 | rounds=0 |
| `step2_repeats_flashlite/pkg_solver__workflow__r2` | `pkg_solver` | `workflow` | `completed` | unconverged | 18/26 (failed) | 196077 | 39.99 | rounds=2 |
| `step2_repeats_flashlite/pkg_solver__team__r1` | `pkg_solver` | `team` | `stopped` | - | 0/26 (failed) | 186433 | 66.67 | d before model call: conservative input reservation requires 19897 of 13567 remaining tokens, leaving no output headroom |
| `step2_repeats_flashlite/pkg_solver__team__r2` | `pkg_solver` | `team` | `stopped` | - | 0/26 (failed) | 187627 | 48.95 | d before model call: conservative input reservation requires 19860 of 12373 remaining tokens, leaving no output headroom |

# Step 4 · 自定义写角色采纳修复与改前/改后验证

## 1. 补丁与 0-API 最小复现

基于干净的 OpenCollab `main`（`0d041fac`，v0.9.6）定位到 `opencollab/application/_scheduler_team.py` 的 `_append_worktree_diff`（L559）与 `adopt_agent`（L609）硬编码检查 `role_collision_key(...) == "coder"`，导致自定义写角色（如 `implementer`、`spec_tester`）即使达到 `DONE` 也会跳过 diff 捕获并被 `adopt_agent` 拒绝。

补丁 [opencollab_fix.patch](../opencollab_fix.patch)（[diff-stat](step4_evidence/diff-stat.txt)）共改动 2 个文件（`+64 / -8` 行）：
- `opencollab/application/_scheduler_team.py`（`+18 / -8`）：新增 `_can_contribute_changes(agent)`，保留内置 `coder` 兼容并允许声明 `file_write` / `apply_patch` 的自定义写角色；保留原 `ValueError` 前缀并细化 4 种拒绝原因（非直属子角色、缺少写工具、阶段非 `DONE`、本轮无捕获改动）。
- `tests/workflows/test_team_agent_adoption.py`（`+46`）：补充 2 组参数化回归测试（5 个用例），基于真实 `WorktreePool` 覆盖自定义写角色成功交付及只读、`STOPPED`、未捕获子角色的拒绝路径。

**离线最小复现**（[repro_adopt_agent_custom_role.py](../repro_adopt_agent_custom_role.py)，0 API 调用）：
- 改前 `main`（`0d041fac`）：耗时 `0.081s`，`captured=False`，抛出 `ValueError: adopt_agent requires a successfully completed direct coder in this turn`。
- 改后补丁分支：耗时 `0.079s`，`captured=True`，成功将 `answer = 42` 合并到交付工作区。

## 2. 静态检查与回归测试证据

- `uv run ruff check .`：通过。
- `uv run lint-imports`：308 个文件、2,104 条依赖、4 条架构契约全部通过（0 违反）。
- `uv run deptry .`：252 个文件扫描通过。
- 扩大回归测试（164 个 team/adoption 相关测试文件，清单见 [pytest_files.txt](step4_evidence/pytest_files.txt)，原始日志见 [pytest.log](step4_evidence/pytest.log)）：**3,889 passed, 0 failed, 14 skipped**（677.50s；跳过项为本地 Docker/VM 依赖或仓库本地过滤器限制）。

## 3. 严格单变量改前/改后对照（`team_scoped.yaml`, `budget=320k`）

两组各跑正式 5 题（每题 1 次，共 10 次），唯一变量为 `_scheduler_team.py`（`main` `0d041fac` vs 补丁版）。模型固定为 `gemini-3.5-flash-lite`，配置固定为 [team_scoped.yaml](../team_scoped.yaml)，总预算 `320,000` tokens，超时 `180s`，上限 `25` 步，关闭模型内部重试。

### 汇总对比

| 版本 | 实现者 DONE | 采纳实现者 (成/败) | 采纳测试者 (成/败) | 空实现率 | 任务全过率 | 平均用例通过率 | 平均 Tokens | 平均耗时 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 改前 `main` | 2/6 | 0/0 | 0/3 | 3/5 (60%) | 0/5 (0%) | 37.27% | 305,834.6 | 79.99s |
| 改后 `fix` | 2/6 | 0/0 | **6/0** | **1/5 (20%)** | **1/5 (20%)** | **54.65%** | **292,635.4** | 89.66s |

### 逐题明细

| 题目 | 版本 | 实现者 DONE | 采纳实现者 | 采纳测试者 | 空实现 | 全过 | 通过用例 | 通过率 | Tokens | 秒 | 交付来源 |
|---|---|---:|---:|---:|---|---|---:|---:|---:|---:|---|
| [semver_range](step4_team_scoped320k_before/semver_range__team__r1/summary.json) | main | 1/1 | 0/0 | 0/1 | 否 | 否 | [30/32](step4_team_scoped320k_before/semver_range__team__r1/conformance_output.txt) | 93.75% | 300,423 | 58.13 | [仲裁者 Bash](step4_team_scoped320k_before/semver_range__team__r1/artifacts/trajectory.jsonl#L129) |
| [semver_range](step4_team_scoped320k_after/semver_range__team__r1/summary.json) | fix | 1/3 | 0/0 | 1/0 | 是 | 否 | [0/32](step4_team_scoped320k_after/semver_range__team__r1/conformance_output.txt) | 0.00% | 316,912 | 91.16 | [空实现](step4_team_scoped320k_after/semver_range__team__r1/artifacts/trajectory.jsonl#L119) |
| [cron_next](step4_team_scoped320k_before/cron_next__team__r1/summary.json) | main | 0/2 | 0/0 | 0/0 | 是 | 否 | [0/31](step4_team_scoped320k_before/cron_next__team__r1/conformance_output.txt) | 0.00% | 308,429 | 65.69 | [空实现](step4_team_scoped320k_before/cron_next__team__r1/artifacts/trajectory.jsonl#L148) |
| [cron_next](step4_team_scoped320k_after/cron_next__team__r1/summary.json) | fix | 0/1 | 0/0 | 2/0 | 否 | 是 | [31/31](step4_team_scoped320k_after/cron_next__team__r1/conformance_output.txt) | 100.00% | 295,502 | 61.66 | [测试者写实现后采纳](step4_team_scoped320k_after/cron_next__team__r1/artifacts/trajectory.jsonl#L133) |
| [mini_merge3](step4_team_scoped320k_before/mini_merge3__team__r1/summary.json) | main | 0/1 | 0/0 | 0/1 | 否 | 否 | [25/27](step4_team_scoped320k_before/mini_merge3__team__r1/conformance_output.txt) | 92.59% | 312,135 | 96.11 | [仲裁者 Bash](step4_team_scoped320k_before/mini_merge3__team__r1/artifacts/trajectory.jsonl#L127) |
| [mini_merge3](step4_team_scoped320k_after/mini_merge3__team__r1/summary.json) | fix | 0/1 | 0/0 | 1/0 | 否 | 否 | [25/27](step4_team_scoped320k_after/mini_merge3__team__r1/conformance_output.txt) | 92.59% | 300,490 | 102.07 | [仲裁者 Bash](step4_team_scoped320k_after/mini_merge3__team__r1/artifacts/trajectory.jsonl#L176) |
| [pkg_solver](step4_team_scoped320k_before/pkg_solver__team__r1/summary.json) | main | 1/1 | 0/0 | 0/1 | 是 | 否 | [0/26](step4_team_scoped320k_before/pkg_solver__team__r1/conformance_output.txt) | 0.00% | 306,446 | 99.69 | [空实现](step4_team_scoped320k_before/pkg_solver__team__r1/artifacts/trajectory.jsonl#L195) |
| [pkg_solver](step4_team_scoped320k_after/pkg_solver__team__r1/summary.json) | fix | 1/1 | 0/0 | 2/0 | 否 | 否 | [0/26](step4_team_scoped320k_after/pkg_solver__team__r1/conformance_output.txt) | 0.00% | 258,189 | 92.37 | [测试者写实现后采纳](step4_team_scoped320k_after/pkg_solver__team__r1/artifacts/trajectory.jsonl#L120) |
| [mini_sql](step4_team_scoped320k_before/mini_sql__team__r1/summary.json) | main | 0/1 | 0/0 | 0/0 | 是 | 否 | [0/31](step4_team_scoped320k_before/mini_sql__team__r1/conformance_output.txt) | 0.00% | 301,740 | 80.31 | [空实现](step4_team_scoped320k_before/mini_sql__team__r1/artifacts/trajectory.jsonl#L79) |
| [mini_sql](step4_team_scoped320k_after/mini_sql__team__r1/summary.json) | fix | 未派出 | 0/0 | 0/0 | 否 | 否 | [25/31](step4_team_scoped320k_after/mini_sql__team__r1/conformance_output.txt) | 80.65% | 292,084 | 101.06 | [仲裁者 Bash](step4_team_scoped320k_after/mini_sql__team__r1/artifacts/trajectory.jsonl#L75) |

### 交付来源 SHA-256 核查（诚实局限分析）

| 互斥的最终 `solution.py` 来源 | 改前 `main` | 改后 `fix` |
|---|---:|---:|
| 合规采纳 `implementer` 并交付 | 0 | 0 |
| `spec_tester` 越权编写 `solution.py` 后被 `adopt_agent` 采纳 | 0 | 2（`cron_next`、`pkg_solver`） |
| `arbiter` 通过 `bash` 旁路直接写入 | 2（`semver_range`、`mini_merge3`） | 2（`mini_merge3`、`mini_sql`） |
| 保留初始空模板 | 3 | 1 |

## 4. 结论与代价

1. **框架硬阻塞已消除**：自定义写角色采纳从 `0/3` 拒绝变为 `6/0` 全通，离线复现与 3,889 条回归测试全部通过。
2. **表面提分不能归因于合规 Blind-TDD 协作**：虽然改后平均用例通过率提高 17.38 个百分点、空实现率从 60% 降至 20%，但 SHA-256 溯源表明非空交付均来自角色越权（`spec_tester` 修改 `solution.py` 或 `arbiter` 用 `bash` 旁路写入），且两组中各有 2 题出现 `DONE` 的 `implementer` 却未被 `arbiter` 调用 `adopt_agent`。
3. **代价与后续方向**：放开自定义写角色采纳后，任何具备写权限却不遵守 Prompt 边界的角色都可能把越权改动合入主工作区。若需在自主 Team 中保证角色分工，框架层仍需补充**路径级写权限隔离**与更可控的交付协议。

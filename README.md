# Blind-TDD：基于 OpenCollab 的双盲测试驱动多智能体实验

本项目基于 [OpenCollab](https://github.com/RISE-X-Lab/OpenCollab)（`v0.9.6`, commit `0d041fac`）构建，探索**双盲测试驱动开发（Blind-TDD）**在编程任务中的协作效果，并对比单智能体（`Single`）、代码硬编排（`Workflow`）与 YAML 自主团队（`Team`）三种模式。

## 1.  Blind-TDD 设计

单智能体在同一上下文中同时编写代码与自测时，测试容易顺着实现逻辑编写，难以暴露问题。

本项目的三个角色：
- **`implementer`（实现者）**：仅读取规格文档 `SPEC.md` 与初始模板，编写 `solution.py`。
- **`spec_tester`（测试者）**：在物理隔离的独立 Git worktree 中仅读取 `SPEC.md`，独立编写 `test_spec.py`。
- **`arbiter`（仲裁者）**：在 `Workflow` 中，编排代码合并双方产物并运行 `pytest`，若失败，仲裁者只读检查 `SPEC.md` 与双方代码，输出结构化裁决（`FIX_IMPL` / `FIX_TEST` / `FIX_BOTH`），由编排代码推动最多 2 轮定向返修。在 `Team` 中，仲裁者自主合并、运行测试并派工返修。

仓库实现了两种多智能体形态：
- **`Workflow`（[`workflows/blind_tdd.py`](workflows/blind_tdd.py)）**：使用 `ctx.parallel` + `ctx.candidate_agent` 做物理隔离，并用 `ctx.adopt_candidate(..., preserve_paths=...)` 对文件归属做路径级硬保护。
- **`Team`（[`team.yaml`](team.yaml) / [`team_scoped.yaml`](team_scoped.yaml)）**：由提示词软约束智能体分工，由 `arbiter` 自主派工并调用 `adopt_agent` 采纳子角色工作树。

## 2. 基线对照实验（Step 2）

在 5 道自建编程题（`semver_range`、`cron_next`、`mini_merge3`、`pkg_solver`、`mini_sql`，共 147 条隐藏一致性测试）上固定同一模型（`gemini-3.5-flash-lite`）、总预算（`200,000` tokens）、超时（`180s`）与步数上限（`25`），完成 5 题基础对照（15 次）及 2 道关键题 3 轮独立重复（补跑 12 次，共 27 次）。

| 模式 | 5 题任务全过率 | 平均用例通过率 | 平均 Tokens | 平均耗时 |
|---|---:|---:|---:|---:|
| `Single`（单智能体） | **2/5 (40%)** | **84.37%** | 178,756 | **31.77s** |
| `Workflow`（硬编排 Blind-TDD） | 1/5 (20%) | 82.31% | **151,542 (-15.2%)** | 32.80s |
| `Team`（自主 Blind-TDD） | 1/5 (20%) | 36.88% | 185,796 | 62.25s |

- **Token 收益与边界**：`Workflow` 平均节省 15.2% tokens（`mini_merge3` 三轮均值 `88,372 ± 42,153` vs `Single` `182,103 ± 8,308`，节省 **51.5%**），但未观察到稳定的正确率提升。
- **物理隔离并没有保证带来思维多样**：`mini_merge3` 中 `Workflow` 三轮内部盲测均通过，但是隐藏测试仅 1/3 满分，也未能捕获 `Single` 遗漏边界缺陷。
- **Team 交付异常**：`Team` 在 9 次运行中有 7 次交付初始空模板，仍有缺陷。详见 [`records/step2_summary.md`](records/step2_summary.md)。

## 3. 框架问题与修复（Step 3 & Step 4）

- **问题根因**：OpenCollab `0d041fac` 在 `opencollab/application/_scheduler_team.py`（L559 / L609）硬编码仅允许角色名为 `coder` 的子智能体被捕获 diff 并由 `adopt_agent` 采纳，导致自定义写角色（`implementer`、`spec_tester`）运行期被拒。
- **OpenCollab Issue**：[RISE-X-Lab/OpenCollab#297](https://github.com/RISE-X-Lab/OpenCollab/issues/297)
- **改进补丁（[`opencollab_fix.patch`](opencollab_fix.patch)）**：改动 2 个文件（`+64 / -8` 行），将硬编码改为按写能力判定角色。
- **离线复现与回归**：[`repro_adopt_agent_custom_role.py`](repro_adopt_agent_custom_role.py) 0-API 复现改前报错（`0.081s`）、改后交付 `answer = 42`（`0.079s`）；通过相关 pytest 回归测试（0 失败，见 [`records/step4_evidence/pytest.log`](records/step4_evidence/pytest.log)）。

**修改前/改后对照**：

| 版本 | `adopt_agent`（`spec_tester`） | 空实现率 | 5 题全过率 | 平均用例通过率 | 平均 Tokens |
|---|---:|---:|---:|---:|---:|
| 改前 `main` | 0/3 | 60% (3/5) | 0% (0/5) | 37.27% | 305,835 |
| 改后 `fix` | **6/0** | **20% (1/5)** | **20% (1/5)** | **54.65%** | **292,635** |

**局限说明**：自主 Team 中仅靠 Prompt 约束无法防止角色越权。

## 4. 目录结构与快速复现

```text
.
├── workflows/blind_tdd.py            # Blind-TDD Workflow 编排
├── team.yaml / team_scoped.yaml      # Team 自主协作配置
├── tasks/                            # 5 道正式编程题及 147 条隐藏测试
├── run_eval.py / run_benchmark.py    # 单题与批量隔离评测脚本
├── pytest_runner.py                  # 独立子进程 pytest 运行器
├── repro_adopt_agent_custom_role.py  # 0-API 框架缺陷最小复现
├── opencollab_fix.patch              # 框架修复补丁与回归测试
├── .env.example                      # API 环境变量模板
└── records/                          # 主线实验记录、汇总报告与回归日志
```

环境：WSL2 Ubuntu、Python `3.12.3`、OpenCollab `0d041fac`（假设位于 `~/OpenCollab`）。

```bash
# 1. 安装依赖
(cd ~/OpenCollab && uv sync --locked --extra dev)

# 2. 0-API 复现框架缺陷与补丁效果（无需 API Key）
~/OpenCollab/.venv/bin/python repro_adopt_agent_custom_role.py
git -C ~/OpenCollab apply "$PWD/opencollab_fix.patch"
~/OpenCollab/.venv/bin/python repro_adopt_agent_custom_role.py

# 撤销上一步的补丁，恢复基线版本
git -C ~/OpenCollab apply -R "$PWD/opencollab_fix.patch"

# 3. 运行 5 题基线对照（参考 .env.example 创建本地 .env.flashlite）
~/OpenCollab/.venv/bin/python run_benchmark.py --env-file .env.flashlite \
  --tasks semver_range,cron_next,mini_sql,mini_merge3,pkg_solver \
  --modes single,workflow,team --runs 1 --budget 200000 \
  --role-budget 80000 --max-rounds 2 --max-steps 25 --timeout 180
```

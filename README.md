# Blind-TDD · OpenCollab 多智能体编程实验

基于 [OpenCollab](https://github.com/RISE-X-Lab/OpenCollab) 实现的双盲测试驱动开发（Blind-TDD）多智能体项目与基线对照实验。核心思路是将同一份规格文档 `SPEC.md` 分别交给 `implementer` 与 `spec_tester` 在物理隔离的 Git worktree 中盲写实现与测试，合并运行 `pytest` 后由只读 `arbiter` 仲裁返修。

## 项目结构

- `workflows/blind_tdd.py`：`Workflow` 形态（`ctx.parallel` + `ctx.candidate_agent` 物理隔离、`ctx.adopt_candidate(..., preserve_paths=...)` 路径保护、结构化 JSON 仲裁循环）
- `team.yaml` / `team_scoped.yaml`：`Team` 形态（YAML 声明式自主协作配置）
- `tasks/`：5 道正式编程题及 147 条独立隐藏一致性测试（`semver_range`、`cron_next`、`mini_merge3`、`pkg_solver`、`mini_sql`）
- `run_eval.py` / `run_benchmark.py` / `pytest_runner.py`：统一隔离评测与轨迹落盘脚本
- `repro_adopt_agent_custom_role.py` / `opencollab_fix.patch`：OpenCollab 框架缺陷的 0-API 复现与补丁
- `records/`：主线实验记录（Step 2 共 27 次对照 + Step 4 共 10 次严格单变量改前/改后对照 + 回归证据）

## 核心实验结果（`gemini-3.5-flash-lite`）

### 1. Step 2：三方基线对照（总预算 `200,000` tokens，5 题基础 + 2 题 3 次重复）

| 模式 | 5 题全过率 | 平均用例通过率 | 平均 Tokens | 平均耗时 |
|---|---:|---:|---:|---:|
| `Single`（单智能体） | **2/5 (40%)** | **84.37%** | 178,756 | **31.77s** |
| `Workflow`（硬编排 Blind-TDD） | 1/5 (20%) | 82.31% | **151,542 (-15.2%)** | 32.80s |
| `Team`（YAML 自主 Blind-TDD） | 1/5 (20%) | 36.88% | 185,796 | 62.25s |

- `Workflow` 平均节省约 15.2% tokens（`mini_merge3` 3 轮均值省 51.5%），但未稳定提升正确率；交叉验证表明同源小模型在盲写下仍共享边界盲区（**Blind ≠ Diverse**）。
- `Team` 在 9 次运行中有 7 次交付初始空模板，由此定位到框架缺陷。详见 [records/step2_summary.md](records/step2_summary.md)。

### 2. Step 3 & Step 4：框架缺陷定位、补丁与严格单变量验证（`team_scoped.yaml`, `320,000` tokens）

OpenCollab `0d041fac` 在 `opencollab/application/_scheduler_team.py`（L559 / L609）硬编码只允许名为 `coder` 的子角色被 `adopt_agent` 捕获和采纳，导致自定义写角色全部被拒。补丁 [opencollab_fix.patch](opencollab_fix.patch)（`+64 / -8` 行，2 文件）改为按写能力判定并补充回归测试，通过 `ruff`、`lint-imports`、`deptry` 及 **3,889 条** pytest 回归测试。

| 版本 | `adopt_agent`（`spec_tester`） | 空实现率 | 5 题全过率 | 平均用例通过率 | 平均 Tokens |
|---|---:|---:|---:|---:|---:|
| 改前 `main` | 0/3 | 60% (3/5) | 0% (0/5) | 37.27% | 305,835 |
| 改后 `fix` | **6/0** | **20% (1/5)** | **20% (1/5)** | **54.65%** | **292,635** |

SHA-256 溯源表明，改后 4 次非空交付均来自角色越权（2 次 `spec_tester` 写 `solution.py` 后被采纳、2 次 `arbiter` 用 `bash` 旁路写入），说明修通框架采纳后仍需路径级写权限隔离才能保证合规分工。详见 [records/step4_before_after_summary.md](records/step4_before_after_summary.md)。

- **OpenCollab Issue**：待补充提交后的 Issue 链接

## 运行与复现

环境：WSL Ubuntu、Python `3.12.3`、[OpenCollab 0d041fac](https://github.com/RISE-X-Lab/OpenCollab/tree/0d041faca476124d27f9e1d8ce9090decbfc166b)（假设位于 `~/OpenCollab`）。

以下命令从本项目根目录执行，假设使用全新的框架副本。先将 `.env.example` 复制为 `.env.flashlite`，填入兼容 OpenAI 接口的服务地址和密钥，离线复现可跳过配置。在线评测会消耗 API 额度，并执行模型生成的代码，请使用隔离环境。

```bash
# 1. 安装框架依赖
git clone https://github.com/RISE-X-Lab/OpenCollab.git ~/OpenCollab
git -C ~/OpenCollab checkout --detach 0d041faca476124d27f9e1d8ce9090decbfc166b
(cd ~/OpenCollab && uv sync --locked --extra dev)

# 2. 0-API 复现框架缺陷与补丁效果（无需 API Key）
~/OpenCollab/.venv/bin/python repro_adopt_agent_custom_role.py
git -C ~/OpenCollab apply "$PWD/opencollab_fix.patch"
~/OpenCollab/.venv/bin/python repro_adopt_agent_custom_role.py

# 恢复基线版本，避免混入补丁效果
git -C ~/OpenCollab apply -R "$PWD/opencollab_fix.patch"

# 3. 运行 5 题基线对照（需在本地 .env.flashlite 配置 API 参数）
~/OpenCollab/.venv/bin/python run_benchmark.py --env-file .env.flashlite \
  --tasks semver_range,cron_next,mini_sql,mini_merge3,pkg_solver \
  --modes single,workflow,team --runs 1 --budget 200000 \
  --role-budget 80000 --max-rounds 2 --max-steps 25 --timeout 180
```

补跑时把上述命令的任务改为 `--tasks mini_merge3,pkg_solver`，设置 `--runs 2`。与首轮合计，每个模式在这两题上各有 3 次结果。

Step 4 在基线版本运行以下命令，再用上面的 `git apply` 命令应用补丁，重复运行同一组命令。每组各题只测一次，结果仅用于观察这组样本的差异。

```bash
for task in semver_range cron_next mini_merge3 pkg_solver mini_sql; do
  ~/OpenCollab/.venv/bin/python run_eval.py --mode team --task "$task" \
    --team-config team_scoped.yaml --budget 320000 --timeout 180 --max-steps 25
done
```

## 实验记录

各次运行的 `summary.json` 包含耗时、用量和隐藏测试评分。Single 和 Team 的事件见 `artifacts/trajectory.jsonl`，Workflow 的调度过程见 `artifacts/orchestration.jsonl` 和同目录的角色 JSON。公开副本已替换本机用户名。新生成的实验目录默认由 Git 忽略，分享前请先检查日志并脱敏。

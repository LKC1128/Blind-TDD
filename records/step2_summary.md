# Step 2 · Blind-TDD 三组对照

本轮没有观察到多 Agent 稳定提高全过率。基础轮 Workflow 平均节省约 15.2% tokens。Team 在 pkg_solver 首轮满分，两次补跑均交付空实现，全部九次 Team 中有七次最终文件与初始模板完全一致。

模型为 gemini-3.5-flash-lite。每次总预算 200,000 tokens，超时参数 180 秒，最多 25 步。Workflow 每角色预算参数 80,000，最多两轮仲裁。Team 的两轮限制来自提示词，运行器没有向 Team 传递相同的角色预算。关闭模型内部重试。耗时取运行器记录，不含隐藏评分。

## 基础实验

|模式|任务全过|用例通过率均值|平均 Tokens|平均秒数|
|---|---:|---:|---:|---:|
|single|2/5|84.37%|178,756|31.77|
|workflow|1/5|82.31%|151,542|32.80|
|team|1/5|36.88%|185,796|62.25|

各题等权。任务名链接到原始摘要，用例数链接到隐藏测试输出。每格仅运行一次。

|任务|模式|全过|用例|通过率|Tokens|秒|运行终态 / 内部结果|
|---|---|---:|---:|---:|---:|---:|---|
|[semver_range](step2_basic_flashlite/semver_range__single__r1/summary.json)|single|0/1|[30/32](step2_basic_flashlite/semver_range__single__r1/conformance_output.txt)|93.75%|194,319|28.35|stopped / 预算不足|
|[semver_range](step2_basic_flashlite/semver_range__workflow__r1/summary.json)|workflow|0/1|[28/32](step2_basic_flashlite/semver_range__workflow__r1/conformance_output.txt)|87.50%|196,419|31.24|completed / unconverged|
|[semver_range](step2_basic_flashlite/semver_range__team__r1/summary.json)|team|0/1|[27/32](step2_basic_flashlite/semver_range__team__r1/conformance_output.txt)|84.38%|175,858|47.62|stopped / 预算不足|
|[cron_next](step2_basic_flashlite/cron_next__single__r1/summary.json)|single|1/1|[31/31](step2_basic_flashlite/cron_next__single__r1/conformance_output.txt)|100.00%|159,245|20.64|completed / 结束|
|[cron_next](step2_basic_flashlite/cron_next__workflow__r1/summary.json)|workflow|0/1|[30/31](step2_basic_flashlite/cron_next__workflow__r1/conformance_output.txt)|96.77%|196,939|33.86|completed / unconverged|
|[cron_next](step2_basic_flashlite/cron_next__team__r1/summary.json)|team|0/1|[0/31](step2_basic_flashlite/cron_next__team__r1/conformance_output.txt)|0.00%|190,977|40.55|stopped / 预算不足 / 空实现|
|[mini_sql](step2_basic_flashlite/mini_sql__single__r1/summary.json)|single|0/1|[11/31](step2_basic_flashlite/mini_sql__single__r1/conformance_output.txt)|35.48%|176,498|49.64|stopped / 预算不足|
|[mini_sql](step2_basic_flashlite/mini_sql__workflow__r1/summary.json)|workflow|0/1|[18/31](step2_basic_flashlite/mini_sql__workflow__r1/conformance_output.txt)|58.06%|140,733|42.93|completed / unconverged|
|[mini_sql](step2_basic_flashlite/mini_sql__team__r1/summary.json)|team|0/1|[0/31](step2_basic_flashlite/mini_sql__team__r1/conformance_output.txt)|0.00%|182,787|58.59|stopped / 预算不足 / 空实现|
|[mini_merge3](step2_basic_flashlite/mini_merge3__single__r1/summary.json)|single|0/1|[25/27](step2_basic_flashlite/mini_merge3__single__r1/conformance_output.txt)|92.59%|173,390|21.63|stopped / 预算不足|
|[mini_merge3](step2_basic_flashlite/mini_merge3__workflow__r1/summary.json)|workflow|1/1|[27/27](step2_basic_flashlite/mini_merge3__workflow__r1/conformance_output.txt)|100.00%|78,619|17.57|completed / ok|
|[mini_merge3](step2_basic_flashlite/mini_merge3__team__r1/summary.json)|team|0/1|[0/27](step2_basic_flashlite/mini_merge3__team__r1/conformance_output.txt)|0.00%|190,332|104.23|stopped / 预算不足 / 空实现|
|[pkg_solver](step2_basic_flashlite/pkg_solver__single__r1/summary.json)|single|1/1|[26/26](step2_basic_flashlite/pkg_solver__single__r1/conformance_output.txt)|100.00%|190,328|38.57|stopped / 预算不足|
|[pkg_solver](step2_basic_flashlite/pkg_solver__workflow__r1/summary.json)|workflow|0/1|[18/26](step2_basic_flashlite/pkg_solver__workflow__r1/conformance_output.txt)|69.23%|145,002|38.39|completed / unconverged|
|[pkg_solver](step2_basic_flashlite/pkg_solver__team__r1/summary.json)|team|1/1|[26/26](step2_basic_flashlite/pkg_solver__team__r1/conformance_output.txt)|100.00%|189,026|60.24|stopped / 预算不足|

## 关键题复跑

每组按基础轮、补跑 r1、补跑 r2 排列。均值 ± 样本标准差，单位分别为百分点、tokens、秒。校准数据不计入。

|题目|模式|全过|用例通过率 %|Tokens|秒|
|---|---|---:|---:|---:|---:|
|mini_merge3|single|1/3|95.06 ± 4.28|182,103.00 ± 8,308.45|24.66 ± 2.82|
|mini_merge3|workflow|1/3|92.59 ± 7.41|88,372.33 ± 42,152.94|20.24 ± 7.54|
|mini_merge3|team|0/3|0.00 ± 0.00|190,718.33 ± 7,108.38|96.44 ± 6.92|
|pkg_solver|single|3/3|100.00 ± 0.00|180,311.67 ± 9,186.56|39.99 ± 1.69|
|pkg_solver|workflow|1/3|79.49 ± 17.76|142,600.67 ± 54,716.53|34.24 ± 8.61|
|pkg_solver|team|1/3|33.33 ± 57.74|187,695.33 ± 1,297.85|58.62 ± 8.97|

|任务|模式|全过|用例|通过率|Tokens|秒|运行终态 / 内部结果|
|---|---|---:|---:|---:|---:|---:|---|
|[mini_merge3](step2_basic_flashlite/mini_merge3__single__r1/summary.json)|single|0/1|[25/27](step2_basic_flashlite/mini_merge3__single__r1/conformance_output.txt)|92.59%|173,390|21.63|stopped / 预算不足|
|[mini_merge3](step2_repeats_flashlite/mini_merge3__single__r1/summary.json)|single|0/1|[25/27](step2_repeats_flashlite/mini_merge3__single__r1/conformance_output.txt)|92.59%|189,937|25.14|stopped / 预算不足|
|[mini_merge3](step2_repeats_flashlite/mini_merge3__single__r2/summary.json)|single|1/1|[27/27](step2_repeats_flashlite/mini_merge3__single__r2/conformance_output.txt)|100.00%|182,982|27.21|completed / 结束|
|[mini_merge3](step2_basic_flashlite/mini_merge3__workflow__r1/summary.json)|workflow|1/1|[27/27](step2_basic_flashlite/mini_merge3__workflow__r1/conformance_output.txt)|100.00%|78,619|17.57|completed / ok|
|[mini_merge3](step2_repeats_flashlite/mini_merge3__workflow__r1/summary.json)|workflow|0/1|[23/27](step2_repeats_flashlite/mini_merge3__workflow__r1/conformance_output.txt)|85.19%|134,547|28.75|completed / ok|
|[mini_merge3](step2_repeats_flashlite/mini_merge3__workflow__r2/summary.json)|workflow|0/1|[25/27](step2_repeats_flashlite/mini_merge3__workflow__r2/conformance_output.txt)|92.59%|51,951|14.39|completed / ok|
|[mini_merge3](step2_basic_flashlite/mini_merge3__team__r1/summary.json)|team|0/1|[0/27](step2_basic_flashlite/mini_merge3__team__r1/conformance_output.txt)|0.00%|190,332|104.23|stopped / 预算不足 / 空实现|
|[mini_merge3](step2_repeats_flashlite/mini_merge3__team__r1/summary.json)|team|0/1|[0/27](step2_repeats_flashlite/mini_merge3__team__r1/conformance_output.txt)|0.00%|183,811|90.99|stopped / 预算不足 / 空实现|
|[mini_merge3](step2_repeats_flashlite/mini_merge3__team__r2/summary.json)|team|0/1|[0/27](step2_repeats_flashlite/mini_merge3__team__r2/conformance_output.txt)|0.00%|198,012|94.11|stopped / 预算不足 / 空实现|
|[pkg_solver](step2_basic_flashlite/pkg_solver__single__r1/summary.json)|single|1/1|[26/26](step2_basic_flashlite/pkg_solver__single__r1/conformance_output.txt)|100.00%|190,328|38.57|stopped / 预算不足|
|[pkg_solver](step2_repeats_flashlite/pkg_solver__single__r1/summary.json)|single|1/1|[26/26](step2_repeats_flashlite/pkg_solver__single__r1/conformance_output.txt)|100.00%|178,328|39.54|stopped / 预算不足|
|[pkg_solver](step2_repeats_flashlite/pkg_solver__single__r2/summary.json)|single|1/1|[26/26](step2_repeats_flashlite/pkg_solver__single__r2/conformance_output.txt)|100.00%|172,279|41.85|stopped / 预算不足|
|[pkg_solver](step2_basic_flashlite/pkg_solver__workflow__r1/summary.json)|workflow|0/1|[18/26](step2_basic_flashlite/pkg_solver__workflow__r1/conformance_output.txt)|69.23%|145,002|38.39|completed / unconverged|
|[pkg_solver](step2_repeats_flashlite/pkg_solver__workflow__r1/summary.json)|workflow|1/1|[26/26](step2_repeats_flashlite/pkg_solver__workflow__r1/conformance_output.txt)|100.00%|86,723|24.34|completed / ok|
|[pkg_solver](step2_repeats_flashlite/pkg_solver__workflow__r2/summary.json)|workflow|0/1|[18/26](step2_repeats_flashlite/pkg_solver__workflow__r2/conformance_output.txt)|69.23%|196,077|39.99|completed / unconverged|
|[pkg_solver](step2_basic_flashlite/pkg_solver__team__r1/summary.json)|team|1/1|[26/26](step2_basic_flashlite/pkg_solver__team__r1/conformance_output.txt)|100.00%|189,026|60.24|stopped / 预算不足|
|[pkg_solver](step2_repeats_flashlite/pkg_solver__team__r1/summary.json)|team|0/1|[0/26](step2_repeats_flashlite/pkg_solver__team__r1/conformance_output.txt)|0.00%|186,433|66.67|stopped / 预算不足 / 空实现|
|[pkg_solver](step2_repeats_flashlite/pkg_solver__team__r2/summary.json)|team|0/1|[0/26](step2_repeats_flashlite/pkg_solver__team__r2/conformance_output.txt)|0.00%|187,627|48.95|stopped / 预算不足 / 空实现|

共 27 次，累计 4,529,179 tokens，记录耗时合计 1175.98 秒。


## 如何解读基础轮

Single 全过 2 题，Workflow 和 Team 各 1 题。Workflow 平均用例通过率比 Single 低约 2 个百分点，平均消耗更少，耗时相近。Team 有三次最终文件与起始空实现逐字节相同，计入端到端成绩。这三次无法用来判断工作树内算法的正确性。停止状态与评分是两个独立维度，例如 pkg_solver 的 Single 与 Team 都因预算终止，但最终文件都通过了隐藏测试。

选择 mini_merge3 和 pkg_solver 补跑，是因为它们在基础轮有方向相反的满分差异，Team 又覆盖了交付失败和满分两种情况。每格三个样本来自独立启动，未固定随机种子。选题依赖首轮结果，不宜将补跑合并成新的五题总体排名，也无法推断统计显著性。

### 逐题证据

- **semver_range**。Single 接受了空预发布和空构建后缀。把 Workflow 最终自编测试放到同轮 Single 文件上离线运行，70 条中有 3 条失败，其中两条正好捕获上述缺陷，另一条[错误地拒绝了合法的补丁版本](step2_basic_flashlite/semver_range__workflow__r1/test_spec.py#L89)。[编排第 49、70、102–138 行](step2_basic_flashlite/semver_range__workflow__r1/artifacts/orchestration.jsonl#L49)显示首次测试失败、仲裁要求双方修复，后续角色预算不足。最终 Workflow 仍漏掉非法分支校验。Team 同样漏掉后缀和分支校验。
- **cron_next**。Single 满分。Workflow 仍接受不合法的单值步长，虽然生成的测试中[已列出这个输入](step2_basic_flashlite/cron_next__workflow__r1/test_spec.py#L94)。同一文件第 146 行又要求不存在的日期返回结果，违反规格。首次仲裁要求双方修复，后续没有拿到第二次裁决，见[轨迹第 53–142 行](step2_basic_flashlite/cron_next__workflow__r1/artifacts/orchestration.jsonl#L53)。Team 的[第 75 行](step2_basic_flashlite/cron_next__team__r1/artifacts/trajectory.jsonl#L75)记录了实现工作树变动，最终交付仍为空实现。
- **mini_sql**。Workflow 多过 7 条，但基础查询、连接和谓词仍有失败。交叉复测中，Workflow 的 11 条自编测试有 4 条在 Single 上失败，涉及过滤、连接、HAVING 和排序分页。[编排第 63–96 行](step2_basic_flashlite/mini_sql__workflow__r1/artifacts/orchestration.jsonl#L63)显示初测失败后没有有效裁决，无法把优势归因于仲裁修复。Team 的[第 63 行](step2_basic_flashlite/mini_sql__team__r1/artifacts/trajectory.jsonl#L63)有实现变动，最终仍是空文件模板。
- **mini_merge3**。Single 漏掉无末尾换行时标记应另起一行的规则。Workflow [首次合并即通过](step2_basic_flashlite/mini_merge3__workflow__r1/artifacts/orchestration.jsonl#L67)，其 7 条测试放在 Single 上也全过。差异来自这次实现，不能归功于测试发现了缺陷。Team [第 42–75 行](step2_basic_flashlite/mini_merge3__team__r1/artifacts/trajectory.jsonl#L42)出现预算停止和输出截断，最后没有交付有效实现。补跑中 Workflow 三次内部均为 ok，只有一次隐藏全过。第一次补跑[第 90 行](step2_repeats_flashlite/mini_merge3__workflow__r1/artifacts/orchestration.jsonl#L90)选择 FIX_TEST，最终仍错两条插入边界和两条换行用例。第二次补跑初测即过，仍错两条换行用例。
- **pkg_solver**。Single 与 Team 满分。Workflow 的八次失败均来自[对版本元组使用一元负号](step2_basic_flashlite/pkg_solver__workflow__r1/solution.py#L97)，不是八个独立推理错误。[首次合并失败后仲裁未给出裁决](step2_basic_flashlite/pkg_solver__workflow__r1/artifacts/orchestration.jsonl#L59)。自编测试在满分 Single 上也有 5/21 失败，其中[两条 caret 断言](step2_basic_flashlite/pkg_solver__workflow__r1/test_spec.py#L76)错误地排除了下界、包含了排他上界。

交叉复测只在临时目录使用最终保存的 test_spec.py 和对应 Single 的 solution.py，沿用 pytest_runner.py。它衡量最终测试的检出能力，无法还原修订前的测试，也不计入正式运行。

## 复跑结论与 Step 3 线索

**独立测试的覆盖范围。** mini_merge3 的 Single 和 Workflow 各有一次满分，Workflow 用例均值略低。两次补跑最终保存的 Workflow 测试各 9 条，同轮 Single 均能通过，尽管第一次补跑的 Single 还存在换行缺陷。三个样本都未显示独立测试有效识别了这个缺陷。pkg_solver 的 Single 三次全过，Workflow 仅一次全过。Workflow 两次 18/26 的根因不同，除基础轮元组取负外，另一次是未定义变量 conflicts_j。[第二次补跑第 90、118–134 行](step2_repeats_flashlite/pkg_solver__workflow__r2/artifacts/orchestration.jsonl#L90)显示仲裁选择修实现，随后预算不足，未收敛。满分那次[初测就通过](step2_repeats_flashlite/pkg_solver__workflow__r1/artifacts/orchestration.jsonl#L63)。两题中都没有观察到由仲裁修复带来的隐藏满分。

**优先排查 Team 交付。** mini_merge3 三次都交付起始文件。第二次补跑的[轨迹第 82–83、114–115 行](step2_repeats_flashlite/mini_merge3__team__r2/artifacts/trajectory.jsonl#L82)记录实现角色预算停止、工作树有改动，随后 adopt_agent 返回 ValueError，要求本轮成功完成的直接子编码角色。该错误记录在 tool_exec 的结果文本中，只统计 tool_error 会漏掉。建议最小复现为让子角色写出文件后预算停止，再核查父角色看到的可采纳状态、拒绝原因和变更恢复路径。可以请求增加结构化的拒绝原因和只读差异检查能力。禁止直接采纳未完成代码可能是预期保护。其他空实现没有相同的拒绝证据，不能归为同一故障。

**预算与终态。** 基础轮四个未收敛 Workflow 的最后一轮均为 NO_VERDICT。建议用固定的失败测试复现剩余预算达不到下一次调用预留量的情形，检查能否在外层结果区分无裁决、预算停止和成功收敛。当前 completed 只说明工作流函数返回，ok 只反映自编测试。还应检查结构化输出成功后出现的 interrupted by user 终态，例如 [SemVer 第 69–70 行](step2_basic_flashlite/semver_range__workflow__r1/artifacts/orchestration.jsonl#L69)紧接着仍记录 FIX_BOTH。现有日志不足以确认中断来源。

**实验边界。** 运行器按三种模式的实际产物打分。Team 是否并行、是否采纳、是否严格分工依赖角色决策。例如 [SemVer 第 12、34、63 行](step2_basic_flashlite/semver_range__team__r1/artifacts/trajectory.jsonl#L12)显示两次分派分开发生，且实现者也写了测试文件。不能据此把三组差异完全归因于盲测。建议保留端到端全过率，同时单列有效提交率、错误测试、仲裁动作和修复后隐藏成绩。要验证修复的因果效果，下一轮应额外保存仲裁前快照，结束后再离线评分。

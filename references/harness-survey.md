# 业内 harness 调研：哪些轮子可以借，哪些不要造

> 背景：本 skill 的 `SKILL.md` 写有「Agent = Model + Harness」。整体审视时确认 L0→L1
> 是唯一没有机器裁决者的交接。本文记录一轮外部调研与取舍结论，避免重新发明轮子。
> 调研日期：2026-12-03（1.7.0 时期）。
>
> **那句判断是调研当时的状态，不要照抄到今天**：1.8.0 已给 L0→L1 装上机器裁决者——
> `kickoff` 写入 L0 原文 sha256，`check_l0.py` 在 SPEC 门禁裁决原文锚点 / 覆盖 /
> 解释契约 / 数字与否定词漂移，`loopctl.py` 的 `check_l0_anchor()` 负责接线，
> 回归用例见 `selftest/cases/l0-fidelity/`、`l0-ablation/`、`neg-l0-*`。
> 下文凡按「L0→L1 无裁决者」推导出的取舍，结论仍然成立，但动机要读成历史。

## 结论先给

| 类别 | 代表 | 结论 |
|---|---|---|
| 评测 / 回归 | promptfoo、Braintrust、DeepEval、Inspect AI、Langfuse | **借用例格式与「资产独立于执行壳」原则**，不装平台、不引 LLM-as-judge |
| 编排 / 状态 | Temporal、LangGraph、Anthropic Managed Agents | **借概念**：人工决策是异步信号、checkpoint ≠ durable execution、session/harness/sandbox 解耦 |
| 追溯 | OpenFastTrace | **已复刻核心判定**，只补 `Status` / `Needs` 词表，不引 Java 运行时 |
| 长任务 harness | Anthropic harness design / C compiler | **借 planner-evaluator、sprint contract、消融法、人工 gate 的边界** |

硬约束：本 skill 承诺 `deps: python stdlib only`，工件是本地 Markdown。因此所有外部工具都只能
「探测到才增强，没装不阻塞」，不能成为必需依赖。

## 1. 评测 / 回归类

- **promptfoo**（MIT，CLI）：YAML 声明式用例 + assertions + red team + CI，本地执行。
  它的价值不在模型比对，而在「用例与评分器独立于执行壳」。
  本轮借它的形态做 `check_l0.py --cases l0/*.jsonl`：`input / expected / assertions / expect`
  一条一行，断言仍由 stdlib 求值。
- **Braintrust / DeepEval / Inspect AI / Langfuse**：版本化数据集、CI 门禁、pytest-native 指标、
  自托管 trace。共同原则是「数据集与评估器是你的，执行器随时可换」。
  选型文章提到托管版 OpenAI Evals 于 2026 年关停（第三方报道，未做一手核验），
  正好说明用例必须沉淀在 git，而不是平台里。
- **不借**：SaaS 席位、线上观测、LLM-as-judge。让另一个模型当裁判，
  等于把「AI 说做完了是陈述不是证据」的问题换个位置重演。

## 2. 编排 / 状态类

- **Temporal Durable AI**：event history 重放；人工审批是 `signal` + `wait_condition`，
  等待期不占进程；LangGraph 插件已 Public Preview。
  本 skill 的 `escalate/answer` 已经是「问题落盘 → 人答 → 按 action 恢复」，
  借的是把人工决策明确当作**异步信号**来看待。
- **LangGraph**：官方明确区分 checkpoint 与 durable execution——checkpoint 只保存数据，
  不保存执行。本 skill 的 `.trustee/state.json` 是 checkpoint，够用，
  但文档不应把它说成 durable execution。
- **Anthropic Managed Agents**：把 session（append-only 事件日志）、harness（调用循环）、
  sandbox（执行环境）三者解耦；harness 崩溃可按 `sessionId` 从事件日志恢复。
  对应本 skill：`state.json` / `scripts/` / 项目目录。结论：harness 应是「牛」不是「宠物」，
  任何脚本失败都不能让 session 不可恢复。
- **不借**：不把 Temporal / LangGraph 加进运行时。skill 是跨语言、跨项目的规程，
  引入具体编排框架会破坏平台无关性。

## 3. 追溯类：OpenFastTrace

OFT 4.11.0（2026-10，GPL-3.0，Java 17+）用 `type~name~revision`、
`Covers:` / `Needs:` / `Status:`，revision 递增会使所有入链失效。
本 skill 的 `rollup_coverage.py` 已复刻 `predated` / `outdated` / `duplicate` /
`unwanted` / `transitive defect`，**不需要整接**（Java 运行时违背零依赖）。
仍值得补的词表：

- `Status: draft / proposed / approved / rejected` —— 现在只有 `评审: reviewed` 一个布尔态；
- 显式 `Needs:` 目标类型 —— 现在靠 ID 前缀隐含类型。

## 4. Anthropic 的一手 harness 经验

[Harness design for long-running application development](https://www.anthropic.com/research/harness-design-long-running-apps)：

- 结构：planner / generator / evaluator。planner 把短 prompt 扩成 product spec，
  但故意保持 high-level——过早写细节且写错会级联到下游。
- **sprint contract**：每个工作块开工前，generator 提案「做什么、怎么算做完」，
  evaluator 审查，迭代到一致才动手。本轮据此做 `## L0→L1 解释契约`。
- evaluator 对每个维度有硬阈值，任一低于阈值该块失败。
- 精简 harness 时用「一次移除一个组件」的消融法判断 load-bearing；
  随模型能力提升，context resets 与 sprint construct 都被移除。
- 原话：每个 harness 组件都编码了「模型自己做不到什么」的假设；
  假设可能错，也可能随模型进步迅速过期。

[Building a C compiler](https://anthropic.com/engineering/building-c-compiler) 补了一条边界：
**verifier 只能判断输出是否匹配，判断不了修复是否够格上线**——所以人工 gate 必须留。
这与本 skill 的提案权/批准权分离同构。

## 5. 落地清单

| 借鉴项 | 落地位置 | 状态 |
|---|---|---|
| promptfoo 声明式用例 | `check_l0.py --cases` + `selftest/cases/l0-fidelity/cases.jsonl` | 已完成 |
| 数据集/评估器独立于执行壳 | 用例与断言全部落盘 git，无平台依赖 | 已完成 |
| sprint contract | `traceability.md` 的 `## L0→L1 解释契约` | 已完成 |
| 消融法 | `selftest/cases/l0-ablation/ablate.sh` | 已完成 |
| 人工决策是异步信号 | `loopctl.py escalate/answer` 的 `action` 绑定 | 1.8.0 已有，语义对齐 |
| session/harness/sandbox 解耦 | `state.json` / `scripts/` / 项目目录 | 1.8.0 已有，语义对齐 |
| OFT `Status` / `Needs` | `traceability.md` 词表 | 已完成 |
| Temporal / LangGraph / SaaS 平台 | 不引入 | 明确排除 |

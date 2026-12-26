# 资料索引：层 → 阶段 → 文件

<!-- 读者：机器 / 维护者；生成器：python3 scripts/paths.py --write-doc-map；不要手改 -->

> **读者：机器 + 维护者**（不是给人从头读到尾的散文）。三张表由 `python3 scripts/paths.py --write-doc-map` 生成，**不要手改**——
> `check_release.py` 会逐行比对，改了下一次自检就红。
> 判断依据在 `scripts/paths.py`：`GUIDE_OF`（阶段 → 必读 / 按需）、`CROSS_DOCS`（跨阶段 → 层 + 触发条件）、
> `SCRIPT_LAYER`（脚本 → 层）、`TEMPLATE_OF`（工件 → 模板），以及工件侧的
> （`STAGE_OF` / `LAYER_OF` / `GATE_OF` + `STATE_GATE_EXTRA` / `READER_OF`）。

## 目录为什么按层分

判据只有一条：**这篇文档教人写某一层的产物吗？**

- 是 → 进 `references/L0..L4/`。`spec.md` 教 L1、`design.md` 教 L2、`verify.md` 教 L4，一对一，不含糊。
- 不是 → 进四个桶之一，而且必须是诚实的桶名：
  - `crosscut/` 管多层。`layer-model.md` 管 L1–L3 的边界、`granularity-ladder.md` 判全链下沉——
    归入任何单层都会把另一层的读者挡在外面。
  - `control/` 管理流程控制。状态机、loop 与度量服务的是流程本身，为其标注层号并不成立。
  - `roles/` 管角色派单。每个 subagent 角色一张卡（唯一职责 / 禁读输入 / 工具权限 / 作业程序 /
    输出契约 / 完成判据），服务的是「谁来执行」而不是某一层；跨阶段共用，所以也不进单层目录。
    卡与 `loopctl.MODE_ROLES`、`paths.ROLE_CARDS` 三方对拍由 `check_release.py` 守。
  - `meta/` 管方法自身。对标谁、自建还是用现成、遇到过哪些问题——改 skill 的人才读。
- `AS-IS/` 是第四种：它不属 L0–L4，是与 L0 并列的第二只读锚（代码现状）。

**目录第一级按层、第二级按阶段。** `references/` 按层建目录，因为方法文档问的是
「教哪一层」；`.trustee/` 按 `层/阶段/` 两级建目录，因为一个阶段可能产两层工件
（`DESIGN` 出 L2 的 `workorders.md` 与 L3 的 `gwt.md`），同一个阶段跨层时产物不同
（`VERIFY` 在 L4 留证据、在 L0 记欠账、在 AS-IS 存测试日志）。两边的连接由表 A
一行一行给出，不靠目录名对齐。

**空目录不建。** `scripts/` 下没有 `L3/`：L3 的验收契约没有独立门禁，由 `check_units.py` 兼判
（它同时看 `workorders.md` 与 `gwt.md`）。建一个空目录只会让人以为这一层有东西没写。

## 表 A：项目侧——一个阶段读什么、写什么

一行就是一个完整闭环：读这几篇方法 → 使用这份模板 → 写这几份工件 → 落在对应目录 → 由这些脚本裁决。

<!-- table:a:begin 由 paths.py --write-doc-map 生成 -->
| 层 | 阶段 | 开工必读（`references/`） | 按需（触发才读） | 产出 → 落点 | 模板 | 门禁 |
|---|---|---|---|---|---|---|
| L0、横切 | **CHARTER** | `crosscut/methodology.md`<br>`L0/agents-contract.md` | `control/one-shot.md`<br>`L0/command-contract.md` | `.trustee/L0/CHARTER/`<br>`intake.md`<br>`raw.md`<br>`change-log.md`<br>`impact.md`<br>`.trustee/crosscut/CHARTER/`<br>`charter.md`<br>`constraints.md`<br>`commands.md`<br>`sources.md` | `assets/L0/intake.template.md`<br>`assets/L0/commands.template.md`<br>`assets/L0/sources.template.md` | `toolchain-probe.py` + `check_sources.py` + `check_l0_anchor（原文指纹）` |
| L1 | **SPEC** | `crosscut/methodology.md`<br>`L1/spec-card.md` | `L1/spec.md`<br>`L1/change-dimensions.md`<br>`crosscut/layer-model.md`<br>`crosscut/granularity-ladder.md` | `.trustee/L1/SPEC/`<br>`spec.md`<br>`traceability.md`<br>`requirements-checklist.md` | `assets/L1/spec.template.md`<br>`assets/L1/traceability.template.md`<br>`assets/L1/requirements-checklist.template.md` | `check_spec.py` + `check_granularity.py` + `check_l0.py` + `check_l0_anchor（原文指纹）` |
| AS-IS | **SURVEY** | `crosscut/methodology.md`<br>`AS-IS/survey-card.md` | `AS-IS/codebase-reality.md`<br>`crosscut/layered-traceability.md`<br>`AS-IS/harness-discipline.md` | `.trustee/AS-IS/SURVEY/`<br>`reality-audit.md`<br>`survey-ledger.md`<br>`baseline_tests.txt`<br>`build-baseline.txt`<br>`lint-baseline.txt` | `assets/AS-IS/reality-audit.template.md`<br>`assets/AS-IS/survey-ledger.template.md` | `check_reality.py` + `check_survey.py` + `verify_evidence.py` |
| L2、L3 | **DESIGN** | `crosscut/methodology.md`<br>`L2/design-card.md` | `L2/design.md`<br>`crosscut/granularity-ladder.md`<br>`crosscut/document-architecture.md` | `.trustee/L2/DESIGN/`<br>`workorders.md`<br>`.trustee/L3/DESIGN/`<br>`gwt.md` | `assets/L2/workorders.template.md`<br>`assets/L3/gwt.template.md` | `check_units.py` + `check_granularity.py` |
| — | **IMPLEMENT** | `crosscut/methodology.md`<br>`L3/implement.md` | `crosscut/execution-flows.md`<br>`L3/debug-fix.md` | 项目里的代码与测试（不落 `.trustee/`） | — | `replay_gate.py` + `设计申报对账` + `暂存区检查（git 仓）` + `git 红线（git 仓）` + `生成 review-input.md` |
| L0、AS-IS、L4 | **VERIFY** | `crosscut/methodology.md`<br>`L4/verify-card.md` | `L4/verify.md`<br>`L4/rework-routing.md`<br>`L4/understanding-fidelity.md`<br>`control/metrics.md` | `.trustee/L0/VERIFY/`<br>`backcheck.md`<br>`.trustee/AS-IS/VERIFY/`<br>`current_tests.txt`<br>`.trustee/L4/VERIFY/`<br>`build.txt`<br>`lint.txt`<br>`changed.txt`<br>`review-input.md`<br>`evidence.md`<br>`review.md`<br>`convergence.md` | `assets/L4/evidence.template.md`<br>`assets/L4/review.template.md`<br>`assets/L4/convergence.template.md`<br>`assets/L4/backcheck.template.md` | `check_evidence.py` + `check_review.py` + `rollup_coverage.py` + `check_convergence.py` + `check_backcheck.py` + `check_survey.py` + `replay_gate.py` + `verify_evidence.py` |
| L4 | **DONE** | `L4/acceptance-card.md` | `control/state-machine.md` | `.trustee/L4/DONE/`<br>`acceptance.md` | `assets/L4/acceptance.template.md` | `check_acceptance.py` |

<!-- table:a:end -->

## 表 B：跨阶段的四桶——按触发条件挑，不要通读

这些文档不属于任何一个阶段。第二列是**层**：只有确实服务某一层的才有值，
`control/`、`roles/` 与 `meta/` 整列是「—」——那不是缺失，是它们本就不在层的坐标系里。

<!-- table:b:begin 由 paths.py --write-doc-map 生成 -->
**`crosscut/`** 跨层规则（写工件） 7 篇 · **`control/`** 流程控制（状态机与门禁） 5 篇 · **`roles/`** 角色卡（subagent 派单） 10 篇 · **`meta/`** 维护方法（改 skill 的人） 4 篇

| 文档（`references/`） | 层 | 什么时候读 |
|---|---|---|
| `crosscut/methodology.md` | 全层 | 开工前先对齐方法论：如何推导、如何判断完成、何时自主决策与何时停下 |
| `crosscut/naming-system.md` | 全层 | 命名、ID 前缀、owns / does-not-own 有分歧 |
| `crosscut/document-architecture.md` | 全层 | 不确定某内容给谁看、落在哪一层 |
| `crosscut/granularity-ladder.md` | L0–L4 | 怀疑已经写完，但下游仍无法执行 |
| `crosscut/layered-traceability.md` | L0–L4 | 要算完成度反推、质疑覆盖缺口 |
| `crosscut/layer-model.md` | L1–L3 | 争 L2 与 L3 的边界：结构 vs 验收 |
| `crosscut/execution-flows.md` | L2–L4 | 需要确认五流程当前所处步骤 |
| `control/one-shot.md` | — | 首次使用本 skill，只需读这一篇 |
| `control/state-machine.md` | — | 状态能否推进或跳过、角色职责如何划分 |
| `control/loop-controller.md` | — | loopctl 子命令语义、状态怎么落盘 |
| `control/autonomous-loop.md` | — | 无人值守的边界、什么时候必须找人 |
| `control/metrics.md` | — | 需要度量流程是否确实改善 |
| `roles/perspective-writer.md` | — | SPEC：某视角 Writer 开工前读（multi 派单 / single 自查） |
| `roles/spec-writer.md` | — | SPEC：Spec Writer 开工前读（综合三视角、写 L1） |
| `roles/surveyor.md` | — | SURVEY：Surveyor 开工前读（只读盘点代码现状） |
| `roles/challenger.md` | — | SURVEY：独立挑战者开工前读（反证主勘察） |
| `roles/designer.md` | — | DESIGN：Designer 开工前读（设计单元与验收契约） |
| `roles/coder.md` | — | IMPLEMENT：Coder 开工前读（单设计单元实现） |
| `roles/reviewer.md` | — | VERIFY：Reviewer 开工前读（独立审查） |
| `roles/verifier.md` | — | VERIFY：Verifier 开工前读（逐条验收、组装证据） |
| `roles/backchecker.md` | — | VERIFY：回看者开工前读（拿原文回看交付物） |
| `roles/acceptor.md` | — | DONE：独立验收者开工前读（交付后的可选验收） |
| `meta/methodology-map.md` | — | 每层对标谁、下一步往哪演进 |
| `meta/tooling-map.md` | — | 某项检查该自建还是用现成工具 |
| `meta/harness-survey.md` | — | 调研可复用的 harness 组件，避免重复实现 |
| `meta/e2e-validation-findings.md` | — | 查阅两轮实证中的失败案例，避免重复 |

<!-- table:b:end -->

## 表 C：每个文档、脚本、模板属于哪一层

表 A 按阶段查「这一阶段读什么」，表 B 按触发查「什么时候读」，表 C 按层查
「这一层到底有哪些东西」。三张表同源，所以不存在第三份要手工同步的清单。

`—` 只有两类：两张索引自身，以及 `scripts/paths.py` / `cli.py` 这两个被所有层共用的模块。

<!-- table:c:begin 由 paths.py --write-doc-map 生成 -->
| 层 | 种类 | 文件 | 位置 |
|---|---|---|---|
| L0 | 文档 | `agents-contract.md` | `references/L0/agents-contract.md` |
| L0 | 文档 | `command-contract.md` | `references/L0/command-contract.md` |
| L0 | 脚本 | `check_backcheck.py` | `scripts/L0/check_backcheck.py` |
| L0 | 脚本 | `check_l0.py` | `scripts/L0/check_l0.py` |
| L0 | 脚本 | `check_sources.py` | `scripts/L0/check_sources.py` |
| L0 | 脚本 | `toolchain-probe.py` | `scripts/L0/toolchain-probe.py` |
| L0 | 模板 | `commands.template.md` | `assets/L0/commands.template.md` |
| L0 | 模板 | `intake.template.md` | `assets/L0/intake.template.md` |
| L0 | 模板 | `sources.template.md` | `assets/L0/sources.template.md` |
| L1 | 文档 | `change-dimensions.md` | `references/L1/change-dimensions.md` |
| L1 | 文档 | `spec-card.md` | `references/L1/spec-card.md` |
| L1 | 文档 | `spec.md` | `references/L1/spec.md` |
| L1 | 脚本 | `check_spec.py` | `scripts/L1/check_spec.py` |
| L1 | 模板 | `requirements-checklist.template.md` | `assets/L1/requirements-checklist.template.md` |
| L1 | 模板 | `spec.template.md` | `assets/L1/spec.template.md` |
| L1 | 模板 | `traceability.template.md` | `assets/L1/traceability.template.md` |
| AS-IS | 文档 | `codebase-reality.md` | `references/AS-IS/codebase-reality.md` |
| AS-IS | 文档 | `harness-discipline.md` | `references/AS-IS/harness-discipline.md` |
| AS-IS | 文档 | `survey-card.md` | `references/AS-IS/survey-card.md` |
| AS-IS | 脚本 | `check_reality.py` | `scripts/AS-IS/check_reality.py` |
| AS-IS | 脚本 | `check_survey.py` | `scripts/AS-IS/check_survey.py` |
| AS-IS | 脚本 | `verify_evidence.py` | `scripts/AS-IS/verify_evidence.py` |
| AS-IS | 模板 | `reality-audit.template.md` | `assets/AS-IS/reality-audit.template.md` |
| AS-IS | 模板 | `survey-ledger.template.md` | `assets/AS-IS/survey-ledger.template.md` |
| L2 | 文档 | `design-card.md` | `references/L2/design-card.md` |
| L2 | 文档 | `design.md` | `references/L2/design.md` |
| L2 | 脚本 | `check_units.py` | `scripts/L2/check_units.py` |
| L2 | 模板 | `workorders.template.md` | `assets/L2/workorders.template.md` |
| L3 | 文档 | `debug-fix.md` | `references/L3/debug-fix.md` |
| L3 | 文档 | `implement.md` | `references/L3/implement.md` |
| L3 | 模板 | `gwt.template.md` | `assets/L3/gwt.template.md` |
| L4 | 文档 | `acceptance-card.md` | `references/L4/acceptance-card.md` |
| L4 | 文档 | `rework-routing.md` | `references/L4/rework-routing.md` |
| L4 | 文档 | `understanding-fidelity.md` | `references/L4/understanding-fidelity.md` |
| L4 | 文档 | `verify-card.md` | `references/L4/verify-card.md` |
| L4 | 文档 | `verify.md` | `references/L4/verify.md` |
| L4 | 脚本 | `check_acceptance.py` | `scripts/L4/check_acceptance.py` |
| L4 | 脚本 | `check_convergence.py` | `scripts/L4/check_convergence.py` |
| L4 | 脚本 | `check_evidence.py` | `scripts/L4/check_evidence.py` |
| L4 | 脚本 | `check_review.py` | `scripts/L4/check_review.py` |
| L4 | 脚本 | `replay_gate.py` | `scripts/L4/replay_gate.py` |
| L4 | 脚本 | `rollup_coverage.py` | `scripts/L4/rollup_coverage.py` |
| L4 | 模板 | `acceptance.template.md` | `assets/L4/acceptance.template.md` |
| L4 | 模板 | `backcheck.template.md` | `assets/L4/backcheck.template.md` |
| L4 | 模板 | `convergence.template.md` | `assets/L4/convergence.template.md` |
| L4 | 模板 | `evidence.template.md` | `assets/L4/evidence.template.md` |
| L4 | 模板 | `review.template.md` | `assets/L4/review.template.md` |
| — | 脚本 | `cli.py` | `scripts/cli.py` |
| — | 脚本 | `paths.py` | `scripts/paths.py` |
| — | 索引 | `ARTIFACT-MAP.md` | `references/ARTIFACT-MAP.md` |
| — | 索引 | `DOC-MAP.md` | `references/DOC-MAP.md` |
| crosscut | 文档 | `document-architecture.md` | `references/crosscut/document-architecture.md` |
| crosscut | 文档 | `execution-flows.md` | `references/crosscut/execution-flows.md` |
| crosscut | 文档 | `granularity-ladder.md` | `references/crosscut/granularity-ladder.md` |
| crosscut | 文档 | `layer-model.md` | `references/crosscut/layer-model.md` |
| crosscut | 文档 | `layered-traceability.md` | `references/crosscut/layered-traceability.md` |
| crosscut | 文档 | `methodology.md` | `references/crosscut/methodology.md` |
| crosscut | 文档 | `naming-system.md` | `references/crosscut/naming-system.md` |
| crosscut | 脚本 | `check_granularity.py` | `scripts/crosscut/check_granularity.py` |
| crosscut | 脚本 | `lexicon.py` | `scripts/crosscut/lexicon.py` |
| control | 文档 | `autonomous-loop.md` | `references/control/autonomous-loop.md` |
| control | 文档 | `loop-controller.md` | `references/control/loop-controller.md` |
| control | 文档 | `metrics.md` | `references/control/metrics.md` |
| control | 文档 | `one-shot.md` | `references/control/one-shot.md` |
| control | 文档 | `state-machine.md` | `references/control/state-machine.md` |
| control | 脚本 | `agents_hook.py` | `scripts/control/agents_hook.py` |
| control | 脚本 | `kickoff.py` | `scripts/control/kickoff.py` |
| control | 脚本 | `loopctl.py` | `scripts/control/loopctl.py` |
| roles | 文档 | `acceptor.md` | `references/roles/acceptor.md` |
| roles | 文档 | `backchecker.md` | `references/roles/backchecker.md` |
| roles | 文档 | `challenger.md` | `references/roles/challenger.md` |
| roles | 文档 | `coder.md` | `references/roles/coder.md` |
| roles | 文档 | `designer.md` | `references/roles/designer.md` |
| roles | 文档 | `perspective-writer.md` | `references/roles/perspective-writer.md` |
| roles | 文档 | `reviewer.md` | `references/roles/reviewer.md` |
| roles | 文档 | `spec-writer.md` | `references/roles/spec-writer.md` |
| roles | 文档 | `surveyor.md` | `references/roles/surveyor.md` |
| roles | 文档 | `verifier.md` | `references/roles/verifier.md` |
| meta | 文档 | `e2e-validation-findings.md` | `references/meta/e2e-validation-findings.md` |
| meta | 文档 | `harness-survey.md` | `references/meta/harness-survey.md` |
| meta | 文档 | `methodology-map.md` | `references/meta/methodology-map.md` |
| meta | 文档 | `tooling-map.md` | `references/meta/tooling-map.md` |
| meta | 脚本 | `check_doc_commands.py` | `scripts/meta/check_doc_commands.py` |
| meta | 脚本 | `check_release.py` | `scripts/meta/check_release.py` |
| dev | 脚本 | `runtests.py` | `scripts/dev/runtests.py` |
| dev | 脚本 | `selftest.py` | `scripts/dev/selftest.py` |

<!-- table:c:end -->

## 四种问法

| 我在想什么 | 看哪 | 不要做什么 |
|---|---|---|
| 现在这个阶段该读什么 | 表 A 对应那一行 | 不要通读 `references/`——一次会话通常只读 2 篇，第 3 篇起基本是跑偏 |
| 这份跨阶段文档什么时候读 | 表 B 的「什么时候读」 | 不要按文件名猜场景 |
| **这份文档 / 脚本属于哪一层** | 表 C | 不要只凭文件名猜——查表 C（工件则是 `ARTIFACT-MAP.md`） |
| 我新写了一篇/一个脚本，索引要改吗 | 下面「登记规则」 | 不要手改表——补 dict，再重新生成 |

## 登记规则

`check_release.py` 核对四个方向，任一不成立就红：

1. **索引不落后于目录**：`references/` 下每个 `.md` 必须在 `GUIDE_OF` 或 `CROSS_DOCS` 里
   （两张索引自身除外）；`scripts/` 下每个 `.py` 必须在 `SCRIPT_LAYER` 或 `SCRIPT_SHARED` 里；
   `assets/` 下每个 `.template.md` 必须挂在某个工件上，或登记为独立模板。
   理由：索引一旦落后，按索引加载的人永远读不到新文档——那篇文档等于没写。
2. **索引不领先于目录**：表里点到的路径必须真实存在（死链检查覆盖）。
3. **声明与目录一致**：`SCRIPT_LAYER` 写 L1，文件就必须位于 `scripts/L1/`；
   `scripts/` 根只允许 `paths.py` 与 `cli.py`。搬了文件忘了改表、或改了表忘了搬，都会红。
4. **层目录不许混**：`references/` 的每个子目录名必须是 `L0`–`L4`、`AS-IS`、`crosscut`、
   `control`、`meta` 之一——新的桶要显式加进 `DIR_GLOSS`，不得随意建立"其他"分类。

所以新增一篇文档的正常动作是三步：写文件 → 在 `scripts/paths.py` 的对应 dict 里加一行 →
跑 `python3 scripts/paths.py --write-doc-map`。漏了第二步，自检会告诉你漏了哪一篇。

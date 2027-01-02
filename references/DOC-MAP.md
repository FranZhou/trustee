# 资料索引：阶段 → 文档 / 脚本 / 模板

<!-- 读者：机器 / 维护者；生成器：python3 scripts/paths.py --write-doc-map；不要手改 -->

> **读者：机器 + 维护者**（不是给人从头读到尾的散文）。三张表由 `python3 scripts/paths.py --write-doc-map` 生成，**不要手改**——
> `check_release.py` 会逐行比对，改了下一次自检就红。
> 判断依据在 `scripts/paths.py`：`GUIDE_OF`（阶段 → 必读 / 按需）、`CROSS_DOCS`（跨阶段 → 适用 + 触发条件）、
> `SCRIPT_BUCKET`（脚本 → 所在桶）、`TEMPLATE_OF`（槽位 → 模板），以及 `scripts/model/slots.py`
> 的槽位表（阶段、槽位、判据）。

## 目录为什么按阶段分

判据只有一条：**这篇文档是在讲某一份槽位产物 / 某个阶段的读法吗？**

- 是 → 进 `references/<阶段>/`，目录名取自 `slots.py` 的 `STAGES`：`CHARTER/`、`SPEC/`、`SURVEY/`、
  `DESIGN/`、`IMPLEMENT/`、`VERIFY/`。`spec.md` 教 SPEC、`design.md` 教 DESIGN、
  `verify.md` 教 VERIFY，一对一，不含糊。`DONE` 不单设目录：它只有交付后的可选验收一份，
  文档 / 脚本 / 模板沿用 `VERIFY/` 桶（`references/VERIFY/acceptance-card.md`、
  `scripts/VERIFY/check_acceptance.py`、`assets/VERIFY/acceptance.template.md`）。
- 不是 → 进四个跨界桶之一，而且必须是诚实的桶名：
  - `crosscut/` 管跨阶段规则。`document-architecture.md` 管「给谁看、落哪个槽位」、
    `granularity-ladder.md` 判全链下沉——归入任何单阶段都会把另一阶段的读者挡在外面。
  - `control/` 管理流程控制。状态机、loop 与度量服务的是流程本身，不属于某一阶段。
  - `roles/` 管角色派单。每个 subagent 角色一张卡（唯一职责 / 禁读输入 / 工具权限 / 作业程序 /
    输出契约 / 完成判据），服务的是「谁来执行」而不是某一阶段；跨阶段共用，所以也不进阶段目录。
    卡与 `loopctl.MODE_ROLES`、`paths.ROLE_CARDS` 三方对拍由 `check_release.py` 守。
  - `meta/` 管方法自身。对标谁、自建还是用现成、遇到过哪些问题——改 skill 的人才读。

**文档按阶段分桶，项目工件也按阶段落盘，判据脚本跟它裁决的槽位同桶。** `references/<阶段>/`、
`assets/<阶段>/` 与 `.trustee/<阶段>/` 同名不同根：读的方法、抄的模板、落盘的产物用同一套阶段名
（`DONE` 的交付后验收沿用 `VERIFY/` 桶，见上）；
`scripts/<阶段>/` 放裁决该阶段槽位的判据脚本（`paths.SCRIPT_BUCKET` 登记，与 `references/` 同名），
跨界工具留在 `crosscut / control / dev / meta` 与唯一的槽位表 `model/slots.py`。槽位 → 判据 → 脚本的
对应由表 A 的判据列给出。

**空目录不建。** `scripts/` 的桶按阶段不按追溯层：没有 `L3/` 这类目录——同一阶段的两份槽位产物
（`workorders.md`、`gwt.md`）都由 `scripts/DESIGN/check_units.py` 判，下沉是否够由 `scripts/crosscut/check_granularity.py`
判；`IMPLEMENT/` 也不建，逐单元约束由 `check_units.py` 与 `loopctl.py` 的状态级检查守。建一个空目录
只会让人以为这一阶段还有脚本没写。

## 表 A：项目侧——一个阶段读什么、写什么

一行就是一个完整闭环：读这几篇方法 → 使用这份模板 → 写这几份工件 → 落在对应目录 → 由这些脚本裁决。

<!-- table:a:begin 由 paths.py --write-doc-map 生成 -->
| 阶段 | 开工必读（`references/`） | 按需（触发才读） | 产出槽位 → 落点 | 模板 | 判据 |
|---|---|---|---|---|---|
| **CHARTER** | `crosscut/methodology.md`<br>`CHARTER/agents-contract.md` | `control/one-shot.md`<br>`CHARTER/command-contract.md` | `raw.md`<br>`intake.md`<br>`charter.md`<br>`change-log.md`<br>`constraints.md`<br>`commands.md`<br>`sources.md`<br>`impact.md` → `.trustee/CHARTER/` | `assets/CHARTER/intake.template.md`<br>`assets/CHARTER/commands.template.md`<br>`assets/CHARTER/sources.template.md` | `l0_anchor` + `exists` + `none` + `toolchain_probe` + `check_sources` |
| **SPEC** | `crosscut/methodology.md`<br>`SPEC/spec-card.md` | `SPEC/spec.md`<br>`SPEC/change-dimensions.md`<br>`crosscut/granularity-ladder.md` | `SPEC-perspective-a.md`<br>`SPEC-perspective-b.md`<br>`SPEC-perspective-c.md`<br>`perspective-merge.md`<br>`spec.md`<br>`traceability.md`<br>`requirements-checklist.md` → `.trustee/SPEC/` | `assets/SPEC/spec.template.md`<br>`assets/SPEC/traceability.template.md`<br>`assets/SPEC/requirements-checklist.template.md` | `perspective` + `perspective_merge` + `check_spec` + `check_l0` + `none` |
| **SURVEY** | `crosscut/methodology.md`<br>`SURVEY/survey-card.md` | `SURVEY/codebase-reality.md`<br>`crosscut/layered-traceability.md`<br>`SURVEY/harness-discipline.md` | `reality-audit.md`<br>`survey-ledger.md`<br>`baseline_tests.txt`<br>`build-baseline.txt`<br>`lint-baseline.txt` → `.trustee/SURVEY/` | `assets/SURVEY/reality-audit.template.md`<br>`assets/SURVEY/survey-ledger.template.md` | `check_reality` + `check_survey` + `log_provenance` |
| **DESIGN** | `crosscut/methodology.md`<br>`DESIGN/design-card.md` | `DESIGN/design.md`<br>`crosscut/granularity-ladder.md` | `workorders.md`<br>`gwt.md` → `.trustee/DESIGN/` | `assets/DESIGN/workorders.template.md`<br>`assets/DESIGN/gwt.template.md` | `check_workorders` + `check_gwt` |
| **IMPLEMENT** | `crosscut/methodology.md`<br>`IMPLEMENT/implement.md` | `IMPLEMENT/debug-fix.md` | `IMPLEMENT-<DS>.md` → `.trustee/IMPLEMENT/` | — | `coder_unit` |
| **VERIFY** | `crosscut/methodology.md`<br>`VERIFY/verify-card.md` | `VERIFY/verify.md`<br>`VERIFY/rework-routing.md`<br>`VERIFY/understanding-fidelity.md`<br>`control/metrics.md` | `current_tests.txt`<br>`build.txt`<br>`lint.txt`<br>`changed.txt`<br>`review-input.md`<br>`evidence.md`<br>`review.md`<br>`convergence.md`<br>`backcheck.md` → `.trustee/VERIFY/` | `assets/VERIFY/evidence.template.md`<br>`assets/VERIFY/review.template.md`<br>`assets/VERIFY/convergence.template.md`<br>`assets/VERIFY/backcheck.template.md` | `log_provenance` + `exists` + `check_evidence` + `check_review` + `check_convergence` + `check_backcheck` |
| **DONE** | `crosscut/methodology.md`<br>`VERIFY/acceptance-card.md` | `control/state-machine.md` | `acceptance.md` → `.trustee/DONE/` | `assets/VERIFY/acceptance.template.md` | `check_acceptance` |

<!-- table:a:end -->

## 表 B：跨阶段的四桶——按触发条件挑，不要通读

这些文档不属于任何一个阶段。「适用」列写它覆盖的槽位或链路；
`control/`、`roles/` 与 `meta/` 整列是「—」——它们服务的是流程、角色或方法本身，不在阶段轴上。

<!-- table:b:begin 由 paths.py --write-doc-map 生成 -->
| 文档（`references/`） | 适用 | 什么时候读 |
|---|---|---|
| `crosscut/document-architecture.md` | 全槽位 | 不确定某内容给谁看、落在哪个槽位 |
| `crosscut/execution-flows.md` | 全链 | 按改动类型选执行流、或判断某类改动该过哪些槽位 |
| `crosscut/granularity-ladder.md` | 全链 | 怀疑已经写完，但下游仍无法执行 |
| `crosscut/layered-traceability.md` | 全链 | 要算完成度反推、质疑覆盖缺口 |
| `crosscut/methodology.md` | 全槽位 | 开工前先对齐方法论：如何推导、工程判据、如何判断完成、何时自主决策与何时停下 |
| `crosscut/naming-system.md` | 全槽位 | 命名、ID 前缀、owns / does-not-own 有分歧 |
| `crosscut/slots-vs-layers.md` | 全槽位 | 分不清槽位 / 阶段 / 追溯层 L0–L4 各指什么 |
| `control/autonomous-loop.md` | — | 无人值守的边界、什么时候必须找人 |
| `control/loop-controller.md` | — | loopctl 子命令语义、槽位怎么落盘 |
| `control/metrics.md` | — | 需要度量流程是否确实改善 |
| `control/one-shot.md` | — | 首次使用本 skill，只需读这一篇 |
| `control/state-machine.md` | — | 槽位状态能否推进或跳过、角色职责如何划分 |
| `roles/acceptor.md` | — | DONE：独立验收者开工前读（交付后的可选验收） |
| `roles/backchecker.md` | — | VERIFY：回看者开工前读（拿原文回看交付物） |
| `roles/challenger.md` | — | SURVEY：独立挑战者开工前读（反证主勘察） |
| `roles/code-reviewer.md` | — | IMPLEMENT：代码审查者开工前读（单元出口只审代码、不看契约） |
| `roles/coder.md` | — | IMPLEMENT：Coder 开工前读（单设计单元实现） |
| `roles/designer.md` | — | DESIGN：Designer 开工前读（设计单元与验收契约） |
| `roles/perspective-writer.md` | — | SPEC：某视角 Writer 开工前读（multi 派单 / single 自查） |
| `roles/reviewer.md` | — | VERIFY：Reviewer 开工前读（独立审查） |
| `roles/spec-writer.md` | — | SPEC：Spec Writer 开工前读（综合三视角、写 spec.md） |
| `roles/surveyor.md` | — | SURVEY：Surveyor 开工前读（只读盘点代码现状） |
| `roles/verifier.md` | — | VERIFY：Verifier 开工前读（逐条验收、组装证据） |
| `meta/e2e-validation-findings.md` | — | 查阅两轮实证中的失败案例，避免重复 |
| `meta/harness-survey.md` | — | 调研可复用的 harness 组件，避免重复实现 |
| `meta/methodology-map.md` | — | 每个环节对标谁、下一步往哪演进 |
| `meta/tooling-map.md` | — | 某项检查该自建还是用现成工具 |

<!-- table:b:end -->

## 表 C：每个文档、脚本、模板属于哪个桶

表 A 按阶段查「这一阶段读什么」，表 B 按触发查「什么时候读」，表 C 按归属查
「这个桶 / 目录到底有哪些东西」。三张表同源，所以不存在第三份要手工同步的清单。

「归属」列：文档、模板与脚本写所在的桶名（阶段名或跨界桶）；脚本的 `scripts/<阶段>/` 与
`references/<阶段>/` 同名，跨界工具在 `crosscut / control / dev / meta`，共享库 `paths.py` / `cli.py`
归 `—`。

`—` 只有两类：两张索引自身，以及 `scripts/paths.py` / `cli.py` 这两个被所有阶段共用的模块。

<!-- table:c:begin 由 paths.py --write-doc-map 生成 -->
| 归属 | 种类 | 文件 | 位置 |
|---|---|---|---|
| CHARTER | 文档 | `agents-contract.md` | `references/CHARTER/agents-contract.md` |
| CHARTER | 文档 | `command-contract.md` | `references/CHARTER/command-contract.md` |
| CHARTER | 脚本 | `check_sources.py` | `scripts/CHARTER/check_sources.py` |
| CHARTER | 脚本 | `toolchain-probe.py` | `scripts/CHARTER/toolchain-probe.py` |
| CHARTER | 模板 | `commands.template.md` | `assets/CHARTER/commands.template.md` |
| CHARTER | 模板 | `intake.template.md` | `assets/CHARTER/intake.template.md` |
| CHARTER | 模板 | `sources.template.md` | `assets/CHARTER/sources.template.md` |
| SPEC | 文档 | `change-dimensions.md` | `references/SPEC/change-dimensions.md` |
| SPEC | 文档 | `spec-card.md` | `references/SPEC/spec-card.md` |
| SPEC | 文档 | `spec.md` | `references/SPEC/spec.md` |
| SPEC | 脚本 | `check_l0.py` | `scripts/SPEC/check_l0.py` |
| SPEC | 脚本 | `check_spec.py` | `scripts/SPEC/check_spec.py` |
| SPEC | 模板 | `requirements-checklist.template.md` | `assets/SPEC/requirements-checklist.template.md` |
| SPEC | 模板 | `spec.template.md` | `assets/SPEC/spec.template.md` |
| SPEC | 模板 | `traceability.template.md` | `assets/SPEC/traceability.template.md` |
| SURVEY | 文档 | `codebase-reality.md` | `references/SURVEY/codebase-reality.md` |
| SURVEY | 文档 | `harness-discipline.md` | `references/SURVEY/harness-discipline.md` |
| SURVEY | 文档 | `survey-card.md` | `references/SURVEY/survey-card.md` |
| SURVEY | 脚本 | `check_reality.py` | `scripts/SURVEY/check_reality.py` |
| SURVEY | 脚本 | `check_survey.py` | `scripts/SURVEY/check_survey.py` |
| SURVEY | 脚本 | `verify_evidence.py` | `scripts/SURVEY/verify_evidence.py` |
| SURVEY | 模板 | `reality-audit.template.md` | `assets/SURVEY/reality-audit.template.md` |
| SURVEY | 模板 | `survey-ledger.template.md` | `assets/SURVEY/survey-ledger.template.md` |
| DESIGN | 文档 | `design-card.md` | `references/DESIGN/design-card.md` |
| DESIGN | 文档 | `design.md` | `references/DESIGN/design.md` |
| DESIGN | 脚本 | `check_units.py` | `scripts/DESIGN/check_units.py` |
| DESIGN | 模板 | `gwt.template.md` | `assets/DESIGN/gwt.template.md` |
| DESIGN | 模板 | `workorders.template.md` | `assets/DESIGN/workorders.template.md` |
| IMPLEMENT | 文档 | `debug-fix.md` | `references/IMPLEMENT/debug-fix.md` |
| IMPLEMENT | 文档 | `implement.md` | `references/IMPLEMENT/implement.md` |
| VERIFY | 文档 | `acceptance-card.md` | `references/VERIFY/acceptance-card.md` |
| VERIFY | 文档 | `rework-routing.md` | `references/VERIFY/rework-routing.md` |
| VERIFY | 文档 | `understanding-fidelity.md` | `references/VERIFY/understanding-fidelity.md` |
| VERIFY | 文档 | `verify-card.md` | `references/VERIFY/verify-card.md` |
| VERIFY | 文档 | `verify.md` | `references/VERIFY/verify.md` |
| VERIFY | 脚本 | `check_acceptance.py` | `scripts/VERIFY/check_acceptance.py` |
| VERIFY | 脚本 | `check_backcheck.py` | `scripts/VERIFY/check_backcheck.py` |
| VERIFY | 脚本 | `check_convergence.py` | `scripts/VERIFY/check_convergence.py` |
| VERIFY | 脚本 | `check_evidence.py` | `scripts/VERIFY/check_evidence.py` |
| VERIFY | 脚本 | `check_review.py` | `scripts/VERIFY/check_review.py` |
| VERIFY | 脚本 | `replay_gate.py` | `scripts/VERIFY/replay_gate.py` |
| VERIFY | 脚本 | `rollup_coverage.py` | `scripts/VERIFY/rollup_coverage.py` |
| VERIFY | 模板 | `acceptance.template.md` | `assets/VERIFY/acceptance.template.md` |
| VERIFY | 模板 | `backcheck.template.md` | `assets/VERIFY/backcheck.template.md` |
| VERIFY | 模板 | `convergence.template.md` | `assets/VERIFY/convergence.template.md` |
| VERIFY | 模板 | `evidence.template.md` | `assets/VERIFY/evidence.template.md` |
| VERIFY | 模板 | `review.template.md` | `assets/VERIFY/review.template.md` |
| crosscut | 文档 | `document-architecture.md` | `references/crosscut/document-architecture.md` |
| crosscut | 文档 | `execution-flows.md` | `references/crosscut/execution-flows.md` |
| crosscut | 文档 | `granularity-ladder.md` | `references/crosscut/granularity-ladder.md` |
| crosscut | 文档 | `layered-traceability.md` | `references/crosscut/layered-traceability.md` |
| crosscut | 文档 | `methodology.md` | `references/crosscut/methodology.md` |
| crosscut | 文档 | `naming-system.md` | `references/crosscut/naming-system.md` |
| crosscut | 文档 | `slots-vs-layers.md` | `references/crosscut/slots-vs-layers.md` |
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
| roles | 文档 | `code-reviewer.md` | `references/roles/code-reviewer.md` |
| roles | 文档 | `coder.md` | `references/roles/coder.md` |
| roles | 文档 | `designer.md` | `references/roles/designer.md` |
| roles | 文档 | `perspective-writer.md` | `references/roles/perspective-writer.md` |
| roles | 文档 | `reviewer.md` | `references/roles/reviewer.md` |
| roles | 文档 | `spec-writer.md` | `references/roles/spec-writer.md` |
| roles | 文档 | `surveyor.md` | `references/roles/surveyor.md` |
| roles | 文档 | `verifier.md` | `references/roles/verifier.md` |
| dev | 脚本 | `runtests.py` | `scripts/dev/runtests.py` |
| dev | 脚本 | `selftest.py` | `scripts/dev/selftest.py` |
| meta | 文档 | `e2e-validation-findings.md` | `references/meta/e2e-validation-findings.md` |
| meta | 文档 | `harness-survey.md` | `references/meta/harness-survey.md` |
| meta | 文档 | `methodology-map.md` | `references/meta/methodology-map.md` |
| meta | 文档 | `tooling-map.md` | `references/meta/tooling-map.md` |
| meta | 脚本 | `check_doc_commands.py` | `scripts/meta/check_doc_commands.py` |
| meta | 脚本 | `check_release.py` | `scripts/meta/check_release.py` |
| — | 脚本 | `cli.py` | `scripts/cli.py` |
| — | 脚本 | `paths.py` | `scripts/paths.py` |
| — | 索引 | `ARTIFACT-MAP.md` | `references/ARTIFACT-MAP.md` |
| — | 索引 | `DOC-MAP.md` | `references/DOC-MAP.md` |

<!-- table:c:end -->

## 四种问法

| 我在想什么 | 看哪 | 不要做什么 |
|---|---|---|
| 现在这个阶段该读什么 | 表 A 对应那一行 | 不要通读 `references/`——一次会话通常只读 2 篇，第 3 篇起基本是跑偏 |
| 这份跨阶段文档什么时候读 | 表 B 的「什么时候读」 | 不要按文件名猜场景 |
| **这份文档 / 脚本属于哪个桶** | 表 C | 不要只凭文件名猜——查表 C（工件则是 `ARTIFACT-MAP.md`） |
| 我新写了一篇/一个脚本，索引要改吗 | 下面「登记规则」 | 不要手改表——补 dict，再重新生成 |

## 登记规则

`check_release.py` 核对三个方向，任一不成立就红：

1. **索引不落后于目录**：`references/` 下每个 `.md` 必须在 `GUIDE_OF` 或 `CROSS_DOCS` 里
   （两张索引自身除外）；`scripts/` 下每个 `.py` 必须在 `SCRIPT_BUCKET` 或 `SCRIPT_SHARED` 里
   （槽位表 `model/slots.py` 单列）；
   `assets/` 下每个 `.template.md` 必须挂在某个槽位上，或登记为独立模板。
   理由：索引一旦落后，按索引加载的人永远读不到新文档——那篇文档等于没写。
2. **索引不领先于目录**：表里点到的路径必须真实存在（死链检查覆盖）。
3. **声明与目录一致**：`SCRIPT_BUCKET` 写 SPEC，文件就必须位于 `scripts/SPEC/`；
   `scripts/` 根只允许 `paths.py` 与 `cli.py`。搬了文件忘了改表、或改了表忘了搬，都会红。
   另外两张索引本身也逐行比对（表与 `paths.py` 现算结果不一致即红），所以手改表没有意义。

**桶名约定**（靠评审守，不靠脚本卡）：`references/` 的子目录只用六个阶段名
（`CHARTER / SPEC / SURVEY / DESIGN / IMPLEMENT / VERIFY`）与四个跨界桶
（`crosscut / control / roles / meta`）；`scripts/` 的阶段桶与 `references/` 同名，跨界工具在
`crosscut / control / dev / meta` 与 `model/`。新的分类先想清楚归哪个桶，不随意建「其他」。

所以新增一篇文档的正常动作是三步：写文件 → 在 `scripts/paths.py` 的对应 dict 里加一行 →
跑 `python3 scripts/paths.py --write-doc-map`。漏了第二步，自检会告诉你漏了哪一篇。

# 资料索引：层 → 阶段 → 文档

> 两张表由 `python3 scripts/paths.py --write-doc-map` 生成，**不要手改**——
> `check_release.py` 会逐行比对，改了下一次自检就红。
> 判断依据在 `scripts/paths.py`：`GUIDE_OF`（阶段 → 必读 / 按需）、`CROSS_DOCS`（服务于什么 + 层 + 触发条件），
> 以及工件侧的四张表（`STAGE_OF` / `LAYER_OF` / `GATE_OF` / `READER_OF`）。

## 为什么目录只按阶段分

三个东西不能共用一套名字：

- **层是多对多的。** `spec.md` 是 L1，`traceability.md` 横跨 L0→L4；一篇 `layer-model.md`
  同时管 L1–L3 的边界。按层建目录，同一篇方法文档要么被拆成几份副本，要么随便挑一层放、
  另一层的人永远找不到它。
- **阶段是单值的。** 一份文档要么是 SPEC 的开工必读，要么不是——没有「半个阶段」。
  只有单值的东西能当目录名。
- **两边要对得上。** `references/stages/<阶段>/` 与 `.trustee/<阶段>/` 逐字同名：
  「SPEC 读 `stages/SPEC/spec.md`、写 `.trustee/SPEC/spec.md`」用的是同一个词，不需要换算。

于是：**目录只装阶段，层降级成表里的一列**——与工件侧「目录名只装阶段、层写进 `LAYER_OF`」
是同一个决定，只是方向相反：那边问「写出什么」，这边问「读什么」。

## 表 A：项目侧——一个阶段读什么、写什么

一行就是一个完整闭环：读这几篇方法 → 抄这份模板 → 写这几份工件 → 落在那个目录 → 由这些脚本裁决。

<!-- table:a:begin 由 paths.py --write-doc-map 生成 -->
| 层 | 阶段 | 开工必读（`references/`） | 按需（触发才读） | 产出 → 落点 | 模板（`assets/`） | 门禁 |
|---|---|---|---|---|---|---|
| L0、横切 | **CHARTER** | `one-shot.md`<br>`stages/CHARTER/contract.md` | `command-contract.md` | `.trustee/CHARTER/`<br>`intake.md`<br>`raw.md`<br>`charter.md`<br>`change-log.md`<br>`constraints.md` | `assets/intake.template.md` | `toolchain-probe.py` |
| L1→L4 | **SPEC** | `stages/SPEC/spec.md`<br>`change-dimensions.md` | `layer-model.md`<br>`granularity-ladder.md` | `.trustee/SPEC/`<br>`spec.md`<br>`traceability.md`<br>`requirements-checklist.md` | `assets/spec.template.md`<br>`assets/traceability.template.md`<br>`assets/requirements-checklist.template.md` | `check_spec.py` + `check_granularity.py` + `check_l0.py` |
| AS-IS | **SURVEY** | `stages/SURVEY/codebase-reality.md` | `layered-traceability.md`<br>`harness-discipline.md` | `.trustee/SURVEY/`<br>`reality-audit.md`<br>`baseline_tests.txt` | `assets/reality-audit.template.md` | `check_reality.py` + `verify_evidence.py` |
| L2、L3 | **DESIGN** | `stages/DESIGN/design.md` | `granularity-ladder.md`<br>`document-architecture.md` | `.trustee/DESIGN/`<br>`workorders.md`<br>`gwt.md` | `assets/workorder.template.md`<br>`assets/gwt.template.md` | `check_units.py` + `check_granularity.py` |
| — | **IMPLEMENT** | `stages/IMPLEMENT/implement.md` | `execution-flows.md` | 项目里的代码与测试（不落 `.trustee/`） | — | `replay_gate.py` |
| L0、AS-IS、L4 | **VERIFY** | `stages/VERIFY/verify.md` | `stages/VERIFY/rework-routing.md`<br>`understanding-fidelity.md`<br>`metrics.md` | `.trustee/VERIFY/`<br>`current_tests.txt`<br>`evidence.md`<br>`review.md`<br>`convergence.md`<br>`backcheck.md` | `assets/evidence.template.md`<br>`assets/review.template.md`<br>`assets/convergence.template.md`<br>`assets/backcheck.template.md` | `check_evidence.py` + `check_review.py` + `rollup_coverage.py` + `check_convergence.py` + `check_backcheck.py` + `replay_gate.py` |

<!-- table:a:end -->

## 表 B：不绑阶段——先看它服务于什么

这些文档不属于任何一个阶段。**不要按顺序通读**，按最后一列的条件挑。

第一列是这一版补上的修正。原先这张表只有「覆盖层」，19 篇里 11 篇落在「全层 / 横切」，
看起来像「一半文档分不出层」。拆开才发现那 11 篇不是同一类东西，而是**分类维度选错了**：
它们的差别不在「服务哪一层」，而在「服务于哪个动作」。

- **写工件**：这一层的产物怎么写才对。只有这一组有层号，而且精确——`change-dimensions`
  只服务 L1、`understanding-fidelity` 只服务 L4，没有一篇含糊。
- **跑流程**：loop 怎么推进、什么时候升级、怎么度量。它服务的是机器，不是某一层；
  给它标个 L2 既不准，又让人以为层分不清。
- **维护方法**：这套方法自己对标谁、该自建还是用现成、踩过什么坑。改 skill 的人才需要。

所以层轴没有失效，失效的是把后两组硬塞进层号。

<!-- table:b:begin 由 paths.py --write-doc-map 生成 -->
**写工件** 10 篇 · **跑流程** 5 篇 · **维护方法** 4 篇

| 文档（`references/`） | 服务于 | 层 | 什么时候读 |
|---|---|---|---|
| `naming-system.md` | 写工件 | 全层 | 命名、ID 前缀、owns / does-not-own 有分歧 |
| `document-architecture.md` | 写工件 | 全层 | 拿不准某内容给谁看、落在哪一层 |
| `granularity-ladder.md` | 写工件 | L0–L4 | 觉得写完了，但下游还是没法执行 |
| `layered-traceability.md` | 写工件 | L0–L4 | 要算完成度反推、质疑覆盖缺口 |
| `command-contract.md` | 写工件 | L0 | 要写 AGENTS.md 的命令契约五槽位 |
| `change-dimensions.md` | 写工件 | L1 | 给 RS 打维度标签、判多维度按哪条验收 |
| `layer-model.md` | 写工件 | L1–L3 | 争 L2 与 L3 的边界：结构 vs 验收 |
| `harness-discipline.md` | 写工件 | AS-IS | SURVEY 的结论站不住、证据强度不够 |
| `execution-flows.md` | 写工件 | L2–L4 | 不知道五流程现在走到第几步 |
| `understanding-fidelity.md` | 写工件 | L4 | review 判得准不准、收敛判据怎么定 |
| `one-shot.md` | 跑流程 | — | 第一次用本 skill，只读这一篇 |
| `state-machine.md` | 跑流程 | — | 状态能不能推进/跳过、角色职责怎么分 |
| `loop-controller.md` | 跑流程 | — | loopctl 子命令语义、状态怎么落盘 |
| `autonomous-loop.md` | 跑流程 | — | 无人值守的边界、什么时候必须找人 |
| `metrics.md` | 跑流程 | — | 要度量流程是不是真的变好了 |
| `methodology-map.md` | 维护方法 | — | 每层对标谁、下一步往哪演进 |
| `tooling-map.md` | 维护方法 | — | 某项检查该自建还是用现成工具 |
| `harness-survey.md` | 维护方法 | — | 调研能借的 harness 轮子，别自己造 |
| `e2e-validation-findings.md` | 维护方法 | — | 查两轮实证踩过的坑，避免重复 |

<!-- table:b:end -->

## 三种问法

| 我在想什么 | 看哪 | 不要做什么 |
|---|---|---|
| 现在这个阶段该读什么 | 表 A 对应那一行 | 不要通读 `references/`——一次会话通常只读 2 篇，第 3 篇起基本是跑偏 |
| 这份文档服务什么、属于哪层、什么时候读 | 表 B 的「服务于」「层」「什么时候读」 | 不要按目录名猜层；也不要以为没有层号就是没分层——它可能在服务流程 |
| 我新写了一篇文档，索引要改吗 | 下面「登记规则」 | 不要手改表——补 `GUIDE_OF` / `CROSS_DOCS`，再重新生成 |

## 登记规则

`check_release.py` 核对两个方向，任一不成立就红：

1. **索引不落后于目录**：`references/` 根下每个 `.md` 必须出现在表 B 或两张索引自身里；
   `references/stages/<阶段>/` 下每个 `.md` 必须出现在表 A 的「必读」或「按需」里。
   理由：索引一旦落后，按索引加载的人永远读不到新文档——那篇文档等于没写。
2. **索引不领先于目录**：表里点到的路径必须真实存在（死链检查覆盖）。

所以新增一篇文档的正常动作是三步：写文件 → 在 `scripts/paths.py` 的对应 dict 里加一行 →
跑 `python3 scripts/paths.py --write-doc-map`。漏了第二步，自检会告诉你漏了哪一篇。

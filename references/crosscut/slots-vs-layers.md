# 槽位、阶段与追溯层：三个词各自指什么

> **看这一篇解决一件事**：3.0 之后流程只认**槽位**；**阶段**是槽位的分组与推进单位；
> **追溯层（L0–L4 / AS-IS）** 只剩需求追溯的语义。本文讲清三者的边界、对照与仍保留
> `L0–L4` 字面的地方；具体规则分别见 `document-architecture.md`（给谁看、落哪）、
> `layered-traceability.md`（怎么算覆盖）、`layer-model.md`（为什么五层）、
> `naming-system.md`（ID 前缀与职责）。

## 一句话分工

| 词 | 是什么 | 在哪生效 | 不是什么 |
|---|---|---|---|
| **槽位**（slot） | 一次落盘的一份产物；33 个，逐行写在 `scripts/model/slots.py` | 落点、判据、模板、交接、`brief`、`gate`、视图与两张索引 | 不是目录，也不是阶段 |
| **阶段**（stage） | 槽位的分组与推进顺序：`CHARTER → SPEC → SURVEY → DESIGN → IMPLEMENT → VERIFY → DONE` | `.trustee/<阶段>/` 目录名、当前阶段派生、预算键、`rework` 目标、`gate <阶段> pass` 的批量裁决 | 不单独存状态，不是需求链的一层 |
| **追溯层**（trace layer） | 需求链上的语义标签：`RQ → RS → DS → AC → EV`，另有 `AS-IS` 现状轴 | `traceability.md` 的固定节、ID 前缀与 parent 链、完成度反推、层位错配检查 | 不是目录，不是返工目标，不是门禁单位 |
| **阶段出口代号 G1/G2/G3** | 旧脚本打印用的阶段门禁别名：G1 = SPEC 出口、G2 = DESIGN 出口、G3 = VERIFY 出口 | 脚本输出与少量模板状态字面（如 `G1-PASS`） | 不是追溯层，也不代表多出来一套坐标系 |

**唯一的一等对象是槽位。** 目录、`next` 的下一步、`brief` 的输入、`gate` 要跑的脚本、
视图与两张索引，全部从槽位表演化（`paths.py` 的投影）。阶段不是独立实体：`current_stage`
= 第一个仍有必过槽位未通过的阶段；最后一个必过槽位通过即转入下一阶段。

## 追溯层与槽位的对照

追溯层标在**条目**上，不标在**文件**上——同一份槽位产物里可以同时出现多条追溯层。
**承载槽位**是这条追溯链的主落点，不是唯一出现处：

| 追溯层 | 条目 / ID | 主要承载槽位 | 所属阶段 | 由谁裁决（对应判据） |
|---|---|---|---|---|
| **L0 干系人需求** | `RQ-xx`；条款账本 `CL-xx` | `raw.md`（只读原文锚）＋ `traceability.md` 的 `## L0 干系人需求` | CHARTER / SPEC | `l0_anchor`（原文指纹）；`check_l0`（条款覆盖、L0 链接） |
| **L1 需求规格** | `RS-xx` | `spec.md` ＋ `traceability.md` 的 `## L1 需求规格` | SPEC | `check_spec`；`check_l0`（`## 链接 L0→L1`） |
| **L2 实施设计** | `DS-xx` | `workorders.md` ＋ `traceability.md` 的 `## L2 实施设计` | DESIGN | `check_workorders` / `check_units` / `check_granularity` |
| **L3 验收契约** | `AC-xx` / `REG-xx` | `gwt.md` ＋ `traceability.md` 的 `## L3 验收契约` | DESIGN | `check_gwt` / `check_units` / `check_granularity` |
| **L4 实现证据** | `EV-xx` | `evidence.md` ＋ `traceability.md` 的 `## L4 实现证据`；`review.md` / `convergence.md` / `backcheck.md` 做行为闭合裁决 | VERIFY | `check_evidence` / `replay_gate` / `check_review` / `check_backcheck` / `rollup_coverage` |
| **AS-IS 代码现状** | `C-xx`（现状语义）与 `REG-xx` 的现状侧 | `reality-audit.md` ＋ `survey-ledger.md` | SURVEY | `check_reality` / `check_survey` |

几条容易误推的地方：

- **`traceability.md` 是 SPEC 的一个槽位，却横跨多条追溯层**：它同时装 L0 表、`链接 L0→L1`、
  L1 表、L2/L3 摘要表与 `## L4 实现证据` 段。所以「某文件是第几层」不成立——看的是行，
  不是文件。
- **`AS-IS` 不是 L0–L4 中的任何一层**：它挂在需求链之外，是一条只读事实轴（代码现在怎样、
  改哪里、什么不能坏）。它不进需求覆盖率分母，但每个设计单元要引用 `C-xx`，
  调整项要带 `REG-xx` 回归不变式。
- **Flow Views（`UJM / TF / UF / SF`）也不是追溯层**：它们是 `spec.md` 内部的视图，
  不进 `RQ → RS → DS → AC → EV` 主链，不占覆盖率分母。
- **`REG-xx` 同时出现在 L3 与 AS-IS**：合同条目落在 `gwt.md`（L3），基线来源在
  `reality-audit.md`（AS-IS）；两者靠 ID 对齐。
- **回写对象用槽位说，不用层号说**：「回写 L1」= 改 `spec.md` 并重跑 SPEC；「回到 L2」=
  `rework DESIGN`。追溯层号只是这些条目在需求链上的位置标签。

## 为什么不再保留「层 → 阶段」映射表

旧版有一张「层 ↔ 阶段」的多对多表（同一层散在多个阶段、同一阶段产出多层），维护它要手抄
两份事实：层到哪里去了、阶段产出哪层。3.0 之后：

- 流程坐标只有**阶段**（目录与推进）与**槽位**（对象与判据）；两者一一归属，表由
  `slots.py` 一行派生，不需要第二张表。
- 追溯层不在流程轴上承担任何职责——它不再是目录（`.trustee/<阶段>/` 一级），不再是阶段
  别名，不再是 `rework` 目标，也不再是 `gate` 的参数。
- 上面那张「追溯层 ↔ 承载槽位」对照表是**语义说明**，不是可切换的坐标系；增加槽位只改
  `slots.py`，这张表随流程改动才更新。

旧文档里「从 L2 重跑」「回到这一层重做」「同一层连败」这类写法，统一按下面的说法读/写：

| 旧说法（层当坐标） | 3.0 说法 |
|---|---|
| 从 L1 / L2 / L3 重跑 | `rework SPEC` / `rework DESIGN` / `rework IMPLEMENT` |
| 回写 L1（或 L2） | 回写 `spec.md`（或 `workorders.md`），再按槽位重跑 |
| 同一层连败 | 同一阶段内连续未通过（阶段预算） |
| 上层 / 下层 | 上游阶段 / 下游阶段；需求链上是上游条目 / 下游条目 |
| 第 N 层产出 | 该层的承载槽位名（`spec.md` / `workorders.md` / `gwt.md` / `evidence.md`） |
| L1 阶段 / L2 阶段 | 没有这种阶段；分别指 SPEC 阶段 / DESIGN 阶段 |
| 层的目录 | 阶段目录 `.trustee/<阶段>/` |

## 仍保留 `L0–L4` 字面的地方

这些是**契约字面或方法正文的语义**，不要顺手改成槽位名：

1. **`traceability.md` 的固定节标题**：`## L0 干系人需求`、`## L1 需求规格`、
   `## L2 实施设计`、`## L3 验收契约`、`## L4 实现证据`、`## 链接 L0→L1` 等
   （`slots.LEDGER_PARTS`），`check_l0.py` / `check_units.py` / `rollup_coverage.py`
   按字面解析；模板里的节标题必须照写。
2. **ID 前缀与 parent 链**：`RQ-` / `RS-` / `DS-` / `AC-` / `REG-` / `EV-`，以及
   `naming-system.md` 里的 ID 家族表。
3. **完成度反推与粒度检查**：`layered-traceability.md` 的 `cov(L0→L1)` 等公式、
   `rollup_coverage.py` 的输出、`granularity-ladder.md` 的「层位错配」判据
   （`check_granularity.py` 按追溯层判断下沉不足 / 过度下沉）。
4. **说明性方法正文**：讲「每层消灭一类不确定性」「五层为什么不能压成三层」时，指的是
   追溯层与承载它的槽位（`layer-model.md`）。
5. **`G1/G2/G3`**：阶段出口代号，与追溯层无关（见上表）。

仓库路径里已经不再有 `L0…L4` / `AS-IS` 目录名：`references/`、`assets/`、`scripts/` 都按阶段分桶
（脚本的判据放它裁决的槽位所在阶段，见 `scripts/paths.py` 的 `SCRIPT_BUCKET`）。

另外两个带「层」的常用词和本模型无关：**测试分层**（单元 / 集成 / 端到端）与
**Blast Radius 六层**（`R1–R6`，用户动作 → 入口 → 领域 → 状态 → 外部 → 回归）。

## 与相关文档的分工

| 想知道什么 | 读哪篇 |
|---|---|
| 每条追溯层为什么存在、为什么不能合并 | `crosscut/layer-model.md` |
| 覆盖与兑现怎么算、分母从哪来 | `crosscut/layered-traceability.md` |
| 写到多细才算够、层位错配怎么判 | `crosscut/granularity-ladder.md` |
| 每层/每个 ID 家族前缀的语义与 owns / does-not-own | `crosscut/naming-system.md` |
| 每个槽位谁读、落哪、归哪道判据 | `ARTIFACT-MAP.md` |
| 内容给谁看、槽位与文档怎么投影 | `crosscut/document-architecture.md` |

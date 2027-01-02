# trustee

<p align="center">
  <strong>把整件事交给 AI，前提是它能交账。</strong>
</p>

<p align="center">
  <a href="CHANGELOG.md"><img src="https://img.shields.io/badge/version-3.1.0-blue?style=flat-square" alt="version"></a>
  <a href="#验证"><img src="https://img.shields.io/badge/gates-631%20checks-brightgreen?style=flat-square" alt="gates"></a>
  <a href="#快速开始"><img src="https://img.shields.io/badge/python-3.8%2B-3776ab?style=flat-square" alt="python"></a>
  <a href="#快速开始"><img src="https://img.shields.io/badge/deps-stdlib%20only-lightgrey?style=flat-square" alt="deps"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green?style=flat-square" alt="license"></a>
</p>

<p align="center">
  <a href="#为什么值得用"><b>为什么值得用</b></a> ·
  <a href="#一张图看全貌">核心机制</a> ·
  <a href="#追溯层五条需求链每层消灭一类不确定性">追溯层</a> ·
  <a href="#槽位流程的唯一对象">槽位</a> ·
  <a href="#一条需求怎么走完">流程与门禁</a> ·
  <a href="#快速开始"><b>快速开始</b></a> ·
  <a href="#运行中补充与外部能力">运行中补充</a> ·
  <a href="#产物与目录">产物与目录</a> ·
  <a href="#常见问题">常见问题</a>
</p>

> **一句话**：`trustee` 是一套给 AI 编码代理用的**开发方法论 skill**——用方法论文档回答「这件事该怎么想、怎么推导、怎么算完成」，用脚本门禁核对「产物齐不齐、对得上吗、有没有回归」，最后交给你一页可复核的证据。
>
> 它不规定模型怎么写代码，只规定**把整件事交出去时，双方各欠对方什么**：你说清「要什么、怎么算成、不改什么」；它证明「做了什么、凭什么说做对了、哪里没做到」。

> [!WARNING]
> **重型 skill，没有轻量 / 降级模式。** 它把「想清边界与验收、留可复核证据」的成本一次性付清，只在大任务上划算。动手前先**预估工作难度**：改文案、调按钮、写个小脚本、解释一段代码这类简单需求，**直接交给 agent** 就行。

![trustee 主循环：你给原文、范围、验收、禁区，AI 按方法论与槽位表推进（brief 五段派单、产物末尾写 `## 交接` 四节），脚本门禁按槽位裁决；通过则交付（可选独立验收），不过则归桶返工，不可逆 / 意图冲突 / 连败超限 / 越红线时停下给人选择题、回答沉淀成规则](assets/images/diagram-loop.png)

---

## 为什么值得用

三件事最容易失效，对应三个机制：

| 最容易失效的地方 | 常见做法 | trustee 的做法 |
|---|---|---|
| **需求在传递中衰减** | 在对话里反复复述、反复纠正 | 槽位承载产物、沿五条追溯层逐层下沉，每条追溯层消灭一类不确定性；原文每句话都有去向 |
| **写代码和验代码是同一人** | AI 自评「已完成」 | 门禁是脚本不是自述；独立审查、重放测试、双向对账 |
| **返工混在一起处理** | 在对话里临时修补，同类错误反复出现 | `rework <槽位\|阶段>` 作废目标及下游放行；同阶段连败或整轮自驱回退到上限停下问人 |

两个判断决定了全部设计：

> **判断一：AI 说「做完了」是陈述，不是证据。** 只有能被机器回译、重放、反证的东西才算数。
>
> **判断二：AI 现场要自己发明的东西越多，幻觉越多。** 五条追溯层不是为了分得细，而是每条交出去之前，下游需要自行决定的事必须为零。

**四条工作立场**（底线，不是装饰）：

1. **方法论指导，而不是结论反推。** 门禁、词表与阈值只是近似检查，不是目标函数；不得为通过检查而堆砌关键词、删除步骤、篡改数字或填写占位符。
2. **精准：每一步都能被推导和核验。** 关键决策说清依据、代价与错了会在哪暴露。
3. **无人干预下的完整闭环。** 只在四类真正越界的情况升级：不可逆取舍、意图冲突、连败超限、越授权红线。
4. **持续演进，小步复利。** 一轮 = 一个可验收增量，不要求一次出最终结论；已看见的改进落进产物去处，下一轮从那里接着走，每一轮让某个可观察维度确实变好。

**一条软件工程判据：让下一次改动更便宜。** 复杂度别留在错误的地方——优先复用与删除（新增要说清「不做的代价」）、边界显式且归属唯一、改动局部化并先保住现状、失败面可观察且不可逆步骤先解决。设计、实现、评审按这四条取舍；现状闭合查重复实现与回归，独立审查查复杂度转嫁（无声明新依赖、绕开边界的直连、只加不删的死代码，落成 P0/P1 或写进残余风险）。

完整方法论（推导链、软件工程判据、风险优先、持续演进、完成判据与反模式）见 `references/crosscut/methodology.md`——**每个阶段开工前必读**；更底层的十条原则收在 `SKILL.md`。

**和 SDD 是什么关系：站在它上面，补的是「完成判据」这一块**

trustee 的流程骨架直接继承 **SDD（Spec-Driven Development，如 GitHub Spec Kit / Kiro）**：先写规格再写代码、User Story + EARS 验收标准、`[NEEDS CLARIFICATION]` 与澄清回合、规格 ≤ 2000 字、规格是唯一事实来源。这一半不新，不另起一套。

增量在 SDD 停下的地方——**SDD 管「把需求说清楚」，靠人和 AI 读文档确认；trustee 管「说清楚之后，凭什么相信 AI 真做对了、做不对时怎么不靠人盯着回来」**：

| | SDD 原生 | trustee 增量 |
|---|---|---|
| **完成判据** | 人和 AI 读文档判断 | 脚本退 exit code：覆盖、证据强度、事实回译、重放、`## 交接` 齐全 |
| **事实锚** | 需求侧 spec | 加一只只读的现状锚：基线快照、勘察范围、现有能力地图、Blast Radius、`REG-xx` |
| **独立性** | 同一上下文自评 / 人 review | 写与验分上下文，独立性如实声明；三视角归一、新增项反证 |
| **返工** | 在对话里修 | 归桶回对应阶段，同阶段连败到上限停下问人，回答沉淀成规则 |
| **状态** | 在对话与文件里 | 外置 `.trustee/state.json`，换会话从 `next` 续上 |

所以更准确的定位是：**SDD 的规格工程 + 一套可被机器裁决的验收闭环**。只想要 SDD 的文档模板，直接用 Spec Kit / Kiro 更轻；需要「无人值守跑完并被追责」，才用得上下面的机制。相关讨论见 `references/crosscut/granularity-ladder.md` 与 `references/control/loop-controller.md`。

**适不适合用，一眼判断**

| 适合交给 trustee | 不适合（直接交给 agent 就好） |
|---|---|
| 有需求原文、验收能跑的功能 / 重构 / 迁移 / 缺陷修复 | 改一个按钮颜色、写个正则、解释一段代码 |
| 要跨会话推进、需要可复核的证据 | 一次性的探索脚本、随口问答 |
| 希望 AI 一次做完，只在不可逆处问人 | 需求还没想清、只想先聊聊 |

判断标准只有一条：**如果这件事你不需要它「交账」、一次对话就能收尾，就直接交给 agent。**

---

## 一张图看全貌

![trustee 全貌：输入与约定（原文锚、项目契约、代码现状、启动时选定的执行模式）→ 七阶段流程（CHARTER → SPEC → SURVEY → DESIGN → IMPLEMENT → VERIFY → DONE，角色间靠产物末尾的 `## 交接` 传递）→ 槽位产物与证据 → 脚本门禁（按槽位 gate、`## 交接` 齐、事实回译、重放）；不通过回到流程，通过进入交付](assets/images/diagram-overview.png)

| 能力面 | 它做什么 | 关键落点 |
|---|---|---|
| **双只读锚** | 原文与代码现状都是「只读事实」，AI 不能改写或凭记忆描述 | `raw.md` 指纹 + `reality-audit.md`（`C-xx`） |
| **五条追溯层** | RQ → RS → DS → AC/REG → EV，逐条消灭一类不确定性（层是语义标签，不是目录） | `traceability.md` 追溯矩阵 |
| **三重闭合** | 需求闭合 + 行为闭合 + 现状闭合，缺一项不算完成；交付前回看对照 charter 的 goal 做目标复核（不成立必写处理去向） | 覆盖反推 + 证据强度 + 重放闸门 + `backcheck.md` |
| **软件工程判据** | 让下一次改动更便宜：优先复用与删除、边界显式归属唯一、改动局部化先保现状、失败面可观察；落到现状闭合与独立审查 | 方法论「软件工程判据」+ `review.md` 质量维度 + 新增符号「不做的代价」 |
| **受保护契约** | 测试与期望、测试发现规则、验证命令、CI 配置、边界/lint 规则文件不得为通过检查而改弱；改弱属于越授权红线，停下问人并留痕 | `CHARTER/agents-contract.md` · `VERIFY/verify.md` · `review.md` 测试有效性 |
| **证据强度** | `auto`（1.0） > `manual`（0.8） > `review`（0.7） > `self`（0）；自报不是证据 | `evidence.md` 逐条 AC 对账 |
| **独立验证** | 写的人与验的人分离：独立审查、回看原文、独立重放；产物头部声明 `- 独立性：独立 — 载体：…`，做不到就如实 `降级 — 原因：…`（`multi` 下不阻断但标「独立性未保证」） | `review.md` · `backcheck.md` · `replay_gate.py` · `loopctl.py status` |
| **执行模式** | 启动时由用户选择：多身份 subagent（各角色独立上下文、互相比对、发现问题上报）或单 agent 一人完成（独立性如实写降级）；话没说完随时可重选；两种模式走同一套角色卡、brief 与交接 | `kickoff.py --mode` · `loopctl.py mode` · `policy.mode` |
| **角色卡** | 每个 subagent 角色一张卡（11 张）：唯一职责、三条易错、必读/禁读输入、工具权限、作业程序、输出契约、完成判据；派单按五段 brief 走卡，不得口头改写 | `references/roles/` · `next` 阶段头 · `check_release.py` 三方对拍 |
| **派单与交接** | `brief <角色键>` 生成五段派单，同时是顺序闸（阶段不符、BLOCKED、前置槽位未产出都拒）；角色交回前在产物末尾写 `## 交接` 四节，下游必读、门禁核齐 | `loopctl.py brief` · 产物末尾 `## 交接` |
| **逐单元进度** | IMPLEMENT 一次只做一个设计单元：`brief coder --unit DS-xx` 记当前单元并拒已完成/依赖未完成；进度记在 `slots["IMPLEMENT-<DS>.md"].units`，`next` / `status` / `view` 可见 | `slots["IMPLEMENT-<DS>.md"].units` · `loopctl.py brief coder --unit` · `.trustee/IMPLEMENT/IMPLEMENT-<DS>.md` |
| **单元代码审查** | 代码质量在 IMPLEMENT 单元出口由独立上下文的代码审查者只审 diff（只看代码、不看契约）；1 审 + 1 修 + 1 复核，不开无限循环 | `IMPLEMENT-<DS>.md` 的 `## 代码审查` 节 · `brief code-reviewer --unit` |
| **交付后可选验收** | 启动时选择 DONE 后要不要由未参与实现的独立 subagent 再做一次工作验收；不做记为跳过；不阻塞交付 | `acceptance.md` · `loopctl.py accept` · `references/VERIFY/acceptance-card.md` |
| **返工归桶** | 同类错误回到它该去的目标槽位 / 阶段，只犯一次 | `references/VERIFY/rework-routing.md` |
| **任务类型起手式** | 新功能 / 缺陷修复 / 重构 / 依赖升级 / 性能优化各有做法与完成口径 | `implement.md` · `debug-fix.md` |
| **零散补充归位** | 用户途中补充的任何一句，先分类再当场落盘 | `loopctl.py amend / constrain / rule / source / advice` |
| **外部能力接入** | 清点可用的 skill / MCP / 代码索引，在对应时机点名调用 | `sources.md`（`SRC-xx` / `U-xx`） |
| **持久化 loop** | 状态外置，换会话从 `next` 接上，不靠对话记忆 | `.trustee/state.json` + `.trustee/README.md` |
| **不绑定版本管理** | git 是加速器不是前提；非 git 项目用文件快照做基线 | `.trustee/.snapshots/` |

---

## 追溯层：五条需求链，每层消灭一类不确定性

**先分清三个词**：**槽位**是流程的唯一对象（下一节）；**阶段**是槽位的分组与推进单位；**追溯层**（L0–L4）只是需求链上的语义标签——它不出现在目录里，也不是阶段、返工目标或门禁单位。三者的边界、对照表与仍保留 `L0–L4` 字面的地方，见 `references/crosscut/slots-vs-layers.md`。

![五条追溯层与承载槽位：L0 原文与干系人需求（raw.md · charter.md / traceability.md 条款账本）→ L1 需求规格（spec.md）→ L2 实施设计（workorders.md）→ L3 验收契约（gwt.md）→ L4 实现证据（evidence.md）；AS-IS 代码现状是需求链之外的另一条只读事实轴，由 SURVEY 槽位承载；括号内是槽位所在阶段，L0–L4 是条目标签，不是阶段或目录](assets/images/diagram-layers.png)

| 追溯层 | 回答什么 | 由哪些槽位承载（阶段） |
|---|---|---|
| **L0 原文与干系人需求** | 谁要什么、为什么、原文每句去哪 | `raw.md` · `charter.md`（CHARTER）＋ `traceability.md` 的条款账本与 `RQ-xx`（SPEC）；多来源清单与冲突裁决 |
| **L1 需求规格** | 要做什么、边界在哪（不写方案） | `spec.md`（SPEC）：链路分片 / Contract Edge / 端到端验收 / Flow Views（UJM/UF/SF）/ Task Flow |
| **L2 实施设计** | 怎么拆、接口、改动边界（不留待定） | `workorders.md`（DESIGN，`DS-xx`） |
| **L3 验收契约** | 怎么证明做对了、失败长什么样 | `gwt.md`（DESIGN，`AC-xx` / `REG-xx`） |
| **L4 实现证据** | 代码 + 测试 + 可复核记录 | `evidence.md` · `review.md` · `convergence.md` · `backcheck.md`（VERIFY） |
| **AS-IS 代码现状**（不属于 L0–L4，是需求链之外的第二条只读事实轴） | 现在实际怎么工作、为什么这么写、改哪里、什么不能坏 | `reality-audit.md` · `survey-ledger.md`（SURVEY）：`C-xx` 语义字段 / Blast Radius / `REG-xx` |

下游追溯条目只允许对上游做三种操作，并显式标记：`[解释]`（把模糊变明确）、`[补充]`（补细节但不改意图）、`[新增]`（上游没有的内容，先回写上游槽位再往下游传）。**禁止静默扩大需求。**

每条需求枝干落笔就带**来源 + 可逆性**：有原文或现状锚点的直接做；两处都指不到但可回滚的，AI 定默认值继续跑并登记否决窗口；只有无锚且不可逆的（迁移、对外契约、删数据、计费、法务口径）才停下问人。

---

## 槽位：流程的唯一对象

`scripts/model/slots.py` 是唯一表（33 个槽位）：每个槽位声明**产物、读者、阶段、判据、模板、是否带 `## 交接` 四节**。阶段只是分组——当前阶段 = 第一个仍有必过槽位未通过的阶段，最后一个必过槽位通过即转入下一阶段。

| 阶段 | 槽位（落 `.trustee/<阶段>/`） | 判据 |
|---|---|---|
| CHARTER | `raw.md` · `intake.md` · `charter.md` · `change-log.md` · `constraints.md` · `commands.md` · `sources.md` · `impact.md` | `l0_anchor` · `exists` · `toolchain_probe` · `check_sources` |
| SPEC | `SPEC-perspective-{a,b,c}.md` · `perspective-merge.md` · `spec.md` · `traceability.md` · `requirements-checklist.md`（可选·advisory） | `perspective` · `perspective_merge` · `check_spec` · `check_l0` |
| SURVEY | `reality-audit.md` · `survey-ledger.md` · `baseline_tests*.txt` · `build-baseline*.txt` · `lint-baseline*.txt` | `check_reality` · `check_survey` · `log_provenance` |
| DESIGN | `workorders.md` · `gwt.md` | `check_workorders` · `check_gwt` |
| IMPLEMENT | `IMPLEMENT-<DS>.md`（逐设计单元，含 `## 代码审查`） | `coder_unit` |
| VERIFY | `evidence.md` · `review.md` · `convergence.md` · `backcheck.md` · `review-input.md` · `current_tests*.txt` · `build*.txt` · `lint*.txt` · `changed.txt` | `check_evidence` · `check_review` · `check_convergence` · `check_backcheck` · `log_provenance` |
| DONE | `acceptance.md`（可选·policy） | `check_acceptance` |

**读法**：落点、`next` 的下一步、`brief` 的输入、`gate` 要跑的脚本、视图与两张索引（`references/ARTIFACT-MAP.md` / `DOC-MAP.md`）都由这张表派生；改表只改 `slots.py`，索引由 `paths.py --write-artifact-map` / `--write-doc-map` 重新生成，`check_release.py` 校验。`gate <槽位>` 只记一个槽位，`gate <阶段> pass` 一次裁决该阶段全部待过必过槽位。**槽位与追溯层的关系**：追溯层标在条目（`RQ-xx` / `RS-xx` / `DS-xx` / `AC-xx` / `EV-xx`）上，不标在文件上——一个槽位可跨多条追溯层，同一个追溯层也由多个槽位共同承载；对照表与保留字面见 `references/crosscut/slots-vs-layers.md`。

**可选槽位标出来源**：`optional` 为 `None` 即必过；`advisory` 是无裁决器的辅助自检（`requirements-checklist.md`）；`event` 事件触发才落盘（`change-log.md` / `constraints.md` / `impact.md` / IMPLEMENT 出口现算的 `changed.txt` / `review-input.md`）；`policy` 由策略或命令契约决定（`acceptance.md` 看 `policy.acceptance`，build/lint 日志看 `commands.md` 是否配置）。只有必过槽位参与阶段完成判定。

**返工目标**由阶段表 `STAGE_TABLE` 派生：可作 `rework` 目标的只有 `SPEC / SURVEY / DESIGN / IMPLEMENT`；`CHARTER` 是立项锚、`VERIFY` 是终点前复核、`DONE` 是本轮终点（之后可用 `evolve` 开下一轮）。退阶取阶段序中的前一阶段（`paths.back_to`）。

三个容易混的点：**返工（`rework`）不是阶段**（只作废目标槽位及下游、不建目录）；**交接不是单独的文件**（带 `handoff=True` 的槽位在产物末尾写 `## 交接` 四节）；**追溯层号（L0–L4）是需求追溯的层，不是目录、不是阶段**（目录按阶段分）。

---

## 一条需求怎么走完

![一条需求怎么走完：CHARTER → SPEC → SURVEY → DESIGN → IMPLEMENT → VERIFY → DONE；返工用 rework 作废目标及下游槽位（含 SURVEY），连败超限 / 意图冲突 / 不可逆取舍 / 越红线进入 BLOCKED 等人做选择题，回答后沉淀成规则](assets/images/diagram-stages.png)

各阶段的产出模板在 `assets/`（15 个），填好的完整样例在 `selftest/cases/golden/`。

| 阶段 | 它做什么 | 产出（落 `.trustee/<阶段>/`） | `gate <阶段> pass` 裁决什么 |
|---|---|---|---|
| **CHARTER** | 把你的话固化成边界、原文锚、来源清单、外部能力清单与命令契约 | `charter.md` · `raw.md` · `intake.md` · `commands.md` · `sources.md` · 事件槽位（`change-log` / `constraints` / `impact`） | 原文指纹未变；五槽位命令实测（`test` 是硬门槛）；外部能力清点、取用落点与冲突裁决 |
| **SPEC** | 逐句承接原文，转译成可验证规格（链路分片 / Contract Edge / 端到端验收 / Flow Views / Task Flow） | 三视角 `SPEC-perspective-{a,b,c}.md` · `perspective-merge.md` · `spec.md` · `traceability.md` · 可选 `requirements-checklist.md` | 三视角逐条比对（分叉未消解不能进）；链路三表 + RS 归属 + Flow Views；条款覆盖缺口为零（情态/量词漂移只 `[WARN]`） |
| **SURVEY** | 圈勘察范围，只看本轮改动片；看代码现状与基线测试：能力地图、每条 RS 现状盘查（已实现 / 可复用 / 需开发）、行为链、意图、活跃性、Blast Radius、候选账本（逐类检索落盘、100% 处置、新增项反证） | `reality-audit.md` · `survey-ledger.md` · 逐仓日志 `baseline_tests*.txt` / `build-baseline*.txt` / `lint-baseline*.txt` | 勘察范围 / 能力地图 / 需求现状盘查 / 现状语义 / 行为证据 / 意图 / 活跃性；事实回译核对；候选账本 13 类覆盖、原始输出行数、100% 处置、独立挑战与双向对账 |
| **DESIGN** | 定怎么拆、怎么证明 | `workorders.md`（每个 DS 带新增符号表与带锚点的复用检查）· `gwt.md` | 两份各跑 `check_units.py` + `check_granularity.py`；缺一份不放行；收口钉 `implement_base` |
| **IMPLEMENT** | 一次一个设计单元：`brief coder --unit` → 失败测试 → 实现 → 写本单元 `IMPLEMENT-<DS>.md`（含 `## 交接`）→ 出口过代码审查 | 代码 + 测试 · 每个 `DS-xx` 一份 `IMPLEMENT-<DS>.md` · 出口现算 `changed.txt` / `review-input.md` | 先红后绿（或等价复现证据）+ 每片 build 通过、test 无新增失败（基线既有失败如实登记）+ 改动范围内 + 逐单元槽位齐全 + `## 代码审查` 闭环 + `replay_gate.py` |
| **VERIFY** | 独立审查、重放测试、界面与交互验收、组装证据、回看原文 | `evidence.md` · `review.md` · `convergence.md` · `backcheck.md` · 现算日志 `current_tests*.txt` / `build*.txt` / `lint*.txt` | 四份产物 + 现算日志全过；改动边界与 `changed.txt` 双向对账；覆盖反推与三重闭合 |
| **DONE** | 交付；可选再用未参与实现的独立 subagent 做一次工作验收（或显式跳过，不阻塞交付） | `.trustee/README.md` 一页总结 + `acceptance.md` 或跳过记录 | `check_acceptance.py`（独立性 / 五小节 / 逐条验收表 / 结论自洽）；`gate VERIFY pass` 收口即进 DONE |

`gate pass` **自己执行**裁决脚本，任一 `exit≠0` 就拒绝登记——它不是「AI 说跑过了」的登记处。测试命令非零但日志里有可解析的失败用例时，日志照样保留，由 `replay_gate` 相对基线裁决：只放过基线既有失败，新增失败一律否决（基线既有失败必须如实登记，不能靠删除/改名/跳过掩盖成「全绿」）。`next` 默认先预检、通过再正式记门禁（命令末尾加 `--dry-run`）：跑同一套裁决，但不写 state、不计连败，修到通过再去掉它正式记。设计单元不单独建 `tasks.md`：任务切片就是设计单元本身（`DS-xx`），`workorders.md` 末尾的「实施顺序」给出会话分组。

**每个设计单元的出口：`## 代码审查`（`gate coder_unit` 前必过）**

![一个设计单元的出口：brief coder → 先红后绿写 IMPLEMENT-<DS>.md → 代码审查者（新上下文，只读代码）写 ### 发现 → 有发现则 Coder 写 ### 处置 并修复、审查者只复核原发现，无发现直接过 → gate coder_unit 结构核查（独立性 / 发现 / 处置 / 复核）](assets/images/diagram-code-review.png)

代码质量门禁判不了，交给新上下文的代码审查者只读代码、不看契约：发现逐条落 `文件:行` 与级别，Coder 逐条处置（P0/P1 不能「不修」），审查者只复核原发现——1 审 + 1 修 + 1 复核，复核出的新问题进 `## 交接`「未决与风险」，不开下一轮。检查表与分级见 `references/roles/code-reviewer.md` 与 `references/VERIFY/verify.md`「审查严重度分级」。

`DONE` 是本轮终点，不是这件事的终点：交付后 AI 还可以用 `loopctl.py evolve "<方向>" --from <产物>:<锚点>` 从已落盘残差选一条开下一轮（回到 SPEC 重跑整条链；原文外的新需求仍走 `amend` 或问你）。口径见 `references/crosscut/methodology.md`「持续演进：每一轮都是下一轮的起点」。

> [!NOTE]
> **不绑定 git**：基线标识与改动清单在 git 仓里用 commit sha / `git diff`；项目用其他版本管理工具（hg / jj / svn …）或完全不使用版本管理时，自动改用 `.trustee/.snapshots/` 的文件快照（`snap-…`，含改动清单与 `verify_evidence --at` 回看源码用的文本副本）。暂存区检查、已推送历史改写检测、历史热点只在 git 仓生效；流程本身不以任何版本管理工具为前提。

---

## 快速开始

### 1. 安装（30 秒）

零第三方依赖，只要 Python ≥ 3.8。

```bash
git clone https://github.com/FranZhou/trustee.git && cd trustee
./install.sh --claude      # 也可 --codex / --workbuddy / --target DIR
export TRUSTEE="$(./install.sh --where)"
```

> [!NOTE]
> 安装器只在本机**唯一命中**某个客户端时自动采用，零个或多个都停下来要你点名——装到没人扫描的目录等于没装。加 `--with-agents --agents-dir <你的项目>` 会往 `AGENTS.md` 写一段入口，命中率最高。支持任何能读 `SKILL.md` 并运行 shell 命令的客户端，其他客户端用 `--target DIR`。

### 2. 一句话启动

一句话包含四个成分：**原文路径 + 范围 + 验收口径 + 禁区**（缺哪个问哪个，不自己编）。

> 把 docs/requirements/renewal.md 按 trustee 跑完，只动 Billing 模块，
> 验收看 pytest -q，不改发票流程。

要求尽量用 `按 trustee 跑` 这类显式说法：skill 的加载不是命令而是检索，没命中不会报错，只会悄悄退化成一次普通编码任务。进入协议后 AI 第一句会自报当前阶段；没自报就是没命中。

展开成命令时只给原文、目标、不做清单与验收，条件表由脚本生成：

```bash
python3 "$TRUSTEE/scripts/control/kickoff.py" --from docs/requirements/renewal.md \
  --goal "付费用户在宽限期内续费后能拿回完整 30 天" \
  --not-do "不动发票流程" \
  --accept "pytest -q 全绿，且新到期日 = 原到期日 + 30 天" \
  --mode single --acceptance no
# → .trustee/CHARTER/{intake,raw}.md + .trustee/CHARTER/charter.md
#   + .trustee/state.json + .trustee/README.md
```

必答只有四项，恰好是代码库里读不出来的：**原文、目标、不做清单、验收口径**。范围边界、约束、已知现状、授权红线由 SURVEY 勘察补——能搜出来的不问人。缺项时 `kickoff.py` exit 1，不往下走：`--from` 会先落一份空条件表，补齐参数重跑即覆盖；`kickoff.py intake.md` 则一个文件都不写。

AI 先问用户两项、不预设推荐：**执行模式**（`--mode multi` 多身份 subagent 各自独立上下文、互相比对并上报 / `--mode single` 单 agent 依次承担全部角色）和 **DONE 后要不要独立验收**（`--acceptance yes|no`）。用户没选或无法问时取保守侧 `single` / `no`。运行中想改说一句（「换成单 agent」「要独立验收」），AI 会重出选择框并用 `loopctl.py mode <single|multi> --acceptance <yes|no>` 重设。

选完再走六步：`kickoff.py` 生成起点 → 念 `.trustee/README.md` 的「我读到了什么」十秒查看（不阻塞，有误可 `amend`/`veto`） → 按 `loopctl.py next` 逐阶段推进、每个阶段记一次 `gate` → 门禁 fail 就归桶自修重跑，同阶段连败或整轮自驱回退到上限才升级 → VERIFY 全过给出收敛结论 → 交付后按启动时的验收选择走（要独立验收：`loopctl.py accept --artifact .trustee/DONE/acceptance.md`；不做：`gate VERIFY pass` 收口时已自动记为跳过）。

**也可以直接驱动状态机**

```bash
python3 "$TRUSTEE/scripts/control/loopctl.py" init membership-renewal   # 在项目根执行
python3 "$TRUSTEE/scripts/control/loopctl.py" next                      # 新会话第一句：我该做什么
python3 "$TRUSTEE/scripts/control/loopctl.py" gate SPEC pass
python3 "$TRUSTEE/scripts/control/loopctl.py" next                      # 门禁过了看下一步
```

`next` 永远告诉你下一步该跑什么、落笔前该先读哪几份，或卡在哪。状态外置在 `state.json`，换会话不必复述历史。

### 3. 看一页

AI 先把 `.trustee/README.md` 的「我读到了什么」念给你确认（十秒），之后你只需要看这一页：现在在哪、哪些决定在等你、交付了什么、目录里每份文件谁读。它随状态自动重写，随时可以重新打开：

```bash
python3 "$TRUSTEE/scripts/control/loopctl.py" view
```

<details>
<summary><b>这一页大概长什么样（示意节选）</b></summary>

```markdown
# TRUSTEE — membership-renewal

> 这页是 state.json 的视图，不要手改。

## 一、现在在哪

| 阶段 | **SURVEY**（CHARTER → SPEC → SURVEY → DESIGN → IMPLEMENT → VERIFY → DONE） |
| 本阶段槽位 | 3/5 已过，待过：`reality-audit.md` · `survey-ledger.md` · `baseline_tests.txt` |
| 连续未通过 | gate fail 0/3 · 记 pass 被拦 0/5 |
| 下一步 | `loopctl.py gate SURVEY pass` |

## 二、我读到了什么

| 项 | 内容 |
|---|---|
| 需求原文 | `docs/requirements/renewal.md`（3,412 字） |
| 目标 | 付费用户在宽限期内续费后能拿回完整 30 天 |
| 验收口径 | pytest -q 全绿，且新到期日 = 原到期日 + 30 天 |
| 不做清单 | 1 条 |

## 三、在等你决定的事项
…
```

</details>

---

## 运行中补充与外部能力

真实需求很少一次说全：用户一开始想不起来要加什么，loop 途中才一句一句补充；也可能想起「有个 MCP / skill / codegraph 可以查这个」。**这两类信息都要当场捕获、识别归类、放对位置**，不靠对话记忆、不攒到最后。

`next` 每次都会把归位入口打出来：

| 意图（改变了什么） | 归位命令 / 落点 | 是否回退 |
|---|---|---|
| **需求**：交付物要多做 / 少做 / 改行为 | `loopctl.py amend "..." --reason "..."` → `change-log.md` | 回到 SPEC |
| **约束**：什么不可协商的规则变了 | `loopctl.py constrain "..." --reason "..."` → `constraints.md`（发 `C-xx`） | 回到 SPEC |
| **项目规范**：以后在这个项目里怎么做事（命令、工具、目录、风格） | `loopctl.py rule "..." --scope commands` → `state.json` + 视图 | 不回退 |
| **外部能力 / 信息源**：可以用某工具 / MCP / 代码索引补上下文 | `loopctl.py source "用户原话" --name X` → `sources.md`（`SRC-xx`，标「用户补充」并留原话） | 不回退 |
| **执行建议**：只改进 loop，不改交付物 | `loopctl.py advice "..." --scope ...` → `feedback.md` | 不回退 |
| **术语 / 取舍 / 边界依据** | 写进 `charter.md` 对应节（术语表 / ADR / 通用边界清单） | 不回退 |

一句跨多类就拆开逐类落位；拿不准用选择题问人；**不静默丢弃，也不擅自归类**。

**外部能力清单（`sources.md`）**：CHARTER 先清点当前会话可用的 skill / MCP / 工具并登记（`kickoff.py` 已铺好三节骨架，原位填）；一个都没有也要显式写「无可用外部能力」——沉默无法区分「没清点」和「没有」。之后 `next` 每阶段点名可用项与取用边界，取用要记 `U-xx`；没有用上就写「未取用：理由」。大仓优先用 codegraph / 符号索引这类能力缩小范围（快照只做基线对账），**外部能力是输入，不是证据**——它不能顶替本轮在仓库上跑出来的证据。

---

## 什么时候会来找你

判据不是「AI 有多不确定」，而是**改错了收不收得回来**。

|  | 可回滚 | 不可回滚 |
|---|---|---|
| **处置** | AI 定默认值直接做，登记一次否决窗口 | `BLOCKED`，停下等人 |
| **典型** | 排序口径、空值归类、字段命名、错误码 | 数据迁移、对外契约、删数据、计费、法务口径 |
| **结果** | 超时自动采纳，交付时逐条列给你 | 不给答复就不动 |

```bash
python3 "$TRUSTEE/scripts/control/loopctl.py" escalate "空 groupIds 怎么归类" --reversible \
  --option "A|视为公共数据" --option "B|视为无权访问"
# → [PENDING] 不阻塞，按 A 继续；窗口内可用 veto Q-01 --choose B 推翻
```

`--reversible` / `--one-way` 必填，没有默认路径：可逆的当不可逆问，人会被打断到不再看；不可逆的当可逆自己定，就没人批准过。推翻默认值会回到提出它的槽位并清掉其下游放行——默认值已被下游用过，旧绿灯不能为新版本背书。

**每次人工回答必须沉淀**：澄清的词 → `charter.md` 术语表；选定方案 → ADR；指出的边界 → 通用边界清单；代码风格 → `loopctl.py rule`。

---

## 产物与目录

产物全在你的项目里，只有一个目录（IMPLEMENT 阶段的产出是代码与测试；出口的 `changed.txt` / `review-input.md` 由 `loopctl` 现算，落在 VERIFY 目录）。本 skill 不改你的 `.gitignore`——`.trustee/` 进不进版本库由你决定：

```
.trustee/
  state.json     # 流程状态（只经 loopctl 改，手改会被封印校验发现）
  README.md      # 给人看：现在在哪、哪些决定在等你、目录里每份文件谁读、什么意思（随状态重写）
  feedback.md    # 执行建议：改 loop 本身，不改交付物（append-only，不进门禁）
  CHARTER/       # 原文、变更账本、章程、约束、命令契约、外部能力清单
  SPEC/          # 三视角理解、消解比对、规格、追溯矩阵、需求自检清单
  SURVEY/        # 现状审计（C-xx 语义字段与 Blast Radius）、候选账本（evidence/ 落检索原始输出）与基线日志
  DESIGN/        # 实施设计 workorders.md + 验收契约 gwt.md
  IMPLEMENT/     # 逐设计单元 IMPLEMENT-<DS>.md（含 ## 交接）
  VERIFY/        # 证据、审查、收敛结论、回看、改动清单、审查输入与当前日志
  DONE/          # 交付后的可选独立验收 acceptance.md
  .snapshots/    # 非 git 项目的基线快照（清单 + 源码副本；不算工件、不进改动清单）
  archive/       # 上一轮整套产物
```

**目录按「阶段 / 产物」一级**：先看阶段，再看槽位表。`.trustee/README.md` 第四节就是**这个目录的说明书**：一张表，每行写清一份文件**谁读**（人 / 机器 / AI）、**哪个阶段**、**现在有没有**、**一句话它到底在讲什么**——还没产出的槽位也占一行，免得后面每多一份文件都是一次意外。

**本轮产物只写 `.trustee/`，零例外。** `AGENTS.md` 是你自己的文件：本 skill 只在 `install.sh --with-agents` 被显式要求时写一段入口标记（`--uninstall` 可撤销），那是安装钩子，不是产物。

**命令靠实测，不靠猜平台名**——同一个语言在不同项目里，参数、scheme、设备名都可能不一样：

```text
1. 问用户三件事：怎么构建 / 测试怎么跑 / 结果怎么看到逐条用例
2. 不答就读 package.json·pyproject.toml·go.mod·Cargo.toml·pom.xml·*.xcodeproj 试出来
3. 写进 .trustee/CHARTER/commands.md 的五槽位（build / test / test-log / lint / coverage）
4. toolchain-probe.py --root . --write   # 契约不存在时建待填模板；填完再 --root . 实测一遍（--write 不代替实测）
```

`test-log` 可留空，退回 `test` 槽位。`replay_gate.py` 认九种日志格式（含 Node.js `node --test` 的 TAP / spec 报告），认不出时明确报错，不静默放行。命令契约读两级：项目 `AGENTS.md` 的 `PROJECT` + 本轮 `.trustee/CHARTER/commands.md` 的 `RUN`；`RUN` 覆盖 `PROJECT` 的槽位必须在「与 PROJECT 的偏离」表登记，否则 CHARTER 不放行。

---

## 三类读者，三套文档

同一件事写给三种读者，内容和展现方式都不同——**一份文档想同时服务三种人，必然对谁都不好**。所以按读者分开写、分开维护：

| 读者 | 文档 | 怎么写 | 怎么消费 |
|---|---|---|---|
| **人** | `README.md` · `CHANGELOG.md` · `.trustee/README.md` | 结论先行，图 + 表 + 可复制命令；细节折叠在「点开看」里，不要求先懂术语 | 几分钟扫读；`.trustee/README.md` 随状态自动重写，随时打开 |
| **AI** | `SKILL.md` · `references/`（每阶段一页**操作卡**必读，完整方法按需） | 命令式规则、显式触发条件与判据、每条指向唯一权威，不抄第二份 | 开工前读方法论，之后 `next` 点名哪篇读哪篇，不通读 |
| **机器** | `references/DOC-MAP.md` · `references/ARTIFACT-MAP.md` · `assets/` 模板 · `scripts/paths.py` | 固定表格、固定锚点、ID 引用，由脚本生成或解析 | `check_release.py` / `check_*.py` 逐行比对，手改一次自检就红 |

**机器看的那套不手改**：`DOC-MAP.md` 与 `ARTIFACT-MAP.md` 分别由 `paths.py --write-doc-map` / `--write-artifact-map` 生成；`assets/` 的模板由具体 `check_*.py` 按固定小节解析。设计依据见 `references/crosscut/document-architecture.md`。

---

## 资料怎么找

```
references/                # 方法正文（AI 读）
  CHARTER/ SPEC/ SURVEY/ DESIGN/ IMPLEMENT/ VERIFY/  # 阶段方法：这一阶段读什么、怎么写才对
  crosscut/                # 跨阶段规则：方法论、槽位/阶段/追溯层关系、五层依据、粒度、归因流程、命名与追溯
  control/                 # 流程控制：状态机、loop、控制器与度量
  roles/                   # 角色卡：每个 subagent 角色一张（11 张）
  meta/                    # 维护方法：供改本 skill 的读者使用
  DOC-MAP.md               # 索引：阶段读什么 / 跨阶段读什么 / 每个文件属于哪一桶
  ARTIFACT-MAP.md          # 索引：槽位 → 读者 / 阶段 / 落点 / 判据 / 必过

assets/                    # 15 个可复制模板（按阶段分目录）+ images/ 静态图 + vale/ 词表规则
scripts/                   # 27 个 .py 判据与工具脚本（加根目录 install.sh 共 28 个脚本）：
  model/slots.py           # 槽位唯一表（33 个槽位）
  paths.py cli.py          # 路径投影与统一入口（根只放这两个）
  CHARTER/ SPEC/ SURVEY/ DESIGN/ VERIFY/  # 判据脚本按阶段分桶，与 references/ 同名
  crosscut/ control/ dev/ meta/  # 粒度判定 / 启动器与状态机 / 自检执行器 / 发布自检
selftest/                  # 门禁自身的回归矩阵（181 个用例集 / 631 条检查）
```

后四个桶不是「分阶段失败的剩余项」：`crosscut/` 管跨阶段规则，`control/` 服务流程本身，`roles/` 服务「谁来执行」，`meta/` 管方法自身。判据只有一条——**这篇文档教人写某一阶段的产物吗？**是就进那一阶段，不是就进四个桶之一。`DONE` 不单设目录：它只有交付后的可选验收一份，文档 / 脚本 / 模板沿用 `VERIFY/` 桶（`VERIFY/acceptance-card.md`、`scripts/VERIFY/check_acceptance.py`、`assets/VERIFY/acceptance.template.md`）。

四种问法，四条路径：

| 我在想什么 | 打开 |
|---|---|
| 这个阶段读什么、写什么、抄哪份模板、落在哪 | `references/DOC-MAP.md` 表 A |
| 某个跨阶段规则什么时候该读 | `references/DOC-MAP.md` 表 B（按触发条件挑，不要通读） |
| **每个文档 / 脚本 / 模板属于哪一桶** | `references/DOC-MAP.md` 表 C（一次登记一行） |
| 某个槽位谁读、归哪个门禁、被判据是什么 | `references/ARTIFACT-MAP.md` |

两张索引同源于 `scripts/model/slots.py` 与 `scripts/paths.py`，`check_release.py` 逐行比对，并核对目录里没有未登记的文件、没有放错桶的文件。所以「新写了一篇没有索引可查到的文档」和「表里写 SPEC、文件却位于 crosscut」都会被抓住。

**判据脚本按阶段分桶**：`scripts/<阶段>/` 与 `references/<阶段>/` 同名，放裁决该阶段槽位的脚本（`IMPLEMENT` 不单设桶——逐单元约束由 `scripts/DESIGN/check_units.py` 与 `loopctl.py` 守）。

**脚本共 28 个，你只手敲四个**：`kickoff.py`（启动）、`loopctl.py`（推进）、`selftest.py`（改完脚本后自检）、`install.sh`（装/卸）。其余 17 个是被 `gate` 自动调用的裁决器（含 `runtests.py`）；剩下 7 个是模型表、库与维护工具（`slots.py` / `paths.py` / `cli.py` / `lexicon.py` / `agents_hook.py` / `check_release.py` / `check_doc_commands.py`）。

---

## 验证

门禁自己也要有回归测试，否则误报和漏报都不会被发现：

```bash
python3 "$TRUSTEE/scripts/dev/selftest.py"
python3 "$TRUSTEE/scripts/meta/check_release.py" --root "$TRUSTEE"   # 发布前：版本与数字跨文件一致
```

```
CASE              CHECK                        WANT  RESULT
golden            check_spec.py spec.md        0     PASS(放行)
gate-formats      replay_gate.py ...           1     PASS(拦截)
--------------------------------------------------------------
631 checks, 0 unexpected
```

正向必须放行、负向必须拦截，**误报与漏报都算失败**。会写文件的用例在临时副本里跑，重复执行结果一致。回归矩阵覆盖 Python / Node.js 工程、非 git 项目、带既有失败测试的工程、多仓（server + app）、1500 文件大仓与多端全链路的完整 `kickoff → DONE`，并做锁定 commit 重跑、日志重放与负向变异。依赖外部工具链的用例（如 `e2e-node` 需要 Node ≥ 18.15）在缺工具时标 SKIP，CI 与维护机用 `--strict-tools` 把 SKIP 当失败。`check_doc_commands.py` 另外核对 README / SKILL / references 里的每条示例命令都真的对得上脚本、子命令与参数（真实 argparse 解析，不靠文档自述）。

---

## 常见问题

<details>
<summary><b>这和我直接让 AI 写代码有什么不同？</b></summary>

直接写也可以很快，但你拿到的通常是「它说做完了」。trustee 多做了三件事：把原文逐句变成可追踪的需求、把「怎么算做对了」提前写成可执行判据、由独立脚本重放测试与对账改动边界。你拿到的是一份能核验的证据，而不是一段自信的总结。
</details>

<details>
<summary><b>能和自动模型路由 / 多模型混用吗？</b></summary>

能。状态外置在 `.trustee/state.json`，门禁是确定性脚本，换模型或压缩上下文后从 `loopctl next` 重入并重读当前阶段操作卡即可；审查/验证由独立上下文甚至另一个模型执行反而更符合独立性要求。启动时选 `--mode multi` 就把每个角色放在独立 subagent 身份里执行（互不可见输入、互相交叉比对，发现问题上报）；选 `--mode single` 时同一个 agent 依次承担全部角色，独立性如实写降级。注意两点：门禁查的是格式、覆盖与可回译事实，浅的语义问题要靠强模型与人工把关——DESIGN / VERIFY / 审查尽量固定强模型，机械修正可交给轻量模型；若路由会按请求切换模型，每个阶段都从 `next` 重新进入，不假设新模型记得上一轮推理。
</details>

<details>
<summary><b>必须用 git 吗？我用 hg / jj / svn 甚至不用版本管理行不行？</b></summary>

行。git 仓用 commit 与 `git diff`；其他项目自动建 `.trustee/.snapshots/` 文件快照做基线，改动清单、双向对账、`--at` 回看源码照常工作；只有暂存区与历史改写检测这类 git 专属检查在 git 仓生效。详见 `references/control/loop-controller.md`「版本管理红线」。
</details>

<details>
<summary><b>每个小改动都要走完七阶段吗？太重了吧？</b></summary>

是的，**重型 skill，没有降级路径**（见上文「适不适合用」）。简单需求直接交给 agent；决定用之后，门禁是本地 Python 脚本、单步几十到几百毫秒，重的是把边界和验收想清楚的那部分，也正是在大任务里省掉返工的那部分。
</details>

---

## 贡献

改动走仓库自己的门禁：先改规格，再改脚本，最后跑 `selftest.py` 与 `check_release.py`。

四份文档分工不重叠：`README.md` 讲它是什么、怎么用；`SKILL.md` 讲执行协议与原则；`references/` 是规格正文；`CHANGELOG.md` 只写给**从旧版本升上来的人**——为什么改、要动什么、怎么确认改对了。设计推导属于 `references/`，写两处必然有一处不同步。

---

## License

MIT · 如果这套协议帮你少返工了一次，点个 Star 让更多人看到它。

---
name: trustee
version: 3.1.0
description: 用户要把一整件事交给 AI 做完时用它接管：按需求文档实现完整功能、一次交付不来回返工、能证明真的做完了。流程由槽位组织、需求按五层追溯（RQ → RS → DS → AC → EV）逐层消灭不确定性，代码现状为第二只读锚（基线快照、Blast Radius、Regression Invariant），脚本门禁裁决覆盖、证据强度与层位错配。核心信条：AI 说"做完了"是陈述不是证据。状态外置 .trustee/state.json，门禁 pass 才推进，同阶段连败到上限强制升级。一句话启动：给原文 + 范围/验收/禁区，自动填表、逐阶段过门禁，只在意图冲突、不可逆取舍、连败超限或越红线时问人。也用于需求漂移、自我验证、幻觉复用、反复返工。触发说法：按 trustee 跑 / 交给 trustee / 照 trustee 来 / 走整套流程。
agent_created: true
user-invocable: true
argument-hint: "[需求原文路径 / 一句话目标；也可直接说“按 trustee 跑”]"
---

# trustee

受托人只欠两样东西：**把事办成**、**向你交账**。其余都是手段。

它改造「需求 → spec → AI 写代码 → 人工 review → 临时修补」这条不断漏损的链路。定位上站在 SDD 之上：继承「先规格后代码、意图沿追溯层传递」的骨架，补上完成判据的机器裁决、代码现状锚与独立复核。两条信条：

1. **AI 说"做完了"是陈述，不是证据。** 只有能被机器回译、重放、反证的东西才算数。
2. **AI 现场要自己发明的东西越多，幻觉越多。** 五条追溯层的槽位产物写到下游不必再决定的深度。

**追溯按五层**：L0 干系人需求 `RQ-` → L1 需求规格 `RS-` → L2 实施设计 `DS-` → L3 验收契约 `AC-`/`REG-` → L4 实现证据 `EV-`。这五层是**需求链的语义标签**（不是阶段、不是目录、不是返工目标）；下游条目挂 parent ID 并标 `[解释]`/`[补充]`/`[新增]`，`[新增]` 先回写上游槽位。分层理由见 `references/crosscut/layer-model.md`（只在争边界时读）。

**流程按槽位组织**：`scripts/model/slots.py`（33 个槽位）是唯一对象表——每个槽位声明产物、读者、阶段、判据、模板与是否带 `## 交接`；产物落 `.trustee/<阶段>/<产物>`。阶段只是槽位的分组（由槽位状态派生：第一个仍有必过槽位未通过的阶段就是当前阶段，不单独存），最后一个必过槽位通过即转入下一阶段（没有 `enter`）。**三个词的边界与对照见 `references/crosscut/slots-vs-layers.md`**；槽位总表见 `references/ARTIFACT-MAP.md`。

**速查**

| 现在要做什么 | 看哪节 | 唯一权威 |
|---|---|---|
| 判断该不该接、有没有被命中 | [何时使用与入口](#何时使用与入口) | 本文件 |
| 刚接到一句话启动 | [一句话启动（固定六步）](#一句话启动固定六步) | 本文件；人读版 `references/control/one-shot.md` |
| 推进阶段、查产物、门禁失败 | [状态机与门禁](#状态机与门禁) | `references/DOC-MAP.md` 表 A + `loopctl.py next` |
| 多身份 subagent 分工 / 改单 agent 模式 / 交付后再验收 | [执行模式与交付后的可选验收](#执行模式与交付后的可选验收) | `references/control/state-machine.md`「执行模式」 + `references/VERIFY/acceptance-card.md` |
| 派 subagent 干某个角色 / 角色职责与输入边界 | [角色卡与派单](#角色卡与派单) | 唯一权威 `references/roles/`（11 张角色卡） |
| 用户要改模式 / 重设独立验收（「换个模式」「改单 agent」「重新选」） | [用户要改模式或验收选择](#用户要改模式或验收选择) | 本文件 |
| 用户中途补充任何信息（需求 / 约束 / 规范 / 外部能力 / 建议 / 依据） | [运行中补充的话](#运行中补充的话先识别归类再当场归位) | 本文件 + `references/control/loop-controller.md` |
| 连败、升级、无人值守边界 | [自动收敛与异常升级](#自动收敛与异常升级) | `references/control/loop-controller.md` 与 `references/control/autonomous-loop.md` |
| 找方法文档、脚本、模板 | [文档与脚本导航](#文档与脚本导航) | `references/DOC-MAP.md` 与 `references/ARTIFACT-MAP.md` |

## 核心原则

完整方法论（推导链、软件工程判据、风险优先、自主决策与升级边界、完成与失败判据、反模式）见 `references/crosscut/methodology.md`——**开工前先对齐这一篇**。下面十条是底线；门禁、词表与阈值只是它们的近似检查，不是目标函数，不得为通过检查而堆砌关键词、删除步骤、篡改数字或填写占位符。

1. **规格是唯一事实来源，且必须可验证。** 不可验证等于没有规格；变更先改规格，再改代码。
2. **写的人与验的人必须分离。** 执行模式由用户启动时选定、不预设推荐（见「执行模式」）；产物头部写独立性声明（`独立 — 载体：…` / `降级 — 原因：…`），脚本只核格式，分级矩阵见 `references/control/state-machine.md`「独立性声明（两级）」。派单按角色卡、不得口头改写；验证只看规格与 diff，不看作者推理。
3. **返工必须归桶回流，不许在对话里临时修补。** 同类错误回到它该去的阶段与槽位，只犯一次（见 `references/VERIFY/rework-routing.md`）。
4. **完成度必须可反推，分母不能由自己写。** 覆盖率与兑现率的分母只来自原文句子（条款账本，脚本从 `raw.md` 切句）与上游追溯节点（`RQ→RS→DS→AC`），不来自 AI 刚写的表。Task Flow（`TF-xx`）、交付面控件清单与 Flow Views 是**需求发现锚点**：不进分母，但每行必须写 `- 来源：`（原文逐字命中 / 现有清单位置 / 推导依据）。四视角（UJM/TF/UF/SF）定义与引用规则见 `references/SPEC/spec-card.md`。
5. **验证左移，人工只在异常时介入。** 默认自动放行，仅机制检测出的异常升级；人的成本随需求积累单调下降。
6. **loop 不得用自己的输出当验证基准。** 理解须经三视角交叉比对，审查须换没有实现者推理的上下文，交付前须拿 `raw.md` 回看一遍。
7. **每条追溯层都是上一条的解释与补充。** 新增必须先回写上游槽位，禁止静默扩大需求。
8. **完成必须三重闭合：需求 + 行为 + 现状，并做目标复核。** 覆盖缺口为零不够，还要证明没有重复实现、没有破坏既有功能（绕开边界直连、只加不删、无声明新依赖由独立审查落 P0/P1 或残余风险）：SURVEY 圈 `## 勘察范围`、出 `## 现有能力地图`与 `## 需求现状盘查`、`C-xx` 与 Blast Radius，新增项独立反证，每个 DS 有 `复用检查`；交付前对照 charter 的 goal 写 `- 目标复核：成立/部分成立/不成立 — <证据锚点>`（非成立写处理去向）。细目见 `references/SURVEY/survey-card.md` 与 `references/VERIFY/verify-card.md`。
9. **文档声称的事实必须回译核对，不能只验格式。** 「命中 3 处」「基线 128 passed」都要能被机器核对。
10. **提案权与批准权分离。** AI 可起草修复与回写文档，但写回契约/长期记忆前必须由独立重放闸门裁决。受保护契约（测试与期望、测试发现规则、验证命令、CI 配置、边界/lint 规则文件）不得为通过检查而改弱；确需变更先停下问人（越授权红线）。

## 何时使用与入口

- **适合**：有需求原文、验收能跑的功能/重构/迁移；跨会话推进；需要可复核证据；反复澄清或反复返工。
- **不适用**：改文案、调颜色、解释代码、一次性原型等无需验收的琐碎改动——直接用 AI 做，不要走本流程。

「一句话启动」只在 skill 先被加载后才成立。三条路任一条都能走通：

| 路 | 怎么触发 | 可靠性 |
|---|---|---|
| 显式点名 | `按 trustee 跑` / `/trustee <需求>` | 最高：名字直接命中 `name` |
| 常驻契约 | 项目 `AGENTS.md` 有入口段（`install.sh --with-agents` 注入） | 高：不依赖语义检索 |
| 场景命中 | 「按 docs/req.md 把这个功能做完，验收看 pytest」 | 中：靠 description 撞上 |

**命中不了不会报错，只会静默降级成普通编码任务**——没有门禁、证据与交账，却看起来在工作。这是最需要防的失败模式。三条硬约定：

1. **加载即自报**：进入协议后第一句说明「我正在按 trustee 协议执行，当前在 X 阶段」。
2. **不强行命中**：改一行、答一个问题、跑一次测试时不要机械套用本协议。
3. **降级路径必须写给人**：`读 <技能根>/SKILL.md，按其中「一句话启动」执行：需求文档 docs/req.md，只改 Billing，验收 pytest -q，不改发票。` 技能根用 `install.sh --where` 查。

## 一句话启动（固定六步）

人不需要读任何一篇文档，只要说一句话——四个成分：**原文路径 + 范围 + 验收口径 + 禁区**（缺哪个问哪个，不自己编）：

```
把 docs/requirements/renewal.md 按 trustee 跑完，只动 Billing 模块，
验收看 pytest -q，不改发票流程。
```

触发说法：`按 trustee 跑` / `交给 trustee` / `照 trustee 来` / `走整套流程`。三种入口最终都落到同一个状态机。

**启动第 0 步：先问用户两项，不预设默认**（用当前平台的选择题工具，如 `AskUserQuestion`；没有就用编号选项文本）。两题都问完、用户选完才开始下一步：

| 问题 | 选项 | 不预设推荐；用户没选 / 无法问时 |
|---|---|---|
| 执行模式？ | `multi` 多身份 subagent（各角色独立上下文、互相比对上报） / `single` 单 agent（依次承担全部角色） | `single` |
| DONE 后要不要让未参与实现的独立 subagent 再做一次工作验收？ | `yes` 要（交付后产出 `acceptance.md` 并登记） / `no` 不做（交付后记为跳过） | `no` |

把用户的选择原样带入 `--mode` 与 `--acceptance`；中途用户要改就按「[用户要改模式或验收选择](#用户要改模式或验收选择)」重出选择框。

选完再走固定六步：

1. `kickoff.py --from <原文> --goal ... --not-do ... --accept ... --mode <single|multi> --acceptance <yes|no>`——条件表由脚本生成，**不要手工复制模板**。`--mode` / `--acceptance` 取自第 0 步用户的选择（未问人就省略会被记为保守侧 `single` / `no`，等于替用户做了决定）。
2. 缺项则 exit 1，只列真缺的；齐备则生成 `charter.md` + `raw.md` + `intake.md`，并渲染 `.trustee/README.md`。
3. 把 `.trustee/README.md` 的「我读到了什么」念给人（约十秒）；这是通知与否决窗口，不是签字门禁——有误随时 `amend` / `veto`，不回复就按当前条件表继续。
4. 按 `loopctl.py next` 逐阶段推进；每阶段记一次 `gate`——**门禁自己跑裁决脚本**，不需要先手跑一遍再报告。
5. 门禁 fail → 归桶 → 自修 → 重跑；同阶段连败到上限才升级。
6. VERIFY 全过 → 给出收敛结论：`.trustee/README.md` 那一页 + 一句话说清交付了什么、哪里没做到。`gate VERIFY pass` 收口即进 DONE；交付后的可选验收按第 0 步的选择走（见「执行模式与交付后的可选验收」）。

**必答项只有四个**：需求原文、目标、不做清单、验收口径——恰好是代码库里读不出来的东西。其余四项（范围边界 / 约束 / 已知现状 / 授权红线）由 SURVEY 勘察推默认值。参数全表见 `kickoff.py --help` 与 `references/control/one-shot.md`。

**补充是零散、逐步来的。** CHARTER 先清点可用的 skill / MCP / 工具填 `sources.md`（`kickoff.py` 已铺三节骨架；没有就写「无可用外部能力」）；任何阶段听到一句「可以用 X 查 Y」或新需求 / 约束 / 规范 / 依据，都当场归类落盘（见「运行中补充的话」）。

**人只会被问四类**：意图冲突、不可逆取舍、连败超限、越授权红线。没有第五类——归不进这四类的，本来就是 AI 该自己定的。

## 状态机与门禁

```
CHARTER → SPEC → SURVEY → DESIGN → IMPLEMENT → VERIFY → DONE
```

阶段不存状态：`current_stage` = 第一个仍有必过槽位未通过的阶段；最后一个必过槽位 pass 即转入下一阶段。每阶段产出 → 独立自检 → 归桶 → 就地修复 → 重跑。`gate <槽位|阶段> pass|fail` 自己执行对应裁决脚本：`gate SPEC pass` 一次裁决该阶段全部待过必过槽位，`gate <槽位>` 只记该槽位；**没有 `--artifact`（槽位即产物）**。**拿不准就先预检**：同一条命令加 `--dry-run`——跑同一套裁决，但不写 state、不计连败、不落 `changed.txt` / `review-input.md`，修到通过再正式记。

**可选槽位的 `optional` 标来源**：`None` 必过；`advisory` 无裁决器的辅助自检（`requirements-checklist.md`）；`event` 事件触发才产出（`change-log.md` / `constraints.md` / `impact.md` / `changed.txt` / `review-input.md`）；`policy` 由策略或命令契约决定（`acceptance.md` 看 `policy.acceptance`，build/lint 日志看 `commands.md` 是否配置）。可选项不参与阶段完成判定。

**返工目标由阶段表派生**：`rework <槽位|阶段>` 只能落到 `STAGE_TABLE` 中 `reworkable` 的阶段（`SPEC / SURVEY / DESIGN / IMPLEMENT`；槽位目标按其 `stage` 派生）；`CHARTER` 是立项锚不可回退、`VERIFY` 是终点前复核、`DONE` 是本轮终点（之后可用 `evolve` 开下一轮）。「上一阶段」按阶段序取前一阶段（`paths.back_to`）。

**持续演进（轮间，不是一次到位）**：一轮 = 一个可验收增量，轮内门禁不放松；不要求一轮出最终结论——已看见的改进落进 `另一轮` 切片 / 残余风险 / P2 / 目标复核处理去向。交付后 `loopctl.py evolve "<方向>" --from <产物>:<锚点>` 从这些已落盘残差里选一条开下一轮、回 SPEC 重跑，`--from` 锚点须在产物里找得到；每轮至少让一个可观察维度确实变好，只改写法不算，候选清空就停。原文之外的新需求不是演进（走 `amend` 或问人）。口径见 `references/crosscut/methodology.md`「持续演进：每一轮都是下一轮的起点」。

| 阶段 | 产出槽位（落 `.trustee/<阶段>/`） | 门禁判什么 |
|---|---|---|
| **CHARTER** | `raw.md` · `intake.md` · `charter.md` · `change-log.md` · `constraints.md` · `commands.md` · `sources.md` · `impact.md` | 原文指纹、五槽位命令实测、外部能力登记、多来源与冲突裁决 |
| **SPEC** | `SPEC-perspective-{a,b,c}.md` · `perspective-merge.md` · `spec.md` · `traceability.md` · `requirements-checklist.md`（advisory） | 三视角消解、链路三表、RS 归属、Flow Views、条款覆盖缺口为零、转译保真 |
| **SURVEY** | `reality-audit.md` · `survey-ledger.md` · 逐仓日志 `baseline_tests*.txt` / `build-baseline*.txt` / `lint-baseline*.txt` | 勘察范围 / 能力地图 / 需求现状盘查 / 现状语义 / 行为证据 / 意图 / 活跃性、事实回译、候选账本对账 |
| **DESIGN** | `workorders.md`（`DS-`）· `gwt.md`（`AC-` / `REG-`） | 设计单元粒度、验收契约与失败样例、`复用检查`；收口钉 `implement_base` |
| **IMPLEMENT** | 逐设计单元 `IMPLEMENT-<DS>.md`（含 `## 代码审查` 节与 `## 交接` 四节）· 代码 + 测试 · 现算 `changed.txt` / `review-input.md` | 改动对账与暂存区、逐单元槽位齐全、`## 代码审查` 结构（独立性/发现/处置/复核）、`replay_gate` 相对基线无新增失败 |
| **VERIFY** | `evidence.md` · `review.md` · `convergence.md` · `backcheck.md` · 现算日志 `current_tests.txt` / `build.txt` / `lint.txt` | 各槽位校验器 + 重放闸门、覆盖反推、双向对账 |
| **DONE**（可选） | `acceptance.md`（或自动 / 显式跳过） | `check_acceptance.py`：独立性 / 五小节 / 逐条验收表 / 结论自洽——不阻塞交付 |

**槽位内容要求与每道门实际跑的脚本不在本文复述**：模板与判据见 `references/DOC-MAP.md` 表 A；门禁与路径绑定以 `references/control/loop-controller.md`「与门禁脚本的绑定」为准。门禁出口代号 `G1` = SPEC、`G2` = DESIGN、`G3` = VERIFY（不是追溯层）。**人不签字**，只在视图上否决默认值或回答升级问题。`spec.md` 只写需求规格、不写方案；`workorders.md` 定怎么拆/怎么做，`gwt.md` 定怎么证明/失败样例——跳过 DESIGN 直接实现必然遗漏。

## 执行模式与交付后的可选验收

**执行模式**（`policy.mode`，封印字段）与 **DONE 后独立验收选择**（`policy.acceptance`，封印字段）都在**启动时由用户选定，不预设推荐**；`loopctl.py mode` 可查看 / 重设，`kickoff.py` / `init` 用 `--mode` 与 `--acceptance` 记录。未明确选择（或无法问用户）取保守侧 `single` / `no`。

| 模式 | 谁承担角色 | 独立性声明 | 什么时候用 |
|---|---|---|---|
| `multi` | 每个角色一个独立 subagent 身份（Perspective Writer ×3 互不可见；Surveyor / 独立挑战者 / Designer / Coder / Reviewer / Verifier / 回看者各自上下文） | `独立 — 载体：<subagent 身份>`；写降级或缺声明在 `status` / `next` / `view` 标「独立性未保证」 | 用户选择：不同身份互相交叉比对，发现的问题写进本角色产物或 `escalate` 上报 |
| `single` | 同一个 agent 依次承担全部角色 | `降级 — 原因：单 agent 模式`（如实记录，不告警）；声明独立会因与模式不符被标出 | 保守侧：用户没选或不想多花 agent |

**交付后的可选验收**（启动时选定 `--acceptance`）：选 `yes` → `gate VERIFY pass` 后由未参与实现的独立 subagent 按 `references/VERIFY/acceptance-card.md` 产出 `.trustee/DONE/acceptance.md`，再 `loopctl.py accept --artifact .trustee/DONE/acceptance.md`（`check_acceptance.py` 裁决，结论与 artifact+sha 记进 `slots["acceptance.md"]`）；选 `no`（或未选）→ 收口时记为跳过（`slots["acceptance.md"].result=skipped`），仍可随时补做。结论 `不通过` 时按提示 `loopctl.py rework <SPEC|SURVEY|DESIGN|IMPLEMENT> --reason '<根因>'` 回到回退回合（返工作废目标及下游放行并作废旧验收记录）。不阻塞交付。

## 角色卡与派单

每个 subagent 角色有一张角色卡（`references/roles/`，11 张；索引见 `references/DOC-MAP.md` 表 B，`next` 在每个阶段头部打印本阶段卡路径）。**角色卡是角色职责的唯一权威**：固定八节——唯一职责 / 三条最容易犯的错 / 必读输入 / 禁读输入（独立性）/ 工具权限 / 作业程序 / 输出契约 / 完成判据与上报出口。卡与 `loopctl.MODE_ROLES`、`paths.ROLE_CARDS` 由 `check_release.py` 三方对拍，少卡 / 缺节 / 角色名漂移都会红。

| 阶段 | 角色 | 角色卡 | 建议模型档位 |
|---|---|---|---|
| SPEC | Perspective Writer（三视角） | `references/roles/perspective-writer.md` | 标准 |
| SPEC | Spec Writer | `references/roles/spec-writer.md` | 高推理 |
| SURVEY | Surveyor | `references/roles/surveyor.md` | 标准 |
| SURVEY | 独立挑战者 | `references/roles/challenger.md` | 高推理 |
| DESIGN | Designer | `references/roles/designer.md` | 高推理 |
| IMPLEMENT | Coder | `references/roles/coder.md` | 标准 |
| IMPLEMENT | 代码审查者 | `references/roles/code-reviewer.md` | 高推理 |
| VERIFY | Reviewer | `references/roles/reviewer.md` | 高推理 |
| VERIFY | Verifier | `references/roles/verifier.md` | 标准 |
| VERIFY | 回看者 | `references/roles/backchecker.md` | 标准 |
| DONE | 独立验收者 | `references/roles/acceptor.md` | 高推理 |

**派单固定五段 brief（两模式同一规则）**，不许用一句「你是资深审核」代替卡：角色卡（先读 `references/roles/<角色>.md`，不得口头改写职责）→ 本次目标（阶段 / 单元 `DS-xx`）→ 输入与禁读清单 → 产物与契约（落点、模板、校验器）→ 完成判据与上报出口。`loopctl.py brief <角色键> [--unit DS-xx]` 直接生成，**不手写 brief**；角色键：`perspective-a/b/c`、`spec-writer`、`surveyor`、`challenger`、`designer`、`coder`、`code-reviewer`、`reviewer`、`verifier`、`backchecker`、`acceptor`。它同时卡顺序：阶段不符、`BLOCKED`、前置槽位未产出合规产物时拒绝；`coder --unit` 必填，拒已完成单元与依赖未完成单元，并把当前单元记进 `slots["IMPLEMENT-<DS>.md"].units`。`code-reviewer --unit` 以 Coder 已写完的单元记录为前置、闭环后拒派；`coder --unit DS-xx --fix` 用于按 `## 代码审查` 的发现返修未放行单元。

**单元代码审查（IMPLEMENT 出口，gate 前必过）**：独立上下文的代码审查者只审本单元 diff（只读代码、不看契约），发现写进 `IMPLEMENT-<DS>.md` 的 `## 代码审查` 节；Coder 写 `### 处置`（P0/P1 不能「不修」），审查者只复核原发现。格式、检查表与预算见 `references/roles/code-reviewer.md`；`single` 模式下这一步只是同一 agent 按卡自查（独立性写降级）。

**交接（角色之间的信息通道）**：带 `handoff=True` 的槽位，交回前在**产物末尾**写 `## 交接` 四节（产出与落点 / 关键发现 / 未决与风险 / 对下游的约束；三视角以 `## 理解条目` 作交接体；Coder 每 `DS-xx` 一份 `IMPLEMENT-<DS>.md`）——没有单独的 `handoff/` 目录。`gate` 核本阶段交接齐全（`acceptance.md` 由 `accept` 核）；下游 brief 带出上游槽位并逐条承接，不认对话转述。两模式同一规则，`mode` 只决定谁承担角色与独立性声明怎么写。

专业性不靠人设，靠**角色边界 + 最小工具权限 + 可校验产物**：平台 subagent 定义按卡的「工具权限」「建议模型档位」映射（不支持指定模型时忽略档位）。`single` 下同一 agent 依次按本阶段角色卡执行并如实写降级声明；主 Agent 不派卡，职责见 `references/control/state-machine.md`「角色划分」。

## 用户要改模式或验收选择

用户在 loop 中表达想改工作方式时——命中任意一句即触发，不按「是否明确说『模式』二字」卡死：词面（`换/改/切模式`、`改成单 agent` / `用 subagent 跑`、`重新选` / `重设 trustee`、`要不要独立验收改一下` / `关掉验收`）或语义（对成本有顾虑，如「太费 agent」；对独立性有要求，如「要独立验收」；且上下文在说 trustee 这一轮怎么跑）。

命中后**停下手上的推进**（不 `gate`、不推进、不写代码），用与启动第 0 步同一个选择框把两项重新问一遍（当前值标出但不预设推荐），再把结果记进 state：

```bash
python3 "$TRUSTEE/scripts/control/loopctl.py" mode <single|multi> --acceptance <yes|no> --note "用户切换：<原话>"
# 只改一项就只传那一项：loopctl.py mode --acceptance yes / loopctl.py mode single
```

改完不重跑已过的门禁、不清已有产物（模式只影响此后独立性声明怎么判与 DONE 的验收走法；`policy.acceptance` 只影响 DONE 之后的行为）。匹配不上但像是在说 trustee 设置时，也重出选择框确认，不静默忽略。确认后按 `loopctl.py next` 继续。

## 运行中补充的话（先识别归类，再当场归位）

用户在 loop 中补的话随机零散，一句「对了…」「顺便…」里可能夹着需求、约束、规范、外部能力、建议或依据。**按它「改变了什么」判定类别，不靠语气或关键词**：听到一句就归类落盘一句，不攒到会话结束；拿不准就问人（不静默丢弃、不擅自归类）；一句跨多类就拆开分别落位。

| 意图（改变了什么） | 判定问题 | 归位（立即执行） | 是否回退 |
|---|---|---|---|
| 需求 | 交付物要多做 / 少做 / 改行为？ | `loopctl.py amend "..." --reason "..."` → `change-log.md` | 回到 SPEC |
| 约束 | 什么不可协商的规则变了？（含当次红线、做法要求） | `loopctl.py constrain "..." --reason "..."` → `constraints.md`（发 `C-xx`） | 回到 SPEC |
| 项目规范 | 以后在这个项目里怎么做事？（命令、工具、目录、风格） | `loopctl.py rule "..." --scope commands` → `state.json` + 视图 | 不回退 |
| 外部能力 / 信息源 | 有个工具 / skill / MCP / codegraph / 文档 / 接口能补上下文或信息？ | `loopctl.py source "可以用 codegraph 查调用链" --name codegraph --type tool` → `sources.md`（`SRC-xx`、标「用户补充」+ 原话；缺省填类型与边界） | 不回退 |
| 执行建议 | 这次 loop 怎么做得更好？不改交付物与约束 | `loopctl.py advice "..." --scope ...` → `feedback.md` | 不回退 |
| 术语 / 取舍 / 边界依据 | 只是解释一个词、一条决定或一条边界的理由？ | 写进 `charter.md` 对应节（术语表 / 架构决策（ADR）/ 通用边界清单）；纯口头解释不影响交付物就口头确认，不强行归档 | 不回退 |

**只要改变了交付物范围，必须先 `amend`**——没跑就继续写代码，等于这个需求在系统里从未存在；只提到可用工具/信息源就当场 `source` 登记（补细节或改可用性用 `--id SRC-xx` 更新原项），不要当需求或约束。**长期约定**（「以后都用 X」）走 `rule --scope ...`，只对这次 loop 的改进建议走 `advice`；拿不准是「约束」还是「规范」时问一句，不要默认忽略。

## 自动收敛与异常升级

每个阶段内部跑受限循环，计数是「连续」失败（门禁 pass 即清零）：可自动修的（模糊词、缺边界、缺 GWT、覆盖缺口、格式、测试失败）进循环，需决策的（意图冲突、不可逆取舍、新架构决策、越红线）直接升级。**整轮也有止损**：上次人工介入后 AI 自驱回退累计达 6 次（`MAX_REWORKS`）即转 `BLOCKED`，按「未完成交付」失败面收尾（卡在哪个阶段、未过的验收项、已试次数与下一步选项），不写完成、不进 DONE；人工回答后预算重计。上限与判定见 `references/control/loop-controller.md` 与 `references/control/autonomous-loop.md`。

**升级请求必须是选择题**：失败条目 + 已尝试修复 + 根因假设 + 2–3 个选项及代价 + 推荐项。**每次人工回答后必须沉淀**：澄清的词 → `charter.md`「术语表」节；选定方案 → `charter.md`「架构决策（ADR）」节；指出的边界 → `charter.md`「通用边界清单」节；代码风格 → `loopctl.py rule`。格式见 `references/CHARTER/agents-contract.md`。

## 持久化 loop：让状态活过上下文

状态外置在 `.trustee/state.json`，新会话从 `loopctl.py status` / `next` 接上，不靠对话记忆。日常最常用四条：`kickoff.py`（或 `init <feature>`）→ `next` → `brief <角色键> [--unit DS-xx]` → `gate <槽位|阶段> pass`；全量命令：`init` / `mode` / `brief` / `status` / `next` / `view` / `gate` / `accept` / `escalate` / `veto` / `confirm` / `answer` / `amend` / `rule` / `constrain` / `advice` / `source` / `rework` / `evolve` / `archive` / `reset`。

`$TRUSTEE` 指技能根（`TRUSTEE=$(install.sh --where)`），**不要写成 `scripts/control/loopctl.py`**（cwd 是你的项目）。`escalate` 必须表态 `--reversible` 或 `--one-way`。失败预算（同阶段连续 fail 3 次 / 记 pass 被拦 5 次 / 整轮自驱回退 6 次）、状态封印与命令语义见 `references/control/loop-controller.md`；`status` / `view` 固定露出四个度量数（门禁次数 · 一次通过阶段数 · 升级次数 · 回退分布）与独立性状态。

## 产物与边界

**本轮产出的文档只落 `.trustee/`，零例外。** 根下只有 `state.json` / `README.md` / `feedback.md` / `archive/` / `.snapshots/` / 阶段目录；工件按 `<阶段>/<产物>` 一级命名，`.trustee/README.md` 是 `state.json` 的人视图（每次状态变更自动重写）；角色交接写进产物末尾的 `## 交接`。完整槽位表、读者与判据见 `references/ARTIFACT-MAP.md` 与 `references/crosscut/document-architecture.md`。

- `AGENTS.md` 由**项目自己**维护：本 skill 只在 `install.sh --with-agents` 时写一段 `trustee:begin/end` 入口标记（安装钩子，不是产物）。
- 命令契约读两级：项目 `AGENTS.md` 的 `PROJECT` + 本轮 `.trustee/CHARTER/commands.md` 的 `RUN`；`RUN` 覆盖 `PROJECT` 的槽位必须在「与 PROJECT 的偏离」表登记，否则 CHARTER 不放行。命令按「用户写/说 → 口述转写 → 探索试通」三条来源降级；`test` 是唯一必填槽位（详见 `references/CHARTER/command-contract.md`）。
- 状态、门禁与路径只由 `loopctl.py` / `scripts/paths.py` 管；手改 `state.json` 会被封印校验发现并拒绝推进。
- **版本管理红线**：技能不绑定 git——hg / jj / svn 或不用版本管理也能走完（基线改用 `.trustee/.snapshots/` 的 `snap-…` 快照）。写历史是唯一回滚不了的动作：`add`/`commit`/`status`/`diff`/`log` 可自行做；`push`、`reset --hard`、`checkout --`、删分支、装 hook 要问；`push --force`、rebase / amend 已推送提交不做。越线须用户明确同意并写下 `loopctl.py rule "允许改写已推送历史：<原因>" --scope git`。
- 拿到需求先给每条 RS 打维度标签：`D-VISUAL` / `D-DATA` / `D-DOMAIN` / `D-INTERFACE` / `D-INTERACTION`；横切标签 `X-INTERFACE` 要兼容 AC 与 `REG-xx`，`X-NFR` 要质量属性场景。维度表与边界裁决见 `references/SPEC/change-dimensions.md`。

## 文档与脚本导航

**47 篇文档里没有「通读」这件事**：开工前对齐 `references/crosscut/methodology.md`；此后一次会话只读本阶段操作卡（`SPEC/spec-card.md` / `SURVEY/survey-card.md` / `DESIGN/design-card.md` / `VERIFY/verify-card.md`；IMPLEMENT 读 `IMPLEMENT/implement.md`；DONE 后验收读 `VERIFY/acceptance-card.md`），完整方法按需再读（非新功能任务读 `IMPLEMENT/debug-fix.md`）。**本阶段要做完哪几件事不在这里**——`next` 每次打印清单与已沉淀的规矩，那是唯一权威。派单只让承担者读本角色卡。索引见 `references/DOC-MAP.md` 与 `references/ARTIFACT-MAP.md`。

**28 个脚本里你只手敲四个**：`kickoff.py`（启动）、`loopctl.py`（推进）、`selftest.py`（改完脚本后自检）、`install.sh`（装/卸）。其余 17 个是被 `gate` 自动调用的裁决器（含 `runtests.py`）；剩下 7 个是模型表、库与维护工具（`slots.py` / `paths.py` / `cli.py` / `lexicon.py` / `agents_hook.py` / `check_release.py` / `check_doc_commands.py`）。

两个容易误判的地方：日志的来源与内容分开判（`runtests.py` 写 `.meta.json`；单跑 `replay_gate.py` 只比内容、不认来源，要放行走 `gate`）；豁免只能从 REG 来（`--allow-changed` 只能由 `gwt.md` 的 REG 块登记）。其余参数看 `--help`；脚本成功静默、失败才输出。

**Agent = Model + Harness：可靠性靠 harness，不靠等模型变强。** 一个永远返回 0 的门禁比没有门禁更危险。改脚本或模板后必跑 `python3 scripts/dev/selftest.py`（**631 条检查 / 181 个用例集**，正向必须放行、负向必须拦截；误报漏报都算失败；缺工具依赖的用例标 SKIP，CI 与维护机加 `--strict-tools` 把 SKIP 当失败）；改文档后跑 `python3 scripts/meta/check_doc_commands.py --root .`；发布前跑 `python3 scripts/meta/check_release.py --root .`。

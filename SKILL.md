---
name: trustee
version: 3.0.0
description: 用户要把一整件事交给 AI 做完时用它接管：按需求文档实现完整功能、一次交付不来回返工、能证明真的做完了。流程由槽位组织、需求按五层追溯（干系人需求 RQ → 需求规格 RS → 实施设计 DS → 验收契约 AC → 实现证据 EV），逐层消灭一类不确定性，以代码现状为第二只读锚（基线快照、Blast Radius、Regression Invariant），脚本门禁裁决覆盖、证据强度与层位错配。核心信条：AI 说"做完了"是陈述不是证据，结论要能被机器回译、重放、反证。状态外置 .trustee/state.json，门禁 pass 才推进，同阶段连败到上限强制升级。一句话启动：给原文 + 范围/验收/禁区，自动填表、逐阶段过门禁，只在意图冲突、不可逆取舍、连败超限或越红线时问人。也用于需求漂移、自我验证、幻觉复用、反复返工。触发说法：按 trustee 跑 / 交给 trustee / 照 trustee 来 / 走整套流程。
agent_created: true
user-invocable: true
argument-hint: "[需求原文路径 / 一句话目标；也可直接说“按 trustee 跑”]"
---

# trustee

受托人只欠两样东西：**把事办成**、**向你交账**。其余都是手段。

它改造「需求 → spec → AI 写代码 → 人工 review → 临时修补」这条不断漏损的链路。定位上它站在 SDD 之上——继承「先规格后代码、意图沿追溯层传递」的骨架，补的是完成判据的机器裁决、代码现状锚与独立复核（SDD 管把需求说清楚，trustee 管凭什么相信 AI 真做对了）。两条信条：

1. **AI 说"做完了"是陈述，不是证据。** 只有能被机器回译、重放、反证的东西才算数。
2. **AI 现场要自己发明的东西越多，幻觉越多。** 五条追溯层的槽位产物写到下游不必再决定的深度。

**追溯按五层**：L0 干系人需求 `RQ-` → L1 需求规格 `RS-` → L2 实施设计 `DS-` → L3 验收契约 `AC-`/`REG-` → L4 实现证据 `EV-`。这五层是**需求链的语义标签**（不是阶段、不是目录、不是返工目标）；下游条目挂 parent ID 并标 `[解释]`/`[补充]`/`[新增]`，`[新增]` 先回写上游槽位。分层理由见 `references/crosscut/layer-model.md` 与 `references/crosscut/granularity-ladder.md`（只在争边界或写不下去时读）。

**流程按槽位组织**：`scripts/model/slots.py`（33 个槽位）是唯一对象表——每个槽位声明产物、读者、阶段、判据、模板与是否带 `## 交接`；产物落 `.trustee/<阶段>/<产物>`。阶段是槽位的分组（由槽位状态派生：第一个仍有必过槽位未通过的阶段就是当前阶段），不单独存；最后一个必过槽位通过即转入下一阶段（没有 `enter`）。**槽位 / 阶段 / 追溯层三者的边界与对照见 `references/crosscut/slots-vs-layers.md`**；槽位总表见 `references/ARTIFACT-MAP.md`。

**速查**

| 现在要做什么 | 看哪节 | 唯一权威 |
|---|---|---|
| 判断该不该接、有没有被命中 | [何时使用与入口](#何时使用与入口) | 本文件 |
| 刚接到一句话启动 | [一句话启动（固定六步）](#一句话启动固定六步) | 本文件；人读版 `references/control/one-shot.md` |
| 推进阶段、查产物、门禁失败 | [状态机与门禁](#状态机与门禁) | `references/DOC-MAP.md` 表 A + `loopctl.py next` |
| 多身份 subagent 分工 / 改单 agent 模式 / 交付后再验收 | [执行模式与交付后的可选验收](#执行模式与交付后的可选验收) | `references/control/state-machine.md`「执行模式」 + `references/VERIFY/acceptance-card.md` |
| 派 subagent 干某个角色 / 角色职责与输入边界 | [角色卡与派单](#角色卡与派单) | 唯一权威 `references/roles/`（10 张角色卡） |
| 用户要改模式 / 重设独立验收（「换个模式」「改单 agent」「重新选」） | [用户要改模式或验收选择](#用户要改模式或验收选择) | 本文件 |
| 用户中途补充任何信息（需求 / 约束 / 规范 / 外部能力 / 建议 / 依据） | [运行中补充的话](#运行中补充的话) | 本文件 + `references/control/loop-controller.md` |
| 连败、升级、无人值守边界 | [自动收敛与异常升级](#自动收敛与异常升级) | `references/control/loop-controller.md` 与 `references/control/autonomous-loop.md` |
| 找方法文档、脚本、模板 | [文档与脚本导航](#文档与脚本导航) | `references/DOC-MAP.md` 与 `references/ARTIFACT-MAP.md` |

## 核心原则

完整方法论（推导链、风险优先、自主决策与升级边界、完成与失败判据、反模式）见 `references/crosscut/methodology.md`——**开工前先对齐这一篇**。下面十条是底线；门禁、词表与阈值只是它们的近似检查，不是目标函数，不得为通过检查而堆砌关键词、删除步骤、篡改数字或填写占位符。

1. **规格是唯一事实来源，且必须可验证。** 不可验证等于没有规格；变更先改规格，再改代码。
2. **写的人与验的人必须分离。** 各角色由独立上下文承担，执行模式**由用户在启动时选定、不预设推荐**：选 `multi`——各角色由独立 subagent 身份执行，互不可见输入、交叉比对，问题写进本角色产物或 `escalate` 上报；选 `single`（或无法问时的保守侧）——同一个 agent 依次承担全部角色。产物头部写 `- 独立性：独立 — 载体：<subagent/会话/模型标识>` 或 `降级 — 原因：<…>`（`single` 下写 `降级 — 原因：单 agent 模式`）；脚本只核声明格式，`multi` 下降级 / 缺声明会被标「独立性未保证」，`single` 下声明独立因与模式不符被标出——矩阵见 `references/control/state-machine.md`「独立性声明（两级）」。每个 subagent 角色有一张角色卡（`references/roles/`），派单按卡、不得口头改写职责。验证只看规格与 diff，不看作者推理。
3. **返工必须归桶回流，不许在对话里临时修补。** 同类错误回到它该去的阶段与槽位，只犯一次（见 `references/VERIFY/rework-routing.md`）。
4. **完成度必须可反推，分母不能由自己写。** 覆盖率与兑现率的分母只来自原文句子（条款账本，由脚本从 `raw.md` 切句）与上游追溯节点（`RQ→RS→DS→AC`），不来自 AI 刚写的表。Task Flow（`TF-xx`）、交付面控件清单与 Flow Views 是**需求发现锚点**，不进覆盖率分母，但每条流程与控件清单每一行都必须写清 `- 来源：`（`原文 — "<原句>"` 反查 `raw.md` 逐字命中 / `现有 <清单> — <位置>` / `推导 — <依据 + 锚点>`）。Flow Views 四视角：UJM（User Journey Map，角色×阶段×触点×想法/感受×痛点/机会，写明改哪一环并收敛到 TF/RS/BR）、TF（Task Flow，一趟正常走完的 Happy Path，必用）、UF（User Flow，挂回 TF 的合法多路径、条件与回退落点）、SF（Screen Flow，屏/浮层/状态节点与出口）；UJM 每个 TF 必须落进某阶段，UF/SF 至少被一条 AC 引用（`- User Flow：UF-xx` / `- Screen Flow：SF-xx`），不用的视角写清核对过什么；定义与字段见 `references/SPEC/spec-card.md`。
5. **验证左移，人工只在异常时介入。** 默认自动放行，仅机制检测出的异常升级；人的成本随需求积累单调下降。
6. **loop 不得用自己的输出当验证基准。** 理解须经三视角交叉比对，审查须换没有实现者推理的上下文，交付前须拿 `raw.md` 回看一遍。
7. **每条追溯层都是上一条的解释与补充。** 新增必须先回写上游槽位，禁止静默扩大需求。
8. **完成必须三重闭合：需求 + 行为 + 现状，并做目标复核。** 覆盖缺口为零不够，还要证明没有重复实现、没有破坏既有功能：SURVEY 先写 `## 勘察范围`（按 SL 的 `本轮改动` 片；`本轮沿用` 只查接口面，`另一轮` / `不做` 不盘），再写 `## 现有能力地图`、`## 需求现状盘查`（每条 RS 明确 已实现 / 可复用 / 需开发）与 `C-xx` 现状语义；每个新增项由独立挑战者换词反证，每个 DS 有 `复用检查`。交付前回看对照 charter 的 goal 回答「最初要的那个结果现在成立吗」（`- 目标复核：成立/部分成立/不成立 — <证据锚点>`，非成立必须写处理去向）。
9. **文档声称的事实必须回译核对，不能只验格式。** 「命中 3 处」「基线 128 passed」都要能被机器核对。
10. **提案权与批准权分离。** AI 可起草修复与回写文档，但写回契约/长期记忆前必须由独立重放闸门裁决。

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
6. VERIFY 全过 → 给出收敛结论：`.trustee/README.md` 那一页 + 一句话说清交付了什么、哪里没做到。`gate VERIFY pass` 收口即进 DONE；交付后按第 0 步选定的验收选择走：选了 `yes` → 让未参与实现的独立 subagent 按 `references/VERIFY/acceptance-card.md` 产出 `.trustee/DONE/acceptance.md` 后 `loopctl.py accept --artifact .trustee/DONE/acceptance.md`；选了 `no` → 收口时已自动记为跳过（也可 `loopctl.py accept --skip --note '<理由>'`）。启动时没选或运行中改了主意用 `loopctl.py mode --acceptance yes|no`。不阻塞交付。

**必答项只有四个**：需求原文、目标、不做清单、验收口径——恰好是代码库里读不出来的东西。其余四项（范围边界 / 约束 / 已知现状 / 授权红线）由 SURVEY 勘察推默认值。参数全表见 `kickoff.py --help` 与 `references/control/one-shot.md`。

**补充是零散、逐步来的。** CHARTER 先按当前会话自己清点可用的 skill / MCP / 工具填进 `sources.md`（`kickoff.py` 已铺好三节骨架，原位填；没有就写「无可用外部能力」）；用户一开始想不起来、loop 途中才想起也没关系——任何阶段听到一句「可以用 X 查 Y」或新需求 / 约束 / 规范 / 依据，都当场识别归类并落盘（见「运行中补充的话」），不靠对话记忆、不攒到最后。

**人只会被问四类**：意图冲突、不可逆取舍、连败超限、越授权红线。没有第五类——归不进这四类的，本来就是 AI 该自己定的。

## 状态机与门禁

```
CHARTER → SPEC → SURVEY → DESIGN → IMPLEMENT → VERIFY → DONE
```

阶段不存状态：`current_stage` = 第一个仍有必过槽位未通过的阶段；最后一个必过槽位 pass 即转入下一阶段。每阶段产出 → 独立自检 → 归桶 → 就地修复 → 重跑。`gate <槽位|阶段> pass|fail` 自己执行对应裁决脚本：`gate SPEC pass` 一次裁决该阶段全部待过必过槽位，`gate <槽位>` 只记该槽位；**没有 `--artifact`（槽位即产物）**。**拿不准就先预检**：同一条命令加 `--dry-run`——跑同一套裁决，但不写 state、不计连败、不落 `changed.txt` / `review-input.md`，修到通过再正式记。

**可选槽位的 `optional` 标来源**：`None` 必过；`advisory` 无裁决器的辅助自检（`requirements-checklist.md`）；`event` 事件触发才产出（`change-log.md` / `constraints.md` / `impact.md` / `changed.txt` / `review-input.md`）；`policy` 由策略或命令契约决定（`acceptance.md` 看 `policy.acceptance`，build/lint 日志看 `commands.md` 是否配置）。可选项不参与阶段完成判定。

**返工目标由阶段表派生**：`rework <槽位|阶段>` 只能落到 `STAGE_TABLE` 中 `reworkable` 的阶段（`SPEC / SURVEY / DESIGN / IMPLEMENT`；槽位目标按其 `stage` 派生）；`CHARTER` 是立项锚不可回退、`VERIFY` 是终点前复核不是可重跑目标、`DONE` 是终点。「上一阶段」按阶段序取前一阶段（`paths.back_to`），不再维护 `BACK_LAYER` / `REWORK_TARGETS` 常量。

| 阶段 | 产出槽位（落 `.trustee/<阶段>/`） | 门禁判什么 |
|---|---|---|
| **CHARTER** | `raw.md` · `intake.md` · `charter.md` · `change-log.md` · `constraints.md` · `commands.md` · `sources.md` · `impact.md` | 绑定原文指纹、五槽位实测、外部能力登记；多来源清单与冲突裁决 |
| **SPEC** | `SPEC-perspective-{a,b,c}.md` · `perspective-merge.md` · `spec.md` · `traceability.md` · `requirements-checklist.md`（advisory 可选） | 三视角条目与消解依据（分叉未消解不能进）、链路三表、RS 归属、Flow Views（四视角声明；UJM/TF/UF/SF 结构、收敛与悬空引用）、条款覆盖缺口为零；条款规范成分与转译保真四条（情态/量词缺失只 `[WARN]`） |
| **SURVEY** | `reality-audit.md` · `survey-ledger.md`（候选账本）· 逐仓日志 `baseline_tests*.txt` / `build-baseline*.txt` / `lint-baseline*.txt` | 勘察范围 / 能力地图 / 需求现状盘查（每条 RS 结论）/ 现状语义 / 行为证据 / 意图判定 / 活跃性 + 事实回译核对（行号/命中数/基线数字）+ 候选账本对账（13 类覆盖 / 原始输出行数 / 100% 处置 / 锚点 / 独立挑战含新增项反证 / 双向对账） |
| **DESIGN** | `workorders.md`（`DS-`）· `gwt.md`（`AC-` / `REG-`） | 设计单元粒度、验收契约与失败样例、每个带现状勘察的 DS 有带锚点的 `复用检查`；收口钉 `implement_base` |
| **IMPLEMENT** | 逐设计单元 `IMPLEMENT-<DS>.md`（含 `## 交接` 四节）· 代码 + 测试 · 现算 `changed.txt` / `review-input.md` | 改动对账与暂存区；逐单元槽位齐全（进度记在 `slots["IMPLEMENT-<DS>.md"].units`）；`replay_gate` 相对基线无新增失败（基线既有失败如实登记） |
| **VERIFY** | `evidence.md` · `review.md` · `convergence.md` · `backcheck.md` · 现算日志 `current_tests.txt` / `build.txt` / `lint.txt` | 每个槽位各有校验器；再加重放闸门、覆盖反推、双向对账 |
| **DONE**（可选） | `acceptance.md`（或自动 / 显式跳过） | `check_acceptance.py`：独立性 / 五小节 / 逐条验收表 / 独立执行 / 发现 / 结论自洽——不阻塞交付 |

**槽位内容要求与每道门实际跑的脚本不在本文复述**：抄哪份模板、判据在哪见 `references/DOC-MAP.md` 表 A；门禁与路径绑定以 `references/control/loop-controller.md`「与门禁脚本的绑定」为准。门禁出口代号 `G1` = SPEC、`G2` = DESIGN、`G3` = VERIFY（脚本输出与少量模板状态字面沿用；它们不是追溯层）。**人不签字**，只在视图上否决默认值或回答升级问题。`spec.md`（SPEC，L1）只写需求规格、不写方案；`workorders.md` 与 `gwt.md`（DESIGN，L2/L3）分别定怎么拆/怎么做与怎么证明/失败样例——跳过 DESIGN 直接实现必然遗漏。

## 执行模式与交付后的可选验收

**执行模式**（`policy.mode`，封印字段）与 **DONE 后独立验收选择**（`policy.acceptance`，封印字段）都在**启动时由用户选定，不预设推荐**；`loopctl.py mode` 可查看 / 重设，`kickoff.py` / `init` 用 `--mode` 与 `--acceptance` 记录。未明确选择（或无法问用户）取保守侧 `single` / `no`。

| 模式 | 谁承担角色 | 独立性声明 | 什么时候用 |
|---|---|---|---|
| `multi` | 每个角色一个独立 subagent 身份（Perspective Writer ×3 互不可见；Surveyor / 独立挑战者 / Designer / Coder / Reviewer / Verifier / 回看者各自上下文） | `独立 — 载体：<subagent 身份>`；写降级或缺声明在 `status` / `next` / `view` 标「独立性未保证」 | 用户选择：不同身份互相交叉比对，发现的问题写进本角色产物或 `escalate` 上报 |
| `single` | 同一个 agent 依次承担全部角色（本流程原先的模式） | `降级 — 原因：单 agent 模式`（如实记录，不告警）；声明独立会因与模式不符被标出 | 保守侧：用户没选或不想多花 agent |

**交付后的可选验收**（启动时选定 `--acceptance`）：
- 启动时选 `yes`：`gate VERIFY pass` 完成交付后，让未参与实现的独立 subagent 按 `references/VERIFY/acceptance-card.md` 产出 `.trustee/DONE/acceptance.md` → `loopctl.py accept --artifact .trustee/DONE/acceptance.md`（`check_acceptance.py` 裁决；结论 `通过 / 有保留 / 不通过` 与 artifact + sha 记进 `slots["acceptance.md"]`）；
- 启动时选 `no`（或未选）：`gate VERIFY pass` 收口时直接记为跳过（`slots["acceptance.md"].result=skipped`），不阻塞交付；仍可随时 `loopctl.py accept --artifact …` 补做；
- 结论 `不通过` 时按提示 `loopctl.py rework <SPEC|SURVEY|DESIGN|IMPLEMENT> --reason '<根因>'` 回到回退回合（返工作废目标及下游槽位放行并作废旧验收记录）。

## 角色卡与派单

每个 subagent 角色有一张角色卡（`references/roles/`，10 张；索引见 `references/DOC-MAP.md` 表 B，`next` 在每个阶段头部打印本阶段卡路径）。**角色卡是角色职责的唯一权威**：固定八节——唯一职责 / 三条最容易犯的错 / 必读输入 / 禁读输入（独立性）/ 工具权限 / 作业程序 / 输出契约 / 完成判据与上报出口。卡与 `loopctl.MODE_ROLES`、`paths.ROLE_CARDS` 由 `check_release.py` 三方对拍，少卡 / 缺节 / 角色名漂移都会红。

| 阶段 | 角色 | 角色卡 | 建议模型档位 |
|---|---|---|---|
| SPEC | Perspective Writer（三视角） | `references/roles/perspective-writer.md` | 标准 |
| SPEC | Spec Writer | `references/roles/spec-writer.md` | 高推理 |
| SURVEY | Surveyor | `references/roles/surveyor.md` | 标准 |
| SURVEY | 独立挑战者 | `references/roles/challenger.md` | 高推理 |
| DESIGN | Designer | `references/roles/designer.md` | 高推理 |
| IMPLEMENT | Coder | `references/roles/coder.md` | 标准 |
| VERIFY | Reviewer | `references/roles/reviewer.md` | 高推理 |
| VERIFY | Verifier | `references/roles/verifier.md` | 标准 |
| VERIFY | 回看者 | `references/roles/backchecker.md` | 标准 |
| DONE | 独立验收者 | `references/roles/acceptor.md` | 高推理 |

**派单固定五段 brief（两种模式同一规则）**，不许用一句「你是资深审核」代替卡：

1. **角色卡**：`references/roles/<角色>.md`——先读它，按卡执行；主 Agent 不得口头改写职责。
2. **本次目标**：一句话 + 当前阶段 / 设计单元（如 `DS-02`）。
3. **输入清单**：本次可读文件与禁读清单（与卡的「禁读输入」一致，不扩大范围）。
4. **产物与契约**：落点、模板 / 校验器（`check_*.py`）、要求返回什么。
5. **完成判据**：卡上的完成判据 + 通过后交回主 Agent 记门禁 / 发现问题走哪条上报路径（写进本角色产物或 `loopctl.py escalate`）。

`loopctl.py brief <角色键> [--unit DS-xx]` 按上表直接生成这五段，**不手写 brief**；角色键：`perspective-a/b/c`、`spec-writer`、`surveyor`、`challenger`、`designer`、`coder`、`reviewer`、`verifier`、`backchecker`、`acceptor`。它同时卡顺序：阶段不符、`BLOCKED`，或前置槽位尚未产出合规产物（三视角→Spec Writer、Surveyor→挑战者、Designer→Coder）时拒绝；`coder --unit` 必填，拒绝已完成单元与依赖未完成单元，并把当前单元记进 `slots["IMPLEMENT-<DS>.md"].units`；`next` 每阶段打印角色键、槽位落点与单元进度。

**交接（角色之间的信息通道，不能漏）**：带 `handoff=True` 的槽位，交回前在**产物末尾**写 `## 交接` 四节（`## 产出与落点` / `## 关键发现` / `## 未决与风险` / `## 对下游的约束`；三视角槽位以 `## 理解条目` 表作交接体；Coder 每个 `DS-xx` 一份 `IMPLEMENT-<DS>.md`）。没有单独的 `.trustee/handoff/` 目录。关键发现、未决风险、对下游约束只认产物里的交接节，不认主 Agent 的对话转述；下游 brief 的输入清单带出上游槽位，必须先读并逐条承接。**两种模式同一规则**：`gate` 核本阶段各交接槽位产物齐全且交接节完整（SPEC 三视角 + split 后的 `spec.md` 等、SURVEY 两份、DESIGN 一份、IMPLEMENT 每个 `DS-xx` 一份、VERIFY 三份），缺一份不放行；`acceptance.md` 的交接由 `accept` 登记时核；`mode` 只决定谁承担角色与独立性声明怎么写。三视角各写进自己的 `SPEC-perspective-*.md`，Spec Writer 直读三份文件归一。

专业性不靠人设，靠**角色边界 + 最小工具权限 + 可校验产物**：平台的 subagent 定义按卡的「工具权限」「建议模型档位」映射（如 Claude Code 的 `name / description / tools / model / prompt`）；平台不支持指定模型时忽略档位，不影响角色边界与输出契约。`single` 下同一个 agent 依次按本阶段角色卡执行并如实写降级声明；主 Agent 自身不派卡，职责见本文件与 `references/control/state-machine.md`「角色划分」。

## 用户要改模式或验收选择

用户在 loop 过程中表达想改工作方式时——命中任意一句即触发，不按「是否明确说『模式』二字」卡死：

- 词面命中：`换/改/切模式`、`改成单 agent` / `用单 agent` / `换回单 agent`、`换多 agent` / `用 subagent 跑`、`重新选` / `重选模式`、`重设 trustee`、`要不要独立验收改一下` / `不用独立验收了` / `要独立验收`、`关掉验收`；
- 语义命中：用户对成本有顾虑（「太费 agent / 少用点 agent」）或对独立性有要求（「要独立验收」）且上下文是在说 trustee 这一轮怎么跑。

命中后**停下手上的推进**（不 `gate`、不推进、不写代码），用与启动第 0 步同一个选择框把两项重新问一遍（当前值标出但不预设推荐），再把结果记进 state：

```bash
python3 "$TRUSTEE/scripts/control/loopctl.py" mode <single|multi> --acceptance <yes|no> --note "用户切换：<原话>"
# 只改一项就只传那一项：loopctl.py mode --acceptance yes / loopctl.py mode single
```

改完不重跑已过的门禁、不清已有产物（模式只影响此后独立性声明怎么判与 DONE 的验收走法；`policy.acceptance` 只影响 DONE 之后的行为）。匹配不上但像是在说 trustee 设置时，也重出选择框确认，不静默忽略。确认后按 `loopctl.py next` 继续。

## 运行中补充的话（先识别归类，再当场归位）

用户在 loop 中补的话是随机、零散的：一句「对了…」「顺便…」里可能同时夹着需求、约束、规范、外部能力、建议或某个取舍的依据，也可能一开始说不全、想起一句补一句。**按它「改变了什么」判定类别，不靠语气或关键词**——听到一句就归类落盘一句，不攒到会话结束、不靠对话记忆；拿不准就出一个选择题问人（不静默丢弃、不擅自归类）；一句跨多类就拆开分别落位。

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

每个阶段内部跑受限循环，计数是「连续」失败（门禁 pass 即清零）。可自动修的（模糊词、缺边界、缺 GWT、覆盖缺口、格式、测试失败）进循环；需决策的（意图冲突、不可逆取舍、新架构决策、越红线）直接升级。**整轮也有止损**：上次人工介入之后 AI 自驱回退累计达 6 次（`MAX_REWORKS`）就停止自愈，转 `BLOCKED` 并按「未完成交付」失败面收尾（列出卡在哪个阶段、未通过的验收项、已试次数与下一步选项），不写完成、不进 DONE；人工回答后预算重新计。上限与判定见 `references/control/loop-controller.md` 与 `references/control/autonomous-loop.md`。

**升级请求必须是选择题**：失败条目 + 已尝试修复 + 根因假设 + 2–3 个选项及代价 + 推荐项。**每次人工回答后必须沉淀**：澄清的词 → `charter.md`「术语表」节；选定方案 → `charter.md`「架构决策（ADR）」节；指出的边界 → `charter.md`「通用边界清单」节；代码风格 → `loopctl.py rule`。格式见 `references/CHARTER/agents-contract.md`。

## 持久化 loop：让状态活过上下文

状态外置在 `.trustee/state.json`，新会话从 `loopctl.py status` / `next` 接上，不靠对话记忆。日常最常用四条：`kickoff.py`（或 `init <feature>`）→ `next` → `brief <角色键> [--unit DS-xx]` → `gate <槽位|阶段> pass`；全量命令：`init` / `mode` / `brief` / `status` / `next` / `view` / `gate` / `accept` / `escalate` / `veto` / `confirm` / `answer` / `amend` / `rule` / `constrain` / `advice` / `source` / `rework` / `archive` / `reset`。

`$TRUSTEE` 指技能根（`TRUSTEE=$(install.sh --where)`），**不要写成 `scripts/control/loopctl.py`**（cwd 是你的项目）。`escalate` 必须表态 `--reversible` 或 `--one-way`。完整语义、失败预算（同阶段连续 fail 3 次 / 记 pass 被拦 5 次 / 整轮自驱回退 6 次）、状态封印与命令表见 `references/control/loop-controller.md`。`status` / `view` 固定露出四个度量数（门禁次数 · 一次通过阶段数 · 升级次数 · 回退分布）与独立性状态；`brief <角色键> [--unit DS-xx]` 生成派单、`accept` / `skip` 记交付验收。

## 产物与边界

**本轮产出的文档只落 `.trustee/`，零例外。** 根下只有 `state.json` / `README.md` / `feedback.md` / `archive/` / `.snapshots/` / 阶段目录；工件按 `<阶段>/<产物>` 一级命名，`.trustee/README.md` 是 `state.json` 的人视图（每次状态变更自动重写）；角色交接写进产物末尾的 `## 交接` 四节（两种模式都必写、`gate` 核）。完整槽位表、读者与判据见 `references/ARTIFACT-MAP.md` 与 `references/crosscut/document-architecture.md`。

- `AGENTS.md` 由**项目自己**维护：本 skill 只在 `install.sh --with-agents` 时写一段 `trustee:begin/end` 入口标记（安装钩子，不是产物）。
- 命令契约读两级：项目 `AGENTS.md` 的 `PROJECT` + 本轮 `.trustee/CHARTER/commands.md` 的 `RUN`；`RUN` 覆盖 `PROJECT` 的槽位必须在「与 PROJECT 的偏离」表登记，否则 CHARTER 不放行。命令不猜平台，按「用户写/说 → 口述转写 → 探索试通」三条来源降级；`test` 是唯一必填槽位，`test-log` 可省（详见 `references/CHARTER/command-contract.md`）。
- 状态、门禁与路径只由 `loopctl.py` / `scripts/paths.py` 管；手改 `state.json` 会被封印校验发现并拒绝推进。
- **版本管理红线**：技能不绑定 git——hg / jj / svn 或不用版本管理也能走完（基线改用 `.trustee/.snapshots/` 的 `snap-…` 文件快照）。写历史是唯一回滚不了的动作：`add`/`commit`/`status`/`diff`/`log` 可自行做；`push`、`reset --hard`、`checkout --`、删分支、装 hook 要问；`push --force`、rebase / amend 已推送提交一律不做。越线只能由用户明确同意后写下 `loopctl.py rule "允许改写已推送历史：<原因>" --scope git`。
- 拿到需求先给每条 RS 打维度标签：`D-VISUAL` / `D-DATA` / `D-DOMAIN` / `D-INTERFACE` / `D-INTERACTION`；横切标签 `X-INTERFACE` 要兼容 AC 与 `REG-xx`，`X-NFR` 要质量属性场景（阈值 + 条件或标准条款）。维度表、AC 模板与边界裁决见 `references/SPEC/change-dimensions.md`。

## 文档与脚本导航

**46 篇文档里没有「通读」这件事**（索引是机器看的，不要通读）：开工前对齐 `references/crosscut/methodology.md`；此后一次会话只读本阶段那页操作卡（`SPEC/spec-card.md` / `SURVEY/survey-card.md` / `DESIGN/design-card.md` / `VERIFY/verify-card.md`；IMPLEMENT 读 `IMPLEMENT/implement.md`，DONE 后的可选验收读 `VERIFY/acceptance-card.md`），完整方法按需再读（缺陷修复/重构/依赖升级/性能优化等非新功能任务读 `IMPLEMENT/debug-fix.md`）。**本阶段要做完哪几件事不在这里**——`next` 每次把清单与已沉淀的规矩打出来，那是唯一权威。派单只让承担者读本角色卡（`references/roles/<角色>.md`），不读全量文档。索引见 `references/DOC-MAP.md` 与 `references/ARTIFACT-MAP.md`。

**28 个脚本里你只手敲四个**：`kickoff.py`（启动）、`loopctl.py`（推进）、`selftest.py`（改完脚本后自检）、`install.sh`（装/卸）。其余 17 个是被 `gate` 自动调用的裁决器（含 `runtests.py`）；剩下 6 个是库与维护工具（`paths.py` / `cli.py` / `lexicon.py` / `agents_hook.py` / `check_release.py` / `check_doc_commands.py`）。

两个容易误判的地方：日志的来源与内容分开判（`runtests.py` 写 `.meta.json`；单跑 `replay_gate.py` 只比内容、不认来源，要放行走 `gate`）；豁免只能从 REG 来（`--allow-changed` 只能由 `gwt.md` 的 REG 块登记，不接受命令行临时给）。其余参数看 `--help`；脚本成功静默、失败才输出。

**Agent = Model + Harness：可靠性靠 harness，不靠等模型变强。** 一个永远返回 0 的门禁比没有门禁更危险。改任何脚本或模板后必跑 `python3 scripts/dev/selftest.py`（**617 条检查 / 170 个用例集**，正向必须放行、负向必须拦截；误报与漏报都算失败，不许调低期望让它变绿；缺工具依赖的用例标 SKIP，CI 与维护机加 `--strict-tools` 把 SKIP 当失败）；改文档后跑 `python3 scripts/meta/check_doc_commands.py --root .`；发布前跑 `python3 scripts/meta/check_release.py --root .`。

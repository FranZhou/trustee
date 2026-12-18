---
name: trustee
version: 2.1.0
description: 用户要把一整件事交给 AI 做完时用它接管：按需求文档实现一个完整功能、一次交付别来回返工、要能证明真的做完了。规定五层工件（干系人需求 RQ → 需求规格 RS → 实施设计 DS → 验收契约 AC → 实现证据 EV）逐层消灭一类不确定性，L1–L4 每层答完 7 项必答、下游零残留决策；以代码现状为第二只读锚（基线快照、影响半径、回归不变式）；脚本门禁裁决覆盖率、证据强度、层位错配。核心信条：AI 说"做完了"是陈述不是证据，结论必须能被机器回译、重放、反证。状态外置 .trustee/state.json，门禁 pass 才推进，同层连败到上限强制升级。一句话启动：给需求文档 + 范围/验收/禁区，AI 自动填表、逐层跑门禁、只在意图冲突/不可逆取舍/连败超限/越红线时回来问。也用于需求漂移、自证式验证、幻觉复用、返工反复。触发说法：按 trustee 跑 / 交给 trustee / 照 trustee 来 / 走整套流程。
agent_created: true
user-invocable: true
argument-hint: "[需求原文路径 / 一句话目标；也可直接说“按 trustee 跑”]"
---

# trustee

受托人只有两个义务：**把事办成**、**向你交账**。这套方法只做这两件事。

它改造「需求 → spec → AI 写代码 → 人肉 review → 打补丁」这条不断漏损的链路。两条信条：

1. **AI 说"做完了"是陈述，不是证据。** 只有能被机器回译、重放、反证的东西才算数。
2. **AI 现场要自己发明的东西越多，幻觉越多。** 五层工件写到下游不必再拍板的深度。

五层：L0 干系人需求 `RQ-` → L1 需求规格 `RS-` → L2 实施设计 `DS-` → L3 验收契约 `AC-`/`REG-` → L4 实现证据 `EV-`。下层条目挂 parent ID 并标 `[解释]`/`[补充]`/`[新增]`，`[新增]` 先回写上层。分层理由见 `references/crosscut/layer-model.md` 与 `references/crosscut/granularity-ladder.md`（只在争边界或写不下去时读）。

**速查（`next` 之外的静态入口）**

| 你现在要做什么 | 看哪节 | 唯一权威 |
|---|---|---|
| 判断该不该接、有没有被命中 | 何时使用 · 入口 | 本文件 |
| 刚接到一句话启动 | 一句话启动（固定六步） | 本文件；人读版 `references/control/one-shot.md` |
| 用户中途追加需求 / 约束 / 规范 / 建议 | 运行中追加的话 | 本文件 + `references/control/loop-controller.md` |
| 推进阶段、查产物 | 流水线状态机 | `references/DOC-MAP.md` 表 A + `next` |
| 门禁失败、连败、升级 | 自动收敛与异常升级 | `references/control/loop-controller.md` |
| 某层方法、判据、反模式 | 加载哪些文档 | `references/DOC-MAP.md` |

## 不可动摇的原则

完整方法论（推导链、风险优先、自主决策与升级边界、完成与失败判据、反模式）见 `references/crosscut/methodology.md`——**开工前先对齐这一篇**。下面十条是底线，门禁、词表与阈值只是它们的近似检查，不是目标函数；不得为过检凑关键词、删步骤、改数字或写占位符。

1. **规格是唯一事实来源，且必须可验证。** 不可验证的规格等于没有规格；变更先改规格，再改代码。
2. **写的人与验的人必须分离。** 验证由全新上下文的独立角色执行，只看规格和 diff，不看作者的推理过程。
3. **返工必须归桶回流，不许在对话里打补丁。** 每一类返工回到它该去的那一层文档，让同类错误只犯一次（归桶见 `references/L4/rework-routing.md`）。
4. **完成度必须可反推，且分母不能由自己写。** 分母来自上游的**原文句子**（条款账本）、**用户这一趟的每一步**（旅程四段 + 主路径每步）与**交付面控件清单**（交互闭环），不来自 AI 刚写的那张 RQ 表。
5. **验证左移，人工只在异常时介入。** 默认自动放行，仅机制检测出的异常升级给人；人的成本必须随需求积累单调下降。
6. **loop 不得用自己的输出当自己的验证基准。** 理解须经三视角交叉比对，审查须换一个没有实现者推理的上下文，交付前须拿 `raw.md` 原文回看一遍。
7. **每层都是上一层的解释与补充。** 新增必须先回写上层；禁止静默扩大需求。
8. **完成必须三重闭合：需求 + 行为 + 现状。** 覆盖缺口为零不等于完成——还要证明没有重复实现、没有破坏既有功能。
9. **文档声称的事实必须回译核对，不能只验格式。** "命中 3 处""基线 128 passed"都必须能被机器核对。
10. **提案权与批准权分离。** AI 可起草修复与回写文档，但写回契约/长期记忆前必须由独立重放闸门裁决。

## 何时使用

- 用 AI 生成非平凡功能代码，且代码与需求经常对不上；
- 反复澄清、反复让 AI 改同一类问题；
- 需要把一次性的纠正沉淀为长期项目资产（规则、规格、测试用例）。

不适用：改文案、调颜色、一次性原型等无需验收的琐碎改动——直接用 AI 做，不要走本流水线。

## 入口：先被命中，再谈协议

「一句话启动」只在 skill 先被加载之后成立。三条路，任一条都能独立走通：

| 路 | 怎么触发 | 可靠性 | 代价 |
|---|---|---|---|
| 显式点名 | `按 trustee 跑` / `/trustee <需求>` | 最高：名字直接命中 `name` | 你得记得名字 |
| 常驻契约 | 项目 `AGENTS.md` 有 trustee 入口段（`install.sh --with-agents` 注入） | 高：不依赖语义检索 | 要改一次项目契约文件 |
| 场景命中 | 「按 docs/req.md 把这个功能做完，验收看 pytest」 | 中：靠 description 撞上 | `description` ≤ 500 字符 |

**命中不了会静默降级**——变成一次普通编码任务，照样改代码，只是没有门禁、证据与交账。这是本 skill 最需要防的失败模式：它看起来在工作。

三条硬约定：

1. **加载即自报**：进入协议后第一句说明「我正在按 trustee 协议执行，当前在 X 阶段」。
2. **不假装命中**：改一行、答一个问题、跑一次测试时不要硬套本协议。
3. **降级路径必须写给人**：`读 <技能根>/SKILL.md，按其中「一句话启动」执行：需求文档 docs/req.md，只动 Billing，验收 pytest -q，别碰发票。` `<技能根>` 见 `install.sh --where`。

## 一句话启动

人不需要读本 skill 的任何一篇文档，只要说一句话（四个成分：**原文路径 + 范围 + 验收口径 + 禁区**，缺哪个问哪个，不自己编）：

```
把 docs/requirements/renewal.md 按 trustee 跑完，只动 Billing 模块，
验收看 pytest -q，别碰发票流程。
```

触发说法：`按 trustee 跑` / `交给 trustee` / `照 trustee 来` / `走整套流程`。三种入口（显式 slash / 自然语言 / `kickoff.py --from`）最终都落到同一个状态机。

AI 收到后固定六步：

1. `kickoff.py --from <原文> --goal ... --not-do ... --accept ...`——条件表由脚本生成，**不要手抄模板**。
2. 缺项则 exit 1，只列出真缺的那几项；齐备则生成 `charter.md` + `raw.md` + `intake.md`，并由 state 渲染出 `.trustee/README.md`。
3. 把 `.trustee/README.md` 的「我读到了什么」一节念给人，十秒确认。
4. 按 `loopctl.py next` 逐层推进，每层记一次 `gate`（**门禁自己跑裁决脚本**，不需要先手跑一遍再报告通过）。
5. 门禁 fail → 归桶 → 自修 → 重跑；同层连败到上限才升级。
6. VERIFY 全过 → 给出收敛结论：`.trustee/README.md` 那一页 + 一句话说清交付了什么、哪里没做到。

**必答项只有四个**：需求原文、目标、不做清单、验收口径——恰好是代码库里读不出来的东西。其余四项（范围边界 / 约束 / 已知现状 / 授权红线）都有默认值，由 SURVEY 勘察推出来。缺项时 **exit 1**，不进入 CHARTER；参数全表见 `kickoff.py --help` 与 `references/control/one-shot.md`。

人在整条流程里只会被问四类：**意图冲突、不可逆取舍、连败超限、越授权红线**。没有第五类——归不进这四类的，本来就是 AI 该自己定的。

## 运行中追加的话：先分意图，再选入口

| 意图 | 判定问题 | 落点 | 是否回退 |
|---|---|---|---|
| 需求变化 | 交付物要不要多做/少做/改行为？ | `loopctl.py amend "..." --reason "..."` → `.trustee/L0/CHARTER/change-log.md` | 回到 SPEC |
| 约束变化 | 什么不可协商的规则变了？（含用户当次说的做法要求） | `loopctl.py constrain "..." --reason "..."` → `.trustee/crosscut/CHARTER/constraints.md`（发 `C-xx`） | 回到 SPEC |
| 项目规范 | 以后在这个项目里怎么做事？（命令、工具、目录、风格） | `loopctl.py rule "..." --scope commands` → `state.json` + 视图 | 不回退 |
| 执行建议 | 这次 loop 怎么做得更好？不改交付物与约束 | `loopctl.py advice "..." --scope ...` → `.trustee/feedback.md` | 不回退 |

禁止靠关键词命中：一句话跨两类就拆开分别处理；拿不准时用一个选择题问人，不要擅自归类。**只要改变了交付物范围，必须先 `amend`**——没跑就继续写代码，等于这个需求在系统里从未存在。

## 产物与状态：只写一个家

**本轮产出的文档只落 `.trustee/`，零例外。** 根下只有 `state.json` / `README.md` / `feedback.md` / `archive/` / 层目录；目录按 `<层>/<阶段>/` 两级，`.trustee/README.md` 是 `state.json` 的人视图（每次状态变更自动重写）。完整布局、读者与每份工件的门禁见 `references/ARTIFACT-MAP.md` 与 `references/crosscut/document-architecture.md`。

- `AGENTS.md` 是**你自己**维护的文件：本 skill 只在 `install.sh --with-agents` 时写一段 `trustee:begin/end` 入口标记（安装钩子，不是产物）。
- 命令契约读两级：项目 `AGENTS.md` 的 `PROJECT` + 本轮 `.trustee/crosscut/CHARTER/commands.md` 的 `RUN`；`RUN` 覆盖 `PROJECT` 的槽位必须在「与 PROJECT 的偏离」表登记，否则 CHARTER 不放行。
- 状态、门禁与路径只由 `loopctl.py` / `scripts/paths.py` 管；手改 `state.json` 会被封印校验发现并拒绝推进。

## 流水线状态机

```
CHARTER → SPEC → SURVEY → DESIGN → IMPLEMENT → VERIFY → DONE
```

每一层产出 → 独立自检 → 归桶 → 就地修复 → 重跑，`gate <状态> pass --artifact <产物>` 自己执行对应裁决脚本（多份产物须逐份记 pass），门禁 pass 才允许 `enter` 下一层。**拿不准产物过不过就先预检**：同一条 `gate ... pass` 命令加 `--dry-run`——跑同一套裁决但不写 state、不计连败、不落 `changed.txt` / `review-input.md`，修到预检通过再正式记：

- **CHARTER**：`charter.md` · `raw.md` · `commands.md` · `sources.md`，绑定原文指纹；
- **SPEC**：`spec.md`（链路分片 SL / 契约边 CT / 端到端验收 E2E / 用户旅程 J / 主路径 F / 起始状态 S / 枝干 BR / 交互闭环）+ `traceability.md`（条款账本，覆盖缺口为零）；
- **SURVEY**：`reality-audit.md` + 逐 case 基线日志，事实回译核对；
- **DESIGN**：`workorders.md`（`DS-`）+ `gwt.md`（`AC-` / `REG-`）；
- **IMPLEMENT**：代码 + 测试；改动声明对账 + 现算 `changed.txt` / `review-input.md`；暂存区 ⊆ 声明；
- **VERIFY**：`evidence.md` · `review.md` · `convergence.md` · `backcheck.md`；重放闸门、覆盖反推、双向对账。

**产出物内容要求与每道门实际跑的脚本不在本文复述**：抄哪份模板、判据在哪见 `references/DOC-MAP.md` 表 A，门禁与路径绑定见 `references/control/loop-controller.md`「与门禁脚本的绑定」（唯一权威）。门禁代号 `G1` = SPEC 出口、`G2` = DESIGN 出口、`G3` = VERIFY 出口；**人不签字**，只在视图上否决默认值或回答升级问题。L1 不写方案、L2 定怎么拆/做、L3 定怎么证明/失败样例，跳过 L2/L3 直接实现必然遗漏。

## 门禁自身的可靠性

**Agent = Model + Harness：可靠性靠 harness，不靠等模型变强。** 一个永远返回 0 的门禁比没有门禁更危险。改任何脚本或模板后必跑 `python3 scripts/dev/selftest.py`（**520 条检查 / 150 个用例集**，正向必须放行、负向必须拦截；误报与漏报都算失败，不许调低期望让它变绿；依赖外部工具链的用例缺工具时标 SKIP，CI 与维护机加 `--strict-tools` 把 SKIP 当失败）；发布前跑 `python3 scripts/meta/check_release.py --root .`。

## 自动收敛与异常升级

每层内部跑受限循环，计数是「连续」失败（门禁 pass 即清零）；可自动修的（模糊词、缺边界、缺 GWT、覆盖缺口、格式、测试失败）进循环，需决策的（意图冲突、不可逆取舍、新架构决策、越红线）直接升级，上限与判定见 `references/control/loop-controller.md` 与 `references/control/autonomous-loop.md`。

**升级请求必须是选择题**：失败条目 + 已尝试修复 + 根因假设 + 2–3 个选项及代价 + 推荐项。**每次人工回答后必须沉淀**：澄清的词 → `charter.md`「术语表」节；选定的方案 → `charter.md`「架构决策（ADR）」节；指出的边界 → `charter.md`「通用边界清单」节；代码风格 → `loopctl.py rule`。格式见 `references/L0/agents-contract.md`。

## 持久化 loop：让状态活过上下文

`loopctl.py` 子命令：`init` / `next` / `status` / `view` / `gate` / `enter` / `escalate` / `veto` / `confirm` / `answer` / `rework` / `reset` / `amend` / `constrain` / `advice` / `rule` / `archive`。日常只用四个：`init <feature>` → `next` → `gate <状态> pass --artifact <产物>` → `enter <下一状态>`。`$TRUSTEE` 指技能根（`TRUSTEE=$(install.sh --where)`），**不要写成 `scripts/control/loopctl.py`**（cwd 是你的项目）。`escalate` 必须表态 `--reversible` 或 `--one-way`。完整语义、失败预算（同层连续 fail 3 次 / 记 pass 被拦 5 次）、状态封印与命令表见 `references/control/loop-controller.md`。

## 版本管理红线

**技能不绑定 git**：项目用 hg / jj / svn 或完全不用版本管理工具都能走完整流程——基线标识与改动清单自动改用 `.trustee/.snapshots/` 文件快照（`snap-…`），暂存区检查、上游祖先检查、历史热点只在 git 仓生效。

写历史是本流程唯一回滚不了的动作（对任何 VCS 都成立）。项目用 git 时三档默认与门禁检查见 `references/control/loop-controller.md`「版本管理红线」：`add`/`commit`/`status`/`diff`/`log` 可自行做；`push`、`reset --hard`、`checkout --`、删分支、装 hook 要问；`push --force`、rebase / amend 已推送提交一律不做。要越线只能由用户明确同意后写下 `loopctl.py rule "允许改写已推送历史：<原因>" --scope git`。

## 变更维度与命令契约

拿到需求先给每条 RS 打维度标签：`D-VISUAL` / `D-DATA` / `D-DOMAIN` / `D-INTERFACE` / `D-INTERACTION`；横切标签 `X-INTERFACE` 要兼容 AC 与 `REG-xx`，`X-NFR` 要质量属性场景（阈值 + 条件或标准条款）。维度表、AC 模板与边界裁决见 `references/L1/change-dimensions.md`。

命令不猜平台，按「用户写/说 → 口述转写 → 探索试通」三条来源降级；`test` 是唯一必填槽位，`test-log` 可省。详见 `references/L0/command-contract.md`。

## 加载哪些文档

**33 篇文档里没有"通读"这件事**（索引是机器看的，不要通读）：开工前对齐 `references/crosscut/methodology.md`，此后一次会话只读本阶段那页操作卡（`L1/spec-card.md` / `AS-IS/survey-card.md` / `L2/design-card.md` / `L4/verify-card.md`；IMPLEMENT 读 `L3/implement.md`），完整方法文档（为什么、反例）按需再读；**本阶段要做完哪几件事不在这 29 篇里**——`next` 每次把清单和已沉淀的规矩打出来，那是唯一权威。索引见 `references/DOC-MAP.md`（阶段读什么 / 跨阶段读什么 / 哪个文件属于哪层）与 `references/ARTIFACT-MAP.md`（工件读者 / 层 / 阶段 / 门禁）。

**24 个脚本里你只手敲四个**：`kickoff.py`（启动）、`loopctl.py`（推进）、`selftest.py`（改完脚本后自检）、`install.sh`（装/卸）。其余 15 个是被 `gate` 自动调用的裁决器；剩下 5 个是库与维护工具（`paths.py` / `cli.py` / `check_release.py` / `check_doc_commands.py` / `agents_hook.py`）。

两个容易误判的地方：日志的来源与内容分开判（`runtests.py` 写 `.meta.json`；单跑 `replay_gate.py` 只比内容、不认来源，要放行走 `gate`）；豁免只能从 REG 来（`--allow-changed` 只能由 `gwt.md` 的 REG 块登记，不接受命令行临时给）。其余参数看 `--help`；脚本成功静默、失败才输出。

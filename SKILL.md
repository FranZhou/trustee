---
name: trustee
version: 1.11.0
description: 用户要把一整件事交给 AI 做完时用它接管：按需求文档实现一个完整功能、一次交付别来回返工、要能证明真的做完了。规定五层工件（干系人需求 RQ → 需求规格 RS → 实施设计 DS → 验收契约 AC → 实现证据 EV）逐层消灭一类不确定性，每层答完 7 项必答、下游零残留决策；以代码现状为第二只读锚（基线快照、影响半径、回归不变式）；脚本门禁裁决覆盖率、证据强度、层位错配。核心信条：AI 说"做完了"是陈述不是证据，结论必须能被机器回译、重放、反证。状态外置 .trustee/state.json，门禁 pass 才推进，同层连败到上限强制升级。一句话启动：给需求文档 + 范围/验收/禁区，AI 自动填表、逐层跑门禁、只在意图冲突/业务取舍/连败超限/越红线时回来问。也用于需求漂移、自证式验证、幻觉复用、返工反复。触发说法：按 trustee 跑 / 交给 trustee / 照 trustee 来 / 走整套流程。
agent_created: true
user-invocable: true
argument-hint: "[需求原文路径 / 一句话目标；也可直接说“按 trustee 跑”]"
---

# trustee

受托人只有两个义务：**把事办成**、**向你交账**。这套方法只做这两件事。

它改造的是「需求 → spec → AI 写代码 → 人肉 review → 打补丁」这条不断漏损的链路。漏点是结构性的：需求在传递中衰减，写代码与验代码是同一个角色，返工混成一锅粥。

两条信条决定了全部设计：

1. **AI 说"做完了"是陈述，不是证据。** 只有能被机器回译、重放、反证的东西才算数。
2. **AI 现场要自己发明的东西越多，幻觉越多。** 所以五层工件不是为了"分得细"，而是把人能做决策的粒度一路写到 AI 不必再发明的深度——每层交出前必须能回答"下游还有几件事得自己拍板"，答案必须是零。

五层：L0 干系人需求 `RQ-` → L1 需求规格 `RS-` → L2 实施设计 `DS-` → L3 验收契约 `AC-`/`REG-` → L4 实现证据 `EV-`。下层条目必须挂 parent ID 并标 `[解释]`/`[补充]`/`[新增]`，`[新增]` 先回写上层。为什么分五层、每层消解哪类不确定性，见 `references/layer-model.md` 与 `references/granularity-ladder.md`；这两篇只在争边界或写不下去时读。

## 何时使用

- 用 AI 生成非平凡功能代码，且代码与需求经常对不上
- 发现自己在同一段对话里反复澄清、反复让 AI 改同一类问题
- 需要把一次性的纠正沉淀为长期项目资产（规则、规格、测试用例）

不适用：改文案、调颜色、一次性原型等无需验收的琐碎改动——直接用 AI 做，不要走本流水线。

## 入口：先被命中，再谈协议

「一句话启动」有个前提常被忽略：**skill 要先被加载，协议才有机会生效。** 加载不是命令，是检索——客户端把 `name` 与 `description` 摆给模型，由模型判断该不该用。所以「说一句话就自动开始」只在命中之后成立。

三条路，**任一条都能独立走通**：

| 路 | 怎么触发 | 可靠性 | 代价 |
|---|---|---|---|
| 显式点名 | 说 `按 trustee 跑` / `/trustee <需求>` | 最高：名字直接命中 `name` | 你得记得名字 |
| 常驻契约 | 项目 `AGENTS.md` 有 trustee 入口段（`install.sh --with-agents` 注入） | 高：不依赖语义检索 | 要改一次项目契约文件 |
| 场景命中 | 「按 docs/req.md 把这个功能做完，验收看 pytest」 | 中：靠 description 里的口语词撞上 | description ≤ 500 字符，装不下所有说法 |

**命中不了会静默降级**——它变成一次普通编码任务，照样能改代码，只是没有门禁、没有证据、没有交账。这是本 skill 最需要防的失败模式：它看起来在工作。

因此三条硬约定：

1. **加载即自报**。进入协议后第一句必须说明「我正在按 trustee 协议执行，当前在 X 阶段」。不说这句，人就无法区分"在跑协议"和"在普通聊天"。
2. **不假装命中**。任务只要求改一行、答一个问题、跑一次测试时，不要套用本协议。硬套会让门禁变成噪音，比不加载更糟。
3. **降级路径必须写给人**。命中失败时人手里要有一句不依赖检索的话：

```
读 <技能根>/SKILL.md，按其中「一句话启动」执行：
需求文档 docs/req.md，只动 Billing，验收 pytest -q，别碰发票。
```

`<技能根>` 随客户端而异（`install.sh --where` 会打印）：`~/.claude/skills/trustee`、`~/.codex/skills/trustee`、`~/.workbuddy/skills/trustee`，或 `--target` 指定。这句话之所以确定，是因为它给的是**文件路径**而不是概念名。

## 一句话启动

人不需要读本 skill 的任何一篇文档，只需要说一句话：

```
把 docs/requirements/renewal.md 按 trustee 跑完，只动 Billing 模块，
验收看 pytest -q，别碰发票流程。
```

触发说法：`按 trustee 跑` / `交给 trustee` / `照 trustee 来` / `走整套流程`——出现任一即进入协议。三种入口（显式 slash / 自然语言 / `kickoff.py --from`）最终都落到同一个状态机，不产生分支流程。

四个成分：**原文路径** + **范围** + **验收口径** + **禁区**。缺哪个就问哪个，不自己编。

AI 收到后固定六步：

1. `kickoff.py --from <原文> --goal ... --not-do ... --accept ...`——条件表由脚本生成，**不要手抄模板**（抄错标题会被判成缺必答项，把格式问题误诊成内容问题）
2. 缺项则 exit 1，只列出真缺的那几项与对应参数；齐备则生成 `.trustee/CHARTER/charter.md` + `raw.md` + `.trustee/state.json`，并由 state 渲染出 `.trustee/README.md`
3. 把 `.trustee/README.md` 第一节「我读到了什么」念给人，十秒确认
4. 按 `loopctl.py next` 逐层推进，每层记一次门禁（**门禁自己跑裁决脚本**，不需要先手跑一遍再报告通过）
5. 门禁 fail → 归桶 → 自修 → 重跑；同层连败到上限才升级
6. VERIFY 全过 → 给出收敛结论：`.trustee/README.md` 那一页 + 一句话说清交付了什么、哪里没做到

仓库内跑 `python3 scripts/kickoff.py`；安装后用 `python3 "$TRUSTEE/scripts/kickoff.py"`。**两者都不能写成 `scripts/...` 而假设 cwd 是仓库**——那是把人送到一个不存在的路径上。

**必答项只有四个**，恰好等于代码库里读不出来的东西：需求原文、目标、不做清单、验收口径。其余四项（范围边界 / 约束 / 已知现状 / 授权红线）都有保守默认值，因为都能由 SURVEY 勘察推出来。这不是把门禁调松，而是把人该答的题压缩到代码说不出来的那四件。`kickoff.py` 缺项时 **exit 1 且一个文件都不写**——启动时把该问的问完，因为中途打断的代价是启动时的十倍。

人在整条流程里只会被问四类：意图冲突、业务取舍、连败超限、越授权红线。**没有第五类**——"我想跟你确认一下"不是升级理由，归不进这四类的，本来就是 AI 该自己定的。

## 运行中追加的话：先分意图，再选入口

| 意图 | 判定问题 | 落点 | 是否回退 |
|---|---|---|---|
| 需求变化 | 交付物要不要多做/少做/改行为？ | `loopctl.py amend "..." --reason "..."` → `.trustee/CHARTER/change-log.md` | 回到 SPEC |
| 约束变化 | 什么不可协商的规则变了？（权限边界、合规、数据规则） | `loopctl.py constrain "..." --reason "..."` → `.trustee/CHARTER/constraints.md` | 回到 SPEC |
| 项目规范 | 以后在这个项目里怎么做事？（命令、工具、目录、风格） | `loopctl.py rule "..." --scope commands --write` → AGENTS.md | 不回退 |
| 执行建议 | 这次 loop 怎么做得更好？不改交付物与约束 | `loopctl.py advice "..." --scope ...` → `.trustee/feedback.md` | 不回退 |

`advice` 记下的建议由 `enter DONE` 报出条数——它是唯一会看这类记录的时刻，写完不读等于没写。

**禁止靠关键词命中**：同一句话可能同时含两类意图，拆开分别处理；拿不准时用一个选择题问人，不要擅自归类。

**红线**：任何一句话只要改变了交付物范围，就必须先 `amend`。没跑就继续写代码，等于这个需求在系统里从未存在——`change-log.md` 里没有它、SPEC 没重跑、VERIFY 也不会为它准备证据，而所有门禁照样全绿。代价不对称：多跑一次 `amend` 是多一轮 SPEC，漏一次是无提示的返工。

## 产物布局：一次运行只有一个家

```
.trustee/                    ← 全部输出只落在这里，项目根不散落任何工件
  README.md          ← 人只看这一页：现在在哪、读到了什么、何时打断你（由 state 渲染，每次状态变更自动重写）
  state.json         ← 机器状态：loop 的唯一状态源，只有 loopctl.py 能改
  CHARTER/           ← raw.md（原文只读锚）、charter.md、change-log.md、constraints.md、intake.md
  SPEC/              ← spec.md、traceability.md、requirements-checklist.md
  SURVEY/            ← reality-audit.md、baseline_tests.txt（+ 同名 .meta.json 来源戳）
  DESIGN/            ← workorders.md（L2 实施设计）、gwt.md（L3 验收契约）
  IMPLEMENT/         ← 无独立工件：代码与测试在项目里，改动边界记进 VERIFY/evidence.md
                       （该目录不会被建出来——空目录只会让人以为这一层有东西没写）
  VERIFY/            ← evidence.md、review.md、convergence.md、backcheck.md、current_tests.txt
```

目录名与 `loopctl.py` 的状态名**逐字一致**（`enter DESIGN` 对应 `.trustee/DESIGN/`），零映射成本；层的归属降级为工件属性，由 `references/ARTIFACT-MAP.md`（与 `scripts/paths.py` 同源生成）承载。

**找文档按三轴，不按目录**：读者 → 层 → 阶段。目录只回答「文件在哪」，回答不了人真正会问的两个问题——「这份我要不要看」「它管哪一层」。所以索引以读者为主序：

| 读者 | 含义 | 有几份 |
|---|---|---|
| 人 | 只看 `.trustee/README.md` 一页，它是 state 的视图 | 1 |
| 机器 | 脚本读它内容并据此拒绝（`check_*`） | 14 |
| AI | 下一阶段落笔前先读，由 `next` 点名 | 3 |

同一张表给出**位置**（`.trustee/<阶段>/`）与**门禁**（谁裁决它）。`check_release.py` 核对两件事：`machine` 确实有校验脚本在读、`ai` 确实被 `next` 点名——两者都兑不了现的工件，就是每轮白写一份没人打开的文件。

**不是本轮的文件会被点名**：`.trustee/` 里任何不落在「阶段目录 × 已登记工件名」的文件（旧归档、临时备份），`loopctl.py view` 单列一节、`status` 报数量。上一轮就有个 agent 自己发明 `.trustee/_previous_run_v2/` 塞了 12 个旧工件，人打开看到 30 份，分不清哪些算数——归档不是错，"归档了但没人知道它不是本轮"才是。

返工不是阶段，是对已有阶段的一次重新进入（`rework <目标>`），不建目录、不占状态。基线日志归 SURVEY、当前日志归 VERIFY——两份日志是不同阶段的产物。

**只有一个写入位置**：路径一律由 `scripts/paths.py` 给出，脚本不许自己拼路径；读取按 v3 阶段目录 → v2 层号目录 → v1 项目根 回退，升级布局不会让存量项目失联。**裸文件名同样走解析**：`gate --test-log baseline_tests.txt` 在 v3 项目里落到 `.trustee/SURVEY/`，在旧项目里仍读项目根。

**`.gitignore` 由你改，不由本 skill 改。** 产物该不该进版本库是项目的决定，启动器只告知存在这个选择——悄悄往别人的 `.gitignore` 写一行，本身就是未被声明的副作用。

## 不可动摇的原则

1. **规格是唯一事实来源，且必须可验证。** 不可验证的规格等于没有规格。变更先改规格，再改代码。
2. **写的人与验的人必须分离。** 验证由全新上下文的独立角色执行，只看规格和 diff，不看作者的推理过程。
3. **返工必须归桶回流，不许在对话里打补丁。** 每一类返工回到它该去的那一层文档，让同类错误只犯一次。
4. **完成度必须可反推，且分母不能由自己写。** 未承接即遗漏，未证明即未完成；AI 自报不计入。分母来自上游的**原文句子**（条款账本）与**交付面控件清单**（交互闭环），不来自 AI 刚写的那张 RQ 表——分母若由被漏掉的一方定义，漏一条需求的缺口恒等于 0。任何一层有缺口，就不能声称上游需求已完成。
5. **验证左移，人工只在异常时介入。** 默认自动放行，仅机制检测出的异常升级给人；人的成本必须随需求积累单调下降，否则 loop 不成立。
6. **loop 不得用自己的输出当自己的验证基准。** 理解须经三视角交叉比对，审查须换一个没有实现者推理的上下文，交付前须拿 `raw.md` 原文回看一遍，无信息增量的轮次不算收敛。没有外部锚点的"无分叉"是自欺。
7. **每层都是上一层的解释与补充。** 下层条目挂 parent ID 并标 `[解释]`/`[补充]`/`[新增]`；新增必须先回写上层。禁止静默扩大需求。
8. **完成必须三重闭合：需求 + 行为 + 现状。** 覆盖缺口为零不等于完成——还要证明没有重复实现、没有破坏既有功能。改代码前先读现状并留证据，每个调整项都要有影响半径与回归不变式。
9. **文档声称的事实必须回译核对，不能只验格式。** AI 写"命中 3 处""复用某文件:42""基线 128 passed"都必须能被机器核对。只验格式的门禁等于让嫌疑人自己写不在场证明。
10. **提案权与批准权分离。** AI 可发现问题、起草修复、回写文档，但不能自己批准转正；写回契约/长期记忆前必须由独立重放闸门裁决——实证中 55% 的自我修复是"修好一个弄坏一个"。

## 文档三轴：谁看、管哪层、落在哪

同一份文档有两个坐标：它在**方法**里管哪一层（L0–L4 / 横切 / AS-IS），和它在**项目**里落在哪。两件事都要能一眼查到，否则「按阶段找文档」的代价是「查不到它属于哪一层」。

| 读者 | 文档 | 层 | 生成后落在哪 | 谁生成 |
|---|---|---|---|---|
| 人 | `.trustee/README.md` | 横切 | `.trustee/` | `loopctl.py` 每次状态变更重写 |
| 机器 | `raw.md` / `change-log.md` / `intake.md` | L0 | `.trustee/CHARTER/` | `kickoff.py` / `amend` |
| 机器 | `spec.md` | L1 | `.trustee/SPEC/` | AI 按 `spec.template.md` 填 |
| 机器 | `traceability.md` | L1→L4 | `.trustee/SPEC/` | AI 按 `traceability.template.md` 填 |
| 机器 | `reality-audit.md` / `baseline_tests.txt` | AS-IS | `.trustee/SURVEY/` | AI + `runtests.py` |
| 机器 | `workorders.md` / `gwt.md` | L2 / L3 | `.trustee/DESIGN/` | AI |
| 机器 | `evidence.md` / `review.md` / `convergence.md` / `backcheck.md` | L4（`backcheck` 记 L0） | `.trustee/VERIFY/` | AI（review 由独立上下文） |
| AI | `charter.md` / `constraints.md` | 横切 | `.trustee/CHARTER/` | `kickoff.py` |
| AI | `requirements-checklist.md` | L1 | `.trustee/SPEC/` | AI |

**人只有一份文件，且它不是工件**：`README.md` 由 `render_view()` 在每次 `save` 时从 `state.json` 现算重写，删掉会自动重建，因此不存在「忘了刷新」。人要看就打开这一页，要做的事只有三条命令（`veto` / `answer` / `enter DONE`）。规则见 `references/document-architecture.md`。

**skill 自己的文档也按阶段分**：`references/stages/<阶段>/` 是这一阶段开工必读的方法，`references/` 根下是跨阶段被多次引用的规则。两者与 `.trustee/<阶段>/` 的对应关系在下节「加载哪些文档」的「本阶段产出」列——同一行就是「读这份方法 → 写这几份产物 → 落在那个目录」。

## 五流程：从代码到收敛

```
IMPLEMENT 产代码
  → ① 自主 diff（范围/风格/测试覆盖自检，Diff Auditor）
  → ② 独立 review（换上下文看契约与 diff，每条发现落到 `文件:行`）
  → ③ 验证（逐条验收 + 证据包 + 完成度反推 + **原文回看**）
  → 有问题：④ 回写（归因到层 → 改 L2/L1 → 标失效 → 视图随之重建）
  → ⑤ 重新 loop（只重跑受影响层 → 收敛判据 → 升级或继续）
  → 无问题：DONE
```

① 拦截范围越界、夹带、约定违反、测试缺失，是替代人肉看 diff 的主力；② 审查者与实现者不共享上下文，P0/P1 必须逐条处置；③ 证据、审查、收敛、回看四份产物齐备，覆盖缺口与重放闸门全过；④ 四要素（原因/影响面/版本号/关系标记）+ 标失效，**L0 只读**；⑤ 从受影响层重跑，信息增量检查防自洽空转。

每一步的输入/输出/门禁/失败路径见 `references/execution-flows.md`。**人只在视图上的异常点被找**——这是减少人工介入且不失控的关键。

## 流水线状态机

主 Agent 只维护状态、驱动自检循环、汇总证据。**门禁默认由自检放行，人不是在固定节点签字，而是在异常时收到选择题。**

| 状态 | 工件层级 | 产出物 | 自检（产出者之外执行） | 升级条件 |
|---|---|---|---|---|
| CHARTER | 横切 | charter.md（目标 / 不做清单 / 验收口径）+ raw.md（原文只读锚）+ **命令契约（五槽位，写进 AGENTS.md / CLAUDE.md）** | `toolchain-probe.py` 把 build / test / **test-log** / lint / coverage **真跑一遍**；没契约退出码 2，把三个必答问题摆到人面前 | 无 |
| SPEC | L1 + L0 链接 | spec.md（**用户故事 + EARS + 枝干清单 BR + 交互闭环表，≤2000 字**）+ traceability（**原文条款账本**） | `check_spec.py`（含交互闭环空格）+ `check_l0.py`（条款覆盖 + L0 承接）+ `check_granularity.py`（层位） | 分叉无法消解、意图冲突、业务取舍 |
| **SURVEY** | AS-IS 事实锚 | reality-audit.md（基线快照 + **逐 case 基线日志** + C-xx 差距矩阵 + 变更三分法 + 影响半径 + REG 索引），**与维度标签交叉印证**（标 D-DATA 却无存量勘察→拦截） | `check_reality.py`（格式 + 基线 case 数属实）+ `verify_evidence.py`（回译核对文件/行号/命中数/可见性/基线数字） | 代码现状与需求严重不符、需人做架构取舍 |
| DESIGN | L2 + L3 | workorders.md（结构/组织，**引用 C-xx**）+ gwt.md（验收契约，含 **REG-xx**）+ traceability（DS/AC 链接） | `check_units.py` 各查一遍 + `check_granularity.py`（层位）+ L1/L2 覆盖缺口=0 + 依赖无环 + 失败样例 + 每个 DS 引用 C-xx | 需新架构决策、业务取舍 |
| IMPLEMENT | L4 代码 | 代码 + 测试（改动边界落进 evidence.md 的「改动边界」一节） | 失败测试先行、build/test 全绿、改动范围内 | 连败超限 |
| VERIFY | L4 证据 | evidence.md + review.md（② 独立审查，含「需求侧发现」：spec 少写了什么）+ convergence + **backcheck.md（拿原文回看交付物 + assumed 枝干收敛）** | `check_evidence.py` + `check_review.py` + `rollup_coverage.py`（需求+现状闭合）+ `check_convergence.py` + `check_backcheck.py` + `replay_gate.py --require-green`（批准权：现在全绿且受保护行为零回归） | 连败超限、review 有未处置的 P0/P1、连续空转、越红线、回看发现缺口未回写 |

> **门禁代号**：`G1` = SPEC 出口、`G2` = DESIGN 出口、`G3` = VERIFY 出口。模板里写 `G1-PASS` 都指 `loopctl.py gate SPEC pass --artifact spec.md`——**gate 自己跑 check_spec**，并绑定产物版本指纹。**人不签字**，只在视图上否决默认值或回答升级问题。

L1 是"需求的初解释 + 设计约束"，**不写方案**；L2 回答怎么拆、怎么做（模块/接口/状态机/依赖）；L3 回答怎么证明做对了（可观测行为 + 失败样例）。**GWT 不承担拆解与设计**——它表达不了模块划分、接口签名、工作依赖，硬塞进去只会两头不讨好；跳过 L2/L3 直接实现必然遗漏。

流程（每层内部先跑自动收敛循环，最多 5 次）：
`CHARTER → SPEC → SURVEY → DESIGN → IMPLEMENT → ①diff → ②review → ③验证 → DONE`
失败 → ④回写（归因到层、标失效、视图随之重建）→ ⑤重新 loop（只重跑受影响层）→ 收敛判定；连败超限或触发升级条件 → 视图上给选择题。

**回写闭环**：AI 自动回写 L2 → 必要时回写 L1（带原因、影响面、版本号，append-only）→ 标记失效的追溯链接与证据 → 从受影响的层重跑整条链路，而不是在 L3 打补丁。**L0 永远只读**，发现 L0 自相矛盾只能升级给人。收敛判定用 `check_convergence.py`，须同时满足代码侧、理解侧、loop 侧三组条件，详见 `references/understanding-fidelity.md`。

## 命名与职责：唯一权威

同一概念两个名字，AI 就会当成两件事；两个概念一个名字，验收就会串味。命名、ID 前缀、每层的 owns / does-not-own、层间交接契约全部收敛到 `references/naming-system.md`，其他文档只引用、不另造同义词。

| 层 | 正式名 | ID | 核心职责（只此一件） | 明确不负责 |
|---|---|---|---|---|
| L0 | 干系人需求 | `RQ-` | 记录谁要什么、为什么 | 解释、方案、验收写法 |
| L1 | 需求规格 | `RS-` | 解释需求 + 边界/非目标 + 可量化验收 + 设计约束 | 模块划分、接口签名、任务切片 |
| L2 | 实施设计 | `DS-` | 怎么拆、怎么做、依赖与改动边界 | 验收判据、发明业务规则 |
| L3 | 验收契约 | `AC-`（`REG-`） | 怎么证明做对了、失败长什么样 | 拆解、设计决策、实现方式 |
| L4 | 实现证据 | `EV-` | 代码 + 测试 + 可复核证据 | 改验收标准迁就实现、自批完成 |

**L1 与 L2 的边界最容易糊**：L1 允许写"设计约束"（必须离线可用、必须兼容某个最低运行环境），不允许写"方案"（用什么架构、怎么分层）。约束是需求的组成部分，方案是设计决策。

四个变更维度同样有唯一定义：`D-VISUAL` / `D-INTERACTION` / `D-DOMAIN` / `D-DATA`；契约与质量属性是横切标签 `X-INTERFACE` / `X-NFR`，不设第五维。旧名由脚本双读，迁移表见命名文档。

## 持久化 loop：让状态活过上下文

SDD 工具的通病是**状态留在对话里**：换会话、上下文压缩、隔天继续，AI 就不知道上一轮卡在哪、试了几次、哪个门禁没过，只能靠人复述。解法是把状态外置：

```bash
python3 "$TRUSTEE/scripts/loopctl.py" init <feature>   # 建 .trustee/state.json
python3 "$TRUSTEE/scripts/loopctl.py" next             # 新会话第一句：我该做什么
python3 "$TRUSTEE/scripts/loopctl.py" gate DESIGN pass --artifact workorders.md --artifact gwt.md
python3 "$TRUSTEE/scripts/loopctl.py" enter IMPLEMENT  # 只有门禁 pass 才允许推进
```

`$TRUSTEE` 指技能根（`TRUSTEE=$(install.sh --where)`）。**不要写成 `scripts/loopctl.py`**——cwd 是你的项目，那里没有这个文件。

| 机制 | 规则 |
|---|---|
| 状态外置 | `.trustee/state.json` 记录状态、尝试次数、门禁结果、待答问题、已沉淀规则 |
| 状态封印 | 只有 `loopctl.py` 能改状态：history 带 `prev` 哈希成链、可裁决字段另有摘要。手改会让 `status` 报「校验失败」并拒绝推进 |
| 一份产物一次裁决 | 一个阶段由多份产物共同担保（DESIGN = workorders + gwt，VERIFY = evidence + review + convergence + backcheck）。`--artifact` 可重复，缺一份 `enter` 直接拒 |
| 推进许可 | 当前层门禁 `pass` 才允许 `enter` 下一层；跳过即拒绝 |
| 失败预算 | 同层连续 fail 3 次，或记 pass 被门禁拦下 5 次 → `BLOCKED`，强制人工选择题，禁止无限自愈。两条路径各自计数，任一次 `gate pass` 通过都清零 |
| 找人的边界 | 按**改错了收不收得回来**划，不按「AI 有多不确定」划：可回滚的取舍由 AI 定默认值继续跑，只留一次否决窗口（`veto` 可推翻，超时自动采纳）；不可逆的（迁移 / 对外契约 / 删数据 / 计费 / 法务口径）才 `BLOCKED` 停下等人 |
| 返工定向 | 门禁 fail 后只能 `rework <目标> --reason '<归桶结论>'`，不许在当前层直接改代码；归因即 `--reason` |
| 断点续跑 | 任何新会话先跑 `next`，不需要复述历史 |
| 规则沉淀 | `answer --rule` 把人的选择写成规则；不带 `--rule` 会显式警告 |

这九个机制合起来，才使"尽可能无人值守"成立：脚本能判的自动放行，脚本判不了的才找人，且找人的形式是选择题。完整语义与命令对照见 `references/loop-controller.md`。

## 门禁自身的可靠性

**Agent = Model + Harness：可靠性靠 harness，不靠等模型变强。** 回译核对、重放闸门、来源戳都是外部装置——所以装置本身必须可信：一个永远返回 0 的门禁比没有门禁更危险，它让人更放心，实际什么都没查。门禁因此也是被评测对象：

```bash
python3 scripts/selftest.py        # 287 条检查 / 65 个用例集，正向必须放行、负向必须拦截
```

| 目录 | 作用 | 失败含义 |
|---|---|---|
| `selftest/cases/golden/` | 填好的完整工件，所有裁决器须 exit 0 | 门禁在误报，会训练用户绕过门禁 |
| `selftest/cases/neg-*` | 每类缺陷的最小反例，须被指定脚本拦截 | 门禁在漏报，绿灯不再可信 |
| `selftest/cases/release` \| `legacy-format` | 发布物齐备、旧格式仍可读 | 升级破坏了存量项目 |

改任何脚本或模板后必须先跑它；误报与漏报都算失败，不许"调低期望让它变绿"。

## 返工归桶表（核心）

收到任何返工意见时，先归类，再决定去向。一条意见横跨多类时，拆成多条分别归桶，不允许笼统记一句"改一下"。

| 返工类型 | 归属层 | 回流动作 | 重新进入 |
|---|---|---|---|
| 需求实现遗漏 | SPEC | 在 spec.md 补需求条目与验收标准 | SPEC（影响设计则再到 DESIGN） |
| **现状勘察遗漏**（没搜到已有实现/调用方） | **SURVEY** | 在 reality-audit.md 补 C-xx、勘察证据与影响半径 | SURVEY → DESIGN → IMPLEMENT |
| **回归破坏**（改坏既有功能） | **SURVEY + DESIGN(L3)** | 补影响半径层与 REG-xx，重跑基线测试 | SURVEY → DESIGN → IMPLEMENT → VERIFY |
| 拆解/设计遗漏 | DESIGN(L2) | 在 workorders.md 补设计单元，标 parent 与关系 | DESIGN → IMPLEMENT |
| 验收覆盖遗漏 | DESIGN(L3) | 在 gwt.md 补 GWT（含失败样例） | DESIGN → IMPLEMENT |
| 需求边界遗漏 | SPEC | 补异常/边界/并发场景 | SPEC，随后补测试用例 |
| 设计方案变化 | DESIGN(L2) | 在 workorders.md 改决策并注明原因 | DESIGN → IMPLEMENT |
| 代码风格/约定 | CHARTER | 在 AGENTS.md 或 rules 加一条硬约定 | 仅重跑受影响的 task |
| 代码质量/缺陷 | IMPLEMENT | 写失败测试复现，再修 | IMPLEMENT → VERIFY |
| 隐性设计约束 | CHARTER + SPEC | 沉淀为约束条目并标注来源 | CHARTER + SPEC |
| **维度混装**（视觉改动想用逻辑测试验收、碰存量数据却标新增） | SPEC | 拆条并按维度重写 AC（DATA 要迁移 AC，VISUAL/INTERACTION 要走查类证据） | SPEC → SURVEY 交叉印证 → DESIGN |

## 自动收敛与异常升级

每层内部跑受限循环：产出 → 独立自检 → 归桶 → 就地修复 → 重跑自检，最多 5 次。计数是「连续」而非累计：门禁 pass 即清零，跨返工不重置。能自动修的（模糊词、缺边界、缺 GWT、覆盖缺口、格式结构、测试失败）进循环；不能自动修的（意图冲突、业务取舍、新架构决策、越红线）直接升级。

**升级请求必须是选择题，不是开放题**：失败的验收条目 + 已尝试的修复 + 根因假设 + 2–3 个选项及各自代价 + 推荐项。人 10 秒能答，而不是从头读一遍文档。

**每次人工回答后必须沉淀**（否则升级次数不会下降，无人值守是空话）：澄清的词 → CHARTER 术语表；选定的方案 → 架构决策记录；指出的边界 → 通用边界清单；代码风格纠正 → AGENTS.md Gotchas。三振出局是硬停止条件：连败到上限即停止自我修复，结构化升级给人。

## 命令契约：问人，不猜平台

**本 skill 不认识任何平台。** 构建命令、测试框架、隐性耦合、工具边界都是项目自己的事——识别对了平台也不等于命令能跑（参数、scheme、设备名仍要人给），多一层"已识别平台"的假安全感反而让人以为不必再问。这一层已整个删掉，只保留一个确定性动作：**执行**。

命令只有三条来源，依次降级：

1. **用户写/说的**。CHARTER 阶段直接问三个问题：怎么构建；测试怎么跑（完整命令、带参数）；结果怎么看到逐条用例。回答即写入项目 `AGENTS.md` 的「命令契约」段——最可信的来源。
2. **用户口述、AI 转写**。落点同样是契约，不是聊天记录。
3. **用户不答，AI 自己探索**。读 `package.json` / `pyproject.toml` / `go.mod` / `Cargo.toml` / `pom.xml` / `*.xcodeproj`，试命令，把试通的写进契约，行尾标 `← agent 探测，未确认`。人写的与没人确认的可信度不同，标注让这个差别一直可见。

`toolchain-probe.py` 只做一件事：把契约里的命令**真跑一遍**，回答"现在这台机器上跑得通吗"。没有契约就退出码 2，让 CHARTER 门禁把三个问题摆到人面前，而不是猜一个默认值。

**`test` 是唯一必填槽位**——没有它就没有批准权，VERIFY 只能退回问人。`test-log` 可省：多数框架的默认输出本来就带逐条用例行，`runtests.py` 会自动退回 `test` 槽位。`replay_gate.py` 认九种日志格式（xctest / swift-testing / pytest / go / cargo / junit / jest / unittest / tap），认不出时用 `--format` 或 `--pattern` 指定，**绝不静默放行**。

## 变更维度：先分类，再验收

拿到需求先打维度标签——**四个维度的验收条件形态完全不同，混在一起验收必然漏验收**：

| 维度 | 信号 | 验收形态 | 主证据 |
|---|---|---|---|
| D-VISUAL 视觉呈现 | 设计稿/标注/样式变更 | 对照标注逐项核对（量化到色值/间距/字号） | manual/review + snapshot |
| D-DATA 数据与持久化 | schema/存储/迁移/存量 | 迁移测试（旧数据可读、幂等、可回滚）+ 存量兼容 + **查询范围表态**（不受影响也要写） | auto（迁移测试） |
| D-DOMAIN 领域逻辑 | 业务规则/计算/状态流转 | EARS/GWT 逐条 + 失败样例 | auto（单元/属性测试） |
| D-INTERACTION 交互行为 | 页面结构/交互流程/状态呈现 | 四态覆盖（加载/空/失败/成功）+ 交互 AC | UI 测试（有限）+ manual 走查 |

**加了字段就要回答「谁能查到什么」**：只写「字段能存能返回」不算完——1.8.0 就是这样加 `groupIds` 的，迁移做了、接口模型加了，过滤逻辑没跟着改，也没人问。`check_spec.py` 现在要求 D-DATA 的 AC 表态到查询范围一级；确实不影响就明写「不影响查询范围」。

多维拆不了按最高风险验收（D-DATA > D-DOMAIN > D-INTERACTION > D-VISUAL）；**碰存量数据却标"新增/D-DOMAIN"是最危险的伪装**，SURVEY 交叉印证拦截。RS 的维度标签由 `check_spec.py` 强制，GWT 的维度×证据兼容由 `check_units.py` 强制。详见 `references/change-dimensions.md`。

## 加载哪些文档

**27 篇文档里没有"通读"这件事**：6 个阶段各有一篇主文档（VERIFY 另加一篇归桶表），20 篇根文档是被问题触发的。按下面两张表加载，一次会话实际读到的通常不超过 3 篇。

分组规则：**只在单个阶段加载**的进 `stages/<阶段>/`（目录名取六个状态之一，与 `loopctl.py`、`.trustee/` 三者逐字一致）；**跨阶段会被多次引用**的留在根目录。禁止在 stages 里复制根目录文档。某工件属于哪个阶段、哪一层、归哪个门禁，查 `ARTIFACT-MAP.md`，不靠目录名猜。

| 阶段 | 开工必读 | 按需（触发条件在括号里） | 本阶段产出（落点） |
|---|---|---|---|
| CHARTER | `one-shot.md`（第一次用）→ `stages/CHARTER/contract.md` | `command-contract.md`（要写 AGENTS.md、五槽位怎么填） | `.trustee/CHARTER/`：`charter.md`、`raw.md`、`intake.md`、`constraints.md`、`change-log.md` |
| SPEC | `stages/SPEC/spec.md` + `change-dimensions.md` | `layer-model.md`（争 L2/L3 边界）、`granularity-ladder.md`（写不下去） | `.trustee/SPEC/`：`spec.md`、`traceability.md`、`requirements-checklist.md` |
| SURVEY | `stages/SURVEY/codebase-reality.md` | `layered-traceability.md`（质疑完成度）、`harness-discipline.md`（结论站不住） | `.trustee/SURVEY/`：`reality-audit.md`、`baseline_tests.txt` |
| DESIGN | `stages/DESIGN/design.md` | `granularity-ladder.md`、`document-architecture.md`（人机分工） | `.trustee/DESIGN/`：`workorders.md`、`gwt.md` |
| IMPLEMENT | `stages/IMPLEMENT/implement.md` | `execution-flows.md`（不知道现在该做什么） | 无独立工件：代码在项目里，改动边界写进 `VERIFY/evidence.md` |
| VERIFY | `stages/VERIFY/verify.md` | `stages/VERIFY/rework-routing.md`（判了 fail，要决定退回哪层）、`understanding-fidelity.md`（review 准不准）、`metrics.md` | `.trustee/VERIFY/`：`evidence.md`、`review.md`、`convergence.md`、`backcheck.md`、`current_tests.txt` |

跨阶段文档（`references/` 根目录）：

| 文档 | 什么时候加载 | 管什么 |
|---|---|---|
| `ARTIFACT-MAP.md` | 想知道某工件属于哪个阶段、哪一层、归哪个门禁 | 「阶段 × 层 × 工件 × 门禁」总表，由 `paths.py` 生成，与代码同源 |
| `one-shot.md` | **第一次用本 skill 时只读这篇** | 入口协议：四成分、六步、必答项为何只有四个、四类打断、换会话怎么接上、三种跑不动 |
| `naming-system.md` | **命名或 ID 前缀有分歧时以它为准** | 五层正式名、ID 前缀、owns / does-not-own、四维命名、旧名迁移表 |
| `granularity-ladder.md` | 觉得「这层写完了但其实没法执行」 | 四类不确定性各 7 项必答、下沉不足与过度的判别、DoR 判据、合法跳层 |
| `layer-model.md` | 争「L2 与 L3 各写什么」 | GWT 为什么不能当拆解/设计文档、五层划分、变更频率差异 |
| `document-architecture.md` | 拿不准某内容给谁看、落在哪一层 | 三类读者、读者×层×阶段三轴、视图由谁现算 |
| `change-dimensions.md` | **写 SPEC 前打维度标签时必读** | 四维度分类信号、分维度 AC 模板、组合拆条、与 SURVEY 交叉印证 |
| `command-contract.md` | **写或改 AGENTS.md 命令契约时读** | 五槽位定义、三条取值路径、`test` 为何唯一必填 |
| `execution-flows.md` | **不知道「现在该做什么」时查这里** | 五流程的输入、输出、门禁、失败路径、视图对应 |
| `state-machine.md` | 推进流程或卡住时 | 各状态进入/退出条件、角色职责、转换规则 |
| `loop-controller.md` | loop 断线或换会话时 | 状态外置、门禁裁决、连败升级、反模式 |
| `layered-traceability.md` | 对「完成度」这个数字有疑问时 | 五层双向追溯、反推公式、覆盖缺口与兑现缺口 |
| `understanding-fidelity.md` | **想提升理解与 review 准确度时先读**（最难也最关键） | 共谋式收敛陷阱、三视角比对、审查隔离、信息增量、收敛判据 |
| `autonomous-loop.md` | 想减少人工介入时先读 | 自检左移、自动收敛循环、选择题升级、规则沉淀飞轮 |
| `harness-discipline.md` | **想让 loop 的结论站得住时先读** | 实证暴露的三个洞、五条纪律（提案/批准分离、评结果不评路径、pass^k、状态外置、指针供给） |
| `e2e-validation-findings.md` | 质疑「门禁结论哪来的」，或**加新门禁前想知道踩过什么坑** | 两轮实证的原始记录：问题归桶 + iOS 载体轮。结论可跨平台复用，命令只属于各自载体 |
| `harness-survey.md` | **动手造新机制前先翻一眼** | 一轮外部调研的存档：评测回归/编排状态/追溯三类轮子哪些能借。选型结论查 `tooling-map.md`，出处查本文 |
| `tooling-map.md` | **决定某项检查该自建还是接现成工具时读** | Vale / INCOSE GfWR 42 条 / OpenFastTrace / Muter 的采纳级别与真实限制 |
| `methodology-map.md` | **长期维护必读** | 每层对标的业内方法论（SDD/EARS/BDD/C4/ADR/测试金字塔）、采纳原则 |
| `metrics.md` | 需要证明流程确实改善了时 | 五维评分与返工分桶统计 |

阶段专属文档（`references/stages/<阶段>/`）：`CHARTER/contract.md`（常驻契约写法、三个必答问题、用户不答怎么探）、`SPEC/spec.md`（AC-centric 澄清、`[NEEDS CLARIFICATION]`、维度标签）、`SURVEY/codebase-reality.md`（**进 SURVEY 必读**：第二只读锚、五步法、变更三分法、六层影响半径、REG）、`DESIGN/design.md`（调研方法、测试分层；结构见 `workorder.template.md` / `gwt.template.md`）、`IMPLEMENT/implement.md`（TDD 闭环、范围纪律、证据片段）、`VERIFY/verify.md`（独立验证、证据强度分级、三振出局）。

**assets/**（模板，复制后填写；填好的完整样例见 `selftest/cases/golden/`）

- `intake.template.md`：**条件表**，一句话启动的唯一输入。八字段，四个必答；**默认由 AI 填**，人只在必答项填不出来时补——人看到的是"三个问题"而不是"一张空表"。
- `spec.template.md` / `workorder.template.md` / `gwt.template.md` / `evidence.template.md` / `review.template.md`：各层主模板。
- `traceability.template.md`：五层追溯矩阵，RQ/RS/DS/AC/EV 稳定 ID + 关系标记 + REG 作为 GWT 第四类型。
- `reality-audit.template.md`：基线快照 + C-xx 差距矩阵 + 三分法 + 六层影响半径 + REG 索引。
- `convergence.template.md`：三视角比对、回写四要素、Loop 轮次与收敛签字。
- `requirements-checklist.template.md`：**需求的单元测试**，30 条问句；`[x]` 只代表需求质量达标，不代表功能实现。禁止写成"验证某功能是否工作"。
- `AGENTS.template.md`：项目常驻契约；命令契约段用 `toolchain-probe.py --emit-agents` 打出，填完再实测一遍。
- `vale/`：Vale 配置与中文规则集（`.vale.ini` + `styles/DomainSpec/`），把 INCOSE R7–R10 做成声明式规则。用法：`vale --config assets/vale/.vale.ini spec.md`。

**scripts/**（确定性检查交给脚本）

**23 个脚本里你只手敲四个**：`kickoff.py`（启动）、`loopctl.py`（推进）、`selftest.py`（改完脚本后自检）、`install.sh`（装/卸）。其余 14 个是被 `gate` 自动调用的裁决器——写产物时不需要记得它们，门禁失败时它自己报出是哪个脚本、哪一条没过。剩下 5 个是库与维护工具（`paths.py` / `cli.py` / `check_release.py` / `migrate_layout.py` / `agents_hook.py`），不直接调用。

> `scripts/` 指**技能根**下的脚本目录，不是项目目录。仓库内跑 `python3 scripts/x.py`；安装后展开为 `python3 "$TRUSTEE/scripts/x.py"`。cwd 不同，混用会得到 `No such file or directory`。

- `kickoff.py intake.md [--feature 名] [--root .] [--force] [--dry-run]`：解析条件表，判必答项是否齐备；缺项 exit 1 且**不生成任何文件**。
- `kickoff.py --from <原文> [--goal ...] [--not-do ...] [--accept ...]`：从原文生成条件表，人不必手抄模板；`intake.md` 已存在时拒绝静默覆盖。
- `loopctl.py init|next|status|gate|enter|escalate|veto|confirm|answer|rework|reset|amend|constrain|advice|rule`：loop 状态机。`escalate` 必须表态 `--reversible`（给默认值继续跑）或 `--one-way`（停下等人），没有默认路径；可逆项用 `veto <ID> --choose` 推翻、`confirm <ID>` 提前确认。`gate` 自己跑裁决脚本；比测试日志的三个阶段加 `--run-tests` 才真执行并盖来源戳，`--trust-log --note` 是显式降级（会长期显示在 `status` 里）。完整参数见 `--help`。
- `agents_hook.py inject|remove|check [AGENTS.md] --skill-root <技能根>`：常驻入口。幂等、可撤销、可校验（技能被移走后 `check` 明确报错而非留一段死指引）。
- `runtests.py [--slot test-log] [--out <日志>] [--cmd "<命令>"]`：按契约执行测试并在旁边写 `<日志>.meta.json`（命令/退出码/HEAD/时间/sha256）。**没有这份 sidecar，日志就只是"AI 交来的一纸自述"**，复制基线成当前即可通过。
- 其余裁决器（`check_spec` / `check_l0` / `check_reality` / `verify_evidence` / `check_units` / `check_granularity` / `check_evidence` / `check_review` / `check_backcheck` / `rollup_coverage` / `check_convergence` / `replay_gate` / `toolchain-probe` / `runtests`）：由 `gate` 调用，参数与判据见各自 `--help` 与 docstring。`replay_gate` 的 `--allow-changed` 豁免清单只能由 `gwt.md` 的 REG 块登记、`loopctl.py` 代传，不接受命令行临时给。

改脚本或模板后必跑 `selftest.py`；发布前跑 `check_release.py`。脚本"成功静默、失败才输出"，不把数千行日志塞进上下文。

---
name: trustee
version: 1.9.1
description: 用户要把一整件事交给 AI 做完时用它接管：按需求文档实现一个完整功能、一次交付别来回返工、要能证明真的做完了。规定五层工件（干系人需求 RQ → 需求规格 RS → 实施设计 DS → 验收契约 AC → 实现证据 EV）逐层消灭一类不确定性，每层答完 7 项必答、下游零残留决策；以代码现状为第二只读锚（基线快照、影响半径、回归不变式）；脚本门禁裁决覆盖率、证据强度、层位错配。核心信条：AI 说"做完了"是陈述不是证据，结论必须能被机器回译、重放、反证。状态外置 .trustee/state.json，门禁 pass 才推进，同层三次失败强制升级。一句话启动：给需求文档 + 范围/验收/禁区，AI 自动填表、逐层跑门禁、只在意图冲突/业务取舍/连败三次/越红线时回来问。也用于需求漂移、自证式验证、幻觉复用、返工反复。触发说法：按 trustee 跑 / 交给 trustee / 照 trustee 来 / 走整套流程。
agent_created: true
user-invocable: true
argument-hint: "[需求原文路径 / 一句话目标；也可直接说“按 trustee 跑”]"
---

# trustee · 托付

## 为什么叫 trustee

受托人只有两个义务：**把事办成**、**向你交账**。这套方法也只做这两件事。

五层工件是"办成"的前提——AI 拿到"人能做决策"的粒度时会自己发明接口签名、边界条件、失败行为、测试断言，**发明量就是幻觉量**，所以地基必须打到它不必发明的深度。脚本门禁、回译核对、重放闸门是"交账"的手段——AI 说"做完了"是一句陈述，不是证据，只有能被机器复核的东西才算数。

它不追求让模型更聪明，它让"把整件事交出去"这个决定变得可作。

## 目的

改造对象是"干系人需求 → spec → AI 写代码 → 人肉 review → 打补丁"这条不断漏损的线性链路。它的漏点是结构性的，不是能力问题：需求在传递中衰减、写代码与验代码是同一个角色、返工混成一锅粥反复发生。

核心是**五层**工件模型与双向追溯：干系人需求（L0）→ 需求规格（L1）→ 实施设计（L2，回答"怎么拆、怎么做"）→ 验收契约（L3，回答"怎么证明做对了"）→ 实现证据（L4）。**GWT 不承担拆解与设计**——那是设计单元的职责；GWT 是原子级验证契约。每层都是上一层的解释与补充：下层条目必须挂 parent ID，标 `[解释]`/`[补充]`/`[新增]`；`[新增]` 必须先回写上层并注明来源。下行保证不遗漏，上行从证据逐层反推完成度。详见 `references/layer-model.md`（为什么分五层）与 `references/layered-traceability.md`（完成度公式）。

**五层的正当性来自"逐层消解不确定性"，不是"分得细"。** SDD 的 spec/plan 停在"人能做决策"的粒度，所以 AI 拿到之后仍要自己发明接口签名、边界条件、失败行为、测试断言、回归边界——**发明量就是幻觉量**。我们的每一层消解一个特定类别：L1 意图（做什么/不做什么/什么不可协商）、L2 结构（落在哪/接口/依赖/改动禁区）、L3 判据（什么算对/什么不算/阈值/证据钩子）、L4 实现（代码/证据/回归/偏差声明）。四类不确定性**不可交换顺序**：结构没定就写判据，AC 会退化成功能描述；判据没定就写代码，测试会退化成实现快照（照着代码写断言，改断言即通过）。每层交出前必须能回答"下游还有几件事得自己拍板"，答案必须是零——这就是**降熵阶梯**。详见 `references/granularity-ladder.md`。

**但需求链只回答"应然"。还有第二个只读锚——代码现状（AS-IS）。** L0 是意图锚（不可改写），代码现状是事实锚（不可臆测）。SPEC 之后、DESIGN 之前插入 `SURVEY` 阶段：记录基线快照 → 盘点现状（带文件:行号与搜索命令）→ 把差距分为复用/新增/调整 → 对每个调整项做六层影响半径分析 → 导出 `REG-xx` 回归不变式（GWT 第四类型）。**没有现状勘察就不许写设计单元**，否则"改动边界"是猜的，AI 会幻觉复用、静默重复、或在看不见的地方破坏既有功能。"完成"因此是三重闭合：需求闭合（做全了）+ 行为闭合（做对了）+ 现状闭合（没重复、没破坏）。详见 `references/stages/SURVEY/codebase-reality.md`。

**文档分双轨**：人轨是三张决策卡片（意图确认/方案决策/收敛报告），由 AI 从机轨自动生成，人只看卡片、只做选择题；机轨是完整执行文档，给 AI 用。人轨是机轨的视图，不是独立维护的副本——这是避免"两份文档对不上"的关键。模板见 `assets/human-cards.template.md`。

**目标形态是尽可能无人值守的 loop。** 三处人工 review 中，找遗漏、补边界、查偏差这类验证性工作全部左移到各层自检并自动化；人只在机制检测出的异常下被打断，且以选择题形式给出，不是开放题。每次人工回答都沉淀为规则，让同类问题不再问第二次。机制详见 `references/autonomous-loop.md`。

**但"让 AI 自己 loop 到自己满意"有致命陷阱：共谋式收敛。** 写理解、写规格、写代码、验代码若共享同一上下文，整个链条会自洽地错下去，所有绿灯都不可信。因此 loop 必须引入三个外部锚点——只读的 L0 原文、互不可见的三视角独立理解、可执行的失败测试；并用对抗式三视角审查、金丝雀缺陷注入、信息增量门槛防止假收敛。AI 发现问题后自动回写 L1/L2（**L0 永远只读**）再继续 loop，直到代码与理解双重收敛。这是全套设计的难点，详见 `references/understanding-fidelity.md`。

**最后一环是 Harness 纪律：凭什么相信门禁的结论。** 本 skill 在真实工程上做过端到端实证（实证载体是一个 iOS/Swift 项目——载体平台不影响方法论，平台相关部分已全部收敛进适配包），暴露出方法论推演看不见的洞：原来的门禁只验文档格式，一份"复用不存在的文件、调用方 1 处（实际 3）、基线 128 passed（实际 3）、声称 internal（实际 public）"的造假文档竟然全部放行。于是增加三道硬约束——`verify_evidence.py` 把文档声称的事实回译到真实代码库逐条核对；`replay_gate.py` 把提案权与批准权分离（AI 可改，闸门裁决，实证中抓住"修好一个弄坏一个"）；`toolchain-probe.py` 实测本机能力而非臆测（实证中连 AI 自己都把"模拟器不可用"判错了，实际有 11 台）。核心信条：**Agent = Model + Harness，可靠性靠 harness 不靠等模型变强**。详见 `references/harness-discipline.md`。

## 何时使用

- 用 AI 生成非平凡功能代码，且代码与需求经常对不上
- 发现自己在同一段对话里反复澄清、反复让 AI 改同一类问题
- 需要把一次性的纠正沉淀为长期项目资产（规则、规格、测试用例）

不适用：改文案、调颜色、一次性原型等无需验收的琐碎改动——直接用 AI 做，不要走本流水线。

## 怎么被命中（入口的三条路）

「一句话启动」有个前提常被忽略：**skill 要先被加载，协议才有机会生效。** 加载不是命令，是检索——客户端把每个 skill 的 `name` 与 `description` 摆给模型，由模型判断这次任务该不该用它。所以「说一句话就自动开始」这句话，只在命中之后成立。

三条路，可靠性递减，**任何一条都能独立走通**：

| 路 | 怎么触发 | 可靠性 | 代价 |
|---|---|---|---|
| 显式点名 | 说 `按 trustee 跑` / `交给 trustee` / `照 trustee 来` | 最高：名字直接命中 `name` 字段 | 你得记得名字 |
| 常驻契约 | 项目 `AGENTS.md` 里有 trustee 入口段（`install.sh --with-agents` 注入） | 高：不依赖语义检索，每次会话都读到 | 要改一次项目契约文件 |
| 场景命中 | 说「按 docs/req.md 把这个功能做完，验收看 pytest」 | 中：靠 description 里的口语词撞上 | 既定上限：description ≤ 500 字符，装不下所有说法 |

**命中不了会静默降级**——它变成一次普通编码任务，照样能改代码，只是没有门禁、没有证据、没有交账。这是本 skill 最需要防的失败模式：它看起来在工作。和"门禁永远返回 0"是同一类问题，区别只是发生在加载之前。

因此有三条硬约定：

1. **加载即自报**。进入本协议后的第一句必须说明「我正在按 trustee 协议执行，当前在 X 阶段」，让人一眼看出命中与否。不说这句，人就无法区分"在跑协议"和"在普通聊天"。
2. **不假装命中**。任务只要求改一行、答一个问题、跑一次测试时，不要套用本协议。硬套会让门禁变成噪音，比不加载更糟。
3. **降级路径必须写给人**。命中失败时人手里要有一句确定有效的话——它不依赖检索，直接指向文件：

```
读 <技能根>/SKILL.md，按其中「一句话启动」执行：
需求文档 docs/req.md，只动 Billing，验收 pytest -q，别碰发票。
```

`<技能根>` 是安装位置，随客户端而异（`install.sh --where` 会打印）：`~/.claude/skills/trustee`、`~/.codex/skills/trustee`、`~/.workbuddy/skills/trustee`，或 `--target` 指定的目录。

这句话之所以确定，是因为它给的是**文件路径**而不是概念名。读文件是确定性动作，语义检索不是。

## 一句话启动（推荐入口）

人不需要读本 skill 的任何一篇文档。只需要说一句话：

```
把 docs/requirements/renewal.md 按 trustee 跑完，只动 Billing 模块，
验收看 pytest -q，别碰发票流程。
```

**触发说法**：`按 trustee 跑` / `交给 trustee` / `照 trustee 来` / `走整套流程`——出现任一即进入本协议，不要当成普通聊天任务处理。若你说的意思是「把这件事整体做完」而 AI 没有提到 trustee，说明没命中，用上节第三句咒语把它叫起来。

## 启动方式（三种都支持）

1. **显式 slash**：`/trustee <需求原文或一句话>`。skill 目录名即命令名；`user-invocable: true`
   与 `argument-hint` 让客户端把它列为可手动调用的命令。显式调用不依赖语义检索，最稳。
2. **自然语言**：`按 trustee 跑` / `交给 trustee` / `照 trustee 来` / `走整套流程`。
   不显式触发时可能退化成普通编码任务，这是最常见的「没命中」。
3. **脚本最短入口**：`kickoff.py --from <原文> --goal ... --not-do ... --accept ...`，
   适合已知必答项、想跳过对话直接立项的场景；常驻入口由 `agents_hook.py` 注入 AGENTS.md。

三种入口最终都落到同一个状态机，不产生分支流程。

## 输入意图路由（按语义，不按关键字）

运行中用户追加的任何话，先判断它改变的是哪一类东西，再选入口：

| 意图 | 判定问题 | 落点 | 是否回退 |
|---|---|---|---|
| 需求变化 | 「交付物要不要多做/少做/改行为？」 | `loopctl.py amend "..." --reason "..."` → `.trustee/CHARTER/change-log.md` | 回到 SPEC |
| 约束变化 | 「什么不可协商的规则变了？」如权限边界、合规、数据规则 | `loopctl.py constrain "..." --reason "..."` → `.trustee/CHARTER/constraints.md` | 回到 SPEC |
| 项目规范 | 「以后在这个项目里怎么做事？」如命令、工具、目录、风格约定 | `loopctl.py rule "..." --scope commands --write` → AGENTS.md | 不回退 |
| 执行建议 | 「这次 loop 怎么做得更好？」不改交付物与约束 | `loopctl.py advice "..." --scope ...` → `.trustee/feedback.md` | 不回退 |

**禁止靠关键词命中**：同一句话可能同时含两类意图，拆开分别处理；拿不准时用一个选择题问人，
不要擅自归类。机会成本排序：误把需求变化当执行建议最危险（会静默漏需求），
误把执行建议当需求变化次之（会制造无谓返工）。

四个成分：**原文路径** + **范围** + **验收口径** + **禁区**。缺哪个就问哪个，不自己编。

AI 收到后固定六步：

1. `kickoff.py --from <原文> --goal ... --not-do ... --accept ...`——条件表由脚本生成，**不要手抄模板**（抄错标题会被判成缺必答项，把格式问题误诊成内容问题）
2. 缺项则 exit 1，只列出真缺的那几项与对应参数；齐备则生成 `.trustee/CHARTER/charter.md` + `.trustee/CHARTER/raw.md` + `.trustee/state.json` + `.trustee/README.md`
3. 把 `.trustee/README.md` 第一节「我读到了什么」念给人，十秒确认
4. 按 `loopctl.py next` 逐层推进，每层跑门禁
5. 门禁 fail → 归桶 → 自修 → 重跑；同层累计 3 次才升级
6. VERIFY 全过 → 给收敛报告卡

仓库内跑用 `python3 scripts/kickoff.py`；安装后脚本在技能根，用 `python3 "$TRUSTEE/scripts/kickoff.py"`。**两者都不能写成 `scripts/...` 而假设 cwd 是仓库**——那是把人送到一个不存在的路径上。

## 文档布局：一次运行的全部产物只有这一个家

```
.trustee/                    ← 全部输出只落在这里，项目根不散落任何工件
  README.md          ← 人只看这一页：读到了什么、何时打断你
  state.json         ← 机器状态：loop 的唯一状态源，只有 loopctl.py 能改
  CHARTER/           ← raw.md（原文只读锚）、charter.md、change-log.md、constraints.md、intake.md
  SPEC/              ← spec.md、traceability.md、requirements-checklist.md、human-cards.md
  SURVEY/            ← reality-audit.md、baseline_tests.txt（+ 同名 .meta.json 来源戳）
  DESIGN/            ← workorders.md（L2 实施设计）、gwt.md（L3 验收契约）
  IMPLEMENT/         ← diff-audit.md（自主 diff 审计）
  VERIFY/            ← evidence.md、review.md、convergence.md、current_tests.txt
```

TRIAGE 不产工件，因此**不建目录**——空目录在 git 里不成立，还会让人以为「这一层有东西没写」。
它是归因状态，出口只有 `rework`。基线日志归 SURVEY、当前日志归 VERIFY：两份日志是不同阶段的产物，
1.9.0 曾把当前日志也记在 SURVEY，于是同一个目录里躺着两份互斥的日志。

**目录名为什么是阶段名而不是层号**：层与阶段是多对多——DESIGN 一个阶段产 L2+L3
两层工件，CHARTER 是横切契约，SURVEY 是与 L0 并列的第二只读锚，TRIAGE 不产工件；
把层号当目录名，这四样就无处安放（历史上 `L3/` 一直没有归属就是这个原因）。
目录名与 `loopctl.py` 的状态名**逐字一致**，所以 `enter DESIGN` 与 `.trustee/DESIGN/`
天然对得上，零映射成本。层的归属没有消失，它降级为工件的属性，由
`references/ARTIFACT-MAP.md`（与 `scripts/paths.py` 同源生成）承载：ID 前缀、追溯矩阵、
`check_granularity.py` 的层位错配判定都以它为轴。

**只有一个写入位置**：路径一律由 `scripts/paths.py` 给出，脚本不许自己拼路径；
读取按 v3 阶段目录 → v2 层号目录 → v1 项目根 回退，所以升级布局不会让存量项目失联。
**裸文件名同样走解析**：`gate --test-log baseline_tests.txt` 在 v3 项目里会落到 `.trustee/SURVEY/`，
在旧项目里仍读项目根——不要求你记住这份文件属于哪一代。

**`.gitignore` 由你改，不由本 skill 改。** 一次运行的产物都在 `.trustee/`，但它该不该进
版本库是项目的决定：有人把 `spec.md` / `traceability.md` 当团队资产提交，有人只想留本地。
启动器只告知存在这个选择，不动你的契约文件——悄悄往别人的 `.gitignore` 写一行，
本身就是未被声明的副作用。要留在本地，自行加一行 `.trustee/` 即可。


**必答项只有四个**，恰好等于代码库里读不出来的东西：需求原文、目标、不做清单、验收口径。其余四项（范围边界 / 约束 / 已知现状 / 授权红线）都有保守默认值，因为都能由 SURVEY 勘察推出来。这就是"一句话"能成立的原因——**不是把门禁调松，而是把人该答的题压缩到代码说不出来的那四件**。

`kickoff.py` 缺项时 **exit 1 且一个文件都不写**。启动时把该问的问完，因为中途打断的代价是启动时的十倍。

人在整条流程里只会被问四类：意图冲突、业务取舍、连败 3 次、越授权红线。**没有第五类**——"我想跟你确认一下"不是升级理由，归不进这四类的，本来就是 AI 该自己定的。完整协议、断点续跑、以及三种"跑不动"的情况见 `references/one-shot.md`。

## 不可动摇的原则

1. **规格是唯一事实来源，且必须可验证。** 不可验证的规格等于没有规格。变更先改规格，再改代码；禁止反过来。
2. **写的人与验的人必须分离。** 验证由全新上下文的独立角色执行，只看规格和 diff，不看作者的推理过程。AI 说"做完了"不算完成，证据包才算。
3. **返工必须归桶回流，不许在对话里打补丁。** 每一类返工回到它该去的那一层文档，让同类错误只犯一次。
4. **完成度必须可反推，且分母用上层节点总数。** 未承接即遗漏，未证明即未完成；AI 自报不计入完成度。任何一层有缺口，就不能声称上游需求已完成。
5. **验证左移，人工只在异常时介入。** 每层产出者不自验，由独立自检角色在本层就地修复；默认自动放行，仅机制检测出的异常升级给人。人工的成本必须随需求积累单调下降，否则 loop 不成立。
6. **loop 不得用自己的输出当自己的验证基准。** 理解须经三视角交叉比对，审查须分一致性/回溯/遗漏三路且盲审，review 可信度须用金丝雀召回率测量，无信息增量的轮次不算收敛。没有外部锚点的"无分叉"是自欺。
7. **每层都是上一层的解释与补充。** 下层条目必须挂 parent ID 并标 `[解释]`/`[补充]`/`[新增]`；新增必须先回写上层。禁止静默扩大需求。
8. **完成必须三重闭合：需求 + 行为 + 现状。** 覆盖缺口为零不等于完成——还要证明没有重复实现、没有破坏既有功能。改代码前先读现状并留证据；每个调整项都必须有影响半径与回归不变式；回归证明不接受 AI 自报。
9. **文档声称的事实必须回译核对，不能只验格式。** AI 写"命中 3 处""复用某文件:42""基线 128 passed"都必须能被机器回译到真实代码库/测试日志核实。只验格式的门禁等于让嫌疑人自己写不在场证明。
10. **提案权与批准权分离。** AI 可以发现问题、起草修复、回写文档（提案权），但不能自己批准转正。写回长期记忆/契约前必须由独立重放闸门裁决——实证中 55% 的自我修复是"修好一个弄坏一个"。AI 自述"我修好了"不算数，重放结果才算。

## 文档双轨：谁看什么

| 轨道 | 文档 | 读者 | 谁写 | 目标 |
|---|---|---|---|---|
| 人轨 | H1 意图确认卡 / H2 方案决策卡 / H3 收敛报告卡 | 人 | AI 从机轨自动生成 | 一屏看完，只做选择题 |
| 机轨 | spec / design / tasks / traceability / evidence / review / convergence | AI | 各阶段 Agent | 无歧义、可执行、可验证、可追溯 |

**人轨是机轨的视图，不独立维护。** 每层自检后自动刷新对应卡片；人只需要看卡片上的异常点和选择题。卡片模板 `assets/human-cards.template.md`，架构规则 `references/document-architecture.md`。

## 五流程总览（操作性入口）

```
IMPLEMENT 产代码
  → ① 自主 diff（范围/风格/测试覆盖自检，Diff Auditor）
  → ② AI review（A 一致性 / B 回溯 / C 遗漏，三路盲审）
  → ③ 验证（逐条验收 + 证据包 + 金丝雀 + 完成度反推）
  → 有问题：④ 回写（归因到层 → 改 L2/L1 → 标失效 → 刷新人轨卡片）
  → ⑤ 重新 loop（只重跑受影响层 → 收敛判据 → 升级或继续）
  → 无问题：DONE
```

- **① 自主 diff**：`diff-audit.md`，拦截范围越界、夹带、约定违反、测试缺失；这是替代人肉看 diff 的主力。
- **② AI review**：`review.md`，三路信息源互不相同；B 类专抓"正确实现了错误规格"。
- **③ 验证**：`evidence.md` + 完成度报告；三脚本全过 + 金丝雀召回 ≥ 2/3。
- **④ 回写**：四要素（原因/影响面/版本号/关系标记）+ 标失效 + 刷新卡片；L0 只读。
- **⑤ 重新 loop**：从受影响层重跑，信息增量检查防自洽空转，三振出局。

每一步的输入/输出/门禁/失败路径见 `references/execution-flows.md`；状态推进与断点续跑由 `scripts/loopctl.py` 固化（见下文「持久化 loop」）。**人只在卡片上的异常点被找**——这是减少人工介入且不失控的关键。

## 流水线状态机

主 Agent 只维护状态、驱动自检循环、汇总证据；具体工作交给对应阶段。**门禁默认由自检放行，人不是在固定节点签字，而是在异常时收到选择题。**

| 状态 | 工件层级 | 产出物 | 自检（产出者之外执行） | 升级条件 |
|---|---|---|---|---|
| CHARTER | 横切 | AGENTS.md / CLAUDE.md + **命令契约（五槽位）** | `detect_platform.py` 定平台 → `toolchain-probe.py` 输出 build / test / **test-log** / lint / coverage 的可执行命令；契约只含无法从代码推断的事实 | 无 |
| SPEC | L1 需求规格 + L0 链接 | spec.md（**用户故事 + EARS 验收标准，≤2000 字**）+ traceability（L0 清单、L0→L1 链接）+ convergence（三视角比对）+ **H1 意图确认卡** | `check_spec.py`（模糊词/维度标签/无残留 [NEEDS CLARIFICATION]）+ `check_l0.py`（L0 锚点/覆盖/解释契约/事实保真）+ 三视角交叉比对 + 澄清回合已消解 + L0 覆盖缺口=0 | 分叉无法消解、意图冲突、业务取舍（Open Questions 选择题） |
| **SURVEY** | AS-IS 事实锚 | reality-audit.md（基线快照 + **逐 case 基线日志** + C-xx 差距矩阵 + 变更三分法 + 影响半径 + REG 索引）**并与维度标签交叉印证**（标 D-DATA 却无存量勘察→拦截） | `check_reality.py`（格式 + **基线日志存在且 case 数属实**）+ **`verify_evidence.py reality-audit.md <项目根> --test-log <基线日志>`**（回译核对事实：文件/行号/命中数/可见性/基线数字） | 代码现状与需求严重不符、需人做架构取舍 |
| DESIGN | L2 实施设计 + L3 验收契约 | workorders.md（结构/组织，**引用 C-xx**）+ gwt.md（验收契约，含 **REG-xx**）+ traceability（DS/AC 链接、关系标记）+ **H2 方案决策卡** | `check_units.py` 各查一遍 + L1/L2 覆盖缺口=0 + 依赖无环（含横向引用校验）+ 失败样例 + 每个 DS 引用 C-xx | 需新架构决策、业务取舍 |
| IMPLEMENT | L4 代码 | 代码 + 测试 + 证据片段 + `diff-audit.md`（① 自主 diff） | 失败测试先行、build/test 全绿、diff 在范围内 | 连败 3 次 |
| VERIFY | L4 证据 | evidence.md + review.md（② 三路审查）+ 完成度报告 + convergence + **H3 收敛报告卡** | ③ `check_evidence.py` + `rollup_coverage.py traceability.md reality-audit.md`（需求+现状闭合）+ `check_convergence.py` + 金丝雀 + **`replay_gate.py <基线测试日志> <当前测试日志> --require-green`**（批准权：现在全绿且受保护行为零回归，九种格式自动识别） | 连败 3 次、金丝雀召回持续低、连续空转、越红线 |

> **门禁代号**：`G1` = SPEC 出口、`G2` = DESIGN 出口、`G3` = VERIFY 出口。模板里写 `G1-PASS` / `G1 放行` 都指 `loopctl.py gate SPEC pass --artifact spec.md`（**gate 自己跑 check_spec**，并绑定产物版本指纹）。**人不签字**，只在 H1/H2/H3 卡片上提异议——签字制只在团队尚未建立信任时作为过渡。

L1 是"需求的初解释 + 设计约束"，**不写方案**——方案属于 L2；**L2 实施设计回答怎么拆、怎么做**（模块/接口/状态机/依赖），**L3 验收契约回答怎么证明做对了**（可观测行为 + 失败样例）。GWT 不是拆解文档——它表达不了模块划分、接口签名、工作依赖，硬塞进去只会两头不讨好。跳过 L2/L3 直接实现必然遗漏。

流程（每层内部先跑自动收敛循环，最多 3 次）：
`CHARTER → SPEC(L1) → SURVEY(现状勘察) → DESIGN(L2设计单元+L3验收契约) → IMPLEMENT(L4代码) → ①自主 diff → ②AI review → ③验证（三重闭合）→ DONE`
失败 → ④回写（归因到层、标失效、刷新卡片）→ ⑤重新 loop（只重跑受影响层）→ 收敛判据；连败 3 次或触发升级条件 → 卡片上向人发选择题。

**回写闭环**（VERIFY 发现理解/规格层问题时）：AI 自动回写 L2 → 必要时回写 L1（带原因、影响面、版本号，append-only）→ 标记失效的追溯链接与证据 → 从受影响的层重跑整条链路，而不是在 L3 打补丁。**L0 干系人需求永远只读**；发现 L0 本身矛盾只能升级给人。收敛判定用 `check_convergence.py`，须同时满足代码侧、理解侧、loop 侧三组条件，详见 `references/understanding-fidelity.md`。

**回写的批准闸门**：回写后准备写回 CHARTER/长期记忆前，必须跑 `replay_gate.py <基线测试日志> <回写后测试日志>`——这是提案权（AI）与批准权（闸门）分离的物理边界。闸门逐 case 对比，任何基线 PASS 的行为变 FAIL/消失即否决回写，连带本次修复一并驳回（防止"修好一个弄坏一个"沉淀成长期错误前提）。只有闸门放行的回写才允许沉淀为规则。

人工签字只有在团队尚未建立信任时作为过渡保留；默认模式是"沉默即通过 + 事后可追责"。

## 命名与职责：唯一权威

同一概念两个名字，AI 就会当成两件事；两个概念一个名字，验收就会串味。因此命名、ID 前缀、每层的 owns / does-not-own、层间交接契约，全部收敛到 `references/naming-system.md`，其他文档只引用、不另造同义词。

| 层 | 正式名 | ID | 核心职责（只此一件） | 明确不负责 |
|---|---|---|---|---|
| L0 | 干系人需求 | `RQ-` | 记录谁要什么、为什么 | 解释、方案、验收写法 |
| L1 | 需求规格 | `RS-` | 解释需求 + 边界/非目标 + 可量化验收 + 设计约束 | 模块划分、接口签名、任务切片 |
| L2 | 实施设计 | `DS-` | 怎么拆、怎么做、依赖与改动边界 | 验收判据、发明业务规则 |
| L3 | 验收契约 | `AC-`（`REG-`） | 怎么证明做对了、失败长什么样 | 拆解、设计决策、实现方式 |
| L4 | 实现证据 | `EV-` | 代码 + 测试 + 可复核证据 | 改验收标准迁就实现、自批完成 |

**L1 与 L2 的边界最容易糊**：L1 允许写"设计约束"（必须离线可用、必须兼容某个最低运行环境这类不可协商项），不允许写"方案"（用什么架构、怎么分层）。约束是需求的组成部分，方案是设计决策——混在一起，人 review 时既看不到纯需求，也审不了真方案。

四个变更维度同样有唯一定义：`D-VISUAL` 视觉呈现 / `D-INTERACTION` 交互行为 / `D-DOMAIN` 领域逻辑 / `D-DATA` 数据与持久化；契约与质量属性是横切标签 `X-INTERFACE` / `X-NFR`，不设第五维。旧名（D-DESIGN/D-UI/D-LOGIC）与旧 ID（O/N/W/G/E）由脚本双读，迁移表见命名文档。

## 持久化 loop：让状态活过上下文

SDD 工具的通病是**状态留在对话里**：换会话、上下文压缩、隔天继续，AI 就不知道上一轮卡在哪、试了几次、哪个门禁没过，只能靠人复述——这是"没法持续 loop"的机械原因。解法是把状态外置：

```bash
python3 "$TRUSTEE/scripts/loopctl.py" init <feature>   # 建 .trustee/state.json
python3 "$TRUSTEE/scripts/loopctl.py" next             # 新会话第一句：我该做什么
python3 "$TRUSTEE/scripts/loopctl.py" gate DESIGN pass --artifact workorders.md  # 结论来自脚本，且绑定产物版本
python3 "$TRUSTEE/scripts/loopctl.py" enter IMPLEMENT  # 只有门禁 pass 才允许推进
```

`$TRUSTEE` 指技能根（`TRUSTEE=$(install.sh --where)`）。**不要写成 `scripts/loopctl.py`**——cwd 是你的项目，那里没有这个文件。

| 机制 | 规则 |
|---|---|
| 状态外置 | `.trustee/state.json` 记录状态、尝试次数、门禁结果、待答问题、已沉淀规则 |
| 状态封印 | 只有 `loopctl.py` 能改状态：history 带 `prev` 哈希成链、可裁决字段另有摘要。手改会让 `status` 报「校验失败」并拒绝推进（1.9.1 起） |
| 推进许可 | 当前层门禁 `pass` 才允许 `enter` 下一层；跳过即拒绝 |
| 失败预算 | 同层连续 fail 3 次 → `BLOCKED`，强制人工选择题，禁止无限自愈 |
| 返工定向 | VERIFY 失败只能进 `TRIAGE`，再由 `rework` 指明回退层并记录原因，不许在 VERIFY 里直接改代码 |
| 断点续跑 | 任何新会话先跑 `next`，不需要复述历史 |
| 规则沉淀 | `answer --rule` 把人的选择写成规则；不带 `--rule` 会显式警告 |

这七个机制合起来，才使"尽可能无人值守"成立：脚本能判的自动放行，脚本判不了的才找人，且找人的形式是选择题。语义与命令的完整对照见 `references/loop-controller.md`。

## 门禁自身的可靠性（自检矩阵）

一个永远返回 0 的门禁比没有门禁更危险——它让人更放心，实际什么都没查。所以门禁本身也是被评测对象：

```bash
python3 scripts/selftest.py        # 194 条检查 / 48 个用例集，正向必须放行、负向必须拦截
```

| 目录 | 作用 | 失败含义 |
|---|---|---|
| `selftest/cases/golden/` | 填好的完整工件，八个脚本须全部 exit 0 | 门禁在误报，会训练用户绕过门禁 |
| `selftest/cases/neg-*` | 每类缺陷的最小反例，须被指定脚本拦截 | 门禁在漏报，绿灯不再可信 |
| `selftest/cases/release` \| `legacy-format` | 发布物齐备、旧格式仍可读 | 升级破坏了存量项目 |

改任何脚本或模板后必须先跑它；误报与漏报都算失败，不许"调低期望让它变绿"。

## 返工归桶表（核心）

价值密度最高的一张表。收到任何返工意见时，先归类，再决定去向。

| 返工类型 | 归属层 | 回流动作 | 重新进入 |
|---|---|---|---|
| 需求实现遗漏 | SPEC | 在 spec.md 补需求条目与验收标准 | SPEC（影响设计则再到 DESIGN） |
| **现状勘察遗漏**（没搜到已有实现/调用方） | **SURVEY** | 在 reality-audit.md 补 C-xx、勘察证据与影响半径 | SURVEY → DESIGN → IMPLEMENT |
| **回归破坏**（改坏既有功能） | **SURVEY + DESIGN(L3)** | 补影响半径层与 REG-xx，重跑基线测试 | SURVEY → DESIGN → IMPLEMENT → VERIFY |
| 拆解/设计遗漏 | DESIGN(L2 实施设计) | 在 workorders.md 补设计单元，标 parent 与关系 | DESIGN → IMPLEMENT |
| 验收覆盖遗漏 | DESIGN(L3 验收契约) | 在 gwt.md 补 GWT（含失败样例），挂到 W | DESIGN → IMPLEMENT |
| 需求边界遗漏 | SPEC | 补异常/边界/并发场景 | SPEC，随后补测试用例 |
| 设计方案变化 | DESIGN(L2 实施设计) | 在 workorders.md 改决策并注明原因 | DESIGN → IMPLEMENT |
| 代码风格/约定 | CHARTER | 在 AGENTS.md 或 rules 加一条硬约定 | 仅重跑受影响的 task |
| 代码质量/缺陷 | IMPLEMENT | 写失败测试复现，再修 | IMPLEMENT → VERIFY |
| 隐性设计约束 | CHARTER + SPEC | 沉淀为约束条目并标注来源 | CHARTER + SPEC |
| **维度混装**（视觉改动想用逻辑测试验收、碰存量数据却标新增） | SPEC | 拆条并按维度重写 AC（DATA 要迁移 AC，VISUAL/INTERACTION 要走查类证据） | SPEC → SURVEY 交叉印证 → DESIGN |

一条意见横跨多类时，拆成多条分别归桶，不允许笼统记一句"改一下"。

## 自动收敛与异常升级

每层内部跑受限循环：产出 → 独立自检 → 归桶 → 就地修复 → 重跑自检，最多 3 次，跨修复累计不重置。能自动修的（模糊词、缺边界、缺 GWT、覆盖缺口、格式结构、测试失败）进循环；不能自动修的（意图冲突、业务取舍、新架构决策、越红线）直接升级。

**升级请求必须是选择题，不是开放题。** 格式：失败的验收条目 + 已尝试的修复 + 根因假设 + 2–3 个选项及各自代价 + 推荐项。人 10 秒能答，而不是从头读一遍文档。

**每次人工回答后必须沉淀**（否则升级次数不会下降，无人值守是空话）：澄清的词 → CHARTER 术语表；选定的方案 → 架构决策记录；指出的边界 → 通用边界清单；代码风格纠正 → AGENTS.md Gotchas。

三振出局是硬停止条件：连败 3 次即停止自我修复，结构化升级给人，禁止无限循环污染上下文。

## 工具适配层（方法论与工具无关）

定义的是流程与产物契约，不绑定具体工具。按所用工具选择原语：

- **具备 subagent + hook 的工具**：只在 VERIFY 的 B 类回溯审查于必要时启用一个独立 subagent；CHARTER/SPEC/DESIGN 不启用 subagent。hook 可自动触发 build/test，但门禁结论仍以脚本 exit code 为准；PR 阶段 AI 审查只给结论、不自动合并。
- **仅有规则文件的工具（Cursor/Copilot）**：用 AGENTS.md + rules 固化契约；VERIFY 退化为独立会话 + 强制自检清单，人工执行证据检查脚本。
- **仅对话的工具**：以新开会话模拟独立验证；每阶段产出物全部落盘为文件，靠文件交接而非上下文记忆。

无论何种工具，都必须保留：产出物落盘、门禁放行、返工归桶、三振出局。缺一项，闭环即失效。

## 平台适配层（方法论多端复用）

五层模型、三重闭合、收敛判据是**平台无关**的；构建命令、测试框架、隐性耦合、AI 能力边界是**平台相关**的，全部收敛进适配包。

**验收命令由探测得出，不由人告知。** 测试命令躺在 `Package.swift` / `pyproject.toml` / `package.json` / `go.mod` 里，是代码库事实，不是人的意图——所以它不在"必答四项"里，也不该在 VERIFY 阶段回过头问人。取值顺序固定：`AGENTS.md` → 适配包 → 探针实测 → 都没有才升级，且问完必须写回契约。规范见 `references/command-contract.md`。

1. **CHARTER 阶段**跑 `python3 scripts/detect_platform.py <项目根>`，确定性识别平台，并**只报告真实存在的适配包**——检测到却没实现时明确失败，不给一个打开就是 404 的路径。
2. `python3 scripts/toolchain-probe.py --root <项目根>` 输出**五个槽位的可执行命令**（build / test / test-log / lint / coverage），DEGRADED 项带上必需参数，直接粘进项目契约。`test-log` 不可缺省：它是批准权闸门唯一的输入。
3. 加载对应适配包（已实现 **ios / android / java / web-js / python / go / rust** 七个），把实测命令、证据强度映射、隐性耦合清单、AI 能力边界写进项目契约。
4. 新增平台 = 按适配包八项契约字段实现新包 + 在两处脚本注册信号与探测组 + 给 `replay_gate.py` 补解析器 + **加自检用例**。步骤见 `references/platform-adapter.md`。

判断口诀：**换一个平台这句话还成立吗？成立→方法论；不成立→适配包。**

`replay_gate.py` 的格式支持是这条链路的硬约束：它认 `xctest` / `swift-testing` / `pytest` / `go` / `cargo` / `junit` / `jest` / `unittest` / `tap` 九种，认不出时用 `--format` 指定或 `--pattern` 给自定义正则。**认不出就明确报错，绝不静默放行**——放行等于把 55% 回归放进来；反过来，只认一种格式则会把其他平台永久否决，闸门退化成路障。

## 变更维度：先分类，再验收

拿到需求先打维度标签——**四个维度的验收条件形态完全不同，混在一起验收必然漏验收**：

| 维度 | 信号 | 验收形态 | 主证据 |
|---|---|---|---|
| D-VISUAL 视觉呈现 | 设计稿/标注/样式变更 | 对照标注逐项核对（量化到色值/间距/字号） | manual/review + snapshot |
| D-DATA 数据与持久化 | schema/存储/迁移/存量 | 迁移测试（旧数据可读、幂等、可回滚）+ 存量兼容 | auto（迁移测试） |
| D-DOMAIN 领域逻辑 | 业务规则/计算/状态流转 | EARS/GWT 逐条 + 失败样例 | auto（单元/属性测试） |
| D-INTERACTION 交互行为 | 页面结构/交互流程/状态呈现 | 四态覆盖（加载/空/失败/成功）+ 交互 AC | UI 测试（有限）+ manual 走查 |

规则：一条需求可含多维但每维各有 AC 与证据；多维拆不了按最高风险验收（D-DATA > D-DOMAIN > D-INTERACTION > D-VISUAL）；**碰存量数据却标"新增/D-DOMAIN"是最危险的伪装**，SURVEY 交叉印证拦截。每条 RS-xx 的维度标签由 `check_spec.py` 强制，GWT 的维度×证据兼容由 `check_units.py` 强制。详见 `references/change-dimensions.md`。

## bundled resources 使用方式

**references/**（按需加载，不要一次全读）

分组规则：**只在单个阶段加载**的文档进 `stages/<阶段>/`，目录名取七个阶段之一（`CHARTER` / `SPEC` / `SURVEY` / `DESIGN` / `IMPLEMENT` / `VERIFY` / `TRIAGE`，与 `loopctl.py` 的状态名、`.trustee/` 下的输出目录**三者逐字一致**）；**跨阶段会被多次引用**的留在根目录。禁止在 stages 里复制根目录文档。

下面两张表就是索引：**第二列回答「什么时候加载」**。某工件属于哪个阶段、哪一层、归哪个门禁裁决，查 `ARTIFACT-MAP.md`，不靠目录名猜。

**按阶段看更省事——每个阶段真正必读的只有 1–2 篇，其余都是按需**：

| 阶段 | 开工必读 | 按需（触发条件写在括号里） | 该阶段门禁 |
|---|---|---|---|
| CHARTER | `one-shot.md`（第一次用）→ `stages/CHARTER/contract.md` | 适配包 `adapters/<平台>.md`（探针判了平台）、`command-contract.md`（要写 AGENTS.md） | `toolchain-probe` |
| SPEC | `stages/SPEC/spec.md` + `change-dimensions.md` | `layer-model.md`（争 L2/L3 边界）、`granularity-ladder.md`（写不下去） | `check_spec` `check_l0` `check_granularity` |
| SURVEY | `stages/SURVEY/codebase-reality.md` | `layered-traceability.md`（质疑完成度）、`harness-discipline.md`（结论站不住） | `check_reality` `verify_evidence` |
| DESIGN | `stages/DESIGN/design.md` | `granularity-ladder.md`、`document-architecture.md`（人轨卡片） | `check_units` `check_granularity` |
| IMPLEMENT | `stages/IMPLEMENT/implement.md` | `execution-flows.md`（不知道现在该做什么） | `replay_gate` |
| VERIFY | `stages/VERIFY/verify.md` | `understanding-fidelity.md`（review 准不准）、`metrics.md` | `check_evidence` `check_convergence` `rollup_coverage` |
| TRIAGE | `state-machine.md` | `loop-controller.md`（断线/换会话） | 不设门禁，出口是 `rework` |

**35 篇文档里没有"通读"这件事**：7 篇阶段文档各管一段流程，21 篇根文档是被问题触发的（"L2 和 L3
到底谁写什么"→ `layer-model.md`），7 篇适配包由 `detect_platform.py` 选定。按这张表加载，
一次会话实际读到的通常不超过 3 篇。

### 跨阶段文档（`references/` 根目录，任何阶段都可能加载）

| 文档 | 什么时候加载 | 管什么 |
|---|---|---|
| `ARTIFACT-MAP.md` | 想知道某文档/工件属于哪个阶段、哪一层、归哪个门禁 | 「阶段 × 层 × 工件 × 门禁」总表，由 `python3 scripts/paths.py` 生成，与代码同源不漂移 |
| `one-shot.md` | **第一次用本 skill 时只读这篇** | 入口协议：四个成分、AI 的固定六步、必答项为何只有四个、人被问的四类边界、换会话怎么用 `status` 接上、三种跑不动的情况 |
| `naming-system.md` | **出现命名或 ID 前缀分歧时以它为准**（唯一权威） | 五层正式名与英文对标、ID 前缀、每层 owns / does-not-own、层间交接契约、四维命名与边界裁决、旧名迁移表 |
| `granularity-ladder.md` | 觉得「这层写完了但其实还没法执行」时 | 为什么必须逐层下沉、四类不确定性各 7 项必答（28 项＝AI 会自己发明的东西全集）、下沉不足与过度的判别话术、DoR 就绪判据、合法跳层条件 |
| `layer-model.md` | 争论「L2 与 L3 各写什么」「GWT 里该不该有设计」时 | 为什么 GWT 不能当拆解/设计文档；五层职责划分、ID 体系、变更频率差异 |
| `document-architecture.md` | 拿不准某内容该进机轨还是人轨卡片时 | 双轨分工、下层是上层的解释/补充/新增、新增必须回写、三张人轨卡何时生成 |
| `change-dimensions.md` | **写 SPEC 前给需求打维度标签时必读** | 四维度（D-VISUAL / D-DATA / D-DOMAIN / D-INTERACTION）分类信号、分维度 AC 模板、组合拆条规则、与 SURVEY 的交叉印证 |
| `command-contract.md` | **VERIFY 不知道该跑什么命令时读** | 五个槽位定义、取值顺序（AGENTS.md → 适配包 → 探针 → 升级）、为何测试命令不该问人、`test-log` 为何不可缺省 |
| `execution-flows.md` | **不知道「现在该做什么」时查这里** | 五流程（自主 diff / AI review / 验证 / 回写 / 重新 loop）的输入、输出、门禁、失败路径与人轨刷新时机 |
| `state-machine.md` | 推进流程或卡住时 | 各状态进入/退出条件、角色职责、转换规则 |
| `loop-controller.md` | loop 断线或换会话时 | 状态外置、门禁裁决、三次失败升级、跨会话续跑、反模式与收敛度量 |
| `layered-traceability.md` | 对「完成度」这个数字有疑问时 | 五层双向追溯、完成度反推公式、覆盖缺口与兑现缺口 |
| `understanding-fidelity.md` | **想提升理解与 review 准确度时先读**（最难也最关键） | 共谋式收敛陷阱、三视角交叉比对、对抗式三路审查、金丝雀元验证、信息增量门槛、回写纪律、收敛判据 |
| `autonomous-loop.md` | 想减少人工介入时先读 | 自检左移、自动收敛循环、异常升级（选择题）、规则沉淀飞轮、自动化程度自检表 |
| `harness-discipline.md` | **想让 loop 的结论站得住时先读这个** | 「结论可信」靠 harness 不靠模型：实证暴露的三个洞、五条纪律（提案/批准分离、评结果不评路径、pass^k、状态外置、指针供给）。实证细节在档案里，本文只留跨平台结论 |
| `e2e-validation-findings.md` | 质疑「门禁结论哪来的」，或**新增门禁前想知道踩过什么坑** | 两轮实证的原始记录：A–E 是 v1.8.0 三工程（Python/Node）问题归桶，文末附录是 v1.5 iOS/Swift 载体轮。**结论可跨平台复用，命令与版本只属于各自载体** |
| `harness-survey.md` | **动手造新机制前先翻一眼**，避免重新发明轮子 | 一轮外部调研的**存档**（2026-12-03）：评测回归 / 编排状态 / 追溯三类轮子哪些能借、Anthropic 的一手 harness 经验、一张带状态的落地清单。**与 `tooling-map.md` 的分工**：选型结论查 `tooling-map.md`，调研出处查本文——两者都容易被当成工具选型文档 |
| `tooling-map.md` | **决定某项检查该自建还是接现成工具时读** | 成熟工具采纳地图（Vale / INCOSE GfWR 42 条 / OpenFastTrace / Muter）：逐阶段采纳级别、四个重点工具的评估与限制（含 Vale 对中文分词的真实边界）、OFT 强在哪（`predated`/`outdated`）、什么时候别用现成的 |
| `methodology-map.md` | **长期维护必读** | 每层对标的业内方法论（SDD/EARS/BDD/C4/ADR/测试金字塔/变异测试）、演进方向、采纳原则 |
| `metrics.md` | 需要证明流程确实改善了时 | 五维评分与返工分桶统计 |
| `platform-adapter.md` | **新增平台适配包时读** | 适配包八项契约字段与新增步骤；表内落点以 `ios.md` 为样例（唯一经本机实测的包），其余六包结构相同、均标注首次使用须探针校准 |

### 阶段专属文档（`references/stages/<阶段>/`，只在该阶段加载）

| 阶段目录 | 文档 | 什么时候加载 | 管什么 |
|---|---|---|---|
| `CHARTER/` | `contract.md` | 建立或修订常驻契约时 | `AGENTS.md` 写法原则（平台无关）——平台专项一律从适配包加载 |
| `SPEC/` | `spec.md` | 进入 SPEC 时 | AC-centric SDD 澄清：用户故事 + EARS 验收标准、澄清回合、`[NEEDS CLARIFICATION]` 机制、维度标签、验收映射 |
| `SURVEY/` | `codebase-reality.md` | **进入 SURVEY 时必读** | 第二只读锚（代码现状）、SURVEY 五步法、变更三分法、六层影响半径、`REG-xx` 回归不变式、三重完成判据。想知道「AI 凭什么说完成了」读它 |
| `DESIGN/` | `design.md` | 进入 DESIGN 时 | 调研方法、澄清问题、测试分层原则；具体结构见 `workorder.template.md` / `gwt.template.md`（本阶段产 L2 与 L3 两层工件） |
| `IMPLEMENT/` | `implement.md` | 进入 IMPLEMENT 时 | L4 代码侧的 TDD 闭环、范围纪律、证据片段 |
| `VERIFY/` | `verify.md` | 进入 VERIFY 时 | 独立验证流程、证据强度分级、三振出局细节 |
| `TRIAGE/` | `triage.md` | 收到返工意见时 | 返工归桶判定流程、隐性约束沉淀方法 |

**适配包（`references/adapters/`，七个）**：`ios.md` / `android.md` / `java.md` / `web-js.md` / `python.md` / `go.md` / `rust.md`。**由 `detect_platform.py` 选定，不要手选**——它只报告真实存在的包，检测到但没实现时明确失败。七包必备八项编号小节（识别信号 / 能力探测 / 命令契约 / 证据强度映射 / 隐性耦合清单 / AI 能力边界 / SURVEY 勘察映射 / 测试策略约定）——`check_release.py` 会拦住缺项的包；`ios.md` 另有两节（AGENTS 片段、平台禁令），因为它是唯一跑过端到端实证的载体。换一个包不用重学期结构。Java 与 Android 共用 Gradle，靠 `AndroidManifest.xml` 分流；**未实测的命令必须自曝，不能伪装成实测过**。

**assets/**（模板，复制后填写；填好的完整样例见 `selftest/cases/golden/`，可直接复制改造）
- `intake.template.md`：**条件表**（一句话启动的唯一输入）。八字段，四个必答（原文/目标/不做清单/验收口径）。**这张表默认由 AI 填**，人只在必答项填不出来时补——人看到的是"三个问题"而不是"一张空表"。
- `requirements-checklist.template.md`：**需求的单元测试**（对标 Spec Kit checklist）。30 条问句，按意图/可判定性/一致性/覆盖/CON/维度专项分组；`[x]` 只代表需求质量达标，不代表功能实现。禁止写成"验证某功能是否工作"，由 `check_granularity.py` 拦截。
- `vale/`：**Vale 配置与中文规则集**（`.vale.ini` + `styles/DomainSpec/`）。把 INCOSE R7（模糊词）/R8（逃生条款）/R9（开放结尾）/R10（冗余不定式）做成声明式规则，语法感知（跳过代码块），可接 CI 与 pre-commit。用法：`vale --config assets/vale/.vale.ini spec.md`。
- `AGENTS.template.md`：项目常驻契约模板。**平台无关**：命令契约段由 `toolchain-probe.py --emit-agents` 生成后原样粘贴，平台专项一律从适配包加载
- `human-cards.template.md`：**人轨三卡**（H1 意图确认 / H2 方案决策 / H3 收敛报告），AI 自动生成，人只做选择题
- `traceability.template.md`：**五层追溯矩阵**，RQ/RS/DS/AC/EV 稳定 ID + 关系标记 + L0→L1→L2→L3 链接，设计单元表含 C-xx 引用，REG 作为 GWT 第四类型
- `reality-audit.template.md`：**SURVEY 现状审计**，基线快照 + C-xx 差距矩阵 + 变更三分法 + 六层影响半径 + REG 索引
- `convergence.template.md`：**收敛判据记录**，三视角比对、金丝雀召回、A/B/C 审查、回写与 loop 轮次
- `spec.template.md`（L1，**用户故事 + EARS AC + 维度标签 + Open Questions**）、`workorder.template.md` + `gwt.template.md`（L2/L3，GWT 带维度标签）、`evidence.template.md` + `review.template.md`（L4）

**scripts/**（确定性检查，交给脚本而非 LLM）

**21 个脚本里你只手敲四个**：`kickoff.py`（启动）、`loopctl.py`（推进）、`selftest.py`（改完脚本后自检）、`install.sh`（装/卸）。其余 13 个是被 `gate` 自动调用的裁决器——写产物的时候不需要记得它们，门禁失败时它自己会报出是哪一条没过。

> 命令里的 `scripts/` 指**技能根**下的脚本目录，不是项目目录。仓库内跑 `python3 scripts/x.py`；安装后展开为 `python3 "$TRUSTEE/scripts/x.py"`（`TRUSTEE=$(install.sh --where)`，即技能根）。两者的 cwd 不同，混用会得到 `No such file or directory`。
- `kickoff.py intake.md [--feature 名] [--root .] [--force] [--dry-run]`：**一句话启动**——解析条件表，判定必答项是否齐备；缺项时 exit 1 且**不生成任何文件**，只输出"要问什么 + 其余项的默认值"；齐备时生成 `charter.md` + `.trustee/state.json` + `kickoff-report.md`（给人看：我读到了什么 / 将自动做什么 / 何时打断你）。必答项恰好等于代码库读不出来的四件事，其余靠 SURVEY 勘察，所以人只需答四题。
- `kickoff.py --from <需求原文> [--goal ...] [--not-do ...] [--accept ...]`：**最短入口**——直接从原文生成条件表，人不必手抄模板。缺项时报出的是真缺项（`--goal` / `--not-do` / `--accept`），不是"标题没认出来"；`intake.md` 已存在时拒绝静默覆盖。
- `agents_hook.py inject|remove|check [AGENTS.md] --skill-root <技能根>`：**常驻入口**——把入口写进项目契约文件，不依赖语义检索（description ≤ 500 字符装不下所有说法，命中不了会静默降级成普通编码任务）。幂等（重复注入替换不叠加）、可撤销（只删自己写的标记块）、可校验（块内记绝对路径，技能被移走后 check 明确报错而非留一段死指引）。
- `loopctl.py init|next|status|gate|enter|escalate|answer|rework|reset|amend|constrain|advice|rule`：**loop 状态机**——状态外置到 `.trustee/state.json`，门禁 pass 才允许推进，同层三次失败自动 BLOCKED，新会话跑 `next` 即可续跑。这是"持续 loop"的操作入口。`gate` 会自己跑裁决脚本；比测试日志的三层加 `--run-tests` 才会真执行测试并给日志盖来源戳，`--trust-log --note` 是显式降级（会长期显示在 `status` 里）。完整参数见 `loopctl.py --help`。
- `paths.py` / `migrate_layout.py`：**文档布局**——统一解析 `.trustee/<阶段>/` 与旧根目录路径，支持存量项目迁移。
- `check_l0.py <traceability.md> [--source ...] [--cases ...]`：**L0 保真闸门**——原文锚点、覆盖、解释契约、新增回写与数字/否定词漂移；`--cases` 跑声明式样例。
- `detect_platform.py <项目根>`：**平台识别**——CHARTER 阶段确定性入口，输出平台与应加载的适配包，绝不靠 AI 猜；**只报告真实存在的适配包**，检测到但未实现时明确失败并给新增指引。
- `toolchain-probe.py [--root .] [--platform X] [--json] [--emit-agents]`：**命令契约探针**——按平台输出 build / test / **test-log** / lint / coverage 五个槽位的可执行命令；`--emit-agents` 直接产出可粘贴进 `AGENTS.md` 的片段，状态分 AVAILABLE / DEGRADED / UNAVAILABLE，DEGRADED 必须带上附加参数。输出直接粘进 AGENTS.md，VERIFY 阶段从这里取命令，**不再回头问人**。
- `runtests.py [--slot test-log] [--out <日志>] [--cmd "<命令>"]`：**执行测试并盖来源戳**——命令取自 `AGENTS.md` 契约，输出由它自己捕获，并在旁边写 `<日志>.meta.json`（命令 / 退出码 / HEAD / 时间 / 日志 sha256）。`gate --run-tests` 调的就是它。1.9.1 起，`SURVEY`/`IMPLEMENT`/`VERIFY` 记 pass 的日志必须有这份 sidecar：没有它，日志就只是"AI 交来的一纸自述"，把基线复制成当前即可通过。
- `check_spec.py spec.md`：检查 L1 规格可验证性——散文规则（模糊词/逃生条款/开放结尾/未决标记/术语替换，**装了 Vale 就交给 Vale：带行列号且自动跳过代码块**，没装则退回内置词表）、验收结构（GWT/EARS）、**每条 RS 的维度标签与该维度强制 AC**、边界覆盖、需求 ID 映射、**残留 [NEEDS CLARIFICATION] 拦截**、**`CON-xx` 约束双向一致**（被引用 ↔ 已登记 ↔ 引用的 RS 存在）。
- `check_reality.py reality-audit.md [gwt.md]`：**SURVEY 格式门禁**——基线可复现、现状侧有文件:行号、勘察证据含命令、ADD 有搜索记录、MODIFY 有六层影响半径与 REG，并与 gwt.md 交叉校验 REG 强度（self 不算）。只验格式，须配合 verify_evidence.py。
- `verify_evidence.py reality-audit.md <项目根> [--test-log <测试日志>] [--mutation-report <mutation.json>]`：**SURVEY 事实门禁**——把文档声称的事实回译到真实代码库核对：文件是否存在、行号是否有效、搜索命中数是否属实、可见性声明（internal/public）是否自洽、基线数字是否等于真实测试日志。实证中抓出全部 5 项造假（幻觉文件/命中数/可见性/基线数字），诚实文档静默放行。**这是防"格式完美但事实造假"的关键**。传 `--mutation-report`（Muter 输出）时追加第五项：涉及文件存在存活变异体 → 说明测试对实现变更不敏感（改实现测试仍绿），该文件的"无回归"结论不可信，auto 证据须降级 review。
- `check_units.py <workorders.md|gwt.md> [traceability.md]`：按文件名自动识别——设计单元查 parent/规模/依赖/改动边界/验收契约指针/C-xx 引用，并校验依赖引用存在且无环；验收契约查 Given-When-Then/parent/类型/失败样例/REG 强度。传 traceability 时校验关系标记与"新增"的回写来源。
- `check_granularity.py <doc...>`：**层位错配门禁**——不查字段齐备（那是 check_spec/check_units 的事），只查"沉过头"或"没沉够"：L1 出现类名/方法签名/文件路径/DDL → 需求被方案绑架；L2 出现 待定/TBD/根据实际情况 → 结构不确定性残留（L3 会写不出可测判据）；L3 出现"功能正常/符合预期"、断言代码、无阈值质量属性 → 判据不可判定；需求质量清单出现"验证/测试"开头的实现式条目或非问句条目 → 清单退化成测试用例。按文件名＋内容特征自动识别层，定位到条目与行号。

- `check_evidence.py evidence.md spec.md`：检查 L4 证据包完整性——每条验收是否有证据、失败样例、测试日志引用。
- `rollup_coverage.py traceability.md [reality-audit.md]`：**三重闭合反推**——从 L4 证据经 L3 验收契约、L2 实施设计逐层推到 L1/L0，输出覆盖缺口、孤儿节点（反向追溯）与兑现缺口；传 reality-audit 时追加现状闭合度与回归缺口清单。分母用上层总数，AI 自报权重为 0；兼容旧四层格式。**同时做版本失效与矩阵缺陷判定**：`predated`（需求升到 `@2` 但链接仍指 `@1`）不计覆盖、`outdated`（证据针对旧版验收）不计分、`duplicate`（同 ID 同版本重复定义）、`unwanted`（表内 parent 与链接表不一致，挂错上层）、`transitive defect`（上游需求未 reviewed，下游证据不算完成）。这五项堵的是"改过之后还绿"——追溯矩阵最容易骗人的失效模式。
- `check_convergence.py convergence.md`：**收敛判定**——检查未消解分叉、金丝雀召回率、A/B/C 三类审查、回写四要素、连续空转。防"收敛到自洽"。

- `replay_gate.py <基线测试日志> <当前测试日志> [--require-green] [--allow-changed x,y] [--protected a,b,c] [--format X] [--pattern <regex>]`：**批准权闸门**——逐 test case 对比回写前后，基线 PASS 变 FAIL/消失即否决（防"修好一个弄坏一个"）。**平台无关**：内置 xctest / swift-testing / pytest / go / cargo / junit / jest / unittest / tap 九种解析器；认不出格式时明确报错（exit 2）而非静默放行；基线 PASS 但当前被 skip 也算否决（跳过等于不再验证）。实证中故意破坏 `saveRenewalDate` 后准确否决，恢复后放行；`--protected` 可限定受保护子集；`--require-green` 要求当前全绿（只比旧的全还绿会放过新增红灯）；`--allow-changed` 的豁免清单只能由 `gwt.md` 的 REG 块登记、`loopctl.py` 代传，不接受命令行临时给。断言被改松无法从日志发现，属已知盲点，靠 diff 审计与 review 证据兜。
- `selftest.py [--case NAME] [--list]`：**门禁的回归矩阵**——按 `selftest/cases/*/expect.json` 跑正向（golden 必须放行）与负向（六类缺陷必须拦截）用例，输出 `N checks, M unexpected`。**永远放行的门禁比没有门禁更危险**，改任何脚本或模板后必须先跑它。
- `check_release.py [--root .]`：**发布自检**——README/LICENSE/CHANGELOG 齐备、README 三节齐全、`name`/`install.sh` 的 `SKILL_NAME`/README 首行三处名字一致、description ≤ 500 字符。改名时最容易漏的就是这三处，互不一致会让装上的技能对上一个不存在的名字。

用法：每层自检时跑对应脚本（CHARTER→`toolchain-probe.py`，L1→`check_spec.py` + `check_granularity.py` + `check_l0.py`，AS-IS→`check_reality.py` + `verify_evidence.py ... <项目根> --test-log <基线日志>`（有变异报告再传 `--mutation-report`），L2/L3→`check_units.py workorders.md` 与 `check_units.py gwt.md` 各一次，并各跑一次 `check_granularity.py`，L4→`check_evidence.py` + `rollup_coverage.py traceability.md reality-audit.md` + `check_convergence.py` + `replay_gate.py <基线> <当前>`）。回写沉淀为长期规则前必过 `replay_gate.py`。**改动脚本或模板后必跑 `selftest.py`**；发布前跑 `check_release.py`。脚本失败则该层自动收敛循环继续，不进下一层。脚本"成功静默、失败才输出"，避免把数千行日志塞进上下文。

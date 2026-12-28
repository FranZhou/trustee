# 命名与职责契约：追溯层、阶段、槽位、ID 的唯一权威定义

> 本文件是**术语与职责的唯一事实来源**。其他文档一律引用这里的名称，不再自造同义词。
> 命名不是美观问题：同一个概念两个名字，AI 就会当成两件事；两个概念一个名字，验收就会串味。
>
> **先分清三套名字**：**槽位**（`spec.md` 等 33 份产物，流程唯一对象，见 `ARTIFACT-MAP.md`）、
> **阶段**（`CHARTER / SPEC / SURVEY / DESIGN / IMPLEMENT / VERIFY / DONE`，槽位分组与推进单位）、
> **追溯层**（`L0–L4`，需求链的语义标签）。三者的边界与对照见 `crosscut/slots-vs-layers.md`；
> 下文说「L1–L4 / 每层」时都指追溯层，**不是阶段、不是目录**。

## 命名四条原则

1. **一名一物**：一个概念只有一个正式名，禁止"顶层规格 / 需求规格 / spec.md"混用。旧名只保留在迁移表里。
2. **名称即职责**：追溯层名回答"这条追溯层产出什么条目"，不用方位词（"顶层"只是在描述位置，层数一变就失效）。
3. **对标可查**：每条追溯层对应一条国际标准或行业实践，新人能顺着名字查到定义（ISO 29148 / IEEE 1016 / ISTQB）。
4. **机器可识别**：正式名与 ID 前缀必须能被脚本确定性解析；自然语言解释另起一段，不混进标题。

## 命名轨道一：五条追溯层

顺序即 V 模型左岸下行：诉求 → 规格 → 设计 →（实现）→ 右岸验收 → 证据。

| 追溯层 | 正式名 | 英文 / 对标 | ID | 由哪个阶段槽位承载 | 回答的问题 |
|---|---|---|---|---|---|
| L0 | **干系人需求** | Stakeholder Requirements（ISO/IEC/IEEE 29148 StR） | `RQ-xx` | CHARTER `raw.md` / `charter.md`；SPEC `traceability.md` 条款账本 | 谁、为什么、要什么 |
| L1 | **需求规格** | Requirements Specification（SRS/SyRS，ISO 29148） | `RS-xx` / `CON-xx` / `BR-xx` | SPEC `spec.md` | 我们把诉求理解成什么，边界与非目标是什么，什么不可协商 |
| L2 | **实施设计** | Software Design Description（IEEE 1016 SDD）+ WBS | `DS-xx` | DESIGN `workorders.md` | 切成几块、每块怎么做、彼此什么依赖 |
| L3 | **验收契约** | Acceptance Criteria（ISTQB / BDD） | `AC-xx`（含 `REG-xx`） | DESIGN `gwt.md` | 每块怎么算做对了、失败长什么样 |
| L4 | **实现证据** | Implementation & Verification Evidence | `EV-xx` | VERIFY `evidence.md` + 代码、测试 | 做出来了吗、凭什么信 |

**AS-IS 代码现状不是第六层**：它是需求链之外的只读事实轴，由 SURVEY 的 `reality-audit.md` / `survey-ledger.md` 承载，ID 为 `C-xx`（变更项）与 `R1–R6`（Blast Radius 六层）。

**`CON-xx` 是 L1（`spec.md`）的第二类条目——设计约束**：最低系统版本、性能预算、合规要求、必须离线可用这类"不可协商项"。它属于需求（它约束解法空间，但不指定解法），因此挂在 L1 而不是 L2；必须有 ID、必须被至少一条 `RS` 引用、必须有可判定方式。出现类名或方法签名就不再是约束，是方案，移到 L2（`workorders.md`）。

**L4 为什么叫"实现证据"而不是"代码与证据"**：代码是产物，证据是判据。这一层的完成判据只有一个——能被独立复核的证据包，代码本身不构成完成证明。

### 旧名的问题（为什么必须改）

| 旧名 | 问题 | 新名如何解决 |
|---|---|---|
| L0 原始需求 | "原始"是相对时间，不是职责；且与"需求规格"共享"需求"二字，容易混淆 | 干系人需求点明来源与归属 |
| L1 顶层需求与设计 | 一名两职：既说需求又说设计；"顶层"是位置词。实际执行时 AI 会把方案写入其中，人 review 时又分不清哪句是需求、哪句是决策 | 需求规格只承载需求与**设计约束**；方案一律下沉 L2 |
| L2 工单 / 实施设计 | 斜杠命名＝没有命名；"工单"是项目管理概念，不是工程工件 | 实施设计；条目叫设计单元（`DS-`） |
| L3 GWT 验收契约 | 把**记法**当成了**工件**——EARS 写的 Acceptance Criteria 同样合法，却因名字被排斥 | 验收契约；GWT 只是它的一种写法 |
| L4 代码与证据 | 两个名词并列，完成判据被代码稀释 | 实现证据；代码是输入，证据是产出 |
| 阶段 `CONTRACT` | 与 L3"验收契约"、接口契约三方撞名 | 阶段改 `CHARTER`（项目章程，对标 Spec Kit constitution） |
| 四个流程视角混用 | User Journey Map（体验定位）、Task Flow（Happy Path）、User Flow 合法多路径、Screen Flow 屏/状态清单是四个对象，混叫一个「flow」就分不清该写阶段、步骤、分支还是屏 | 分别给 ID：`UJM-xx` User Journey Map、`TF-xx` Task Flow、`UF-xx` User Flow、`SF-xx` Screen Flow；各管一件事 |

### ID 前缀为什么是 RQ/RS/DS/AC/EV

旧前缀 `O/N/W/G/E` 是任意字母，只能靠记忆。新前缀是**英文首字母缩写**：见名知义，且与表格里的英文列一一对应。`REG-xx` 保留为验收契约的回归子族——它约束的是**基线行为**而非新功能，独立前缀避免与功能 AC 混算。

**前缀策略**：新增 ID 家族必须先列入下表并同步对应脚本与校验文案——每新增一个前缀，就新增一种可反推的完成度口径。迁移表中标注「双读」的旧名，仅由对应脚本在读取时兼容；未标注「双读」的旧名不兼容。新文档一律使用正式名，不扩展新的旧名兼容。

### 全部 ID 家族（脚本按这些前缀解析，不得自行新增）

| 前缀 | 名字 | 落在哪 | 谁写 | 判它的脚本 |
|---|---|---|---|---|
| `CL-xx` | 原文条款 | `traceability.md` 的「原文条款」 | 句子由脚本切，AI 只填去向 | `check_l0.py` |
| `RQ-xx` | 干系人需求 | `traceability.md` 的「L0 干系人需求」 | AI 从条款收敛 | `check_l0.py` |
| `RS-xx` | 需求规格条目 | `spec.md` | AI | `check_spec.py` |
| `CON-xx` | 设计约束 | `spec.md` 的「设计约束登记」 | AI | `check_spec.py` |
| `BR-xx` | 枝干（补出来的边界/异常） | `spec.md` 的「枝干清单」 | AI，必须标来源与锚点 | `check_spec.py` |
| `UJM-xx` | User Journey Map（角色与目标 + 阶段 × 用户行为 × 触点 × 想法/感受 × 痛点 × 机会 + 本轮变化与收敛；体验视角，不是操作路径） | `spec.md` 的「Flow Views」 | AI（按需） | `check_spec.py` |
| `TF-xx` | Task Flow（功能切片级：一趟任务正常走完的一条 Happy Path——四段起点/中段/终点/中断 + Happy Path 表 + 起始状态表；无决策点、异常归 BR） | `spec.md` 的「Task Flow」 | AI（必用） | `check_spec.py` |
| `UF-xx` | User Flow（挂回 TF；入口、角色/条件、多路径与决策、走到哪、回退落点、承接 RS/BR） | `spec.md` 的「Flow Views」 | AI（按需） | `check_spec.py`、`check_units.py` |
| `SF-xx` | Screen Flow 节点（屏/浮层/状态 + 出现条件、可见什么、出口、挂回 TF/UF） | `spec.md` 的「Flow Views」 | AI（按需） | `check_spec.py`、`check_units.py` |
| `C-xx` | 变更项（现状差距） | `reality-audit.md` | AI 勘察后 | `check_reality.py` |
| `R1–R6` | Blast Radius 的六层 | `reality-audit.md` 的调整项 | AI | `check_reality.py` |
| `DS-xx` | 设计单元 | `workorders.md` | AI | `check_units.py` |
| `AC-xxa` | 验收契约条目（L3） | `gwt.md` | AI 从 L2（设计单元 DS）展开 | `check_units.py` |
| `REG-xx` | Regression Invariant | `gwt.md` | AI，必须挂 `C-xx` | `check_units.py` |
| `EV-xx` | 证据条目 | `evidence.md` | 验证者 | `check_evidence.py` |
| `Q-xx` | 待人回答的取舍 | `state.json` 的 `pendings` | `loopctl.py escalate` | `loopctl.py` |
| `P-xx` | 视角理解条目 | 三视角 `SPEC-perspective-*.md` 的 `## 理解条目` 表，归并见 `perspective-merge.md` | 三个独立上下文 | `perspective_merge` |

> `spec.md`（L1）里每条 RS 的 `- AC：` 是 Acceptance Criteria 陈述，不分配 ID；带 ID 的 `AC-xx` 只属于 L3 的 `gwt.md`。

三条纪律：

1. **ID 一旦分配不复用、不重编号**；条目实质变更时加版本 `RS-01@2`，不改写历史。
2. **前缀决定分母**：新增一个 ID 家族就等于新增一种可反推的完成度口径，所以不许临时发明（例如拿 `T-xx` 当任务清单）。
3. **文件名不随概念改名**：`spec.md` / `workorders.md` / `gwt.md` / `traceability.md` / `evidence.md` 是脚本分派与存量项目的稳定标识。

**Flow Views 不进五层追溯分母**：`UJM-xx` / `TF-xx` / `UF-xx` / `SF-xx` 都是 `spec.md` 内部的视图，不写入 `traceability.md` 的 `RQ→RS→DS→AC→EV` 主链，也不参与覆盖 / 兑现缺口计算。它们只在 SPEC 内做结构与悬空核对（`check_spec.py`），并在 DESIGN 门禁与 AC 双向核对（AC 写 `- User Flow：UF-xx` / `- Screen Flow：SF-xx`，`check_units.py`）。

## 每条追溯层的职责契约（由哪些槽位承载）

> 判断职责是否清晰，只问一句：**这件事如果做错了，应该退回哪个槽位 / 阶段？** 答不出来就是职责没定义。

### L0 干系人需求（CHARTER `raw.md` + SPEC `traceability.md` 条款账本）

- **Owns**：原始意图、业务约束、验收期望、优先级
- **Does not own**：解释、范围裁剪、技术方案、验收写法
- **写入者**：提出需求的人；**AI 只读，永不改写**
- **入口**：需求可编号为 `RQ-xx`
- **出口**：无内部矛盾（矛盾只能升级给人，不许 AI 调和）
- **失败回流**：不回流。L0 是锚，锚动了就是新需求

### L1 需求规格（SPEC `spec.md`）

- **Owns**：每条 `RQ` 的解释与边界（含非目标）、可量化 Acceptance Criteria（EARS/GWT）、**设计约束**（必须离线可用、必须兼容某个最低运行环境这类"不可协商项"）
- **Does not own**：模块划分、接口签名、数据结构、状态机、任务切片、实现步骤——**这些一律是 L2（`workorders.md`）**
- **写入者**：AI 起草；**人可纠正解释**（视图「我读到了什么」是通知与否决窗口，不阻塞推进）
- **入口**：L0 覆盖缺口为 0
- **出口门禁**：`check_spec.py` 静默（含 `CON-xx` 双向一致）+ `check_granularity.py` 层位无越界 + 澄清回合闭合（无残留 `[NEEDS CLARIFICATION]`）+ 需求质量清单无否决项（三视角比对写入 `perspective-merge.md`，由 `perspective_merge` 在 SPEC 门禁裁决）
- **失败回流**：解释偏差改 `spec.md`（SPEC 阶段）；诉求本身矛盾升级到人

### L2 实施设计（DESIGN `workorders.md`）

- **Owns**：模块边界与不能动的部分、接口契约、数据结构与迁移策略、状态机、设计单元切片与依赖、规模估算
- **Does not own**：验收判据（那是 L3 `gwt.md`）、新业务规则的发明（新规则必须回写 L1 `spec.md`）
- **写入者**：AI（必须先完成 SURVEY 现状勘察）
- **入口**：`cov(L1→L2)=1`，且每个 `DS` 引用至少一个 `C-xx` 变更项
- **出口门禁**：`check_units.py workorders.md` 静默 + 依赖无环 + 接口契约齐备 + 每个 `DS` 指向 `AC`
- **失败回流**：设计缺陷改 `workorders.md`（DESIGN 阶段）；发现需求缺口回 SPEC（`spec.md`）；发现现状误判回 SURVEY（`reality-audit.md`）

### L3 验收契约（DESIGN `gwt.md`）

- **Owns**：每条 `DS` 的可观测行为（Given/When/Then 或 EARS）、失败样例、边界与异常、证据钩子、`REG-xx` Regression Invariant
- **Does not own**：拆解、设计决策、实现方式；**也不得引入 L1 `spec.md` 没有的业务规则**
- **写入者**：AI 从 L2 展开；独立 Verifier 复核（不看作者推理）
- **入口**：`cov(L2→L3)=1`
- **出口门禁**：`check_units.py gwt.md` 静默 + 每 `DS` ≥1 条 `AC` + 失败样例表存在 + 维度×证据兼容
- **失败回流**：验收漏场景改 `gwt.md`（DESIGN 阶段）；Acceptance Criteria 与需求冲突回 SPEC

### L4 实现证据（VERIFY `evidence.md` + 代码、测试）

- **Owns**：代码变更、测试、证据包、diff 范围审计
- **Does not own**：修改 Acceptance Criteria 来迁就实现（**明令禁止**）、自批完成
- **写入者**：AI 实现；**独立 Verifier 复核**
- **入口**：L3 门禁通过，失败测试先行
- **出口门禁**：`check_evidence.py` + `check_review.py` + `check_convergence.py` + `check_backcheck.py` + `rollup_coverage.py` + `replay_gate.py`
- **失败回流**：实现缺陷回 IMPLEMENT；行为偏差回 DESIGN（`gwt.md`）；设计缺陷回 DESIGN（`workorders.md`）；理解偏差回 SPEC（`spec.md`）

## 追溯层之间的交接契约（handoff）

每条追溯层向下交接时，必须显式给出"下游可以假设什么、不许假设什么"。少了这一段，AI 就会自行补空白——这是需求漂移的机械成因。

> 这里说的是**追溯层与追溯层之间**的契约；角色与角色之间的交接写在产物末尾的 `## 交接` 四节（`handoff=True` 的槽位），两者不是一回事。

| 交接（承载槽位） | 上游必须保证 | 下游只可假设 | 下游禁止 |
|---|---|---|---|
| L0→L1（CHARTER/SPEC → `spec.md`） | 每条 `RQ` 可独立编号、无隐含前置 | 原文即事实，不得改写 | 用"合理推断"替换原文 |
| L1→L2（`spec.md` → `workorders.md`） | 每条 `RS` 有可量化 AC、边界、非目标 | 需求稳定；约束不可协商 | 发明新业务规则；用实现细节反推需求 |
| L2→L3（`workorders.md` → `gwt.md`） | 每个 `DS` 有接口契约与改动边界 | 结构已定，验收只描述行为 | 改模块划分；把结构性断言写成验收 |
| L3→L4（`gwt.md` → `evidence.md`） | 每条 `AC` 可观测、有证据钩子 | Acceptance Criteria 即判据，不可协商 | 改 AC 适配实现；跳过失败样例 |

**跨追溯层禁令**：任何槽位发现"上游缺失"，只能回写上游槽位并标 `[新增]` + 来源，不许在本槽位静默补齐。回写必须过 `replay_gate.py`（提案权/批准权分离）。

## 什么才算"可以交给 AI"

不是"写得详细"就能交给 AI，而是同时满足四个条件。缺任何一条，这个槽位就必须有人解释，loop 也必然断在这里：

| 条件 | 判据 | 不满足的后果 |
|---|---|---|
| **可解析** | 条目有稳定 ID、固定字段、机器能定位（`DS-03` 而不是"那个缓存的部分"） | AI 无法引用，追溯断裂 |
| **可判定** | 有脚本能给出 pass/fail，而不是"看起来对" | 门禁退化成自我评价 |
| **有禁止项** | 显式写"不能动什么、不许假设什么" | AI 自行补空白＝需求漂移 |
| **可归因** | 失败能映射回具体条目与追溯层（AC-02b 失败 → DS-02） | 返工只能在对话里临时修补 |

这四条是"无人值守"的真正前提。反过来，人也只需在这四条失效时介入——而不是在每个阶段签字。

## 命名轨道二：五个变更维度

维度回答的是"这次改动**动了什么对象**"，不是"在哪个阶段做"。此处只钉名字——**判定信号、边界裁决、每维的 AC 模板、与 SURVEY 的联动都在 `SPEC/change-dimensions.md`**，不在本文件重述：

| 维度 | 正式名 | 一句话 |
|---|---|---|
| `D-VISUAL` | 视觉呈现 | 只改外观，不改行为 |
| `D-INTERACTION` | 交互行为 | 人要看、要观察交互结果的行为 |
| `D-DOMAIN` | 领域逻辑 | 业务规则、计算、状态流转 |
| `D-DATA` | 数据与持久化 | schema、迁移、存量数据 |
| `D-INTERFACE` | 程序化接口 | 机器能断言的对外行为 |

`D-INTERFACE` 单独成维的理由：**不要让 CLI/API 受 UI 维度约束**——一个只在命令行跑的改动，若只能标 D-INTERACTION，就不得不伪造一份界面证据。分界线只有一条：人会"看"的归交互，机器能"断言"的归接口。

`X-INTERFACE` / `X-NFR` 是横切标签，不占维度位，但会追加硬性要求（兼容 AC 与 `REG-xx`；数字 + 单位阈值）——要求内容见 `SPEC/change-dimensions.md`，判定由 `check_spec.py` 执行。

### 旧维度名的问题

| 旧名 | 问题 | 新名 |
|---|---|---|
| `D-DESIGN` | 与阶段 `DESIGN`、与"设计文档"三方撞名；实际含义只是视觉 | `D-VISUAL` |
| `D-UI` | UI 在业内包含视觉，与 `D-DESIGN` 天然重叠；实际含义是交互 | `D-INTERACTION` |
| `D-LOGIC` | "逻辑"没有归属，UI 逻辑、缓存逻辑都叫逻辑 | `D-DOMAIN`（钉在领域层） |
| `D-DATA` | 含义准确，保留 | `D-DATA` |

## 命名轨道三：七个阶段与槽位产出

| 阶段 | 正式名 | 旧名 | 槽位产出（落 `.trustee/<阶段>/`） |
|---|---|---|---|
| CHARTER | 项目章程 | CONTRACT（不兼容） | `raw.md` · `intake.md` · `charter.md` · `commands.md` · `sources.md` + 事件槽位（`change-log.md` / `constraints.md` / `impact.md`） |
| SPEC | 需求规格 | — | 三视角 `SPEC-perspective-{a,b,c}.md` · `perspective-merge.md` · `spec.md` · `traceability.md` · 可选 `requirements-checklist.md` |
| SURVEY | 现状勘察 | — | `reality-audit.md` · `survey-ledger.md` · 基线日志 |
| DESIGN | 实施设计 | — | `workorders.md` + `gwt.md` |
| IMPLEMENT | 实现 | — | 代码 + 测试 + 逐设计单元 `IMPLEMENT-<DS>.md`（改动边界记入 `evidence.md`） |
| VERIFY | 验证 | — | `evidence.md` · `review.md` · `convergence.md` · `backcheck.md` · `review-input.md` · 现算日志 |
| DONE | 交付验收 | — | 可选 `acceptance.md`（或显式跳过） |

返工（`rework`）不是阶段：它是作废目标及下游槽位放行的动作，不占状态、不建目录，目标只能是 `STAGE_TABLE.reworkable` 的阶段（`SPEC / SURVEY / DESIGN / IMPLEMENT`）。

**阶段名与维度名不再共享词根**：`DESIGN` 阶段产出实施设计，`D-VISUAL` 才是视觉维度。这是旧命名最大的隐性混淆源。

## 术语使用检查清单

新增或修改文档时，逐条自检：

- [ ] 这个名词是否已有正式名？有就引用，不造同义词
- [ ] 追溯层名是否回答了"产出什么条目"？出现"顶层/中间层/底层"就是位置词，改
- [ ] 是否用记法代替了工件？（GWT/EARS 是写法，AC 才是条目；承载它的槽位是 `gwt.md`）
- [ ] 维度标签是否与改动对象对得上？对不上说明维度选错，先回 `SPEC/change-dimensions.md` 裁决
- [ ] 契约类改动是否带了 `X-INTERFACE`？质量属性是否带了数字？
- [ ] 新增术语是否同步写进本文件的迁移表？

## 迁移表（旧 → 新）

**工件文件名是稳定标识，不随概念改名**：`spec.md`（L1）、`workorders.md`（L2）、`gwt.md`（L3）、`traceability.md`、`evidence.md`。标题与正文用正式名，文件名保持不变——改名会破坏脚本按文件名分派与已有项目的引用。文件名与概念名的对应关系以本表为准。

| 旧 | 新 | 脚本读取兼容（现状） |
|---|---|---|
| L0 原始需求 / `O-xx` | L0 干系人需求 / `RQ-xx` | 不兼容（`check_l0.py` 只认 `RQ-`） |
| L1 顶层需求与设计 / `N-xx` / `R-xx` | L1 需求规格 / `RS-xx` | 仅 `R-` 双读（`check_spec.py`、`check_evidence.py`；`N-` 不兼容） |
| L2 工单/实施设计 / `W-xx` | L2 实施设计 / `DS-xx` | 双读（`check_units.py` 接受 `DS\|W\|U\|T`） |
| L3 GWT 验收契约 / `G-xx` | L3 验收契约 / `AC-xx` | 双读（`check_units.py` 接受 `AC\|G\|REG`） |
| L4 代码与证据 / `E-xx` | L4 实现证据 / `EV-xx` | 旧四层追溯格式读取兼容（`rollup_coverage.py` 接受单字母前缀） |
| `D-DESIGN` | `D-VISUAL` | 双读（`check_spec.py`、`check_units.py`） |
| `D-UI` | `D-INTERACTION` | 双读（`check_spec.py`、`check_units.py`） |
| `D-LOGIC` | `D-DOMAIN` | 双读（`check_spec.py`、`check_units.py`） |
| 阶段 `CONTRACT` | 阶段 `CHARTER` | 不兼容（`loopctl.py`、`paths.py` 只认 `CHARTER`） |
| `流程视图` | `Flow Views` | 双读（`check_spec.py` 接受 `## Flow Views` 与 `## 流程视图`） |
| `用户旅程图` / `旅程图` | `User Journey Map`（`UJM-xx`） | 双读（`check_spec.py` 小节标题与声明表） |
| `任务流程` | `Task Flow`（`TF-xx`） | 双读（`check_spec.py` 小节标题） |
| `用户流` | `User Flow`（`UF-xx`） | 双读（`check_spec.py`；`check_units.py` 接受 `- User Flow：` / `- 用户流：`） |
| `屏幕流` | `Screen Flow`（`SF-xx`） | 双读（`check_spec.py`；`check_units.py` 接受 `- Screen Flow：` / `- 屏幕：`） |

**兼容口径只作用于读取**：脚本接受旧名是为了让迁移期已有文档能被解析，不改变任何裁决标准；新写的文档与模板必须使用正式名。

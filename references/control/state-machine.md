# 状态机与角色职责

> **本文是「状态怎么转、谁能写、什么算退出」的唯一语义权威。** 三件东西不在这里重复：
> 每个阶段「做完」的逐项判据由 `next` 每次按槽位表现算打印；
> 命令语义在 `control/loop-controller.md`；失败预算的数字只在 `control/loop-controller.md`「三个外置」写一次。
> 本文提到它们时只给结论，不再抄一遍——同一件事写两处，两处迟早会不一样。

## 为什么需要显式状态机

直接让 AI"实现这个功能"，会退化成一个漂移循环：生成 → 偏离 → 临时修补 → 再偏离。根因是缺少三样东西：上下文约束、决策边界、模型对自己产出的确认偏差。状态机用强制的阶段性产物和门禁把这些补上。

## 执行模式：一个角色由谁承担

同一个角色可以由不同数量的上下文承担，这件事记录在 `state.json` 的 `policy.mode` 字段（封印保护）；DONE 后是否做独立验收记在 `policy.acceptance`。启动时由用户选定、不预设推荐（未选或无法问取 `single`）；`loopctl.py mode` 可查看 / 运行中切换（用户要求改时 AI 重出选择框），`kickoff.py --mode` 在启动时记录：

| 模式 | 谁承担角色 | 独立性声明口径 | 适用 |
|---|---|---|---|
| `multi` | 每个角色由一个**独立 subagent 身份**承担：Perspective Writer ×3、Spec Writer、Surveyor、独立挑战者、Designer、Coder（单设计单元上下文）、Reviewer、Verifier、回看者各自独立上下文、互不可见输入 | 必须写 `独立 — 载体：<subagent 身份>`；写 `降级` / 缺声明会在 `status` / `next` / `view` 标「独立性未保证」 | 用户选择：不同 agent 能交叉比对，发现问题及时上报 |
| `single` | 保守侧（用户未选 / 无法问时）或用户不想多花 agent 时指定：**同一个 agent** 依次承担全部角色（本流程原先的模式） | 如实写 `降级 — 原因：单 agent 模式`；`status` / `next` / `view` 不再把降级当告警，但声明为 `独立` 会因与模式不符被标出 | 成本优先、单会话小任务 |

**跨身份比对与上报（`multi`）**：多身份模式下各 subagent 只看自己该看的输入（见「独立性声明（两级）」的隔离输入矩阵），产出的理解 / 发现由下游身份交叉比对——三视角产物由 Spec Writer 直读三份归一（比对表写进 `perspective-merge.md`）、审查发现对照 `evidence.md` 与 `review-input.md`、回看对照原文；对不上或越界的问题有两种上报路径：

- 写进本角色的产物（`review.md` 的发现、`perspective-merge.md` 的分叉、`backcheck.md` 的缺口、`survey-ledger.md` 的缺口与回写），由脚本门禁与处置表接住；
- 需要人拍板的（不可逆取舍、意图冲突）或机制卡死时，交主 Agent 用 `loopctl.py escalate` 升级，不自行决定、不静默丢弃。

**角色卡是派单的唯一权威**：每个 subagent 角色有一张卡（`references/roles/`，共 10 张；索引见 `references/DOC-MAP.md` 表 B，`next` 在每阶段头部打印本阶段卡路径）。卡固定八节：唯一职责 / 三条最容易犯的错 / 必读输入 / 禁读输入（独立性）/ 工具权限 / 作业程序 / 输出契约 / 完成判据与上报出口。每种角色派单都固定五段 brief，不得用一句「你是资深 XX」代替：

| 段 | 内容 |
|---|---|
| 1 角色卡 | `references/roles/<角色>.md` — 先读卡、按卡执行；主 Agent 不得口头改写职责 |
| 2 本次目标 | 一句话 + 当前阶段 / 设计单元（如 `DS-02`） |
| 3 输入清单 | 本次可读文件与禁读清单（与卡的「禁读输入」一致，不扩大） |
| 4 产物与契约 | 落点、模板 / 校验器（`check_*.py`）、要求返回什么 |
| 5 完成判据 | 卡上的完成判据 + 通过后交回主 Agent 记门禁 / 发现问题走哪条上报路径 |

**派单由脚本生成、交接写在产物里（两种模式同一规则）**：`loopctl.py brief <角色键> [--unit DS-xx]` 按槽位表生成五段 brief（角色键见 `next`），**不手写 brief**。`brief` 同时是顺序闸：阶段不符、`BLOCKED`，或前置槽位尚未产出合规产物（三视角→Spec Writer、Surveyor→挑战者、Designer→Coder）时拒绝；`coder --unit` 必填，拒绝已完成单元与依赖未完成单元。带 `handoff=True` 的槽位交回前必须在**产物末尾**写 `## 交接` 四节：`## 产出与落点` / `## 关键发现` / `## 未决与风险` / `## 对下游的约束`（三视角槽位以 `## 理解条目` 表作交接体；Coder 每个 `DS-xx` 一份 `IMPLEMENT-<DS>.md`）；**关键发现、未决风险、对下游的约束只认产物里的交接节，不认主 Agent 转述**。下游 brief 必须带出上游槽位并列为必读输入；`gate` 核本阶段交接槽位齐全、四节完整，缺一份不放行；`acceptance.md` 的交接由 `accept` 登记时核。`mode` 只决定谁承担角色与独立性声明怎么写。三视角条目由各自落盘、Spec Writer 直读三份 `SPEC-perspective-*.md` 归一。逐单元进度记在 `slots["IMPLEMENT-<DS>.md"].units`：`coder --unit` 写当前单元，`gate IMPLEMENT` 逐单元核交接、全部齐全才放行，`next` / `status` / `view` 可见。

平台的 subagent 定义（`name / description / tools / model` 等）按卡的「工具权限」与「建议模型档位」映射；平台不支持指定模型时忽略档位，角色边界与输出契约不变。`single` 模式下同一个 agent 依次按本阶段角色卡执行，独立性如实写降级。卡与 `loopctl.MODE_ROLES`、`paths.ROLE_CARDS` 由 `check_release.py` 三方对拍：少卡、缺节、角色名漂移都会红。

## 角色划分

职责分离是这套流程的骨架。区分"任务组织"与"工作责任"两个维度：

| 角色 | 职责 | 是否可写 | 上下文 | 角色卡 |
|---|---|---|---|---|
| 主 Agent | 维护状态、驱动自检循环、汇总证据、生成派单（`brief` 五段）、升级时向人发选择题 | 只写状态文件，不写业务代码 | 核心上下文，全程持有 | —（派单方） |
| Perspective Writer ×3 | 从原文锚（L0，`raw.md` / RQ）各生成一份独立理解（功能/场景/约束反例） | 写本视角槽位 `.trustee/SPEC/SPEC-perspective-{a\|b\|c}.md`（含 `## 理解条目` 表） | 三个互不可见的上下文，禁止看彼此产出 | `references/roles/perspective-writer.md` |
| Spec Writer | 交叉比对三视角、歧义狩猎、产出 `spec.md`（L1）可验证规格 | 写 `perspective-merge.md` + `spec.md` + `traceability.md` | 独立，只看 L0 与三份理解，不看作者推理 | `references/roles/spec-writer.md` |
| Surveyor | 只读盘点代码现状：基线快照、语义字段（现状语义/行为证据/意图判定/活跃性）、差距矩阵、变更三分法、Blast Radius | 写 reality-audit.md 与 survey-ledger.md（Q/H/行为证据） | 独立，先看代码再看 `spec.md`（L1），禁止假设 | `references/roles/surveyor.md` |
| 独立挑战者 | 反证主勘察一轮：抽查原始输出与行数、换词重查「不存在」、核对行为证据锚点 | 只写 survey-ledger.md 的 `## 独立挑战` 节 | 新上下文，未参与主勘察；只看落盘产物与代码 | `references/roles/challenger.md` |
| Designer | 只读产出 DESIGN 的两份槽位：`workorders.md`（L2 实施设计，结构/组织）与 `gwt.md`（L3 验收契约），引用 C-xx | 写 workorders.md / gwt.md | 独立，只看 spec + reality-audit + 代码 | `references/roles/designer.md` |
| Coder | 按单个设计单元实现 | 写业务代码、测试与本单元 `.trustee/IMPLEMENT/IMPLEMENT-<DS>.md`（含 `## 交接`） | 单设计单元上下文，用完即弃 | `references/roles/coder.md` |
| 改动对账（自主 diff） | ① 自主 diff：`gate IMPLEMENT` 现算 `changed.txt` 核对改动范围，`check_evidence.py` 在 VERIFY 把边界表与 `changed.txt` 双向对账；范围/夹带/约定/测试同步自检 | 实现者写 evidence 边界表，对账结论由脚本判 | 确定性改动清单（git diff / 文件快照）+ 独立脚本，不看作者推理 | —（确定性脚本） |
| Reviewer | ② 独立审查：换上下文看契约与 diff，每条发现落到 `文件:行` | 只读，写 review.md | 与实现者不共享上下文，看不到作者推理与 evidence 自评 | `references/roles/reviewer.md` |
| Verifier | 执行验收、组装证据包；回填 traceability 的 L4 证据段 | 写 evidence.md；`traceability.md` 的 `## L4 实现证据` | 全新上下文，只看规格与产物 | `references/roles/verifier.md` |
| 回看者 | 交付前拿 `raw.md` 回看交付物（逐条 RQ、流程回放、目标复核），不打开 `spec.md` | 写 backcheck.md | 未参与实现的新上下文，禁读 spec 与实现推理 | `references/roles/backchecker.md` |
| 独立验收者 | 交付后可选验收：对照验收口径逐条复核、自己新跑命令、写结论 | 写 acceptance.md | 未参与实现的 subagent（与 mode 无关） | `references/roles/acceptor.md` |
| 闸门（Gatekeeper：`loopctl gate` 调脚本） | **持批准权**：重放基线/当前测试日志，任何受保护行为回归即否决回写转正 | 只读日志，写裁决 | 确定性脚本 `replay_gate.py`，不看 AI 自述、不评路径只看结果 | —（确定性脚本） |
| 人（司令员） | 仅四类异常时做选择题：意图冲突、不可逆取舍、连败、越红线；回答后沉淀规则 | 全部 | 全程，但默认不被打断 | — |

**状态文件由 `scripts/control/loopctl.py` 管理**：状态、尝试次数、门禁结果外置到 `.trustee/state.json`，新会话跑 `next` 即可续跑；语义以本文件为准，持久化以实现为准（见 `control/loop-controller.md`）。

**提案权与批准权必须分离**：上面除闸门（Gatekeeper，`replay_gate.py`）外的所有角色（含主 Agent、Verifier）都只有提案权——可以发现问题、起草修复、写回文档，但不能自己批准把候选规则沉淀进 CHARTER/长期记忆。批准权只属于闸门脚本（`replay_gate.py`）与人（异常决策）。这是防"55% 自我修复修好一个破坏一个"的结构性装置：AI 自述"我修好了"不算批准，重放结果才算。

关键约束：
1. **每个阶段的产出者都不能自检自己的产出。** 自检首先由确定性门禁脚本执行：只读产物、不采信作者自述；产出者可以运行它，但不能判定自己通过。需要语义判断的独立复核由全新上下文的产物承担（`review.md`、`backcheck.md`、`perspective-merge.md`、`survey-ledger.md` 的独立挑战）。
2. **独立复核只标问题、不修改**——修复交回产出者，否则会形成「自己改自己验」的循环。
3. **人不是流程的一站，而是异常的处理者**——见 `control/autonomous-loop.md`。

### 独立性声明（两级）

写的人与验的人分开，是整套方法论的信任根。工具判不了「你是不是真换了上下文」，所以只把选择摆到明面上：**每份声称独立角色的产物，头部必须写一行 `- 独立性：`，二选一。**

| 产物 | 角色 | 必须隔离的输入（禁止看） | 声明写法 |
|---|---|---|---|
| `review.md` | Reviewer | 实现者推理、`evidence.md` 自评、上一轮 review 结论 | `- 独立性：独立 — 载体：<…>` / `降级 — 原因：<…>` |
| `evidence.md` | Verifier | 实现过程与实现者自评 | 同上 |
| `convergence.md` | 主 Agent（loop 持有者） | 实现者自评（只按落盘产物记账） | 同上 |
| `survey-ledger.md` | 独立挑战者 | 主勘察推理（只看落盘原始输出与代码） | 同上 |
| `backcheck.md` | 回看者 | `spec.md` 与实现推理（只看 `raw.md`、交付物，以及主 Agent 抄来的 assumed 枝干清单：`BR-xx` + 原假设一句） | 同上 |
| `acceptance.md`（DONE 后可选） | 独立验收者（未参与实现的 subagent） | 实现过程与实现者推理（对照 `charter.md` / `spec.md` 与交付物自行重跑） | `- 独立性：独立 — 载体：<subagent 身份>`（验收者总是另起上下文，与 `mode` 无关） |

- `独立 — 载体：<会话/子代理/模型标识>`：确实另开了上下文（平台无关：换会话、独立子代理、另一模型都行）。`mode=multi` 下每个角色一个 subagent 身份；载体写清是哪个身份（如 `子代理：spec-writer-1`）。
- `降级 — 原因：<为什么只能同上下文>`：环境不支持或用户指定 `mode=single` 时**诚实写**——不阻断流程，但校验器打提醒；`status` / `view` / `next` 在 `multi` 下标「独立性未保证」，交付结论可信度低于独立档。`single` 模式下降级是如实声明（不告警），声明「独立」反而因与模式不符被标出。能开新上下文就不要降级。
- 脚本只核对声明格式（有没有写载体/原因），**不判声明是否属实**；造假声明与伪造证据同罪，靠流程外复核（`review-input.md` 指纹、落盘原始输出、回放日志）。
- 只有上表六份产物需要独立性声明；门禁脚本的确定性检查与产出者自跑脚本不在此列。前五份由 `check_review.py` / `check_evidence.py` / `check_convergence.py` / `check_survey.py` / `check_backcheck.py` 在对应门禁核对（`survey-ledger.md` 在 SURVEY，其余在 VERIFY），`acceptance.md` 由 `check_acceptance.py` 在 `loopctl.py accept` 登记时核对。

### 角色 → 产物 → 门禁

| 阶段 | 产出角色 | 落盘产物 | 判据（`gate` 键 / 脚本；键的权威见 `control/loop-controller.md`） | 独立上下文产物 |
|---|---|---|---|---|
| CHARTER | 主 Agent | `charter.md` · `raw.md` · `commands.md` · `sources.md` | `l0_anchor` · `exists` · `toolchain_probe`（`toolchain-probe.py`）· `check_sources`（`check_sources.py`） | — |
| SPEC | Perspective Writer ×3 · Spec Writer | `SPEC-perspective-{a,b,c}.md` · `perspective-merge.md` · `spec.md` · `traceability.md` | `perspective` · `perspective_merge` · `check_spec`（`check_spec.py` + `check_granularity.py`）· `check_l0`（`check_l0.py`） | `SPEC-perspective-{a,b,c}.md`（三视角独立理解，含 `## 理解条目`） |
| SURVEY | Surveyor · 独立挑战者 | `reality-audit.md` · `survey-ledger.md` · 基线日志 | `check_reality`（`check_reality.py` + `verify_evidence.py`）· `check_survey`（`check_survey.py`）· `log_provenance`（基线日志） | `survey-ledger.md` 独立挑战 |
| DESIGN | Designer | `workorders.md` · `gwt.md` | `check_workorders` · `check_gwt`（各跑 `check_units.py` + `check_granularity.py`） | — |
| IMPLEMENT | Coder | 代码 · 测试 · `changed.txt` · `review-input.md` | `coder_unit`（`replay_gate.py` + 状态级检查：申报对账 / 暂存区 / git 红线） | — |
| VERIFY | Verifier · Reviewer · 回看者 · 主 Agent（`convergence.md`） | `evidence.md` · `review.md` · `convergence.md` · `backcheck.md` | `check_evidence` · `check_review` · `check_convergence` · `check_backcheck` · `log_provenance`（当前日志）；复核 `rollup_coverage.py` · `verify_evidence.py` · `check_survey.py` · `replay_gate.py` | `evidence.md` · `review.md` · `backcheck.md` |
| DONE | 独立验收者（可选，未参与实现的 subagent） | `acceptance.md`（启动时选 `--acceptance yes` 才做；不做时收口自动记为跳过，也可 `--skip`） | `check_acceptance`（`check_acceptance.py`；登记时裁决，不阻塞交付） | `acceptance.md` |

> 理解视角比对在 SPEC 的独立槽位 `perspective-merge.md`（由 `perspective_merge` 在 SPEC 门禁裁决，分叉未消解不能进 spec）；`convergence.md` 只留「回写记录 / Loop 轮次 / 收敛签字」，由主 Agent（loop 持有者）维护、在 VERIFY 过门禁。`traceability.md` 的 `## L4 实现证据` 由 Verifier 按 `evidence.md` 回填（`rollup_coverage.py` 的完成度反推靠它，空着时 `证据=0`）。

## 状态转换规则

```
CHARTER ──(契约就绪)──> SPEC
SPEC   ──(自检通过 / 自动收敛)──> SURVEY
SURVEY ──(现状勘察通过)──> DESIGN
DESIGN ──(自检通过 / 自动收敛)──> IMPLEMENT
IMPLEMENT ─(每个设计单元自检)──> 下一个 / 全部完成 ──> ①自主 diff
①自主 diff ─(通过)──> ②AI review ─(通过)──> ③验证
③验证 ─(代码+理解+loop 三组判据全通过)──> DONE
②③ ─(根因在上游阶段)──> ④回写 ──> ⑤重新 loop ──> 回到对应入口
VERIFY ──(根因在 SPEC / DESIGN)──> 回写闭环 ──(带原因/影响面/版本号)──> 失效链接与证据 ──> 从受影响阶段重跑

任一状态 ──(自检失败)──> 归桶（rework 的 --reason）──> 就地修复 ──> 重跑自检
                     └─ 归不到本阶段 ──> rework <SPEC|SURVEY|DESIGN|IMPLEMENT> ──> 重跑该阶段门禁
任一状态 ──(连败超限 / 意图冲突 / 不可逆取舍 / 越红线)──> ESCALATE ──(人做选择题)──> 沉淀规则 ──> 回到对应状态
任一状态 ──(上次人介入后 AI 自驱回退 ≥ 6 次)──> BLOCKED（整轮止损）──> 未完成交付失败面：卡在哪 / 哪条没过 / 已试什么 / 下一步
```

每个阶段内部是受限循环（产出→自检→修复→自检），不是线性一次通过。状态推进的默认条件是自检通过，不是人签字。

**返工目标由阶段表派生**：`rework` 只能落到 `STAGE_TABLE` 的 `reworkable` 阶段（`SPEC / SURVEY / DESIGN / IMPLEMENT`；槽位目标按其 `stage` 派生）；`CHARTER` 是立项锚不可回退、`VERIFY` 是终点前复核不是可重跑目标、`DONE` 是终点；「上一层」按阶段序取前一阶段（`paths.back_to`），例外理由写在表里。

### CHARTER
进入：项目启动或架构发生重大变更。
退出：契约文件只含无法从代码推断的事实，且命令可实际执行。
注意：契约是常驻的，不随单个需求重跑。它随架构决策、新约定、反复出现的返工而更新。

### SPEC（AC-centric 澄清，对标 SDD）
进入：CHARTER 槽位全过。
动作：三个 Perspective Writer 从原文锚（L0）各写一份独立理解（互不可见）→ Spec Writer 直读三份交叉比对，分叉点逐条消解（比对表写入 `perspective-merge.md`）→ 产 `spec.md`（L1：User Story + EARS Acceptance Criteria，≤2000 字）→ 澄清回合：AI 反审规格，未定项打 [NEEDS CLARIFICATION] 并以选择题升级，人答后回写 → 每条 RS 打变更维度标签（D-VISUAL/D-DATA/D-DOMAIN/D-INTERFACE/D-INTERACTION）→ 门禁自检（`check_spec.py` + `check_l0.py` + `check_granularity.py`）→ 归桶就地修复 → 重跑，至失败预算上限。
退出条件（自检通过，默认自动放行）：
- 模糊词 Hunting 清单已清空，无残留 [NEEDS CLARIFICATION]
- 每条需求有唯一 ID、EARS/GWT Acceptance Criteria 与**维度标签**；各维度强制 AC 齐全（DATA→显式 `- 迁移：` / `- 查询范围：`；VISUAL/INTERACTION→能观察到渲染/交互结果的证据，方式随项目；DOMAIN→失败路径；X-NFR→量化阈值）；模糊词/维度词表只作 `[WARN]` 提示，语义由模型写在字段里
- 异常/边界/并发/权限场景已列举
- **Flow Views**：`## Flow Views` 四行声明表齐全（UJM / TF / UF / SF，TF 必用），用则结构落地（UJM 阶段表与 TF 收敛、UF 多路径挂回、SF 节点出口；无悬空 ID），不用写清核对过什么；由 `check_spec.py` 校验。声明用的 UF / SF 在 DESIGN 门禁由 `check_units.py` 与 AC 双向核对（`- User Flow：UF-xx` / `- Screen Flow：SF-xx`）
- `check_spec.py` 通过，L0 覆盖缺口=0
> 三视角交叉比对在 SPEC 门禁由 `perspective_merge` 裁决：`perspective-merge.md` 的分叉未消解不能进 spec；三视角逐字相同同样不放行。

升级条件：分叉查原文与契约都无法消解、需求里有互相矛盾的表述（意图冲突）、两个方案都合理且选错收不回来（不可逆取舍）。升级时给人选择题，不是开放题。

### SURVEY（AS-IS 现状勘察，DESIGN 强制前置）
进入：SPEC 门禁通过（`spec.md` 自检通过）。
动作：Surveyor 只读盘点代码 → 记录基线快照（commit + 全量测试命令 + 结果）→ **圈 `## 勘察范围`**（只看 `SL` 的 `本轮改动` 片 → 端仓/目录/入口 + 排除项与理由；`本轮沿用` 只查接口面、`另一轮`/`不做` 不盘）→ **先写 `## 现有能力地图`**（相关现有能力、代码叫法/别名、位置、现状语义、判定 已实现/可复用/需调整/无关）→ 针对每条 RS 搜索现状（含别称与入口反查）并留 `文件:行号` 与命令证据，八类符号 + 五类跨进程耦合逐类检索写进候选账本 `survey-ledger.md`（Q-xx 落盘原始输出 = 全量分母，命中数按行数核；H-xx 只登记进入判断的候选，大量无关命中可按范围合并一行处置，100% 处置）→ **写 `## 需求现状盘查`**（逐条 RS 结论 已实现 / 可复用 / 需开发 + 依据）→ 同时写清行为语义、行为证据、意图判定与调整项活跃性 → 差距归入 C-xx 并标复用/新增/调整、每个 C 挂账本依据 → 对每个调整项做 R1–R6 Blast Radius → 导出 REG-xx 索引 → 新上下文独立挑战一轮（含逐个新增项换词/换入口反证）并回写缺口 → 门禁复核（`check_reality.py --spec` + `check_survey.py` + `verify_evidence.py`）→ 归桶修复 → 重跑，至失败预算上限。
退出条件（自检通过，默认自动放行）：
- `## 勘察范围` 存在且带锚点；范围按 `SL` 的 `本轮改动` 片圈定（`本轮沿用` 只查接口面、`另一轮`/`不做` 不盘）
- 基线快照可复现，命令来自 CHARTER（且已被 `toolchain-probe.py` 实测确认可用）
- 每个 C-xx 有 parent（RS-xx）、需求侧、现状侧定位、勘察证据
- `## 现有能力地图` 至少一条（绿地写 `- 无现有能力：<依据+锚点>`）；`## 需求现状盘查` 覆盖 spec 每条 RS，结论只能是 已实现 / 可复用 / 需开发 且带依据（C-xx 的 parent 必须被覆盖）
- 每个 C-xx 有现状语义（带 `→` 的行为链）、行为证据、意图判定（有意/遗留/不确定/缺失），且勘察证据 / 行为证据 / 意图依据均带可核对锚点（`文件:行号` / 反引号命令或符号 / ID / commit / 测试名 / 计数）；调整项有活跃性
- 复用项有具体位置；新增项有搜索记录；调整项有六层 Blast Radius 与 REG
- **格式门禁**：`check_reality.py reality-audit.md --spec spec.md` 通过（格式 + 勘察范围 + 能力地图 + 需求现状盘查 + 语义字段；传 `gwt.md` 时另做 REG 交叉校验）
- **账本门禁**：`check_survey.py survey-ledger.md reality-audit.md` 通过——13 类覆盖；Q-xx 原始输出落盘且行数=命中数；H-xx 100% 处置且落点可核对；每个 C-xx 有可执行行为证据锚点（基线 PASS 用例名或落盘非空输出文件）与 `- 账本依据：`；每个 `处置=改` 的 H-xx 与 C 双向对账；独立挑战字段齐全、抽查条目至少 2 个真实 ID、有新增项时 `新增项反证` 逐个覆盖所有新增 C
- **事实门禁**：`verify_evidence.py reality-audit.md <项目根> --test-log <基线日志>` 通过——把文档声称的文件:行号、命中数、可见性、基线数字回译到真实代码库核对。实证中前者放行而后者抓出 5 项造假的案例，说明**两道门必须都过**。多仓时逐仓 `--test-log`（可重复，按各仓通过数之和核对基线总数）、`--at 仓库=<sha>` 逐仓绑勘察快照
- 基线测试日志落盘（单仓 `baseline_tests.txt`，多仓按端仓 `baseline_tests.<仓>.txt`，都落在 `.trustee/SURVEY/`），供 VERIFY 的 `replay_gate` 使用
升级条件：现状与需求严重不符（需要重新定义需求边界）、改动会触及安全/资金/不可逆数据且人需决定。**"不知道现状"不是升级理由——去读代码；读不到才升级。** **"grep 一下说没有"也不是证据——`verify_evidence.py` 会重跑你的搜索命令。**
纪律：Surveyor 只读，不改代码；L0 与代码现状都是只读锚；独立挑战必须换新上下文，不能自己证实自己。

### DESIGN（产出 `workorders.md`：L2 实施设计 + `gwt.md`：L3 验收契约）
进入：SURVEY 自检通过（无 reality-audit 不准写设计单元）。
动作：Designer 只读浏览代码库，不写代码 → 先产出 workorders.md（模块/接口/状态机/依赖/规模，**引用 C-xx 变更分类与基线快照**）→ 再展开 gwt.md（每条设计单元的 Happy Path / 边界 / 异常 + 失败样例 + **调整项对应的 REG-xx**）→ 门禁自检（`check_units.py` + `check_granularity.py`）→ 归桶修复 → 重跑。
退出条件（自检通过，默认自动放行）：
- 设计单元：明确"会改哪些模块/哪些不能动"、接口契约/状态流转/异常恢复写清、规模≤200 行、依赖无环、挂 parent 与关系标记、引用 C-xx 与基线快照、每个 DS 有带锚点的 `- 复用检查：`（`需求现状盘查` 标「已实现」的只设计验证不重做）
- GWT：每条设计单元至少一条 GWT，每条有 Given-When-Then + parent + 类型 + 证据钩子，失败样例表已填；每个调整类 C-xx 有 REG 承接
- `check_units.py workorders.md` 与 `check_units.py gwt.md` 均通过
- 追溯覆盖缺口 L1→L2 = 0、L2→L3 = 0（每个设计单元都有 GWT 承接）
- 每个 C-xx 至少被一个设计单元的 `- 关联变更项：C-xx` 引用（C-xx ↔ DS-xx 的对应关系在 DESIGN 阶段建立）
升级条件：需要新架构决策（超出 CHARTER 授权）、影响产品行为的方案取舍。**"细节不够"不算升级理由——补边界和补 GWT 是门禁脚本能自动验的，应在循环内解决。**

### IMPLEMENT
进入：DESIGN 门禁通过（旧代号 G2；`gate DESIGN pass` 收口钉 `implement_base`）。进入时按 workorders.md 的 `## DS-xx` 展开逐单元槽位 `IMPLEMENT-<DS>.md`。
动作：一次会话只做一个设计单元——先 `loopctl.py brief coder --unit DS-xx`（拒绝已完成单元与依赖未完成单元，并把当前单元记进 `slots["IMPLEMENT-<DS>.md"].units`）→ 先写失败测试 → 实现 → 跑绿 → 留证据片段 → 写 `IMPLEMENT-<DS>.md`（含 `## 交接` 四节，落盘并把槽位记 pass 即该单元完成）。
每个设计单元的自动门禁：
- 失败测试先于实现存在（否则退回本单元重来）
- 相关 build 通过、test 相对基线无新增失败（基线既有失败如实登记，见 `VERIFY/verify.md`）
- diff 在 workorders.md 声明的"改动边界"内，无范围外改动
- 每个 REG-xx 对应的回归测试已执行且 PASS（不只是本设计单元的新测试）
- 全量测试结果与 reality-audit.md 的基线快照对比，无新增 FAIL
退出条件：每个计划单元都有合规的 `IMPLEMENT-<DS>.md` 槽位产物（`gate IMPLEMENT pass` 逐单元核 `coder_unit`；`next` / `status` 显示已完成 x/n）。
全部设计单元通过后执行 **① 自主 diff**（`gate IMPLEMENT` 现算 `changed.txt` 并与 workorders 声明对账，实现者按 diff 自检范围/夹带/约定/测试同步/新规则检测），结论写进 `evidence.md` 的「改动边界」一节，VERIFY 由 `check_evidence.py` 与 `changed.txt` 双向对账；通过后进入 VERIFY 的 ② 独立 review。

> 五个流程（自主 diff / 独立 review / 验证 / 回写 / 重新 loop）的输入输出与门禁详见 `crosscut/execution-flows.md`；本文件只定义状态转换。

### VERIFY
进入：① 自主 diff 通过。
动作：② Reviewer 换上下文审查（契约 + diff，发现必须落到行）→ ③ Verifier 按验收逐条执行、组装证据包 → 回看者拿 `raw.md`（加主 Agent 抄来的 assumed 枝干清单）回看交付物 → **三重闭合 + 三组收敛判据全过才放行**。
退出条件（默认自动放行）：
- **需求闭合**：`rollup_coverage.py traceability.md reality-audit.md` 覆盖缺口=0、回归缺口=0
- **行为闭合**：`review.md` 无未处置的 P0/P1、无 self 证据
- **现状闭合**：`check_reality.py` + `check_survey.py`（有账本时）+ `verify_evidence.py` 通过、每个 REG 有 auto/review 证据、全量测试相对基线无新增失败（基线既有失败保持原样并如实写出失败数）
- **批准闸门**：`replay_gate.py <基线日志> <当前日志>` 退出码 0——现有通过项零回归且无新增失败。闸门脚本持批准权，AI 自述不算数。两份日志的具体位置由 `gate` 从 `state.json` 取，不写死——旧布局项目读它当年的位置。多仓时逐仓各比一对（`baseline_tests.<仓>.txt` vs `current_tests.<仓>.txt`），任一仓缺日志都不放行
- 理解侧：无未消解分叉、`backcheck.md` 确认交付物与原文锚（L0，`raw.md`）无偏差、L0→L1→L2 追溯承接完整
- loop 侧：至少一轮有信息增量、最近 2 轮无 no-op（由 `check_convergence.py` 判定）；高风险/争议判据可另做重复采样（pass^k），属可选强化、不设门禁字段
升级条件：连败超限、分叉消解不了、回看发现交付物偏离原文、连续无信息增量、触及安全/资金/不可逆操作。
**这里本不该再出现需求遗漏或边界遗漏——如果出现了，说明 SPEC / DESIGN 自检失效，走回写闭环回到上游阶段，而不是在 VERIFY 继续临时修补。**

### DONE
进入：VERIFY 自检通过 **且 replay_gate 闸门放行**。
动作：本轮产物留在原处作为下次的上下文资产（`.trustee/archive/` 只放**上一轮**整套产物，不由 DONE 自动搬）；若本轮发生过人工升级，把人的回答沉淀到 `charter.md` 的术语表 / 架构决策（ADR）/ 通用边界清单，或 `loopctl.py rule`。
**沉淀前的批准闸门**：任何候选规则/修复要写回 CHARTER 或长期记忆成为"以后所有任务的隐形前提"之前，必须过 `replay_gate.py`——提案权归 AI，批准权归闸门。实证：UIC+Capital One 数据中 55% 的自我修复是"修好触发失败、破坏原本正常功能"，没有这道闸门，这些回归会被沉淀成污染后续所有任务的错误前提。闸门否决时，本次修复连同其候选规则一并驳回，重新归因后再试。
注意：归档是"代码数字孪生"的一部分——把隐性知识结构化留存，避免重复思考。沉淀这一步是升级次数单调下降的前提，不可省略；但**未经闸门批准的沉淀比不沉淀更危险**。

**可选交付验收（DONE 之后，不阻塞交付）**：启动时用户已选定 `policy.acceptance`（`yes` / `no`，封印字段；未选按 `no`）。`yes` → `gate VERIFY pass` 交付后由未参与实现的独立 subagent 按 `references/VERIFY/acceptance-card.md` 产出 `.trustee/DONE/acceptance.md`（对照 `charter.md` 验收口径与 `AC-xx` 逐条复核、自己新跑命令、写发现与结论），`loopctl.py accept --artifact .trustee/DONE/acceptance.md` 登记；`no` → 收口时自动记为跳过（`slots["acceptance.md"].result=skipped`），仍可随时补做。结论 `不通过` 时按发现 `loopctl.py rework <SPEC|SURVEY|DESIGN|IMPLEMENT> --reason '<根因>'` 从 DONE 回到回退回合重跑（返工作废对应阶段及下游槽位放行，并清掉旧验收记录）；`有保留` 时交付说明必须如实写出未验证项与保留理由。运行中改选择：`loopctl.py mode --acceptance yes|no`。

**持续演进（DONE 之后，可选）**：本轮结束不等于这件事结束——已看见的下一轮方向应已写进产物去处。`loopctl.py evolve "<方向>" --from <产物>:<锚点>` 只在 `DONE` 之后可用——方向必须来自已落盘的残差（`spec.md` 的 `另一轮` 链片 / `convergence.md` 目标复核的处理去向 / `evidence.md` 残余风险 / `review.md` 的 P2 / `acceptance.md` 的发现 / `feedback.md` 的执行建议），`--from` 的锚点必须在产物里找得到；它写 change-log（来源 `ai-evolve` + 出处）、重置 `impact.md` 为待确认、作废 SPEC 及下游并清旧验收，回到 SPEC 重跑整条链。演进不记 `rework`、不吃返工预算；每轮至少让一个可观察维度确实变好，原文之外的新需求仍走 `amend` 或升级问人；候选清空或只剩原文外方向就停下交账。口径见 `crosscut/methodology.md`「持续演进：每一轮都是下一轮的起点」。

## 状态文件

主 Agent 通过 `scripts/control/loopctl.py` 把状态写入 `.trustee/state.json`（**唯一载体**，任何文档不得另造别名，v4）：`policy`（`mode` / `acceptance` / `survey_base` / `implement_base`）、`slots`（每个槽位的结果 / sha / 交接节 / 逐仓来源 / 逐单元进度）、`attempts` / `deny`（按阶段计时）、`escalation` / `pendings` / `rules` / `l0` / `acceptance` / `history` / `seal` / `head`。**阶段不存字段**——当前阶段由槽位结果派生。禁止把状态只存在对话上下文里——上下文会腐烂，文件不会。

**返工与推翻默认值作废的是「目标槽位（或阶段）及其下游」的放行**。一次 pass 是对当时那一版上游的裁决；上游改了下游就得重跑——否则回上游改一轮会顺带绕过下游那道门禁。

**封印（`seal` / `head`）的判定边界**：它防的是「手改 state.json 让门禁看起来过了」，不是敌意篡改。3.0 只认 v4 结构，不做旧代兼容；未知字段直接判失败并提示 `reset`。

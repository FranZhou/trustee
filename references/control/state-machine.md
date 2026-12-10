# 状态机与角色职责

> **本文是「状态怎么转、谁能写、什么算退出」的唯一语义权威。** 三件东西不在这里重复：
> 每个阶段「做完」的逐项判据由 `next` 每次打印（唯一副本在 `loopctl.py` 的 `STAGE_CHECKLIST`）；
> 命令语义在 `control/loop-controller.md`；失败预算的数字只在 `SKILL.md` 的持久化表里写一次。
> 本文提到它们时只给结论，不再抄一遍——同一件事写两处，两处迟早会不一样。

## 为什么需要显式状态机

直接让 AI"实现这个功能"，会退化成一个漂移循环：生成 → 偏离 → 打补丁 → 再偏离。根因是缺少三样东西：上下文约束、决策边界、模型对自己产出的确认偏差。状态机用强制的阶段性产物和门禁把这些补上。

## 角色划分

职责分离是这套流程的骨架。区分"任务组织"与"工作责任"两个维度：

| 角色 | 职责 | 是否可写 | 上下文 |
|---|---|---|---|
| 主 Agent | 维护状态、驱动自检循环、汇总证据、升级时向人发选择题 | 只写状态文件，不写业务代码 | 核心上下文，全程持有 |
| Perspective Writer ×3 | 从 L0 各生成一份独立理解（功能/场景/约束反例） | 写理解条目到 convergence.md | 三个互不可见的上下文，禁止看彼此产出 |
| Spec Writer | 交叉比对三视角、歧义狩猎、产出 L1 可验证规格 | 写 spec.md + 消解记录 | 独立，只看 L0 与三份理解，不看作者推理 |
| Spec Auditor | 独立自检 L1：歧义是否清空、覆盖是否完整 | 只读，写审计报告 | 全新上下文，不看 Spec Writer 推理 |
| Surveyor | 只读盘点代码现状：基线快照、差距矩阵、变更三分法、影响半径 | 写 reality-audit.md | 独立，先看代码再看 L1，禁止假设 |
| Reality Auditor | 独立复核现状勘察：证据可复现、ADD 有搜索记录、MODIFY 有 REG | 只读，写审计报告 | 全新上下文，不看 Surveyor 推理 |
| Designer | 只读产出 L2 实施设计（结构/组织）与 L3 验收契约，引用 C-xx | 写 workorders.md / gwt.md | 独立，只看 spec + reality-audit + 代码 |
| Unit Auditor | 独立自检 L2/L3：设计单元 parent/规模/依赖、GWT 完整性、失败样例 | 只读，写审计报告 | 全新上下文 |
| Coder | 按单个设计单元实现 | 写业务代码 + 测试 | 单设计单元上下文，用完即弃 |
| Diff Auditor | ① 自主 diff：范围/风格/测试覆盖自检 | 只读，结论归入 evidence.md「改动边界」 | 全新上下文，只看 diff + workorders.md + CHARTER |
| Reviewer | ② 独立审查：换上下文看契约与 diff，每条发现落到 `文件:行` | 只读，写 review.md | 与实现者不共享上下文，看不到作者推理与 evidence 自评 |
| Verifier | 执行验收、组装证据包 | 写 evidence.md | 全新上下文，只看规格与产物 |
| Gatekeeper（闸门） | **持批准权**：重放基线/当前测试日志，任何受保护行为回归即否决回写转正 | 只读日志，写裁决 | 确定性脚本 `replay_gate.py`，不看 AI 自述、不评路径只看结果 |
| 人（司令员） | 仅四类异常时做选择题：意图冲突、不可逆取舍、连败、越红线；回答后沉淀规则 | 全部 | 全程，但默认不被打断 |

**状态文件由 `scripts/control/loopctl.py` 管理**：状态、尝试次数、门禁结果外置到 `.trustee/state.json`，新会话跑 `next` 即可续跑；语义以本文件为准，持久化以实现为准（见 `control/loop-controller.md`）。

**提案权与批准权必须分离**：上面除 Gatekeeper 外的所有角色（含主 Agent、Verifier）都只有提案权——可以发现问题、起草修复、写回文档，但不能自己批准把候选规则沉淀进 CHARTER/长期记忆。批准权只属于 Gatekeeper（`replay_gate.py`）与人（异常决策）。这是防"55% 自我修复修好一个弄坏一个"的结构性装置：AI 自述"我修好了"不算批准，重放结果才算。

关键约束：
1. **每层产出者都不能自检自己的产出**——Spec Writer 不判歧义清空，Designer 不判覆盖完整，Coder 不审自己的代码。独立的意义在于上下文和视角，不只是多开一个 Agent。
2. **Auditor 只标问题不修改**——修复交回产出者，否则会形成"自己改自己验"的循环。
3. **人不是流程的一站，而是异常的处理者**——见 `control/autonomous-loop.md`。

## 状态转换规则

```
CHARTER ──(契约就绪)──> SPEC
SPEC   ──(自检通过 / 自动收敛)──> SURVEY
SURVEY ──(现状勘察通过)──> DESIGN
DESIGN ──(自检通过 / 自动收敛)──> IMPLEMENT
IMPLEMENT ─(每个设计单元自检)──> 下一个 / 全部完成 ──> ①自主 diff
①自主 diff ─(通过)──> ②AI review ─(通过)──> ③验证
③验证 ─(代码+理解+loop 三组判据全通过)──> DONE
②③ ─(根因在上层)──> ④回写 ──> ⑤重新 loop ──> 回到对应入口
VERIFY ──(根因在 L1/L2)──> 回写闭环 ──(带原因/影响面/版本号)──> 失效链接与证据 ──> 从受影响层重跑

任一状态 ──(自检失败)──> 归桶（rework 的 --reason）──> 就地修复 ──> 重跑自检
                     └─ 归不到本层 ──> rework <SPEC|SURVEY|DESIGN|IMPLEMENT> ──> 重跑该层门禁
任一状态 ──(连败超限 / 意图冲突 / 不可逆取舍 / 越红线)──> ESCALATE ──(人做选择题)──> 沉淀规则 ──> 回到对应状态
```

每层内部是受限循环（产出→自检→修复→自检），不是线性一次通过。状态推进的默认条件是自检通过，不是人签字。

### CHARTER
进入：项目启动或架构发生重大变更。
退出：契约文件只含无法从代码推断的事实，且命令可实际执行。
注意：契约是常驻的，不随单个需求重跑。它随架构决策、新约定、反复出现的返工而更新。

### SPEC（AC-centric 澄清，对标 SDD）
进入：拿到干系人需求。
动作：三个 Perspective Writer 从 L0 各生成独立理解（互不可见）→ 交叉比对，分叉点逐条消解 → Spec Writer 产 L1（用户故事 + EARS 验收标准，≤2000 字）→ 澄清回合：AI 反审规格，未定项打 [NEEDS CLARIFICATION] 并以选择题升级，人答后回写 → 每条 RS 打变更维度标签（D-VISUAL/D-DATA/D-DOMAIN/D-INTERFACE/D-INTERACTION）→ Spec Auditor 独立自检 → 归桶就地修复 → 重跑，至失败预算上限。
退出条件（自检通过，默认自动放行）：
- 三视角交叉比对无未消解分叉（消解须有依据：查 L0 原文 / CHARTER 约定 / 已升级）
- 模糊词 Hunting 清单已清空，无残留 [NEEDS CLARIFICATION]
- 每条需求有唯一 ID、EARS/GWT 验收标准与**维度标签**；各维度强制 AC 齐全（DATA→迁移/存量；VISUAL/INTERACTION→走查类证据；DOMAIN→失败路径；X-NFR→量化阈值）
- 异常/边界/并发/权限场景已列举
- `check_spec.py` 通过，L0 覆盖缺口=0
升级条件：分叉查原文与契约都无法消解、需求里有互相矛盾的表述（意图冲突）、两个方案都合理且选错收不回来（不可逆取舍）。升级时给人选择题，不是开放题。

### SURVEY（AS-IS 现状勘察，DESIGN 强制前置）
进入：L1 自检通过。
动作：Surveyor 只读盘点代码 → 记录基线快照（commit + 全量测试命令 + 结果）→ 针对每条 L1 搜索现状并留 `文件:行号` 与命令证据 → 差距归入 C-xx 并标复用/新增/调整 → 对每个调整项做 R1–R6 影响半径 → 导出 REG-xx 索引 → Reality Auditor 独立复核 → 归桶修复 → 重跑，至失败预算上限。
退出条件（自检通过，默认自动放行）：
- 基线快照可复现，命令来自 CHARTER（且已被 `toolchain-probe.py` 实测确认可用）
- 每个 C-xx 有 parent（RS-xx）、对应设计单元（DS-xx）、需求侧、现状侧定位、勘察证据
- 复用项有具体位置；新增项有搜索记录；调整项有六层影响半径与 REG
- **格式门禁**：`check_reality.py reality-audit.md` 通过（传 `gwt.md` 时另做 REG 交叉校验，但 SURVEY 阶段还没有 gwt.md，`gate` 只传前者）
- **事实门禁**：`verify_evidence.py reality-audit.md <项目根> --test-log <基线日志>` 通过——把文档声称的文件:行号、命中数、可见性、基线数字回译到真实代码库核对。实证中前者放行而后者抓出 5 项造假的案例，说明**两道门必须都过**
- 基线测试日志落盘（`baseline_tests.txt`，落在 `.trustee/AS-IS/SURVEY/`），供 VERIFY 的 `replay_gate` 使用
升级条件：现状与需求严重不符（需要重新定义需求边界）、改动会触及安全/资金/不可逆数据且人需拍板。**"不知道现状"不是升级理由——去读代码；读不到才升级。****"grep 一下说没有"也不是证据——verify_evidence 会重跑你的搜索命令。**
纪律：Surveyor 只读，不改代码；L0 与代码现状都是只读锚。

### DESIGN（产出 L2 实施设计 + L3 验收契约）
进入：SURVEY 自检通过（无 reality-audit 不准写设计单元）。
动作：Designer 只读浏览代码库，不写代码 → 先产出 workorders.md（模块/接口/状态机/依赖/规模，**引用 C-xx 变更分类与基线快照**）→ 再展开 gwt.md（每条设计单元的主路径/边界/异常 + 失败样例 + **调整项对应的 REG-xx**）→ Unit Auditor 独立自检 → 归桶修复 → 重跑。
退出条件（自检通过，默认自动放行）：
- 设计单元：明确"会改哪些模块/哪些不能动"、接口契约/状态流转/异常恢复写清、规模≤200 行、依赖无环、挂 parent 与关系标记、引用 C-xx 与基线快照
- GWT：每条设计单元至少一条 GWT，每条有 Given-When-Then + parent + 类型 + 证据钩子，失败样例表已填；每个调整类 C-xx 有 REG 承接
- `check_units.py workorders.md` 与 `check_units.py gwt.md` 均通过
- L1→L2 覆盖缺口=0，L2→L3 覆盖缺口=0（每个设计单元都有 GWT 承接）
升级条件：需要新架构决策（超出 CHARTER 授权）、影响产品行为的方案取舍。**"细节不够"不算升级理由——补边界和补 GWT 是 Auditor 能自动验的，应在循环内解决。**

### IMPLEMENT
进入：G2 通过。
动作：一次会话只做一个设计单元。先写失败测试 → 实现 → 跑绿 → 留证据片段。
每个设计单元的自动门禁：
- 失败测试先于实现存在（否则退回本单元重来）
- 相关 build/test 全绿
- diff 在 workorders.md 声明的"改动边界"内，无范围外改动
- 每个 REG-xx 对应的回归测试已执行且 PASS（不只是本设计单元的新测试）
- 全量测试结果与 reality-audit.md 的基线快照对比，无新增 FAIL
全部设计单元通过后执行 **① 自主 diff**（Diff Auditor 独立看 diff，检查范围/夹带/约定/测试同步/新规则检测），结论写进 `evidence.md` 的「改动边界」一节，通过后进入 VERIFY 的 ② 独立 review。

> 五个流程（自主 diff / 独立 review / 验证 / 回写 / 重新 loop）的输入输出与门禁详见 `crosscut/execution-flows.md`；本文件只定义状态转换。

### VERIFY
进入：① 自主 diff 通过。
动作：② Reviewer 换上下文审查（契约 + diff，发现必须落到行）→ ③ Verifier 按验收逐条执行、组装证据包 → 回看者拿 `raw.md` 回看交付物 → **三重闭合 + 三组收敛判据全过才放行**。
退出条件（默认自动放行）：
- **需求闭合**：`rollup_coverage.py traceability.md reality-audit.md` 覆盖缺口=0、回归缺口=0
- **行为闭合**：`review.md` 无未处置的 P0/P1、无 self 证据
- **现状闭合**：`check_reality.py` + `verify_evidence.py` 通过、每个 REG 有 auto/review 证据、全量测试结果 = 基线快照
- **批准闸门**：`replay_gate.py .trustee/AS-IS/SURVEY/baseline_tests.txt .trustee/AS-IS/VERIFY/current_tests.txt` 退出码 0——受保护行为零回归。Gatekeeper 持批准权，AI 自述不算数
- 理解侧：无未消解分叉、`backcheck.md` 确认交付物与 L0 原文无偏差、L0→L1→L2 逐层承接完整
- loop 侧：至少一轮有信息增量、最近 2 轮无 no-op（由 `check_convergence.py` 判定）；关键判据重复采样（pass^k，k=3）
升级条件：连败超限、分叉消解不了、回看发现交付物偏离原文、连续空转、触及安全/资金/不可逆操作。
**这里本不该再出现需求遗漏或边界遗漏——如果出现了，说明 L1/L2 自检失效，走回写闭环回到上层，而不是在 L3 继续打补丁。**

### DONE
进入：VERIFY 自检通过 **且 replay_gate 闸门放行**。
动作：本轮产物留在原处作为下次的上下文资产（`.trustee/archive/` 只放**上一轮**整套产物，不由 DONE 自动搬）；若本轮发生过人工升级，把人的回答沉淀为 CHARTER/L1 模板/Gotchas 条目。
**沉淀前的批准闸门**：任何候选规则/修复要写回 CHARTER 或长期记忆成为"以后所有任务的隐形前提"之前，必须过 `replay_gate.py`——提案权归 AI，批准权归闸门。实证：UIC+Capital One 数据中 55% 的自我修复是"修好触发失败、弄坏原本正常功能"，没有这道闸门，这些回归会被沉淀成污染后续所有任务的错误前提。闸门否决时，本次修复连同其候选规则一并驳回，重新归因后再试。
注意：归档是"代码数字孪生"的一部分——把隐性知识结构化留存，避免重复思考。沉淀这一步是升级次数单调下降的前提，不可省略；但**未经闸门批准的沉淀比不沉淀更危险**。

## 状态文件

主 Agent 通过 `scripts/control/loopctl.py` 把状态写入 `.trustee/state.json`（**唯一载体**，任何文档不得另造别名），记录：当前状态、当前设计单元、各层自检结果、失败次数计数器、返工归桶记录、**人工升级记录及沉淀去向**。计数器按「同层连续未通过」累计，触发三振时据此判断。禁止把状态只存在对话上下文里——上下文会腐烂，文件不会。

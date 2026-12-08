# 分层方法论地图：每层对标业内成熟实践

> 本文件回答两个问题：每一层"抄的是谁"、这一层还能从哪里继续进化。长期维护时，优先从"演进方向"列取材。

## 分层 × 方法论对照

| 层 | 产出 | 对标的业内方法论 | 借鉴了什么 | 演进方向 |
|---|---|---|---|---|
| **CHARTER** | `charter.md` + `constraints.md` + 命令契约 `commands.md` | Kiro steering / GitHub AGENTS.md 约定；"只写无法从代码推断的事"研究（LLM 自动生成上下文文件反而降 0.5–3% 成功率） | 上下文工程三原则：可推断不写、实测命令、渐进披露 | MCP 化：契约从"文件"演进为"可查询服务" |
| **SPEC** | AC 为核心的澄清规格 | **SDD（GitHub Spec Kit / Kiro）**：EARS 记法、`/speckit.clarify` 澄清回合、`[NEEDS CLARIFICATION]` 标记、规格 ≤2000 字、非目标与负空间 | 用户故事 + AC 组织；AI 反向审规格列歧义；人答后回写 | 规格即测试：AC 直接生成 RED 测试骨架（Spec Kit test-first 文章路线） |
| **SURVEY** | 现状勘察 + 差距矩阵 | 变更影响分析实践（变更分类 × 影响维度矩阵，ONES 等）；任务分类治理（database/interface change 按"最强风险"归类）；blast radius 分级 | 基线快照、变更三分法、六层影响半径、REG 不变式 | 依赖图工具化：用 LSP/callgraph 自动生成 R1/R2，人工只查字符串耦合 |
| **DESIGN · L2 实施设计** | 实施设计 | C4 model（上下文/容器/组件分层表达结构）；ADR（架构决策记录）；任务切片与依赖（Spec Kit tasks） | 设计单元承载结构信息，验收契约不承载 | C4-DSL（Structurizr）让结构可 diff；ADR 自动从 DESIGN 提取 |
| **DESIGN · L3 验收契约** | 验收契约 | **BDD/ATDD**（Cucumber Given-When-Then）；EARS（事件/状态/不变量句式）；契约测试（Pact 思想：验收即契约） | 主路径/边界/异常/回归四类型；失败样例表 | AC→测试骨架生成；自然语言→可执行规格的差距收敛 |
| **IMPLEMENT** | 代码+测试 | TDD 红绿重构；Spec Kit 的契约→测试→源码强制顺序；pass^k（多次采样择优） | 失败测试先行、diff 范围纪律 | 采样并行实现 + 判别器择优；小步提交可回放 |
| **VERIFY** | 三重闭合 | 测试金字塔；SWE-CoWork 等基准的"自报完成≠完成"；UIC+Capital One 55% 自我修复为负；代码审查的最佳实践"审查者与作者分离" | 独立审查（发现落到 `file:line`）、原文回看、replay 闸门 | 审查发现自动定位到 diff；证据强度自动化提升 |
| **返工归桶**（`rework`） | 归桶回流 | 5 Whys / 根因分析；返工分桶统计（QE 实践）；规则沉淀（steering 演进） | 归桶表、三振出局、沉淀飞轮 | 从返工数据自动建议 CHARTER 新条目 |

## 横切机制的对标

| 机制 | 对标来源 |
|---|---|
| 三视角交叉比对 | 红队/蓝队对抗；多 agent 辩论研究（multi-agent debate） |
| 完成度反推 | 需求追溯矩阵（requirements traceability matrix，航空/医疗行业标准做法） |
| 命名与层级 | ISO/IEC/IEEE 29148（StR→SRS）、IEEE 1016（SDD）、ISTQB（AC）、Clean Architecture（表现/领域/数据分层） |
| 持久化 loop | durable execution / 工作流引擎（Temporal 思想）；状态机即代码；CI runner 的 gate + retry + 人工介入语义 |
| 横向追溯 | RTM horizontal traceability；构建图环检测（build graph cycle detection） |
| Harness 纪律 | 2026 共识 Agent = Model + Harness（同模型改 harness 51.8%→80.7%）；eval-driven development |
| 提案权/批准权分离 | UIC+Capital One 自我修复研究；PR review 制度的 AI 化 |
| 人/机器/AI 三类读者 | Spec Kit 的 spec↔视图分离；Kiro 的 human-in-the-loop 审核点 |

## 采纳原则（防止盲目追新）

1. **只吸收可确定性检查的**：不能落成脚本或清单的手法不进流程，避免"方法论堆砌"。
2. **每层最多一个主对标**：演进时替换对标而不是叠加——复杂度是这套 skill 最大的腐蚀源。
3. **平台特性进项目的 `AGENTS.md`，方法进化进本文件 + CHANGELOG**：skill 内不放平台适配包（1.3.0 已删），换平台方法论不动。
4. **实证优先于论文**：像 verify_evidence 的造假实验一样，新机制先在真实项目上证明能抓到真问题再进主干。

## 版本演进记录

见根目录 `CHANGELOG.md`——**只留当前这一版**，完整沿革看 `git log CHANGELOG.md`（一次合并
一个 commit）。每轮迭代只记四段：**为什么改**（哪个真实失败案例）→ **改了什么** →
**升级要做什么**（已有的产物/命令/路径怎么动，缺哪个小节 `check_release.py` 会拒）→ **验证证据**
（脚本输出 / 实证结果）。设计理由与判据全文写进 `references/` 与 `SKILL.md`，不写进 CHANGELOG——
同一件事写两处，两处必然有一处过时，而读者无从判断哪一处算数。

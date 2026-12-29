# 方法论地图：每个阶段 / 槽位对标业内成熟实践

> 本文件回答两个问题：每个阶段 / 槽位"抄的是谁"、它还能从哪里继续进化。长期维护时，优先从"演进方向"列取材。

## 阶段 / 槽位 × 方法论对照

| 阶段 · 槽位（追溯层） | 产出 | 对标方法论 | 借鉴了什么 | 演进方向 |
|---|---|---|---|---|
| **CHARTER** | `charter.md`（含长期沉淀：术语/ADR/通用边界）+ `constraints.md` + `commands.md` + `sources.md` | Kiro steering / `AGENTS.md` 约定；"只写无法从代码推断的事"研究；DDD 的 ubiquitous language；Nygard ADR；Amazon Working Backwards（目标/验收反向定义）；多来源需求合并与冲突裁决 | 上下文工程三原则（可推断不写、实测命令、渐进披露）；术语表 + 架构决策 + 边界清单作为 append-only 项目记忆；来源清单（权威序）、冲突裁决表、OCR 派生副本留痕 | 长期沉淀区的结构化检索；契约与决策的版本化 |
| **SPEC** | 链路分片 SL / Contract Edge（CT）/ 端到端 E2E + 可验证规格 | **SDD（Spec Kit / Kiro）**；ISO/IEC/IEEE 29148 / INCOSE 需求质量（可验证、无歧义、可追溯）；INVEST；ATAM 质量属性场景；EARS；RFC 2119 情态分级；Example Mapping | User Story + EARS AC；非目标与负空间；澄清回合与澄清访谈（草案 + 具体例子 + 选择题）；条款规范成分抽取（情态/量词/触发例外/定义引用）；转译保真四条；质量属性六要素与响应度量；情态动词分层；SFDIPOT 风险扫描 | 规格→测试骨架生成；质量属性场景可执行化（阈值/标准符合项） |
| **SURVEY** | 现状勘察 + 差距矩阵 | 变更影响分析（变更分类 × 影响维度矩阵）；Blast Radius；**Feathers 特征测试/seam**；STRIDE 威胁建模；FMEA；风险优先测试；语义化代码理解与意图考古（commit/PR/ADR/测试作为可执行规格） | 基线快照（含环境指纹/非功能基线/flaky 清单）、变更三分法、Blast Radius R1–R6、跨进程/运行时耦合五类、REG（Regression Invariant）、特征测试钉现状；现状语义/行为证据/意图判定/活跃性/数据现实；读码假设 + 动态验证；证据强度阶梯 | LSP/callgraph 自动生成 R1/R2；依赖/配置/告警资产的自动盘点 |
| **DESIGN · `workorders.md`（L2）** | 实施设计 + ADR | C4 model（上下文/容器/组件）；arc42；**ADR（Nygard）**；**Building Evolutionary Architectures**（适应度函数）；Google SRE 可观测性/发布就绪；Walking Skeleton / Tracer Bullet；FMEA-lite | 结构信息只归 `workorders.md`（L2）；片内结构四行；风险触发的威胁建模/可观测性/兼容迁移/失效分析；把结构约束落成可执行适应度函数；ADR 五段式 | 结构可 diff（C4-DSL）；适应度函数进 CI；ADR 自动从设计提取 |
| **DESIGN · `gwt.md`（L3）** | 验收契约 | **BDD/ATDD**（Given-When-Then）；ISTQB 测试设计技术（等价类/边界值/判定表/状态迁移）；Pact 的 consumer-driven contract；属性测试；滥用用例（abuse case）；变异测试 | Happy Path / 边界 / 异常 / Regression Invariant 四类；失败样例表；按维度选证据与测试设计方法；Contract Edge 按侧验证；E2E 验收 | AC→可执行测试骨架；契约测试自动化；变异门禁化 |
| **IMPLEMENT** | 代码+测试 | TDD 红绿重构；Feathers《修改代码的艺术》（特征测试/seam/legacy discipline）；hermetic tests / flaky 治理；pass^k | 先红后绿、diff 范围纪律、确定性测试、flaky 不靠重试、先钉现状再重构 | 采样并行实现 + 判别器择优；可回放的小步提交 |
| **VERIFY** | 三重闭合 + 证据包 | 测试金字塔；SWE-CoWork 等基准的"自报完成≠完成"；NDAA/UIC Capital One 55% 自修复回归；代码审查"作者/审查者分离"；ODC 缺陷分类；Google SRE 发布就绪；OWASP ASVS；WCAG 2.2 AA | 独立审查、原文回看、replay 闸门、ODC 八类缺陷、八维质量、风险触发加查、变异检测、发布就绪 | 审查发现自动定位到 diff；证据强度与发布信号自动回填 |
| **返工归桶**（`rework`） | 归桶回流 | 5 Whys / 根因分析 / blameless postmortem；返工分桶统计；规则/记忆沉淀飞轮 | 归桶表、连败触顶、从问题补到机制/契约/长期记忆 | 从返工数据自动建议 CHARTER/门禁改进；按桶驱动的方法演进 |

## 横切机制的对标

| 机制 | 对标来源 |
|---|---|
| 三视角交叉比对 | 红队/蓝队对抗；多 agent 辩论研究（multi-agent debate）；pre-mortem |
| 风险优先与最薄切片 | FMEA（失效模式与影响分析）；风险优先测试；Walking Skeleton / Tracer Bullet；Cynefin（先探明再扩面） |
| 完成度反推 | 需求追溯矩阵（航空/医疗行业标准）；ISO 29148 双向追溯 |
| 命名与追溯层 | ISO/IEC/IEEE 29148（StR→SRS）、IEEE 1016（SDD）、ISTQB（AC）、DDD（ubiquitous language）、Clean Architecture |
| 质量属性与验收 | ATAM 质量属性场景；ISO/IEC 25010；OWASP ASVS；WCAG 2.2 AA；RFC 2119 |
| 架构可演进 | Building Evolutionary Architectures 适应度函数；ADR；C4 / arc42 |
| 持久化 loop | durable execution / 工作流引擎（Temporal 思想）；状态机即代码；CI runner 的 gate + retry + 人工介入语义 |
| 横向追溯 | RTM horizontal traceability；构建图环检测（build graph cycle detection） |
| Harness 纪律 | 2026 共识 Agent = Model + Harness（同模型改 harness 51.8%→80.7%）；eval-driven development；hermetic tests |
| 提案权/批准权分离 | UIC+Capital One 自我修复研究；PR review 制度的 AI 化 |
| 人/机器/AI 三类读者 | Spec Kit 的 spec↔视图分离；Kiro 的 human-in-the-loop 审核点 |
| 检查清单与复盘 | Gawande《清单革命》（每个判据落到一个责任点）；Toyota 5 Whys / A3；blameless postmortem |

## 软件工程知识域对照（SWEBOK 视角）

> 检查方法论是否只覆盖「需求到证据」、却漏掉软件工程本身的维度。**空白是明确不做的范围，不是遗漏**：排期估算、团队沟通、采购属于组织流程，这套「单次委托、可验收交付」的方法论不承载。

| 知识域 | 本方法论承接 | 边界 / 不做的 |
|---|---|---|
| 软件需求 | 原文条款账本、RS / AC、澄清回合、`X-NFR` 质量属性场景 | 不做工时与排期估算、商业论证 |
| 软件设计 | L2 实施设计（改动边界、片内结构四行、新增 / 既有符号表、ADR、状态机、契约）、适应度函数 | 不做「未来会用到」的通用架构；项目特有架构约定归 `constraints.md` / `AGENTS.md` |
| 软件构造 | 逐单元 TDD（先红后绿）、范围纪律、复用检查、改旧代码先特征测试 | 不规定语言 / 框架 / 目录风格（项目定） |
| 软件测试 | GWT 验收契约、失败样例、测试设计菜单、契约 / 属性 / 变异测试、独立复核、replay 闸门 | 不把覆盖率当目标；不代替人工探索性测试 |
| 软件维护 | `evolve` + 残差候选、Regression Invariant、特征测试、返工归桶与沉淀 | 不在单轮里塞范围外优化；维护性改进记进下一轮候选 |
| 软件配置管理 | 基线快照、改动清单对账（`changed.txt`）、`amend` 变更日志、`impact.md` | 不接管项目自身的分支 / 发布流水线（外部 CI 管） |
| 软件工程管理 | 阶段状态机、切片规模、连败上限、升级四类、独立审查角色 | 不排期、不估人天；一轮 = 一个可验收增量 |
| 软件工程质量 | ISO/IEC 25010 类别、质量属性场景、STRIDE / OWASP ASVS / WCAG、pre-mortem、残余风险 | 只对触及的类别负责，未触及的不写满 |
| 软件工程过程 | 槽位 / 阶段、门禁、返工归桶、经验沉淀（`rule` / ADR / 术语 / 检查器） | 团队流程与沟通协议不在范围（单人委托模型） |

## 采纳与退役原则（防止盲目追新，也防止只增不减）

1. **只吸收可确定性检查的**：不能落成脚本或清单的手法不进流程，避免"方法论堆砌"。
2. **每个阶段 / 槽位最多一个主对标**：演进时替换对标而不是叠加——复杂度是本 skill 最大的腐蚀源。
3. **平台特性进项目的 `AGENTS.md`，方法进化进本文件 + CHANGELOG**：skill 内不放平台适配包，换平台方法论不动。
4. **实证优先于论文**：像 verify_evidence 的造假实验一样，新机制先在真实项目上证明能抓到真问题再进主干。
5. **会过期，必须能在版本评审里退役**：harness 组件（门禁、字段、模板段）编码的是对当前模型缺陷的假设，模型变强后假设会过期。每次大版本评审跑一次**消融**——拿掉一个门禁 / 字段 / 模板段，用真实任务重跑；真实失败没有重新出现，就降级为提示或删掉。只增不减本身就是腐化源；加机制前先问一句：它在什么条件下被删掉。

## 版本演进记录

见根目录 `CHANGELOG.md`。每轮迭代只记四段：**为什么改**（哪个真实失败案例）→ **改了什么** →
**升级要做什么**（已有的产物/命令/路径怎么动，缺哪个小节 `check_release.py` 会拒）→ **验证证据**
（脚本输出 / 实证结果）。设计理由与判据全文写进 `references/` 与 `SKILL.md`，不写进 CHANGELOG——
同一件事写两处，两处必然有一处过时，而读者无从判断哪一处算数。

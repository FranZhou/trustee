# SPEC — {FEATURE_NAME}

> 本文件是骨架：`{...}` 是待填占位符，未填时门禁会失败——这是预期行为。
> 已填好、可完整通过全部门禁的样例见 `selftest/cases/golden/spec.md`。

- 状态：DRAFT / G1-PASS
- 关联需求：{干系人需求链接或编号}
- 负责人：{人}
- 规格 ≤ 2000 字；超了先拆 feature

## 目标

{一句话说清要达成什么，从用户/业务视角}

## 非目标（本次明确不做）

- {不做 X}
- {不修改 Y}
- {不支持 Z}

## 设计约束登记（CON）

> **约束是需求的组成部分，不是设计方案**：它说"什么不可协商"，不说"怎么做"。
> 与 L2 的界线：出现类名、方法签名、文件路径就是方案，移到 `workorders.md`。
> 每条约束必须有 ID 且被至少一条 RS 引用——没人引用的约束，要么删掉，要么说明漏了需求。

| ID | 约束（不可协商项） | 来源 | 可判定方式 | 被哪些 RS 引用 |
|---|---|---|---|---|
| CON-01 | 必须兼容的最低运行环境（如 iOS 15 / Node 18 / Python 3.9 / JDK 17，按项目实际填） | 产品要求 | 构建配置 + API 可用性检查 | RS-01 |
| CON-02 | 冷启动 p95 < 800ms | 性能预算单 | Instruments 实测 | RS-03 |
| CON-03 | 断网可完成续费全流程 | 业务规则 | 断网走查 + 集成测试 | RS-01 |

引用写法：在 RS 条目下写 `- 受约束：CON-01`，可多条。`check_spec.py` 校验定义与引用双向一致。

## 变更维度总览

| 需求 ID | 维度 | 证据类型 | 自动化/手工 |
|---|---|---|---|
| RS-01 | D-DOMAIN | 单元测试 | 自动 |
| RS-02 | D-DATA | 迁移测试 + 存量兼容 + 查询范围核对 | 自动 + review |

> 维度 = D-VISUAL / D-DATA / D-DOMAIN / D-INTERACTION（可多选）；契约变更加 `X-INTERFACE`，质量属性加 `X-NFR`。各维度强制 AC 见 `references/change-dimensions.md`；多维度拆不了按最高风险（D-DATA > D-DOMAIN > D-INTERACTION > D-VISUAL）验收。

## 核心需求（用户故事 + 验收标准）

### RS-01 — {场景名}
- 维度：D-DOMAIN
- 故事：作为{角色}，我想要{能力}，以便{价值}
- AC：When {触发条件}，the system shall {可观测行为}
- 边界：If {异常/重复/并发/超时}，then the system shall {失败行为}
- 证据：{测试函数名 / 走查方式}

### RS-02 — {场景名}
- 维度：D-DATA
- 故事：作为{角色}，我想要{能力}，以便{价值}
- AC：When 旧版本 v{n-1} 的{存量数据}存在，the system shall 升级后可读且字段值不变
- 迁移：When 迁移执行，the system shall 幂等且失败可回滚
- 查询范围：{受影响就写清过滤/命中条件怎么变；不受影响就明写「不影响查询范围」}
- 证据：{迁移测试名}

### RS-03 — {场景名}
- 维度：D-VISUAL + D-INTERACTION
- 故事：作为{角色}，我想要{能力}，以便{价值}
- AC：When 渲染{组件}，the system shall 与设计稿 v{x} 标注一致（{色值/间距/字号}）
- 四态：When {加载/空/失败/成功}，the system shall 分别呈现{具体状态}
- 证据：{设计走查清单 + UI 测试名}（视觉还原主证据为 manual/review）

## 属性（不变量，可选）

- 属性：{for any ... 的不变量描述} — Validates: RS-{ID}

## Open Questions

| 问题 | 选项与代价 | 决定 | 回写位置 |
|---|---|---|---|
| {消解不了的歧义} | A: {...} / B: {...}（推荐 B） | {已答} | {已回写 RS-0x} |

> 未消解的歧义打 `[NEEDS CLARIFICATION: {问题}]`；影响面/查询路径需要人拍板时打 `[NEEDS CONFIRMATION: {问题}]` 并用 `loopctl.py escalate` 升级。两种标记 G1 前都必须清空，`check_spec.py` 会拦截残留。

## 验收映射表

| 需求 ID | 维度 | 验收标准摘要 | 证据类型 | 自动化/手工 | 覆盖状态 |
|---|---|---|---|---|---|
| RS-01 | D-DOMAIN | {摘要} | 单元测试 | 自动 | 待验证 |
| RS-03 | D-VISUAL | {摘要} | 设计走查 | 手工 | 待验证 |

## 歧义狩猎记录

| 模糊词/缺口 | 处理结果 |
|---|---|
| {例：某模糊时间词} | 量化为 {具体条件} |
| {例：并发场景缺失} | 补 RS-03 的边界行 |

## 门禁

- [ ] `check_spec.py` 通过（含维度标签与无残留澄清标记）
- [ ] 零模糊词，规格 ≤ 2000 字
- [ ] 每条需求有 ID、维度标签、AC、证据
- [ ] 各维度强制 AC 齐全（DATA→迁移/存量；VISUAL/INTERACTION→走查类证据；DOMAIN→失败样例；X-NFR→数字+单位；X-INTERFACE→兼容 AC + REG）
- [ ] 澄清回合已跑，无残留 [NEEDS CLARIFICATION]
- [ ] G1 放行：`loopctl.py gate SPEC pass --artifact spec.md`（H1 意图确认卡无人异议；有异议即阻断）

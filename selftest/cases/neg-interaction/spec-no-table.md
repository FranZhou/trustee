# SPEC — 会员续费延长（golden 样例）

> 这是填好的样例，用于验证"按模板填完即可通过门禁"。改造成自己的需求时，只替换内容，保留条目结构。

- 状态：G1-PASS
- 关联需求：RQ-01 续费主流程 / RQ-02 到期后延长
- 负责人：示例负责人
- 规格 ≤ 2000 字；超了先拆 feature

## 目标

会员在到期后 7 天内续费时，有效期按自然日顺延 30 天，且重复回调只延长一次。

## 非目标（本次明确不做）

- 不做自动续费扣款
- 不做跨账号合并有效期
- 不支持按小时粒度延长

## 设计约束登记（CON）

| ID | 约束（不可协商项） | 来源 | 可判定方式 | 被哪些 RS 引用 |
|---|---|---|---|---|
| CON-01 | 最低支持 iOS 15 | 产品要求 | 构建配置 + API 可用性检查 | RS-01 |
| CON-02 | 旧版本已存的到期时间在升级后必须仍可读 | 存量兼容 | 存量数据迁移测试 | RS-02 |

## 变更维度总览

| 需求 ID | 维度 | 证据类型 | 自动化/手工 |
|---|---|---|---|
| RS-01 | D-DOMAIN | 单元测试 | 自动 |
| RS-02 | D-DATA | 迁移测试 + 存量兼容 | 自动 + review |
| RS-03 | D-INTERACTION | UI 走查 + 单元测试 | 手工 + 自动 |

## 核心需求（用户故事 + 验收标准）

### RS-01 — 到期后续费延长 30 天

- 维度：D-DOMAIN
- 故事：作为会员，我想要在到期后 7 天内续费时获得 30 天有效期，以便不中断权益
- AC：When 会员在到期后 7 天内完成续费，the system shall 把有效期设为原到期日加 30 天
- 边界：If 同一笔支付的回调重复到达，then the system shall 只延长一次；If 会员在到期 7 天后续费，then the system shall 从当前时间起算 30 天
- 证据：`swift test --filter RenewalTests` 的 test_extend_within_grace 与 test_duplicate_callback
- 受约束：CON-01

### RS-02 — 存量到期时间升级后可读

- 维度：D-DATA
- 故事：作为老用户，我想要升级后原有到期时间不丢失，以便权益不被重置
- AC：When 旧版本写入的到期时间存在，the system shall 升级后读取到完全相同的值
- 迁移：When 迁移执行两次，the system shall 结果一致且失败可回滚
- 查询范围：不影响（只增可读字段，不过滤条件）
- 证据：`swift test --filter MigrationTests` 的 test_legacy_expiry_read 与 test_migration_idempotent
- 受约束：CON-02

### RS-03 — 续费确认弹窗

- 维度：D-INTERACTION
- 故事：作为会员，我想要在扣款前看到确认弹窗，以便误点不会直接扣款
- AC：When 点续费按钮，the system shall 弹出确认弹窗；When 点确认，the system shall 发起一次扣款
- 四态：加载中显示转圈、空态不可达、失败提示重试、成功关闭弹窗
- 空态：When 弹窗无内容，the system shall 不展示确认按钮
- 证据：`swift test --filter RenewalDialogTests` 的 test_dialog_confirm

## 枝干清单（BR）

| ID | 适用 RS | 对象 | 触发 | 期望行为 | 来源 | 锚点 | 可逆性 | 状态 |
|---|---|---|---|---|---|---|---|---|
| BR-01 | RS-01 | 支付回调 | 重复到达（二次/多次） | 只延长一次，第二次返回 200 且不写入有效期 | derived | 原文：重复回调不叠加 | reversible | confirmed |
| BR-02 | RS-01 | 续费时间点 | 超出 7 天宽限期 | 从当前时间起算 30 天，返回 200 | derived | 原文：到期 7 天内续费顺延 30 天 | reversible | confirmed |
| BR-03 | RS-01 | 支付回调 | 验签失败或金额异常 | 拒绝写入，返回 400 并记录拒绝日志 | observed | 现状：C-01 支付校验复用（含签名校验失败返回 400） | reversible | confirmed |
| BR-04 | RS-02 | 到期时间字段 | 为空（null / 空值） | 迁移后保持为空，不写入默认到期日 | observed | 现状：C-03 到期时间字段类型调整（列未设 NOT NULL） | reversible | confirmed |
| BR-05 | RS-02 | 到期时间 | 其他用户跨账号读取 | 返回 403，响应不含任何有效期字段 | observed | 现状：C-01 查询按 account_id 收口（AccountScope） | reversible | confirmed |
| BR-06 | RS-03 | 弹窗内容 | 为空（无可确认内容） | 不展示确认按钮，仅可关闭 | derived | 原文：点续费按钮后弹确认 | reversible | confirmed |
| BR-07 | RS-03 | 确认动作 | 扣款失败或超时 | 留在弹窗并提示重试，不重复扣款 | observed | 现状：C-01 支付校验复用 | reversible | confirmed |

## Open Questions

| 问题 | 选项与代价 | 决定 | 回写位置 |
|---|---|---|---|
| 7 天宽限期是否包含到期当天 | A: 含当天（多 1 天权益） / B: 不含 | 已答：含当天 | RQ-01 已确认 |

## 验收映射表

| 需求 ID | 维度 | 验收标准摘要 | 证据类型 | 自动化/手工 | 覆盖状态 |
|---|---|---|---|---|---|
| RS-01 | D-DOMAIN | 7 天内续费顺延 30 天且幂等 | 单元测试 | 自动 | 已覆盖 |
| RS-02 | D-DATA | 存量到期时间可读且迁移幂等 | 迁移测试 | 自动 + review | 已覆盖 |
| RS-03 | D-INTERACTION | 点续费弹窗、点确认扣款一次 | UI 走查 + 单元测试 | 手工 + 自动 | 已覆盖 |

## 歧义狩猎记录

| 模糊词/缺口 | 处理结果 |
|---|---|
| "尽快生效" | 量化为"续费成功后 1 次写入内生效" |
| 并发续费 | 由 RS-01 边界行的幂等条件覆盖 |

## 门禁

- [x] `check_spec.py` 通过（含维度标签与无残留澄清标记）
- [x] 零模糊词，规格 ≤ 2000 字
- [x] 每条需求有 ID、维度标签、AC、证据
- [x] 各维度强制 AC 齐全
- [x] 澄清回合已跑，无残留澄清标记
- [x] G1 放行：`loopctl.py gate SPEC pass --artifact spec.md`（H1 卡片无人异议）

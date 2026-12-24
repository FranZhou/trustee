# TRACEABILITY — 会员续费延长（golden 样例）

> 五层工件追溯矩阵。稳定 ID 一旦分配不复用、不重编号。
> 链接必须标关系：解释 / 补充 / 新增。`新增` 必须先回写上层并注明来源。

## 原文条款

> 原文被切成句子，每句必须有一个去向。分母在这里，不在 RQ 表里。

| 条款 | 原文片段 | 去向 | 依据 |
|---|---|---|---|
| CL-01 | 到期 7 天内续费顺延 30 天，重复回调不叠加 | RQ-01 | 原文第一句，主流程与幂等要求 |
| CL-02 | 老用户升级后到期时间不丢失 | 他端: 服务端 | 老用户存量迁移由服务端负责，本端只读迁移后的 expires_at 字段，字段定义见 docs/schema.md |

## L0 干系人需求

| ID | 摘要 | 来源 | 证据锚点 |
|---|---|---|---|
| RQ-01 | 到期 7 天内续费顺延 30 天，重复回调不叠加 | 需求评审 2026-11-28 | docs/req.md#到期 7 天内续费顺延 30 天 |
| RQ-02 | 老用户升级后到期时间不丢失 | 用户反馈汇总 页 3 | docs/req.md#老用户升级后到期时间不丢失 |
## L1 需求规格

| ID | 类型 | 摘要 | 评审 |
|---|---|---|---|
| RS-01 | req | 宽限期内续费顺延 30 天且幂等 | reviewed |
| RS-02 | constraint | 存量秒级到期时间升级后可读且迁移幂等 | reviewed |

## L2 实施设计

| ID | parent | 关系 | 摘要 | 规模 | 依赖 | 变更项 |
|---|---|---|---|---|---|---|
| DS-01 | RS-01 | 解释 | 复用支付校验 + 新增延长写入 + paymentId 幂等 | 90 | 无 | C-01 / C-02 |
| DS-02 | RS-02 | 解释 | 统一秒级解码入口，只读不改存储 | 60 | DS-01 | C-03 |

## L3 验收契约

| ID | parent | 类型 | Acceptance Criteria（Given-When-Then） | 证据钩子 |
|---|---|---|---|---|
| AC-01a | DS-01 | Happy Path | Given 到期后第 3 天 When 续费成功 Then 到期日 +30 天 | test_extend_within_grace |
| AC-01b | DS-01 | 异常 | Given 同 paymentId 已处理 When 回调重发 Then 不再延长 | test_duplicate_callback |
| AC-02a | DS-02 | Happy Path | Given 秒级时间戳存量 When 升级后读取 Then 原值一致 | test_legacy_expiry_read |
| REG-01 | DS-02 | Regression Invariant | Given 基线 test_legacy_adapter When 调整解码 Then 仍 PASS | test_legacy_adapter |

## L4 实现证据

| ID | 关联AC | 结果 | 强度 | 说明 |
|---|---|---|---|---|
| EV-01 | AC-01a | PASS | auto | `swift test --filter test_extend_within_grace` |
| EV-02 | AC-01b | PASS | auto | `swift test --filter test_duplicate_callback` |
| EV-03 | AC-02a | PASS | auto | `swift test --filter test_legacy_expiry_read` |
| EV-04 | REG-01 | PASS | auto | 基线 test_legacy_adapter 仍 PASS |

结果: PASS / PARTIAL / FAIL　强度: auto / manual / review / self


## L0→L1 解释契约

| RQ | generator 提案 | evaluator 裁决 | 验证钩子 |
|---|---|---|---|
| RQ-01 | 按原文解释为可观测行为：到期 7 天内续费顺延 30 天 | agreed | RS-01（spec AC） |
| RQ-02 | 按原文解释为可观测行为：老用户升级后到期时间不丢失 | agreed | RS-02（spec AC） |

## 链接 L0→L1

| L0 | L1 | 关系 | 解释/补充内容 |
|---|---|---|---|
| RQ-01 | RS-01 | 解释 | 把"顺延 30 天"落成可测的到期日计算与幂等条件 |
| RQ-02 | RS-02 | 解释 | 把"不丢失"落成存量读取与迁移幂等两条 AC |

## 链接 L1→L2

| L1 | L2 | 关系 | 来源/回写记录 |
|---|---|---|---|
| RS-01 | DS-01 | 解释 | 复用 C-01 的支付校验，新增 C-02 的延长写入 |
| RS-02 | DS-02 | 解释 | 由 C-03 的调整导出统一解码入口 |

## 链接 L2→L3

| L2 | L3 | 类型 | 说明 |
|---|---|---|---|
| DS-01 | AC-01a | Happy Path | 顺延 Happy Path |
| DS-01 | AC-01b | 异常 | 幂等边界 |
| DS-02 | AC-02a | Happy Path | 存量读取 |
| DS-02 | REG-01 | Regression Invariant | 保护旧解码路径 |

## 门禁记录

- [x] L0 覆盖缺口 = 0（每条干系人需求有 L1 承接）
- [x] L1 覆盖缺口 = 0（每条需求规格条目有设计单元承接）
- [x] L2 覆盖缺口 = 0（每个设计单元有验收契约承接）
- [x] 无孤儿节点
- [x] 无 predated 链接、无 outdated 证据
- [x] 无 duplicate、无 unwanted、无 transitive defect
- [x] 每个调整类变更项有 REG 承接
- [x] 全量测试结果与基线快照一致，无新增 FAIL
- [x] 完成度报告已审阅，无冲突证据

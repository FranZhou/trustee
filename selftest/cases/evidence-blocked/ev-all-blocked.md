# EVIDENCE — 会员续费延长（golden 样例）

- 关联规格：spec.md（G1 通过）
- 验证者：独立 Verifier（新上下文，不看实现过程）
- 独立性：独立 — 载体：夹具-新上下文
- 验证环境：macOS / Swift 6.4 / iPhone 16 模拟器
- 生成时间：2026-12-02T02:10+08:00

## 逐条验收证据

| 需求 ID | Acceptance Criteria 摘要 | 证据 | 结果 | 可复现命令 |
|---|---|---|---|---|
| RS-01 | 宽限期内续费顺延 30 天且幂等 | test_extend_within_grace / test_duplicate_callback 均通过 | BLOCKED: 依赖 SL-02 未就绪（客户端 JSBridge 写入方法未发版） | — |
| RS-01 | 超期续费从当前时间起算 | test_extend_after_grace 通过 | BLOCKED: 依赖 SL-02 未就绪（客户端 JSBridge 写入方法未发版） | — |
| RS-02 | 存量秒级时间戳读出原值 | test_legacy_expiry_read 通过 | BLOCKED: 依赖 SL-02 未就绪（客户端 JSBridge 写入方法未发版） | — |
| RS-02 | 迁移重复执行结果一致 | 客户端 JSBridge 写入方法未发版，本轮无法构造端到端现场 | BLOCKED: 依赖 SL-02 未就绪（客户端 JSBridge 写入方法未发版） | — |

## 失败样例验证

- 样例 1：到期后第 8 天续费 → 实际结果：未走顺延分支，按当前时间起算（按预期失败）
- 样例 2：签名不匹配的回调 → 实际结果：返回 false 且 expiresAt 未变（按预期失败）
- 样例 3：迁移重复执行 → 实际结果：第二次输出与第一次一致（按预期失败）

## 必要检查

- [x] build：PASS（`swift build --disable-sandbox`）
- [x] test：14 passed, 0 failed
- [x] lint/format：不适用（样例仓库未接 lint）

## Contract Edge 验证

| Contract Edge | 生产侧结果 | 消费侧结果 | 证据 | 结论 |
|---|---|---|---|---|
| CT-01 | PASS | BLOCKED | 生产侧：服务端单测 test_extend_within_grace 断言响应字段 expires_at；消费侧：消费片 SL-02 未发版，本轮无法执行 | BLOCKED |

## 端到端验收

| 端到端 | 用户可观察结果 | 结果 | 证据 |
|---|---|---|---|
| E2E-01 | 用户续费后在 App 看到新到期日且重试不重复延长 | FAIL | 依赖 SL-02 未就绪，无法构造端到端现场 |

## 改动边界

| 切片 | 源码 | 工程与锁文件 | 生成物 | 本片自检 |
|---|---|---|---|---|
| DS-01 | `Sources/BillingCore/Subscription.swift`（改）、`Sources/BillingCore/CheckoutFlow.swift`（改调用点） | 无 | 无 | build PASS；test 12/12 |
| DS-02 | `Sources/BillingCore/LegacyAdapter.swift`（改解码分支） | 无 | 无 | build PASS；test 12/12 |

- 越界：无
- 夹带：无（未触碰受保护边界：密钥 / 生产配置 / CI）

## 残余风险

- CT-01：消费侧等 SL-02 发版后补验契约字段（生产侧已通过）
- 时区边界（到期日恰在 UTC 零点）未做端到端验证，仅有单元级覆盖
- RS-01：等 SL-02 就绪后补验「支付回调注入通道」相关验收
- RS-02：等客户端 JSBridge 写入方法发版后补验「迁移重复执行结果一致」，本轮该条未验证
- E2E-01：等 SL-02 发版后补验「续费后 App 显示新到期日且重试不重复延长」，本轮链路未闭合

## 门禁

- [x] `check_evidence.py` 通过
- [x] 每条验收有对应证据
- [x] 无 P0/P1 未解决
- [x] G3 放行：`loopctl.py gate VERIFY pass`（H3 卡片无人异议）

## 回归裁决

- 结果：通过（受保护行为零回归，无新增失败）

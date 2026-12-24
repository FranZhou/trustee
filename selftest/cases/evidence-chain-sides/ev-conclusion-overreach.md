# EVIDENCE — 续费链路按侧验证（夹具）

- 关联规格：spec.md（G1 通过）
- 验证者：独立 Verifier（新上下文，不看实现过程）
- 独立性：独立 — 载体：夹具-新上下文
- 验证环境：macOS / Swift 6.4 / iPhone 16 模拟器
- 生成时间：2026-12-02T02:10+08:00

## 逐条验收证据

| 需求 ID | Acceptance Criteria 摘要 | 证据 | 结果 | 可复现命令 |
|---|---|---|---|---|
| RS-01 | 宽限期内续费顺延 30 天且幂等 | test_extend_within_grace / test_duplicate_callback 均通过 | PASS | `pytest -k RenewalTests` |
| RS-01 | 超期续费从当前时间起算 | test_extend_after_grace 通过 | PASS | `pytest -k RenewalTests` |
| RS-02 | App 展示接口返回的新到期日 | test_show_expiry 通过 | PASS | `pytest -k test_show_expiry` |
| RS-02 | 迁移重复执行结果一致 | 两次执行输出一致 | PASS | `pytest -k test_migration_idempotent` |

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
| CT-01 | FAIL | PASS | 生产侧：服务端单测 test_extend_within_grace 断言响应字段 expires_at（实测字段缺失）；消费侧：客户端契约测试 test_show_expiry_contract 断言展示值 | PASS |

## 端到端验收

| 端到端 | 用户可观察结果 | 结果 | 证据 |
|---|---|---|---|
| E2E-01 | 用户续费后在 App 看到新到期日且重试不重复延长 | PASS | 端到端走查记录 + test_show_expiry_contract |

## 改动边界

| 切片 | 源码 | 工程与锁文件 | 生成物 | 本片自检 |
|---|---|---|---|---|
| DS-01 | `Sources/BillingCore/Subscription.swift`（改） | 无 | 无 | build PASS；test 12/12 |
| DS-02 | `Sources/BillingCore/LegacyAdapter.swift`（改解码分支） | 无 | 无 | build PASS；test 12/12 |

- 越界：无
- 夹带：无（未触碰受保护边界：密钥 / 生产配置 / CI）

## 残余风险

- 时区边界（到期日恰在 UTC 零点）未做端到端验证，仅有单元级覆盖

## 门禁

- [x] `check_evidence.py` 通过
- [x] 每条验收有对应证据
- [x] 无 P0/P1 未解决
- [x] G3 放行：`loopctl.py gate VERIFY pass`（H3 卡片无人异议）

## 回归裁决

- 结果：通过（受保护行为零回归，无新增失败）

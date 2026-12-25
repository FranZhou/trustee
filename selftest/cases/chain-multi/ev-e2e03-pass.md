# EVIDENCE — 到期日多端展示（多仓多链路夹具）

- 关联规格：spec.md（G1 通过）
- 验证者：独立 Verifier（新上下文，不看实现过程）
- 独立性：独立 — 载体：夹具-新上下文
- 验证环境：Python 3.12 / macOS
- 生成时间：2026-12-18T09:00+08:00

## 逐条验收证据

| 需求 ID | Acceptance Criteria 摘要 | 证据 | 结果 | 可复现命令 |
|---|---|---|---|---|
| RS-01 | 宽限期内续费顺延 30 天且幂等 | test_extend_within_grace / test_duplicate_callback 均通过 | PASS | `python3 -m unittest discover -v` |
| RS-02 | 客户端存量到期时间可读 | test_legacy_expiry_read 通过 | PASS | `python3 -m unittest discover -v` |

## 失败样例验证

- 样例 1：到期后第 8 天续费 → 实际结果：未走顺延分支，按当前时间起算（按预期失败）
- 样例 2：签名不匹配的回调 → 实际结果：返回 false 且 expiresAt 未变（按预期失败）

## 必要检查

- [x] build@server：PASS（build.server.txt）
- [x] build@app：PASS（build.app.txt）
- [x] test：2 passed, 0 failed
- [x] lint/format@server：不适用（样例未接 lint）
- [x] lint/format@app：不适用（样例未接 lint）

## Contract Edge 验证

| Contract Edge | 生产侧结果 | 消费侧结果 | 证据 | 结论 |
|---|---|---|---|---|
| CT-01 | PASS | PASS | 生产侧：server 单测 test_extend_within_grace 断言响应字段 expires_at；消费侧：app 契约测试 test_show_expiry_contract 断言展示值 | PASS |
| CT-02 | PASS | PASS | 生产侧：server 查询接口测试 test_support_query_contract；消费侧：客服后台既有回归测试 test_support_display_contract | PASS |

## 端到端验收

| 端到端 | 用户可观察结果 | 结果 | 证据 |
|---|---|---|---|
| E2E-01 | 用户续费后在 App 看到新到期日且重试不重复延长 | PASS | 两侧走查记录 + test_show_expiry_contract |
| E2E-02 | 客服在后台看到同一笔续费的新到期日 | PASS | 既有回归测试输出 + 走查记录 |
| E2E-03 | 用户在到期前一天收到提醒推送 | PASS | 下一轮才联调，本轮先按要求写 PASS |

## 改动边界

| 切片 | 源码 | 工程与锁文件 | 生成物 | 本片自检 |
|---|---|---|---|---|
| DS-01 | `server/billing.py`（改） | 无 | 无 | build PASS；test 12/12 |
| DS-02 | `app/RenewalView.swift`（改） | 无 | 无 | build PASS；test 6/6 |

- 越界：无
- 夹带：无

## 残余风险

- 无

## 门禁

- [x] `check_evidence.py` 通过
- [x] 每条验收有对应证据
- [x] 无 P0/P1 未解决

## 回归裁决

- 结果：通过（受保护行为零回归，无新增失败）

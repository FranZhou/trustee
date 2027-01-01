# SURVEY LEDGER — 会员续费延长（golden 样例）

> SURVEY 阶段第二份产物：现状勘察的候选账本（填好的模板样例）。
> 检索记录 Q-xx 落盘原始输出；候选命中 H-xx 100% 处置；变更项 C-xx 有可执行行为证据；
> reality-audit 的每个 C 有账本依据，双向对账；独立挑战由新上下文反证一轮。

## 检索记录

| Q | 假设 | 检索方式 | 原始输出 | 命中数 | 覆盖类别 |
|---|---|---|---|---|---|
| Q-01 | 检索「符号实现」相关现状入口 | `grep -rn "checkout\|expiry\|expiresAt" Sources/ Tests/` | `evidence/q-01.txt` | 1 | 符号实现 |
| Q-02 | 检索「契约实现」相关现状入口 | `grep -rn "checkout\|expiry\|expiresAt" Sources/ Tests/` | `evidence/q-02.txt` | 0 | 契约实现 |
| Q-03 | 检索「扩展/混入」相关现状入口 | `grep -rn "checkout\|expiry\|expiresAt" Sources/ Tests/` | `evidence/q-03.txt` | 0 | 扩展/混入 |
| Q-04 | 检索「状态传播」相关现状入口 | `grep -rn "checkout\|expiry\|expiresAt" Sources/ Tests/` | `evidence/q-04.txt` | 0 | 状态传播 |
| Q-05 | 检索「隐式通知」相关现状入口 | `grep -rn "checkout\|expiry\|expiresAt" Sources/ Tests/` | `evidence/q-05.txt` | 0 | 隐式通知 |
| Q-06 | 检索「持久化」相关现状入口 | `grep -rn "checkout\|expiry\|expiresAt" Sources/ Tests/` | `evidence/q-06.txt` | 0 | 持久化 |
| Q-07 | 检索「构建边界」相关现状入口 | `grep -rn "checkout\|expiry\|expiresAt" Sources/ Tests/` | `evidence/q-07.txt` | 0 | 构建边界 |
| Q-08 | 检索「现有测试」相关现状入口 | `grep -rn "checkout\|expiry\|expiresAt" Sources/ Tests/` | `evidence/q-08.txt` | 1 | 现有测试 |
| Q-09 | 检索「配置与开关」相关现状入口 | `grep -rn "checkout\|expiry\|expiresAt" Sources/ Tests/` | `evidence/q-09.txt` | 0 | 配置与开关 |
| Q-10 | 检索「跨进程契约与序列化」相关现状入口 | `grep -rn "checkout\|expiry\|expiresAt" Sources/ Tests/` | `evidence/q-10.txt` | 0 | 跨进程契约与序列化 |
| Q-11 | 检索「任务与调度」相关现状入口 | `grep -rn "checkout\|expiry\|expiresAt" Sources/ Tests/` | `evidence/q-11.txt` | 0 | 任务与调度 |
| Q-12 | 检索「权限与安全边界」相关现状入口 | `grep -rn "checkout\|expiry\|expiresAt" Sources/ Tests/` | `evidence/q-12.txt` | 0 | 权限与安全边界 |
| Q-13 | 检索「可观测性与运维资产」相关现状入口 | `grep -rn "checkout\|expiry\|expiresAt" Sources/ Tests/` | `evidence/q-13.txt` | 0 | 可观测性与运维资产 |

## 候选命中

| H | 位置 | 来源 | 处置 | 依据/落点 |
|---|---|---|---|---|
| H-01 | `Sources/BillingCore/CheckoutFlow.swift:24` | Q-01 | 改 | C-01 |
| H-02 | `Sources/BillingCore/Subscription.swift:1` | Q-01 | 改 | C-02 |
| H-03 | `Sources/BillingCore/LegacyAdapter.swift:18` | Q-01 | 改 | C-03 |
| H-04 | `Tests/BillingCoreTests/BillingCoreTests.swift:1` | Q-08 | 回归点 | REG-01 |
| H-05 | `Sources/BillingCore/CheckoutFlow.swift:24` 的失败分支 | Q-01 | 无关 | `Sources/BillingCore/CheckoutFlow.swift:24` 的失败分支不在本次改动范围，保留既有抛错行为 |

## 行为证据

| C | 锚点 | 说明 |
|---|---|---|
| C-01 | testPaymentVerify | 基线日志 PASS 用例，锁定支付校验通过路径 |
| C-02 | testExpiryCalc | 基线日志 PASS 用例，锁定只读到期日计算（无写入入口） |
| C-03 | `evidence/probe-c03.txt` | 落盘的解码分支输出，固定秒级时间戳解码现状 |

## 独立挑战

- 挑战者：新上下文子代理（独立上下文，未参与主勘察）
- 独立性：独立 — 载体：夹具-新上下文
- 挑战方式：抽查 Q-01 原始输出并重跑 `grep -rn "checkout" Sources/`；换关键词重查 `grep -rn "renew\|extend" Sources/ Tests/`；抽查探针 `evidence/probe-c03.txt`
- 抽查条目：Q-01、Q-08、H-03、C-02、REG-01
- 结论：抽查一致：原始输出行数与命中数对得上，重查未发现遗漏的写入入口
- 新增项反证：C-02（换词 `grep -rniE "alias|legacy"` 与入口反查，未发现现成实现，维持新增）
- 缺口与回写：无 — 抽查 5 条与重查 2 条均未发现缺口

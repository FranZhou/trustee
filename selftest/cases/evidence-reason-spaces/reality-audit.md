# REALITY AUDIT — 会员续费延长（golden 样例）

> SURVEY 阶段产物。只读盘点：记录需求到来之前代码的实际状态，以及需求与现状之间的差距。
> 每条 C 挂 parent（L1 的 RS-xx）。分类只能是 复用 / 新增 / 调整 三者之一。

## 基线快照

- 分支 / commit：abc1234
- 全量测试命令：swift test --disable-sandbox --filter BillingCoreTests
- 基线日志：baseline_tests.txt（12 个 case）
- 基线结果：12 passed, 0 failed
- 基线构建：PASS
- 勘察时间：2026-12-02

## 勘察范围

- 本轮改动片：SL-01 → 目录 `src/` 与相关测试（夹具）；`本轮沿用` 只查接口面，`另一轮` / `不做` 不盘
- 排除：无（夹具）

## 现有能力地图

| 能力 | 代码叫法/别名 | 位置 | 现状语义 | 判定 |
|---|---|---|---|---|
| 现有能力（夹具） | existing / legacy | `Sources/BillingCore/CheckoutFlow.swift:24` | 现状实现与本次需求相关（夹具） | 可复用 |

## 需求现状盘查

| 需求 | 需求点 | 结论 | 依据 |
|---|---|---|---|
| RS-01 | 本次需求点（夹具） | 需开发 | C-01、C-02 |
| RS-02 | 本次需求点（夹具） | 需开发 | C-03 |

## C-01 — 续费支付校验复用

- parent：RS-01
- 对应设计单元：DS-01
- 需求侧：RQ-01 续费主流程
- 现状侧：Sources/BillingCore/CheckoutFlow.swift:24 `checkout()` 已完成支付状态校验
- 勘察证据：`grep -rn "func checkout" Sources/` 命中 1 处；阅读实现确认已含状态与签名校验
- 变更分类：复用
- 判定依据：支付校验逻辑与本次需求完全一致，直接调用即可；延长逻辑另立 C-02
- 现状语义：Sources/BillingCore/CheckoutFlow.swift:24 `checkout()` 已完成支付状态校验 → 经现有调用方触发 checkout() → 产生现状侧描述的可观察行为与副作用（失败分支保持现状）
- 行为证据：`grep -rn "func checkout" Sources/` 命中 1 处；阅读实现确认已含状态与签名校验；基线日志 baseline_tests.txt 逐 case 核对
- 意图判定：有意（依据：基线测试 test_legacy_expiry_read 锁定该行为，复用位语义吻合见上）
- 复用位置：Sources/BillingCore/CheckoutFlow.swift:24（校验段），语义吻合理由：同样校验订阅状态与回调签名

## C-02 — 有效期延长方法

- parent：RS-01
- 对应设计单元：DS-01
- 需求侧：RS-01 到期后顺延 30 天
- 现状侧：不存在 — Sources/BillingCore/Subscription.swift 只有只读 expiresAt 计算属性，无延长入口
- 勘察证据：`grep -rn "expiresAt\|extend" Sources/` 命中 3 处，均为只读读取；无写入点
- 变更分类：新增
- 判定依据：代码库无延长方法，expiresAt 也无外部写入路径，确为新增能力
- 现状语义：不存在 — Sources/BillingCore/Subscription.swift 只有只读 expiresAt 计算属性，无延长入口 → 经现有调用方触发 现有入口 → 产生现状侧描述的可观察行为与副作用（失败分支保持现状）
- 行为证据：`grep -rn "expiresAt\|extend" Sources/` 命中 3 处，均为只读读取；无写入点；基线日志 baseline_tests.txt 逐 case 核对
- 意图判定：缺失（搜索记录已确认不存在现成实现）
- 搜索记录：`grep -rn "extend\|renew" Sources/ Tests/` 命中均为展示逻辑；`find . -iname "*renew*"` 仅命中测试文件

## C-03 — 到期时间存储字段类型调整

- parent：RS-02
- 对应设计单元：DS-02
- 需求侧：RS-02 存量到期时间升级后可读
- 现状侧：Sources/BillingCore/LegacyAdapter.swift:18 以秒级时间戳存 expiry，新代码需按 Date 读
- 勘察证据：`grep -rn "expiry" Sources/` 命中 4 处；`sed -n '1,40p' Sources/BillingCore/LegacyAdapter.swift` 确认解码分支只有一个
- 变更分类：调整
- 判定依据：既有字段可用但读取口径不同，属既有行为改变，必须证明老数据仍可读
- 现状语义：Sources/BillingCore/LegacyAdapter.swift:18 以秒级时间戳存 expiry，新代码需按 Date 读 → 经现有调用方触发 现有入口 → 产生现状侧描述的可观察行为与副作用（失败分支保持现状）
- 行为证据：`grep -rn "expiry" Sources/` 命中 4 处；`sed -n '1,40p' Sources/BillingCore/LegacyAdapter.swif…；基线日志 baseline_tests.txt 逐 case 核对
- 意图判定：有意（依据：基线测试 test_legacy_expiry_read 锁定该行为，取舍见 Blast Radius）
- 活跃性：活跃 — 当前入口仍在调用链上（见现状语义与 Blast Radius R1）
- 回归契约：REG-01
- 回归验证：新增 test_legacy_expiry_read + 基线测试 test_legacy_adapter 须仍 PASS

### Blast Radius（调整项必填，六层逐层写）

- R1 直接调用方：2 处 — 依据：`grep -rn "expiry" Sources/` 命中行 — 回归点：REG-01
- R2 协议/继承：1 个 Codable 实现 — 依据：LegacyAdapter.swift:18 的 decode 分支 — 回归点：REG-01
- R3 状态/事件：无 — 依据：该类型无 @Published 与回调 — 回归点：不需
- R4 数据：存量秒级时间戳 — 依据：LegacyAdapter.swift:18 字段注释 — 回归点：REG-01
- R5 构建/接口：无 public API 变化 — 依据：类型为 internal，见声明行 — 回归点：全量构建
- R6 测试：test_legacy_adapter / test_legacy_expiry_read — 依据：Tests/BillingCoreTests/BillingCoreTests.swift — 回归点：基线测试须仍 PASS

## Regression Invariant 清单

| REG | 变更项 | 保护的老行为 | 证据钩子 | 证据强度要求 |
|---|---|---|---|---|
| REG-01 | C-03 | 旧版秒级时间戳仍能读出正确的到期时间 | test_legacy_expiry_read | auto |

## 改动后核对

- [x] 全量测试命令与基线快照一致
- [x] 全量测试结果：14 passed, 0 failed，与基线对比无新增 FAIL
- [x] 每个调整项的 Blast Radius 六层齐全，每层有依据
- [x] Blast Radius 内所有"有"的点都有 REG 或既有测试引用
- [x] 每个 REG 在 evidence.md 中有 auto/review 强度的证据
- [x] `check_reality.py reality-audit.md gwt.md` 通过

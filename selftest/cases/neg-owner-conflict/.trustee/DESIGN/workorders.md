# WORK ORDERS — 会员续费延长（golden 样例）

> L2 实施设计。回答"怎么拆、怎么做、互相什么依赖"，不写验收细节（属 L3）。

## DS-01 — 续费延长单元

- parent：RS-01
- 关系：[解释]
- 目标：复用既有支付校验，新增"顺延 30 天"写入方法，并对重复回调做幂等
- 规模：90
- 依赖：无
- 可并行：是

### 改动边界

- 会改的模块：Sources/BillingCore/Subscription.swift（新增延长方法）、Sources/BillingCore/CheckoutFlow.swift（调用点）
- 明确不能动的模块：Sources/BillingCore/LegacyAdapter.swift — 存量解码口径属 RS-02，另由 DS-02 处理

### 接口契约

- 数据结构：沿用 Subscription 的 expiresAt（Date）与 lastAppliedPaymentId（String?）
- 方法签名 / API：`extendIfNeeded(byDays:paymentId:)` 返回 Bool，表示本次是否真的延长
- 模块依赖变化：无新增依赖

### 片内结构

- 归属与触达：`RenewalStateMachine` 唯一持有状态迁移与幂等键，串行队列由 `RenewalStateMachine` 唯一持有；`SubscriptionService` 只调 `stateMachine.advance(_:completion:)`，不自建队列、不缓存状态
- 不在这一层做：Service 不做幂等判断、不重试、不直接改存储（见 `DS-01`）
- 函数与错误：每个函数 ≤ 40 行；错误在 Store 边界转成 `RenewalError`，以 completion 回调返回，不打日志
- 依赖方向：Service → StateMachine → Store，单向；StateMachine 不反向引用 Service（见 `DS-01`）

### 新增符号（对外形态）

| 符号 | 形态 | 文件 | 可见性 | 调用方数 | 不做的代价 |
|---|---|---|---|---|---|
| `extendIfNeeded(byDays:paymentId:)` | func | `Sources/BillingCore/Subscription.swift` | internal | 2 | 支付回调与后台补单两条路径都要自己算到期日，口径一分叉就会出现同一笔回调延长两次（见 `DS-01`） |
| `lastAppliedPaymentId` | type | `Sources/BillingCore/Subscription.swift` | internal | 3 | 幂等键没有落点时，重复回调只能靠时间窗口猜，补单与回滚对不上账（见 `DS-01`） |
### 既有符号（本片改动）

- 无既有符号改动：这一片只新增延长入口与幂等键字段，`Subscription` 现有方法签名与调用方不动，旧数据字段原样保留

### 状态流转

未延长 → 校验支付 → 命中宽限期则写 expiresAt 与 lastAppliedPaymentId → 已延长（幂等：同 paymentId 直接返回 false）。

### 异常与恢复

- 失败路径：支付校验失败则不改任何字段
- 超时 / 重试：回调重试依赖 paymentId 幂等，不阻塞
- 回滚 / 补偿：写入为单字段更新，失败即整体不生效

### 验收契约指针

- 对应 GWT：AC-01a、AC-01b
- 对应 Regression Invariant：无（本单元不含调整项）

### 现状勘察（来自 SURVEY，强制前置）

- 基线快照：见 reality-audit.md（abc1234 / 12 passed）
- 关联变更项：C-01、C-02
- 复用检查：按 reality-audit 的 C-01 结论核对既有实现（夹具：查过别名与入口，无重复实现）
- 变更分类：复用 / 新增

## DS-02 — 存量到期时间兼容单元

- parent：RS-02
- 关系：[解释]
- 目标：把秒级时间戳解码收敛到单一入口，保证旧数据读出与原值一致
- 规模：60
- 依赖：DS-01
- 可并行：否

### 改动边界

- 会改的模块：Sources/BillingCore/LegacyAdapter.swift（解码分支）
- 明确不能动的模块：Sources/BillingCore/CheckoutFlow.swift — 支付路径与本需求无关

### 接口契约

- 数据结构：LegacyExpiry 的 decode 统一走秒级解释
- 方法签名 / API：`decodeExpiry(_:) -> Date`（internal）
- 模块依赖变化：无

### 片内结构

- 归属与触达：解码逻辑归 `LegacyAdapter` 唯一持有，串行队列由 `LegacyAdapter` 唯一持有；`Subscription` 只读取已解码结果，不自行兼容旧格式
- 不在这一层做：`Subscription` 不写兼容分支、不猜缺失字段
- 函数与错误：每个函数 ≤ 40 行；解码失败抛 `DecodingError`，由 Adapter 统一转译
- 依赖方向：`LegacyAdapter` → `Subscription`，单向

### 新增符号（对外形态）

- 无新增符号：解码收敛复用 LegacyAdapter 现有的 decodeExpiry 入口，只改分支，不新增类型
### 既有符号（本片改动）

| 符号 | 动作 | 文件 | 调用方数 | 为什么改 |
|---|---|---|---|---|
| `LegacyAdapter.decodeExpiry(_:)` | 改语义 | `Sources/BillingCore/LegacyAdapter.swift` | 2 | 旧记录里秒与毫秒混存，继续按毫秒解释会把到期时间算差 1000 倍，续费提前或延后都不可接受（见 `DS-01`） |

### 状态流转

读取旧记录 → 判断字段形态 → 秒级解释 → 返回 Date；不修改存储。

### 异常与恢复

- 失败路径：字段缺失返回 nil，由调用方按"无到期时间"处理
- 超时 / 重试：纯解码，无重试
- 回滚 / 补偿：不写数据，无补偿需求

### 验收契约指针

- 对应 GWT：AC-02a、REG-01

### 现状勘察（来自 SURVEY，强制前置）

- 基线快照：见 reality-audit.md
- 关联变更项：C-03
- 复用检查：按 reality-audit 的 C-03 结论核对既有实现（夹具：查过别名与入口，无重复实现）
- 变更分类：调整

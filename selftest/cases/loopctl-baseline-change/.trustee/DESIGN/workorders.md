# WORK ORDERS — 排班视图的区间合并

## DS-01 — 合并核心：排序 + 单次扫描

- parent：RS-01
- 关系：[解释]
- 目标：新增一个纯函数，把一组闭区间按起点排序后单次扫描，合并重叠与相接的段
- 规模：40
- 依赖：无
- 可并行：是

### 改动边界

- 会改的模块：src/intervals/core.py（新增合并函数，复用已有 Interval）
- 明确不能动的模块：src/intervals/core.py 中的 contains / overlaps —— 属 REG-01 保护范围，改了就破坏既有判定

### 接口契约

- 数据结构：输入与输出均为 `list[Interval]`，不引入新的区间类型
- 方法签名 / API：`def merge_intervals(items: list[Interval]) -> list[Interval]`
- 模块依赖变化：无新增依赖（只用标准库，不排序外部包）
### 片内结构

- 归属与触达：本片的状态与幂等键归 `Subscription` 唯一持有，入口是 `extendIfNeeded(byDays:paymentId:)`；调用方只经它触达，不自算到期日、不自建队列
- 不在这一层做：调用方不做幂等判断、不重试、不直接改存储（见 `DS-01`）
- 函数与错误：每个函数 ≤ 40 行；错误在存储边界转成 `RenewalError`，以返回值上报，不打日志
- 依赖方向：调用方 → `Subscription` → 存储，单向；存储不反向引用调用方

### 新增符号（对外形态）

| 符号 | 形态 | 文件 | 可见性 | 调用方数 | 不做的代价 |
|---|---|---|---|---|---|
| `extendIfNeeded(byDays:paymentId:)` | func | `Sources/BillingCore/Subscription.swift` | internal | 2 | 支付回调与后台补单两条路径都要自己算到期日，口径一分叉就会出现同一笔回调延长两次（见 `DS-01`） |
| `lastAppliedPaymentId` | type | `Sources/BillingCore/Subscription.swift` | internal | 3 | 幂等键没有落点时，重复回调只能靠时间窗口猜，补单与回滚对不上账（见 `DS-01`） |




### 既有符号（本片改动）

- 无既有符号改动：这一片只新增上报入口与幂等键，既有方法签名与调用方都不动

### 状态流转

未排序列表 → 按 (start, end) 排序 → 游标取首段 → 逐段比较：起点 ≤ 当前段终点则扩展当前段终点（取两者最大值），否则收敛当前段并开新段 → 输出有序结果。

### 异常与恢复

- 失败路径：`Interval` 自身已拒绝 start > end，合并函数不重复校验，直接依赖构造期保证
- 超时 / 重试：纯内存计算，无超时概念
- 回滚 / 补偿：无副作用，不产生部分写入

### 验收契约指针

- 对应 GWT：AC-01a / AC-01b / AC-01c
- 对应 Regression Invariant：无（本单元只新增，不含调整项）

### 现状勘察（来自 SURVEY，强制前置）

- 基线快照：见 reality-audit.md（无 git，工作区快照 / 基线 3 条用例全绿）
- 关联变更项：C-01、C-02
- 复用检查：按 reality-audit 的 C-01 结论核对既有实现（夹具：查过别名与入口，无重复实现）
- 变更分类：复用（C-01）/ 新增（C-02）
- 复用点（若有）：src/intervals/core.py:5 的 Interval，直接复用它表达区间，不另立结构

---

## DS-02 — 公开导出与有序输出契约

- parent：RS-02
- 关系：[补充]
- 目标：把合并函数加入包的公开面，并保证输出顺序契约由测试锁定
- 规模：15
- 依赖：DS-01
- 可并行：否

### 改动边界

- 会改的模块：src/intervals/__init__.py（__all__ 增加一项）
- 明确不能动的模块：src/intervals/__init__.py 中原有的三个导出项顺序与名称 —— 属 REG-01 保护范围

### 接口契约

- 数据结构：无变化
- 方法签名 / API：导出 `merge_intervals`，与 core.py 内签名一致
- 模块依赖变化：__init__ 多 import 一个符号，无新包依赖
### 片内结构

- 归属与触达：解码分支归 `LegacyAdapter.decodeExpiry(_:)` 唯一持有；调用方只读已解码结果，不自行兼容旧格式
- 不在这一层做：调用方不写兼容分支、不猜缺失字段（见 `DS-01`）
- 函数与错误：每个函数 ≤ 40 行；解码失败抛 `DecodingError`，由 `LegacyAdapter` 统一转译
- 依赖方向：调用方 → `LegacyAdapter` → 模型，单向

### 新增符号（对外形态）

- 无新增符号：解码收敛复用 LegacyAdapter 现有的 decodeExpiry 入口，只改分支，不新增类型



### 既有符号（本片改动）

- 无既有符号改动：这一片只新增上报入口与幂等键，既有方法签名与调用方都不动

### 状态流转

调用方 `from intervals import merge_intervals` → 直接取得 core 内实现，不做包装。

### 异常与恢复

- 失败路径：导出名与实现不一致时，导入即报 ImportError，属编译期可见失败
- 超时 / 重试：不适用
- 回滚 / 补偿：回滚只需从 __all__ 移除该名字，既有导出不受影响

### 验收契约指针

- 对应 GWT：AC-02a
- 对应 Regression Invariant：REG-01
- 覆盖检查：目标（公开面可用 + 有序）由 AC-02a 承接；调整项（__all__ 扩展）由 REG-01 承接

### 现状勘察（来自 SURVEY，强制前置）

- 基线快照：见 reality-audit.md（无 git，工作区快照 / 基线 3 条用例全绿）
- 关联变更项：C-03
- 复用检查：按 reality-audit 的 C-03 结论核对既有实现（夹具：查过别名与入口，无重复实现）
- 变更分类：调整
- 调整项（若有）：C-03 → Blast Radius 见 reality-audit.md R5；回归契约见 REG-01

---

## 实施顺序（会话切片）

- Wave 1：DS-01（无依赖）
- Wave 2：DS-02（依赖 DS-01）

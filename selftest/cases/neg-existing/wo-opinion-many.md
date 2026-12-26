# WORK ORDERS — 录屏埋点（负例：意见超过三条上限）

## DS-01 — 埋点上报

- parent：RS-01
- 关系：[解释]
- 目标：录制结束后把事件上报到统计服务
- 规模：80
- 依赖：无
- 可并行：是

### 改动边界

- 会改的模块：Sources/Tracking/Tracker.swift
- 明确不能动的模块：Sources/Tracking/LegacyAdapter.swift — 存量口径不在本需求

### 接口契约

- 数据结构：RecordingEvent
- 方法签名 / API：`report(_ event:)`
- 模块依赖变化：无

### 片内结构

- 归属与触达：录制事件的序列化归 `RecordingReporter` 唯一持有；调用方只经 `report(_:)` 触达，不自建缓冲、不自己拼字段
- 不在这一层做：调用方不做落盘、不做去重、不碰文件句柄（见 `DS-01`）
- 函数与错误：每个函数 ≤ 40 行；写失败抛 `RecordingError`，由 `RecordingReporter` 统一转译并记一条日志
- 依赖方向：调用方 → `RecordingReporter` → 文件，单向；存储层不反向上引调用方

### 新增符号（对外形态）

| 符号 | 形态 | 文件 | 可见性 | 调用方数 | 不做的代价 |
|---|---|---|---|---|---|
| `RecordingReporter` | protocol | `Sources/Tracking/RecordingReporter.swift` | internal | 1 | 回放侧要按录制侧同一份序列化读回字段，两处各写一份必然分叉（见 `DS-01`） |

### 既有符号（本片改动）

| 符号 | 动作 | 文件 | 调用方数 | 为什么改 |
|---|---|---|---|---|
| `Tracker.start()` | 改签名 | `Sources/Tracking/Tracker.swift` | 3 | 录制要带 sessionId 才能和回放对齐，旧签名拿不到这个值，三处调用点必须一起改（见 `DS-01`） |

### 设计意见（落不到行的）

| 意见 | 符号 | 处置 | owner |
|---|---|---|---|
| `RecordingReporter` 这个命名承载不了序列化职责 | `RecordingReporter` | 已改：拆成 Reporter 与 Serializer | 我 |
| `report(_:)` 的参数名太平，看不出单位 | `report(_:)` | 不改：`RecordingEvent` 自带 timescale 字段 | 我 |
| `Tracker` 与 `Reporter` 职责相邻，容易互相调用 | `Tracker.start()` | 不改：调用链只有一处，再分一层就是转发 | 我 |
| 事件序列化放在上报里会让失败重试变复杂 | `RecordingReporter` | 已改：序列化前移到事件构造时 | 我 |

### 状态流转

空闲 → 录制 → 上报 → 空闲。

### 异常与恢复

- 失败路径：上报失败丢弃事件并记一条日志
- 超时 / 重试：不重试
- 回滚 / 补偿：无

### 验收契约指针

- 对应 GWT：AC-01a

### 现状勘察（来自 SURVEY，强制前置）

- 基线快照：见 reality-audit.md
- 关联变更项：C-01
- 变更分类：新增
- 复用检查：按 reality-audit.md 的 C-01 结论核对既有实现（夹具：查过别名与入口，无重复实现）

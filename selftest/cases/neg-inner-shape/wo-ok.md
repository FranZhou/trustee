# WORK ORDERS — 录屏埋点（正例：一个调用方但有具体受影响场景）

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

- 无既有符号改动：这一片只新增上报入口，Tracker 的既有方法签名与调用方都不动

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

# WORK ORDERS — 排班视图的区间合并

## DS-01 — 合并核心：排序 + 单次扫描

- parent：RS-01
- 关系：[解释]
- 目标：新增一个纯函数，把一组闭区间按起点排序后单次扫描，合并重叠与相接的段
- 规模：30
- 依赖：无
- 可并行：是

### 改动边界

- 会改的模块：src/intervals/core.py（新增合并函数，复用已有 Interval）
- 明确不能动的模块：src/intervals/core.py 中的 contains / overlaps / Interval —— 属 REG-01 保护范围，改了就破坏既有判定

### 接口契约

- 数据结构：输入与输出均为 `list[Interval]`，不引入新的区间类型
- 方法签名 / API：`def merge_intervals(items: list[Interval]) -> list[Interval]`
- 模块依赖变化：无新增依赖（只用标准库）

### 片内结构

- 归属与触达：合并结果由 `merge_intervals` 在局部列表内唯一持有，调用方只通过返回值触达，不共享中间状态
- 不在这一层做：不解析外部输入、不做持久化、不修改传入的 Interval 对象（见 `DS-01`）
- 函数与错误：单函数 ≤ 40 行；非法区间由 `Interval.__post_init__` 抛 `ValueError`，合并函数不吞异常
- 依赖方向：`__init__.py` → `core.py` → 标准库，单向

### 新增符号（对外形态）

| 符号 | 形态 | 文件 | 可见性 | 调用方 | 不做的代价 |
|---|---|---|---|---|---|
| `merge_intervals` | func | `src/intervals/core.py` | public | 2 | 包导出与合并测试都要自己排序与扫描，空档/相接的语义会各写一份（见 `DS-01`） |

### 既有符号（本片改动）

- 无既有符号改动：本片只在 core.py 新增 merge_intervals，不动 contains / overlaps / Interval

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

- 基线快照：见 reality-audit.md（基线 4 条：3 通过、1 条既有失败）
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

- 会改的模块：src/intervals/__init__.py（导入并导出 merge_intervals）、tests/test_merge.py（新增合并行为用例）
- 明确不能动的模块：src/intervals/__init__.py 中原有的三个导出项顺序与名称 —— 属 REG-01 保护范围

### 接口契约

- 数据结构：无变化
- 方法签名 / API：导出 `merge_intervals`，与 core.py 内签名一致
- 模块依赖变化：__init__ 多 import 一个符号，无新包依赖

### 片内结构

- 归属与触达：公开导出面由 `__init__.py` 的 `__all__` 唯一持有，调用方 `from intervals import merge_intervals` 直接触达
- 不在这一层做：不在包入口做包装或默认参数改写，不复制 core 内实现（见 `DS-01`）
- 函数与错误：包入口只做 re-export；导入失败即 ImportError，由 Python 直接报出（见 `DS-01`）
- 依赖方向：调用方 → `intervals/__init__.py` → `intervals/core.py`，单向

### 新增符号（对外形态）

- 无新增符号：复用 core.py 的 merge_intervals，只做公开导出

### 既有符号（本片改动）

| 符号 | 动作 | 文件 | 调用方 | 为什么改 |
|---|---|---|---|---|
| `__all__` | 改语义 | `src/intervals/__init__.py` | 3 | 公开面要能导入合并入口，同时保留既有三项导出（见 `DS-01`） |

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

- 基线快照：见 reality-audit.md（基线 4 条：3 通过、1 条既有失败）
- 关联变更项：C-03
- 复用检查：按 reality-audit 的 C-03 结论核对既有实现（夹具：查过别名与入口，无重复实现）
- 变更分类：调整
- 调整项（若有）：C-03 → Blast Radius 见 reality-audit.md R5；回归契约见 REG-01

---

## 实施顺序（会话切片）

- Wave 1：DS-01（无依赖）
- Wave 2：DS-02（依赖 DS-01）

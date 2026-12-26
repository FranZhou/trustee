# WORK ORDERS — 排班区间合并与多端展示

## DS-01 — 服务端合并核心：排序 + 单次扫描

- parent：RS-01
- 关系：[解释]
- 目标：在服务端新增一个纯函数，把一组闭区间按起点排序后单次扫描，合并重叠与相接的段
- 规模：35
- 依赖：无
- 可并行：是

### 改动边界

- 会改的模块：server/src/intervals/core.py（新增合并函数，复用已有 Interval）、server/src/intervals/__init__.py（导出新增入口）、server/tests/test_merge.py（新增合并用例）
- 明确不能动的模块：server/src/intervals/core.py 中的 contains / overlaps / Interval —— 属 REG-01 保护范围，改了就破坏既有判定

### 接口契约

- 数据结构：输入与输出均为 `list[Interval]`，不引入新的区间类型；输出字段保持 start / end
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

| 符号 | 动作 | 文件 | 调用方数 | 为什么改 |
|---|---|---|---|---|
| `__all__` | 改语义 | `src/intervals/__init__.py` | 3 | 公开面要能导入合并入口，同时保留既有三项导出（见 `DS-01`） |

### 状态流转

未排序列表 → 按 (start, end) 排序 → 游标取首段 → 逐段比较：起点 ≤ 当前段终点则扩展当前段终点（取两者最大值），否则收敛当前段并开新段 → 输出有序结果。

### 异常与恢复

- 失败路径：`Interval` 自身已拒绝 start > end，合并函数不重复校验，直接依赖构造期保证
- 超时 / 重试：纯内存计算，无超时概念
- 回滚 / 补偿：无副作用，不产生部分写入

### 验收契约指针

- 对应 GWT：AC-01a / AC-01b / AC-01c
- 对应 Regression Invariant：REG-01
- 覆盖检查：目标（合并 + 有序）由 AC-01a / AC-01b / AC-01c 承接；调整项（__all__ 扩展）由 REG-01 承接

### 现状勘察（来自 SURVEY，强制前置）

- 基线快照：见 reality-audit.md（server 基线 3 条用例全绿）
- 关联变更项：C-01、C-02、C-03
- 复用检查：按 reality-audit 的 C-01 结论核对既有实现（夹具：查过别名与入口，无重复实现）
- 变更分类：复用（C-01）/ 新增（C-02）/ 调整（C-03）
- 复用点（若有）：server/src/intervals/core.py:5 的 Interval，直接复用它表达区间，不另立结构
- 调整项（若有）：C-03 → Blast Radius 见 reality-audit.md R5；回归契约见 REG-01

---

## DS-02 — App 展示渲染入口与公开导出

- parent：RS-02
- 关系：[补充]
- 目标：在 App 端新增有序区间渲染入口，把区间列表渲染成一行展示文本，并锁定空列表与顺序契约
- 规模：20
- 依赖：DS-01
- 可并行：否

### 改动边界

- 会改的模块：app/src/render.py（新增 render_schedule 并扩展导出）、app/tests/test_render.py（新增渲染用例）
- 明确不能动的模块：app/src/render.py 中的 format_span 输出格式与 `__all__` 中原有导出项 —— 属 REG-02 保护范围

### 接口契约

- 数据结构：输入为含 start 与 end 字段且按 start 升序的区间对象列表，输出为字符串
- 方法签名 / API：`def render_schedule(intervals) -> str`
- 模块依赖变化：无新增依赖，不反向引用 server 内部模块

### 片内结构

- 归属与触达：展示文本由 `render_schedule` 用局部生成器拼装，调用方只读返回值
- 不在这一层做：不重新排序、不合并区间（那是服务端职责），不做界面样式（见 `DS-01`）
- 函数与错误：空列表返回空字符串，不抛异常；单函数 ≤ 20 行
- 依赖方向：调用方 → `render.py` → 标准库，单向

### 新增符号（对外形态）

| 符号 | 形态 | 文件 | 可见性 | 调用方 | 不做的代价 |
|---|---|---|---|---|---|
| `render_schedule` | func | `src/render.py` | public | 1 | 每个调用方各自拼接展示文本，分隔符与空列表处理会各写一份（见 `DS-01`） |

### 既有符号（本片改动）

| 符号 | 动作 | 文件 | 调用方数 | 为什么改 |
|---|---|---|---|---|
| `__all__` | 改语义 | `src/render.py` | 1 | 公开面导出渲染入口，同时保留既有 format_span（见 `DS-01`） |

### 状态流转

有序区间列表 → 逐个 format_span → 用顿号连接 → 返回一行展示文本。

### 异常与恢复

- 失败路径：空列表直接返回空串；非区间对象由属性访问失败自然报错，不吞异常
- 超时 / 重试：纯内存格式化，无 IO 与超时概念
- 回滚 / 补偿：无副作用，回滚只需从 __all__ 移除该名字，既有导出不受影响

### 验收契约指针

- 对应 GWT：AC-02a / AC-02b / AC-02c
- 对应 Regression Invariant：REG-02
- 覆盖检查：目标（按序渲染 + 空列表安全）由 AC-02a / AC-02b / AC-02c 承接；调整项（__all__ 扩展）由 REG-02 承接

### 现状勘察（来自 SURVEY，强制前置）

- 基线快照：见 reality-audit.md（app 基线 1 条用例全绿）
- 关联变更项：C-04、C-05
- 复用检查：按 reality-audit 的 C-04 结论核对既有实现（夹具：查过别名与入口，无重复实现）
- 变更分类：新增（C-04）/ 调整（C-05）
- 调整项（若有）：C-05 → Blast Radius 见 reality-audit.md R5；回归契约见 REG-02

---

## 实施顺序（会话切片）

- Wave 1：DS-01（无依赖）
- Wave 2：DS-02（依赖 DS-01）

# WORK ORDERS — 排班视图的区间合并

## DS-01 — 合并核心：排序 + 单次扫描

- parent：RS-01
- 关系：[解释]
- 目标：新增一个纯函数，把一组闭区间按起点排序后单次扫描，合并重叠与相接的段
- 规模：30
- 依赖：无
- 可并行：是

### 改动边界

- 会改的模块：src/intervals.js（新增合并函数，复用已有 Interval）
- 明确不能动的模块：src/intervals.js 中的 contains / overlaps / Interval —— 属 REG-01 保护范围，改了就破坏既有判定

### 接口契约

- 数据结构：输入与输出均为 Interval 数组，不引入新的区间类型
- 方法签名 / API：`function mergeIntervals(items)` — 接收 Interval 数组，返回新的 Interval 数组
- 模块依赖变化：无新增依赖（只用运行时内置的数组方法）

### 片内结构

- 归属与触达：合并结果由 `mergeIntervals` 在局部列表内唯一持有，调用方只通过返回值触达，不共享中间状态
- 不在这一层做：不解析外部输入、不做持久化、不修改传入的 Interval 对象（见 `DS-01`）
- 函数与错误：单函数 ≤ 40 行；非法区间由 `Interval` 构造器抛 `RangeError`，合并函数不吞异常
- 依赖方向：`src/intervals.js` 单文件内自包含，无模块互相依赖

### 新增符号（对外形态）

| 符号 | 形态 | 文件 | 可见性 | 调用方 | 不做的代价 |
|---|---|---|---|---|---|
| `mergeIntervals` | func | `src/intervals.js` | public | 2 | 公开导出与合并测试都要自己排序与扫描，空档/相接的语义会各写一份（见 `DS-01`） |

### 既有符号（本片改动）

- 无既有符号改动：本片只在 intervals.js 新增 mergeIntervals，不动 contains / overlaps / Interval

### 状态流转

未排序列表 → 按 (start, end) 排序 → 游标取首段 → 逐段比较：起点 ≤ 当前段终点则扩展当前段终点（取两者最大值），否则收敛当前段并开新段 → 输出有序结果。

### 异常与恢复

- 失败路径：`Interval` 构造器已拒绝 start > end，合并函数不重复校验，直接依赖构造期保证
- 超时 / 重试：纯内存计算，无超时概念
- 回滚 / 补偿：无副作用，不产生部分写入

### 验收契约指针

- 对应 GWT：AC-01a / AC-01b / AC-01c
- 对应 Regression Invariant：无（本单元只新增，不含调整项）

### 现状勘察（来自 SURVEY，强制前置）

- 基线快照：见 reality-audit.md（基线 3 条用例全绿）
- 关联变更项：C-01、C-02
- 复用检查：按 reality-audit 的 C-01 结论核对既有实现（夹具：查过别名与入口，无重复实现）
- 变更分类：复用（C-01）/ 新增（C-02）
- 复用点（若有）：src/intervals.js:3 的 Interval，直接复用它表达区间，不另立结构

---

## DS-02 — 公开导出与有序输出契约

- parent：RS-02
- 关系：[补充]
- 目标：把合并函数加入模块导出，并保证输出顺序契约由测试锁定
- 规模：15
- 依赖：DS-01
- 可并行：否

### 改动边界

- 会改的模块：src/intervals.js（导出 mergeIntervals）、test/merge.test.js（新增合并行为用例）
- 明确不能动的模块：src/intervals.js 中原有的三个导出项名称与行为 —— 属 REG-01 保护范围

### 接口契约

- 数据结构：无变化
- 方法签名 / API：导出 `mergeIntervals`，与 src/intervals.js 内实现一致
- 模块依赖变化：module.exports 多导出一个名字，无新包依赖

### 片内结构

- 归属与触达：公开导出面由 `module.exports` 唯一持有，调用方 `require('./src/intervals.js')` 直接触达
- 不在这一层做：不做包装或默认参数改写，不复制实现（见 `DS-01`）
- 函数与错误：模块入口只做导出；名字写错即运行期 TypeError，由 Node 直接报出（见 `DS-01`）
- 依赖方向：调用方 → `src/intervals.js`，单向

### 新增符号（对外形态）

- 无新增符号：复用 src/intervals.js 的 mergeIntervals，只做公开导出

### 既有符号（本片改动）

| 符号 | 动作 | 文件 | 调用方 | 为什么改 |
|---|---|---|---|---|
| `module.exports` | 改语义 | `src/intervals.js` | 3 | 公开面要能导入合并入口，同时保留既有三项导出（见 `DS-01`） |

### 状态流转

调用方 `const { mergeIntervals } = require('./src/intervals.js')` → 直接取得实现，不做包装。

### 异常与恢复

- 失败路径：导出名与实现不一致时，导入侧拿到 undefined，调用即 TypeError，属启动期可见失败
- 超时 / 重试：不适用
- 回滚 / 补偿：回滚只需从导出对象移除该名字，既有导出不受影响

### 验收契约指针

- 对应 GWT：AC-02a
- 对应 Regression Invariant：REG-01
- 覆盖检查：目标（公开面可用 + 有序）由 AC-02a 承接；调整项（导出对象扩展）由 REG-01 承接

### 现状勘察（来自 SURVEY，强制前置）

- 基线快照：见 reality-audit.md（基线 3 条用例全绿）
- 关联变更项：C-03
- 复用检查：按 reality-audit 的 C-03 结论核对既有实现（夹具：查过别名与入口，无重复实现）
- 变更分类：调整
- 调整项（若有）：C-03 → Blast Radius 见 reality-audit.md R5；回归契约见 REG-01

---

## 实施顺序（会话切片）

- Wave 1：DS-01（无依赖）
- Wave 2：DS-02（依赖 DS-01）

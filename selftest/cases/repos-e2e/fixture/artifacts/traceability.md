# TRACEABILITY — 排班区间合并与多端展示

## 原文条款

| 条款 | 原文片段 | 去向 | 依据 |
|---|---|---|---|
| CL-01 | 同一人的重叠或首尾相接班次应该合并成一段显示，空档保持断开 | RQ-01 | 合并语义的主句 |
| CL-02 | 合并出来的段按开始时间升序排列，服务端算完直接给出有序结果 | RQ-01 | 服务端输出有序的契约 |
| CL-03 | App 端把有序的段渲染成一行展示文本，用户一眼能看出连续在岗时段 | RQ-01 | 客户端的展示要求，同一条需求的端到端结果 |
| CL-04 | 不同人的班次不要合并，这里只处理同一个人 | RQ-01 | 合并范围的反例，必须保留 |

## L0 干系人需求

| ID | 摘要 | 来源 | 证据锚点 |
|---|---|---|---|
| RQ-01 | 同一人的重叠或首尾相接班次合并成一段并按开始时间升序，App 渲染成一行展示文本 | docs/requirements/scheduling.md | docs/requirements/scheduling.md#同一人的重叠或首尾相接班次应该合并成一段显示 |

## L1 需求规格

| ID | 类型 | 摘要 | 评审 |
|---|---|---|---|
| RS-01 | req | 相接/重叠/包含合并、空档断开、不同人不合并、空输入返回空列表并按起点升序 | reviewed |
| RS-02 | req | 有序区间按列表顺序渲染为一行展示文本，空列表返回空串，既有格式化行为不变 | reviewed |

## L2 实施设计

| ID | parent | 关系 | 摘要 | 规模 | 依赖 | 变更项 |
|---|---|---|---|---|---|---|
| DS-01 | RS-01 | 解释 | 排序 + 单次扫描合并，复用 Interval，公开面导出合并入口 | 40 | 无 | C-01 / C-02 / C-03 |
| DS-02 | RS-02 | 补充 | App 新增有序区间渲染入口，扩展公开导出面 | 20 | DS-01 | C-04 / C-05 |

## L3 验收契约

| ID | parent | 类型 | Acceptance Criteria（Given-When-Then） | 证据钩子 |
|---|---|---|---|---|
| AC-01a | DS-01 | Happy Path | Given [0,5] 与 [5,9] When 合并 Then 输出一段 [0,9] 且 start=0、end=9 | test_merge_touching |
| AC-01b | DS-01 | 边界 | Given [0,5] 与 [6,9] When 合并 Then 两段不合并 | test_merge_gap_stays_split |
| AC-01c | DS-01 | 异常 | Given 空输入 When 合并 Then 空列表不抛错 | test_merge_empty |
| AC-02a | DS-02 | Happy Path | Given 契约形状的有序区间对象 When 渲染 Then 输出按列表顺序连接的展示文本 | test_render_contract |
| AC-02b | DS-02 | 边界 | Given 空列表 When 渲染 Then 返回空字符串 | test_render_empty |
| AC-02c | DS-02 | 边界 | Given 有序区间列表 When 渲染 Then 保持输入顺序 | test_render_schedule |
| REG-01 | DS-01 | Regression Invariant | Given 基线三条判定用例 When 公开面扩展 Then 仍 PASS | test_core.py 三条 |
| REG-02 | DS-02 | Regression Invariant | Given 基线格式化用例 When 公开面扩展 Then 仍 PASS | test_format_span |

## L4 实现证据

| ID | 关联AC | 结果 | 强度 | 说明 |
|---|---|---|---|---|
| EV-01 | AC-01a | PASS | auto | `python3 -m unittest tests.test_merge` |
| EV-02 | AC-01b | PASS | auto | `python3 -m unittest tests.test_merge` |
| EV-03 | AC-01c | PASS | auto | `python3 -m unittest tests.test_merge` |
| EV-04 | AC-02a | PASS | auto | `python3 -m unittest tests.test_render` |
| EV-05 | AC-02b | PASS | auto | `python3 -m unittest tests.test_render` |
| EV-06 | AC-02c | PASS | auto | `python3 -m unittest tests.test_render` |
| EV-07 | REG-01 | PASS | auto | `python3 -m unittest tests.test_core` 三条 |
| EV-08 | REG-02 | PASS | auto | `python3 -m unittest tests.test_render` 的 format_span 用例 |

结果: PASS / PARTIAL / FAIL　强度: auto / manual / review / self


## L0→L1 解释契约

| RQ | generator 提案 | evaluator 裁决 | 验证钩子 |
|---|---|---|---|
| RQ-01 | 按原文解释为可观测行为：服务端合并有序区间，客户端渲染展示文本 | agreed | RS-01、RS-02（spec AC） |

## 链接 L0→L1

| L0 | L1 | 关系 | 解释/补充内容 |
|---|---|---|---|
| RQ-01 | RS-01 | 解释 | 把"合并成一段、按开始时间升序"落成相接/重叠/包含与排序的可测条件 |
| RQ-01 | RS-02 | 解释 | 把"渲染成一行展示文本"落成按列表顺序渲染且仅依赖 start/end 字段的契约 |

## 链接 L1→L2

| L1 | L2 | 关系 | 来源/回写记录 |
|---|---|---|---|
| RS-01 | DS-01 | 解释 | 合并算法落在 server 的 core 内，复用 C-01 的 Interval |
| RS-02 | DS-02 | 补充 | 展示渲染需要 app 的公开面导出，由 C-05 的调整导出 |

## 链接 L2→L3

| L2 | L3 | 类型 | 说明 |
|---|---|---|---|
| DS-01 | AC-01a | Happy Path | 相接合并且字段符合契约 |
| DS-01 | AC-01b | 边界 | 空档断开 |
| DS-01 | AC-01c | 异常 | 空输入 |
| DS-01 | REG-01 | Regression Invariant | 保护既有判定与导出 |
| DS-02 | AC-02a | Happy Path | 契约形状渲染 |
| DS-02 | AC-02b | 边界 | 空列表渲染 |
| DS-02 | AC-02c | 边界 | 保持输入顺序 |
| DS-02 | REG-02 | Regression Invariant | 保护既有格式化 |

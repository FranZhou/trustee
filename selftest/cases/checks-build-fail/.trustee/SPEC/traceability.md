# TRACEABILITY — 排班视图的区间合并

## 原文条款

| 条款 | 原文片段 | 去向 | 依据 |
|---|---|---|---|
| CL-01 | 同一人的重叠或首尾相接班次应该合并成一段显示，空档保持断开 | RQ-01 | 合并语义的主句 |
| CL-02 | 合并出来的段按开始时间升序排列，前端拿到就能直接渲染 | RQ-01 | 排序要求，属同一条需求的输出契约 |
| CL-03 | 不同人的班次不要合并，这里只处理同一个人 | RQ-01 | 合并范围的反例，必须保留 |

## L0 干系人需求

| ID | 摘要 | 来源 | 证据锚点 |
|---|---|---|---|
| RQ-01 | 同一人的重叠或首尾相接班次合并成一段，空档保持断开，结果按开始时间排序 | docs/requirements/scheduling.md | docs/requirements/scheduling.md#同一人的重叠或首尾相接班次应该合并成一段 |
## L1 需求规格

| ID | 类型 | 摘要 | 评审 |
|---|---|---|---|
| RS-01 | req | 相接/重叠合并，空档断开，包含去重，空输入不报错 | reviewed |
| RS-02 | req | 输出按起点升序且同起点合并，既有判定行为不变 | reviewed |

## L2 实施设计

| ID | parent | 关系 | 摘要 | 规模 | 依赖 | 变更项 |
|---|---|---|---|---|---|---|
| DS-01 | RS-01 | 解释 | 排序 + 单次扫描合并，复用 Interval | 40 | 无 | C-01 / C-02 |
| DS-02 | RS-02 | 补充 | 公开面导出与有序契约 | 15 | DS-01 | C-03 |

## L3 验收契约

| ID | parent | 类型 | Acceptance Criteria（Given-When-Then） | 证据钩子 |
|---|---|---|---|---|
| AC-01a | DS-01 | Happy Path | Given [0,5] 与 [5,9] When 合并 Then 一段 [0,9] | test_merge_touching |
| AC-01b | DS-01 | 边界 | Given [0,5] 与 [6,9] When 合并 Then 两段不合并 | test_merge_gap_stays_split |
| AC-01c | DS-01 | 异常 | Given 空输入 When 合并 Then 空列表不抛错 | test_merge_empty |
| AC-02a | DS-02 | Happy Path | Given 乱序输入 When 合并 Then 起点升序 | test_merge_unsorted_input |
| REG-01 | DS-02 | Regression Invariant | Given 基线三条判定用例 When 公开面扩展 Then 仍 PASS | test_core.py 三条 |

## L4 实现证据

| ID | 关联AC | 结果 | 强度 | 说明 |
|---|---|---|---|---|
| EV-01 | AC-01a | PASS | auto | `pytest tests/test_merge.py::test_merge_touching` |
| EV-02 | AC-01b | PASS | auto | `pytest tests/test_merge.py::test_merge_gap_stays_split` |
| EV-03 | AC-01c | PASS | auto | `pytest tests/test_merge.py::test_merge_empty` |
| EV-04 | AC-02a | PASS | auto | `pytest tests/test_merge.py::test_merge_unsorted_input` |
| EV-05 | REG-01 | PASS | auto | `pytest tests/test_core.py` 三条 |

结果: PASS / PARTIAL / FAIL　强度: auto / manual / review / self


## L0→L1 解释契约

| RQ | generator 提案 | evaluator 裁决 | 验证钩子 |
|---|---|---|---|
| RQ-01 | 按原文解释为可观测行为：重叠或首尾相接班次合并成一段 | agreed | RS-01（spec AC） |

## 链接 L0→L1

| L0 | L1 | 关系 | 解释/补充内容 |
|---|---|---|---|
| RQ-01 | RS-01 | 解释 | 把"合并成一段"落成相接/重叠/包含三条可测条件 |
| RQ-01 | RS-02 | 解释 | 把"按开始时间排序"落成输出有序契约；同时约束既有判定不得改变 |

## 链接 L1→L2

| L1 | L2 | 关系 | 来源/回写记录 |
|---|---|---|---|
| RS-01 | DS-01 | 解释 | 合并算法落在 core 内，复用 C-01 的 Interval |
| RS-02 | DS-02 | 补充 | 有序契约需要公开面导出，由 C-03 的调整导出 |

## 链接 L2→L3

| L2 | L3 | 类型 | 说明 |
|---|---|---|---|
| DS-01 | AC-01a | Happy Path | 相接合并 |
| DS-01 | AC-01b | 边界 | 空档断开 |
| DS-01 | AC-01c | 异常 | 空输入 |
| DS-02 | AC-02a | Happy Path | 有序输出 |
| DS-02 | REG-01 | Regression Invariant | 保护既有判定 |

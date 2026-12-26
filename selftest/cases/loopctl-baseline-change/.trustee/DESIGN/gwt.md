# ACCEPTANCE — 排班视图的区间合并

每条契约都必须能被外部观察到：给定输入区间集合，观察输出列表。判据里不出现内部调用与断言代码，
否则「改断言即通过」就会重新变成可能。

## AC-01a — 相接区间必须合并

- parent：DS-01
- 对应需求：RS-01
- 类型：Happy Path
- 维度：D-DOMAIN
- 证据钩子：`test_merge_touching`

- 端到端：E2E-01
Given 两个闭区间 [0,5] 与 [5,9]，端点 5 同时属于两者
When 对它们执行合并
Then 输出只有一个区间，起点 0、终点 9；输出长度等于 1

## AC-01b — 空档必须断开

- parent：DS-01
- 对应需求：RS-01
- 类型：边界
- 维度：D-DOMAIN
- 证据钩子：`test_merge_gap_stays_split`

Given 两个闭区间 [0,5] 与 [6,9]，两者之间隔着 1 个单位
When 对它们执行合并
Then 输出是两个区间，起点依次为 0 与 6，且都保持原样未被扩展

## AC-01c — 空输入不得报错

- parent：DS-01
- 对应需求：RS-01
- 类型：异常
- 维度：D-DOMAIN
- 证据钩子：`test_merge_empty`

Given 区间列表为空
When 执行合并
Then 输出为空列表，且不抛任何异常；stderr 无输出

## AC-02a — 乱序输入必须产出升序结果

- parent：DS-02
- 对应需求：RS-02
- 类型：Happy Path
- 维度：D-DOMAIN
- 证据钩子：`test_merge_unsorted_input`

Given 乱序输入 [10,12]、[0,3]、[5,6]，三者互不相接
When 执行合并
Then 输出三个区间的起点序列恰为 0、5、10，逐项相等

## REG-01 — 既有判定行为不得改变

- parent：DS-02
- 对应需求：RS-02
- 类型：Regression Invariant
- 维度：D-DOMAIN
- 变更项：C-03
- 保护的老行为：`contains` 与 `overlaps` 的闭区间判定语义、以及包公开面原有三项导出
- 证据强度要求：auto
- 证据钩子：`test_contains_inclusive_bounds`、`test_overlaps_touching_endpoints_count`、`test_interval_rejects_inverted_bounds`
- 基线变更：tests.test_core.TestInterval.test_overlaps_touching_endpoints_count — 业主在 BLOCKED 选择题里确认『免单优先于封顶』，相接判定的旧期望按 RS-02 回写为新规则，见决策记录

Given 基线快照中的三条判定用例（见 baseline_tests.txt）
When 公开面新增合并入口后重跑全量测试
Then 三条用例仍然全部通过，一条都不允许消失或被跳过

---

## 失败样例（这些写法不算通过）

| 不算通过的写法 | 为什么不算 |
|---|---|
| 输出 [0,9] 但把 [6,9] 也合了 | 闭区间相隔 1 个单位仍是空档，合并即错 |
| 空输入返回 None | 调用方拿到 None 会立刻在 len() 上崩 |
| 乱序输入按原顺序返回 | 有序契约未实现，只是恰好没报错 |
| 基线三条用例被删掉/改名后「全绿」 | 消失的用例不算通过，属回归 |
| 把 REG-01 的证据标成 self | 自己声明自己没坏，不构成证据 |

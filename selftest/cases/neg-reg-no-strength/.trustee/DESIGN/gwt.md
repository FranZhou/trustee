# ACCEPTANCE — Regression Invariant 缺项样例

## AC-01a — 相接区间必须合并

- parent：DS-01
- 对应需求：RS-01
- 类型：Happy Path
- 维度：D-DOMAIN
- 证据钩子：`test_merge_touching`

Given 闭区间 [0,5] 与 [5,9]
When 执行合并
Then 输出一个区间 [0,9]

## REG-01 — 既有判定行为不得改变

- parent：DS-02
- 对应需求：RS-02
- 类型：Regression Invariant
- 维度：D-DOMAIN
- 证据钩子：`test_contains_inclusive_bounds`

Given 基线三条判定用例
When 公开面扩展后重跑
Then 三条用例仍然通过

---

## 失败样例（这些写法不算通过）

| 不算通过的写法 | 为什么不算 |
|---|---|
| 基线用例被删掉后「全绿」 | 消失的用例不算通过 |

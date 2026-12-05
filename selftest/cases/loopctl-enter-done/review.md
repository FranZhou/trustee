# REVIEW — 排班区间合并

- 审查者：独立 Reviewer（未参与实现，只看产物与 diff）
- 审查时间：2026-12-04T21:40:00+08:00

## 审查输入

- 看了：`raw.md` 原文、`spec.md` 的 RS-01/RS-02、`gwt.md` 的 AC-01..AC-04、`src/schedule.py` 的 diff（38 行）
- 没看：作者的实现推理、`evidence.md` 的自评、上一轮 review 结论

## 需求侧发现

- spec 没写的需求：0 条
- 理由：对着 `raw.md` 逐条核过交付物，三段原话都有对应行为，没有额外要求

## 发现

### [P1-1] 相等端点被判为不相接
- 文件：src/schedule.py:41
- 事实：`if a.end < b.start` 把 start == end 判成不相接，而 RS-01 要求首尾相接也合并成一段。

### [P2-1] 循环内重复排序
- 文件：src/schedule.py:55
- 事实：每轮都重新排序一次；输入已在入口排好，这里只是把复杂度抬到 O(n² log n)。

## 处置

| 发现 | 处置 | 依据 |
|---|---|---|
| P1-1 | 已改 | `src/schedule.py:41` 改为 `<=`，`tests/test_merge.py:19` 覆盖 [0,5]+[5,9] |
| P2-1 | 关掉：该行只在 `_normalize()` 里，被测用例直接构造数据时才会走到，主路径不经过 | `src/schedule.py:55` 的调用点仅 `tests/test_merge.py:26` |

## 裁决

- 结论：APPROVED
- P0：0 · P1：1 · P2：1

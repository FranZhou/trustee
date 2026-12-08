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

## 通用质量维度

| 维度 | 结论 | 依据 |
|---|---|---|
| 并发与时序 | OK(tool: test_overlaps_touching_endpoints_count) | `src/schedule.py` 是被调用方传入区间的纯函数，不持有状态，也没有回调 |
| 资源生命周期 | OK(code: src/schedule.py:8) | 全文件无句柄、连接、缓存；`_normalize()` 只分配局部列表 |
| 错误处理 | OK(code: src/schedule.py:22) | `src/schedule.py:22` 对空输入与单区间有显式分支，不依赖异常兜底 |
| 数据与状态边界 | 见 P1-1 | `src/schedule.py:41` 的相等端点就是边界判定写错 |
| 安全 | N/A：纯内存区间计算，没有外部输入解析与权限判定 | — |
| 性能 | 见 P2-1 | `src/schedule.py:55` 的循环内重复排序 |
| 可维护性 | OK(code: src/schedule.py:60) | 三个函数各一件事，没有重复逻辑或调试残留 |

## 处置

| 发现 | 处置 | 依据 |
|---|---|---|
| P1-1 | 已改 | `src/schedule.py:41` 改为 `<=`，`tests/test_merge.py:19` 覆盖 [0,5]+[5,9] |
| P2-1 | 关掉：该行只在 `_normalize()` 里，被测用例直接构造数据时才会走到，主路径不经过 | `src/schedule.py:55` 的调用点仅 `tests/test_merge.py:26` |

## 裁决

- 结论：APPROVED
- P0：0 · P1：1 · P2：1

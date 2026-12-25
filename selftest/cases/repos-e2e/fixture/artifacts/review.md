# REVIEW — 排班区间合并与多端展示

- 审查者：独立 Reviewer（未参与实现，只看产物与 diff）
- 独立性：独立 — 载体：夹具-新上下文
- 审查时间：2026-12-18T00:10:00+08:00

## 审查输入

- 看了：`raw.md` 原文、`spec.md` 的 RS-01/RS-02、`gwt.md` 的 AC-01a/AC-01b/AC-01c/AC-02a/AC-02b/AC-02c/REG-01/REG-02、`server/src/intervals/core.py` 与 `server/src/intervals/__init__.py` 的 diff、`server/tests/test_merge.py`、`app/src/render.py` 的 diff、`app/tests/test_render.py`
- 没看：作者的实现推理、`evidence.md` 的自评、上一轮 review 结论

## 需求侧发现

- spec 没写的需求：0 条
- 理由：对着 `raw.md` 逐条核过交付物，合并、断开、排序、App 渲染、不合并不同人五处原话都有对应行为，没有额外要求

## 发现

无

实现与契约一致，未发现需要处置的 P0/P1。

## 通用质量维度

| 维度 | 结论 | 依据 |
|---|---|---|
| 并发与时序 | OK(code: server/src/intervals/core.py:22) | `merge_intervals` 是只读入参的纯函数，不持有共享状态，也没有回调 |
| 资源生命周期 | OK(code: server/src/intervals/core.py:27) | 全文件无句柄、连接、缓存；只分配局部列表 |
| 错误处理 | OK(code: server/src/intervals/core.py:10) | 非法区间由 `Interval.__post_init__` 抛 `ValueError`，合并函数不吞异常 |
| 数据与状态边界 | OK(tool: test_merge_empty) | 空输入返回 `[]`，闭区间端点按 `<=` 合并，见 `server/tests/test_merge.py` |
| 安全 | N/A：纯内存区间计算与文本渲染，没有外部输入解析与权限判定 | — |
| 性能 | OK(code: server/src/intervals/core.py:29) | 只排序一次并单次扫描，复杂度 O(n log n)；渲染为单次遍历 O(n) |
| 可维护性 | OK(code: app/src/render.py:16) | 渲染入口复用 format_span，函数单一职责，无重复逻辑或调试残留 |
| 测试有效性 | OK(tool: test_render_contract) | 消费侧契约测试只依赖 start/end 字段，不引入 server 内部实现，见 `app/tests/test_render.py` |

## 缺陷类型覆盖

| 类型 | 本次核查点 | 结论 |
|---|---|---|
| 赋值与初始化 | 区间对象构造时的字段初值 | 覆盖：`server/src/intervals/core.py:5` 的 `Interval` 两端都在构造时赋值，无默认空值路径 |
| 检查与条件 | 端点比较与空输入分支 | 覆盖：`server/src/intervals/core.py:27` 对空输入直接返回，`:33` 用 `<=` 合并相接端点 |
| 接口 | `merge_intervals(items)` 的入参出参契约与两仓导出 | 覆盖：`server/src/intervals/__init__.py:4` 与 `app/src/render.py:3` 导出新符号，既有导出不变 |
| 时序与串行化 | 并发调用与共享状态 | N/A：两个入口都是纯函数，区间由调用方传入，函数内不持有跨调用状态 |
| 算法与数据结构 | 排序与合并的复杂度 | 覆盖：`server/src/intervals/core.py:29` 排序一次后线性扫描，无循环内重复排序 |
| 功能 | 与 RS-01/RS-02 的一致性 | 覆盖：`server/tests/test_merge.py` 的 test_merge_touching / test_merge_nested 与 `app/tests/test_render.py` 的 test_render_schedule 通过 |
| 构建 / 打包 / 合并 | 依赖与锁文件 | N/A：两仓只改源码与测试，没有依赖变更或冲突残留 |
| 文档 | 函数行为变更处的说明 | 覆盖：`server/src/intervals/core.py:23` 与 `app/src/render.py:12` 的 docstring 写明闭区间相接语义与空列表行为 |

## 外部输入

- 已有同名实现：无。`grep -rn "merge" server/` 只命中本次新增的 merge_intervals；`grep -rn "render_schedule" app/` 只命中本次新增实现与测试。
- 测试缺口：无。新增 10 条用例覆盖 AC-01a/AC-01b/AC-01c/AC-02a/AC-02b/AC-02c 与 REG-01/REG-02。
- 返工热点：无。本轮无返工记录。
- 申报偏差：无。改动文件与 evidence 改动边界表一致。
- 结构原语分散：无。合并只由 `merge_intervals` 一处实现，渲染只由 `render_schedule` 一处实现。
- 本轮约束：无额外约束。

## 处置

| 发现 | 处置 | 依据 |
|---|---|---|
| 无 | — | 本轮无 P0/P1 发现 |

## 裁决

- 结论：APPROVED
- P0：0 · P1：0 · P2：0

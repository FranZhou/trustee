# BACKCHECK — 拿原文回看交付物

- 独立性：独立 — 载体：夹具-新上下文

> 只看 raw.md 与能跑的交付物，不看 spec.md：对着自己的解释回看，只会看出解释自洽。

## RQ-01 — 同一人的重叠或首尾相接班次合并成一段并按开始时间展示

- 原文锚点：同一人的重叠或首尾相接班次应该合并成一段显示
- 现在成立吗：成立
- 验证方式：`python3 -m unittest discover -v`（server 9 条 + app 5 条全绿；[0,5] 与 [5,9] 输出 [0,9]；[0,5] 与 [6,9] 保持两段；有序区间 [0,3]、[5,9] 渲染为 "0-3、5-9"；见 `server/tests/test_merge.py`、`app/tests/test_render.py`）
- 缺口：无
- 回写：无

## 流程回放

| 流程 | 走通了吗 | 依据（逐步落点，或断在第几步） |
|---|---|---|
| TF-01 | 走通 | 起点：`server/src/intervals/core.py:22` 读到原始班次列表 → 中段：`merge_intervals` 单次扫描合并并按 start 排序，test_merge_touching 通过 → 终点：`app/src/render.py:11` 的 render_schedule 渲染成展示文本，test_render_contract 通过 → 中断：空列表在 server 返回 [] 并在 app 渲染为空串，test_merge_empty 与 test_render_empty 通过 |

## 假设核对

| 枝干 | 原假设 | 核对结论 | 依据 |
|---|---|---|---|
| BR-05 | 空列表渲染为空字符串而不是报错或 None | 确认 | 实跑 test_render_empty，render_schedule([]) 返回 ""；列表页按空串渲染不会崩 |

## 回看结论
- 目标复核：成立 — 见 RQ-01 的验证方式与证据记录

- 新增需求：无
- 未承接：无
- 第一次试用会先抱怨：间隔正好 1 个单位的两个班次不合并，看起来像漏了 —— 这是闭区间语义的必然结果，已在 AC-01b 用断言锁住，并写进 spec 的歧义狩猎记录

# REVIEW — 合法样例

- 审查者：独立 Reviewer
- 审查时间：2026-12-04T22:10:00+08:00

## 审查输入

- 看了：`raw.md` 原文、`spec.md` 的 RS-01、`src/a.py` 的 diff（12 行）
- 没看：作者推理与 evidence 自评

## 需求侧发现

- spec 没写的需求：2 条

## 发现

### [P1-1] 空输入未处理
- 文件：src/a.py:18
- 事实：`segments[0]` 直接取值，空列表会抛 IndexError。

## 处置

| 发现 | 处置 | 依据 |
|---|---|---|
| P1-1 | 已改 | `src/a.py:19` 增加空列表提前返回，`tests/test_a.py:7` 覆盖 |

## 裁决

- 结论：NEEDS CHANGES
- P0：0 · P1：1 · P2：0

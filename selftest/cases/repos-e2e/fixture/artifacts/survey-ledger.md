# SURVEY LEDGER — 排班视图的区间合并

> SURVEY 阶段第二份产物：现状勘察的候选账本（示例夹具）。

## 检索记录

| Q | 假设 | 检索方式 | 原始输出 | 命中数 | 覆盖类别 |
|---|---|---|---|---|---|
| Q-01 | 检查是否存在与「符号实现」相关的现状实现 | `grep -rn "needle" .` | `evidence/q-01.txt` | 0 | 符号实现 |
| Q-02 | 检查是否存在与「契约实现」相关的现状实现 | `grep -rn "needle" .` | `evidence/q-02.txt` | 0 | 契约实现 |
| Q-03 | 检查是否存在与「扩展/混入」相关的现状实现 | `grep -rn "needle" .` | `evidence/q-03.txt` | 0 | 扩展/混入 |
| Q-04 | 检查是否存在与「状态传播」相关的现状实现 | `grep -rn "needle" .` | `evidence/q-04.txt` | 0 | 状态传播 |
| Q-05 | 检查是否存在与「隐式通知」相关的现状实现 | `grep -rn "needle" .` | `evidence/q-05.txt` | 0 | 隐式通知 |
| Q-06 | 检查是否存在与「持久化」相关的现状实现 | `grep -rn "needle" .` | `evidence/q-06.txt` | 0 | 持久化 |
| Q-07 | 检查是否存在与「构建边界」相关的现状实现 | `grep -rn "needle" .` | `evidence/q-07.txt` | 0 | 构建边界 |
| Q-08 | 检查是否存在与「现有测试」相关的现状实现 | `grep -rn "needle" .` | `evidence/q-08.txt` | 0 | 现有测试 |
| Q-09 | 检查是否存在与「配置与开关」相关的现状实现 | `grep -rn "needle" .` | `evidence/q-09.txt` | 0 | 配置与开关 |
| Q-10 | 检查是否存在与「跨进程契约与序列化」相关的现状实现 | `grep -rn "needle" .` | `evidence/q-10.txt` | 0 | 跨进程契约与序列化 |
| Q-11 | 检查是否存在与「任务与调度」相关的现状实现 | `grep -rn "needle" .` | `evidence/q-11.txt` | 0 | 任务与调度 |
| Q-12 | 检查是否存在与「权限与安全边界」相关的现状实现 | `grep -rn "needle" .` | `evidence/q-12.txt` | 0 | 权限与安全边界 |
| Q-13 | 检查是否存在与「可观测性与运维资产」相关的现状实现 | `grep -rn "needle" .` | `evidence/q-13.txt` | 0 | 可观测性与运维资产 |

## 候选命中

| H | 位置 | 来源 | 处置 | 依据/落点 |
|---|---|---|---|---|
| H-01 | `server/src/intervals/core.py:5` | Q-01 | 改 | C-01 |
| H-02 | `server/src/intervals/__init__.py:1` | Q-01 | 改 | C-02 |
| H-03 | `server/src/intervals/__init__.py:4` | Q-01 | 改 | C-03 |
| H-04 | `app/src/render.py:1` | Q-01 | 改 | C-04 |
| H-05 | `app/src/render.py:1` | Q-01 | 改 | C-05 |

## 行为证据

| C | 锚点 | 说明 |
|---|---|---|
| C-01 | test_overlaps_touching_endpoints_count | 基线日志中的用例，固定该变更项涉及的现状行为 |
| C-02 | test_contains_inclusive_bounds | 基线日志中的用例，固定该变更项涉及的现状行为 |
| C-03 | test_overlaps_touching_endpoints_count | 基线日志中的用例，固定该变更项涉及的现状行为 |
| C-04 | test_format_span | 基线日志中的用例，固定该变更项涉及的现状行为 |
| C-05 | test_format_span | 基线日志中的用例，固定该变更项涉及的现状行为 |

## 独立挑战

- 挑战者：新上下文子代理（独立上下文，未参与主勘察）
- 独立性：独立 — 载体：夹具-新上下文
- 挑战方式：抽查 Q-01 原始输出并重跑 `grep -rn "needle" .`；换关键词重查 `find . -name '*interval*'`
- 抽查条目：Q-01、H-01、C-01
- 结论：抽查一致，原始输出与命中数对得上，未发现遗漏
- 新增项反证：C-02（换词 `grep -rniE "alias|legacy"` 与入口反查，未发现现成实现，维持新增）；C-04（换词 `grep -rniE "alias|legacy"` 与入口反查，未发现现成实现，维持新增）
- 缺口与回写：无 — 抽查 3 条与重查 2 条均未发现缺口

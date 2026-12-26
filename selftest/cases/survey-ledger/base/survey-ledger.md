# SURVEY LEDGER — 账本用例

## 检索记录

| Q | 假设 | 检索方式 | 原始输出 | 命中数 | 覆盖类别 |
|---|---|---|---|---|---|
| Q-01 | 检索「符号实现」相关现状 | `grep -rn "run\|App" src/` | `evidence/q-01.txt` | 2 | 符号实现 |
| Q-02 | 检索「契约实现」相关现状 | LSP 调用链查询 `App` 的引用 | `evidence/q-02.txt` | 2 | 契约实现 |
| Q-03 | 检索「扩展/混入」相关现状 | `grep -rn "run\|App" src/` | `evidence/q-03.txt` | 0 | 扩展/混入 |
| Q-04 | 检索「状态传播」相关现状 | `grep -rn "run\|App" src/` | `evidence/q-04.txt` | 0 | 状态传播 |
| Q-05 | 检索「隐式通知」相关现状 | `grep -rn "run\|App" src/` | `evidence/q-05.txt` | 0 | 隐式通知 |
| Q-06 | 检索「持久化」相关现状 | `grep -rn "run\|App" src/` | `evidence/q-06.txt` | 0 | 持久化 |
| Q-07 | 检索「构建边界」相关现状 | `grep -rn "run\|App" src/` | `evidence/q-07.txt` | 0 | 构建边界 |
| Q-08 | 检索「现有测试」相关现状 | `grep -rn "run\|App" src/` | `evidence/q-08.txt` | 0 | 现有测试 |
| Q-09 | 检索「配置与开关」相关现状 | `grep -rn "run\|App" src/` | `evidence/q-09.txt` | 0 | 配置与开关 |
| Q-10 | 检索「跨进程契约与序列化」相关现状 | `grep -rn "run\|App" src/` | `evidence/q-10.txt` | 0 | 跨进程契约与序列化 |
| Q-11 | 检索「任务与调度」相关现状 | `grep -rn "run\|App" src/` | `evidence/q-11.txt` | 0 | 任务与调度 |
| Q-12 | 检索「权限与安全边界」相关现状 | `grep -rn "run\|App" src/` | `evidence/q-12.txt` | 0 | 权限与安全边界 |
| Q-13 | 检索「可观测性与运维资产」相关现状 | `grep -rn "run\|App" src/` | `evidence/q-13.txt` | 0 | 可观测性与运维资产 |

## 候选命中

| H | 位置 | 来源 | 处置 | 依据/落点 |
|---|---|---|---|---|
| H-01 | `src/app.py:1` | Q-01 | 改 | C-01 |
| H-02 | `src/app.py:2` | Q-02 | 改 | C-02 |
| H-03 | `src/app.py:1` 调用方 | Q-01 | 回归点 | REG-01 |
| H-04 | `src/app.py:8` | Q-01 | 无关 | `src/app.py:8` 与本次目标无关，保留现状 |
| H-05 | `src/app.py:2` 边界 | Q-02 | 回归点 | C-02 |

## 行为证据

| C | 锚点 | 说明 |
|---|---|---|
| C-01 | test_alpha | 基线 PASS 用例锁定既有入口行为 |
| C-02 | `evidence/probe-c02.txt` | 落盘探针输出固定边界行为 |

## 独立挑战

- 挑战者：新上下文子代理（独立上下文，未参与主勘察）
- 独立性：独立 — 载体：夹具-新上下文
- 挑战方式：抽查 Q-01 原始输出并重跑 `grep -n "def run" src/app.py`；抽查探针 `evidence/probe-c02.txt`
- 抽查条目：Q-01、H-02、C-01、REG-01
- 结论：抽查一致，命中数与原始输出行数对得上
- 新增项反证：无（本轮无新增项）
- 缺口与回写：无 — 抽查 4 条与重查 1 条均未发现缺口

# EVIDENCE — 排班区间合并与多端展示

- 关联规格：spec.md（G1 通过）
- 验证者：独立 Verifier（新上下文，不看实现过程）
- 独立性：独立 — 载体：夹具-新上下文
- 验证环境：python3 / unittest
- 生成时间：2026-12-18T00:00+08:00

## 逐条验收证据

| 需求 ID | Acceptance Criteria 摘要 | 证据 | 结果 | 可复现命令 |
|---|---|---|---|---|
| RS-01 | 相接与重叠合并为一段并输出有序区间 | test_merge_touching / test_merge_nested / test_merge_unsorted_input 通过（current_tests.server.txt） | PASS | `python3 -m unittest tests.test_merge` |
| RS-01 | 空档保持断开 | test_merge_gap_stays_split 通过（current_tests.server.txt） | PASS | `python3 -m unittest tests.test_merge` |
| RS-01 | 空输入返回空结果而不报错 | test_merge_empty 通过（current_tests.server.txt） | PASS | `python3 -m unittest tests.test_merge` |
| RS-02 | 有序区间按列表顺序渲染为一行展示文本 | test_render_schedule / test_render_contract 通过（current_tests.app.txt） | PASS | `python3 -m unittest tests.test_render` |
| RS-02 | 空列表渲染为空字符串 | test_render_empty 通过（current_tests.app.txt） | PASS | `python3 -m unittest tests.test_render` |
| RS-02 | 既有包含/重叠判定与格式化行为不变 | test_core.py 三条与 test_format_span 通过（见两仓 current 日志） | PASS | `python3 -m unittest discover -v` |

## 失败样例验证

- 样例 1：[0,5] 与 [6,9] 相隔 1 个单位 → 期望保持两段，实际两段（按预期）
- 样例 2：空输入 → 期望空列表且不抛错，实际 []（按预期）
- 样例 3：空列表渲染 → 期望空字符串，实际 ""（按预期）

## 必要检查

- [x] build@server：PASS（build.server.txt）
- [x] build@app：PASS（build.app.txt）
- [x] test：14 passed, 0 failed（server 9 条 + app 5 条）
- [x] lint/format@server：不适用（样例未接 lint）
- [x] lint/format@app：不适用（样例未接 lint）

## 改动边界

| 切片 | 源码 | 工程与锁文件 | 生成物 | 本片自检 |
|---|---|---|---|---|
| DS-01 | `server/src/intervals/core.py`、`server/src/intervals/__init__.py`、`server/tests/test_merge.py` | 无 | 无 | build compileall PASS；test 9/9 |
| DS-02 | `app/src/render.py`、`app/tests/test_render.py` | 无 | 无 | build compileall PASS；test 5/5 |

- 越界：无
- 夹带：无（未触碰受保护边界：无密钥、无生产配置、无 CI 改动）

## 残余风险

- 跨天、跨周等日历规则不在本 feature 范围（见 spec 非目标），未做端到端验证
- 渲染分隔符「、」为固定格式，多语言与样式适配留待后续轮次

## 门禁

- [x] `check_evidence.py` 通过
- [x] 每条验收有对应证据
- [x] 无 P0/P1 未解决
- [x] G3 放行：`loopctl.py gate VERIFY pass`

## Contract Edge 验证

| Contract Edge | 生产侧结果 | 消费侧结果 | 证据 | 结论 |
|---|---|---|---|---|
| CT-01 | PASS | PASS | 生产侧：server 测试 test_merge_touching / test_merge_unsorted_input 断言 start/end 字段与升序；消费侧：app 测试 test_render_contract 只用 start/end 字段渲染 | PASS |

## 端到端验收

| 端到端 | 用户可观察结果 | 结果 | 证据 |
|---|---|---|---|
| E2E-01 | 排班管理员打开排班列表看到同一人的连续在岗时段按开始时间排好并显示成一行文本 | PASS | server 9 条 + app 5 条测试全绿（current_tests.server.txt、current_tests.app.txt）与走查记录 |

## 回归裁决

- 结果：通过（受保护行为零回归，无新增失败）

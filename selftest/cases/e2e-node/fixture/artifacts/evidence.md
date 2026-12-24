# EVIDENCE — 排班区间合并

- 关联规格：spec.md（G1 通过）
- 验证者：独立 Verifier（新上下文，不看实现过程）
- 独立性：独立 — 载体：夹具-新上下文
- 验证环境：node --test（Node 18+ 内置测试运行器）
- 生成时间：2026-12-18T00:00+08:00

## 逐条验收证据

| 需求 ID | Acceptance Criteria 摘要 | 证据 | 结果 | 可复现命令 |
|---|---|---|---|---|
| RS-01 | 相接与重叠合并为一段 | merge touching intervals / merge nested 通过（current_tests.txt） | PASS | `node --test test/merge.test.js` |
| RS-01 | 空档保持断开 | merge gap stays split 通过（current_tests.txt） | PASS | `node --test test/merge.test.js` |
| RS-01 | 空输入返回空结果而不报错 | merge empty 通过（current_tests.txt） | PASS | `node --test test/merge.test.js` |
| RS-02 | 乱序输入输出按起点升序 | merge unsorted input 通过（current_tests.txt） | PASS | `node --test test/merge.test.js` |
| RS-02 | 起点相同的两段合并为一段 | merge same start 通过（current_tests.txt） | PASS | `node --test test/merge.test.js` |
| RS-02 | 既有包含/重叠判定行为不变 | core.test.js 三条通过（见 current_tests.txt） | PASS | `node --test test/core.test.js` |

## 失败样例验证

- 样例 1：[0,5] 与 [6,9] 相隔 1 个单位 → 期望保持两段，实际两段（按预期）
- 样例 2：空输入 → 期望空列表且不抛错，实际 []（按预期）
- 样例 3：`new Interval(10, 5)` → 期望抛 RangeError，实际抛错（按预期）

## 必要检查

- [x] build：PASS（`for f in src/*.js test/*.js; do node --check "$f" || exit 1; done`，见 build.txt）
- [x] test：9 passed, 0 failed（current_tests.txt，与基线 3 条相比无新增失败）
- [x] lint：未配置：本项目只用 Node 内置模块，没有 lint 配置
- [x] coverage：未配置：本项目以 node --test 逐条用例作验收证据，不测覆盖率

## 改动边界

| 切片 | 源码 | 工程与锁文件 | 生成物 | 本片自检 |
|---|---|---|---|---|
| DS-01 | `src/intervals.js` | 无 | 无 | build node --check PASS；test 9/9 |
| DS-02 | `src/intervals.js`、`test/merge.test.js` | 无 | 无 | build node --check PASS；test 9/9 |

- 越界：无
- 夹带：无（未触碰受保护边界：无密钥、无生产配置、无 CI 改动）

## 残余风险

- 跨天、跨周等日历规则不在本 feature 范围（见 spec 非目标），未做端到端验证
- 输入规模只有个位数区间，未压测大列表下的排序开销

## 门禁

- [x] `check_evidence.py` 通过
- [x] 每条验收有对应证据
- [x] 无 P0/P1 未解决
- [x] G3 放行：`loopctl.py gate VERIFY pass`

## Contract Edge 验证

- 无 Contract Edge：本轮没有需要验证的跨片 Contract Edge

## 端到端验收

| 端到端 | 用户可观察结果 | 结果 | 证据 |
|---|---|---|---|
| E2E-01 | 用户完成全部可观察结果 | PASS | 端到端测试输出摘录 |

## 回归裁决

- 结果：通过（受保护行为零回归，无新增失败）

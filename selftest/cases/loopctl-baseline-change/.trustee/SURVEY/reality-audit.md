# REALITY AUDIT — 排班视图的区间合并

## 基线快照

- 分支 / commit：main（无 git 仓库，快照为工作区文件树，见下方说明）
- 全量测试命令：`python3 -m unittest discover -v`（取自 AGENTS.md 的 test 槽位，与 test-log 槽位同源）
- 基线日志：baseline_tests.txt（3 个 case，取自 tests/test_core.py）
- 基线结果：3 passed, 0 failed（unittest 汇总为 `Ran 3 tests — OK`）
- 基线构建：PASS（`python3 -m compileall -q .`）
- 勘察时间：2026-12-02

## 勘察范围

- 本轮改动片：SL-01 → 目录 `src/` 与相关测试（夹具）；`本轮沿用` 只查接口面，`另一轮` / `不做` 不盘
- 排除：无（夹具）

## 现有能力地图

| 能力 | 代码叫法/别名 | 位置 | 现状语义 | 判定 |
|---|---|---|---|---|
| 现有能力（夹具） | existing / legacy | `src/intervals/core.py:5` | 现状实现与本次需求相关（夹具） | 可复用 |

## 需求现状盘查

| 需求 | 需求点 | 结论 | 依据 |
|---|---|---|---|
| RS-01 | 本次需求点（夹具） | 需开发 | C-01、C-02 |
| RS-02 | 本次需求点（夹具） | 需开发 | C-03 |

## C-01 — 区间表示与闭区间语义
- 账本依据：H-01



- parent：RS-01
- 对应设计单元：DS-01
- 需求侧：RS-01 相接算合并
- 现状侧：src/intervals/core.py:5 `Interval` dataclass，start/end 两端包含；`__post_init__` 拒绝 start > end
- 勘察证据：`grep -n "class Interval" src/intervals/core.py` 命中 1 处；3 条基线测试中 test_overlaps_touching_endpoints_count 明确断言 [0,5] 与 [5,9] 重叠
- 变更分类：复用
- 判定依据：闭区间语义已在类型与测试中固化，合并逻辑必须对齐它，不需要重新定义
- 现状语义：src/intervals/core.py:5 `Interval` dataclass，start/end 两端包含；`__post_in… → 经现有调用方触发 Interval → 产生现状侧描述的可观察行为与副作用（失败分支保持现状）
- 行为证据：`grep -n "class Interval" src/intervals/core.py` 命中 1 处；3 条基线测试中 test_overlaps_touching_en…；基线日志 baseline_tests.txt 逐 case 核对
- 意图判定：有意（依据：基线测试 test_core 锁定该行为，复用位语义吻合见上）
- 复用位置：src/intervals/core.py:5 — 语义吻合理由：同一份区间定义，避免合并层自造半开区间语义
- 搜索记录：不适用（复用项）
- Blast Radius：不适用（复用项不改符号）
- 回归契约：不适用（复用项不改既有符号）
- 回归验证：基线测试 test_overlaps_touching_endpoints_count 为 PASS

## C-02 — 区间合并能力缺失
- 账本依据：H-02



- parent：RS-01
- 对应设计单元：DS-01
- 需求侧：RS-01 重叠/相接合并、空档断开
- 现状侧：src/intervals/__init__.py 只导出 contains / overlaps，合并函数不存在（src/ 与 tests/ 内均无 merge 相关符号）
- 勘察证据：`grep -rn "merge" src/ tests/` 命中 0 处；`grep -rn "sort" src/` 命中 0 处；读 __init__.py 的 `__all__` 确认公开面只有三项
- 变更分类：新增
- 判定依据：代码库不存在任何合并或排序逻辑，确为新增能力
- 现状语义：src/intervals/__init__.py 只导出 contains / overlaps，合并函数不存在（src/ 与 tests… → 经现有调用方触发 现有入口 → 产生现状侧描述的可观察行为与副作用（失败分支保持现状）
- 行为证据：`grep -rn "merge" src/ tests/` 命中 0 处；`grep -rn "sort" src/` 命中 0 处；读 __init__.py 的 `__all…；基线日志 baseline_tests.txt 逐 case 核对
- 意图判定：缺失（搜索记录已确认不存在现成实现）
- 搜索记录：`grep -rn "merge|union|combine" src/ tests/` — 命中 0；`ls src/intervals/` 仅 `__init__.py` 与 `core.py`
- 复用位置：不适用（新增项）
- Blast Radius：不适用（新增项）
- 回归契约：不适用（新增不改既有行为）
- 回归验证：新测试 test_merge_touching / test_merge_nested / test_merge_gap_stays_split / test_merge_empty

## C-03 — 公开导出面
- 账本依据：H-03



- parent：RS-02
- 对应设计单元：DS-02
- 需求侧：RS-02 输出有序，且既有判定行为不变
- 现状侧：src/intervals/__init__.py:4 `__all__ = ["Interval", "contains", "overlaps"]`，公开面无合并入口
- 勘察证据：`grep -n "__all__" src/intervals/__init__.py` 命中 1 处；包内无其它模块
- 变更分类：调整
- 判定依据：需要在公开面增加一个导出项；既有三项必须原样保留，属既有接口面的扩展
- 现状语义：src/intervals/__init__.py:4 `__all__ = ["Interval", "contains", "overl… → 经现有调用方触发 __all__ = ["Interval", "contains", "overlaps"] → 产生现状侧描述的可观察行为与副作用（失败分支保持现状）
- 行为证据：`grep -n "__all__" src/intervals/__init__.py` 命中 1 处；包内无其它模块；基线日志 baseline_tests.txt 逐 case 核对
- 意图判定：有意（依据：基线测试 test_core 锁定该行为，取舍见 Blast Radius）
- 活跃性：活跃 — 当前入口仍在调用链上（见现状语义与 Blast Radius R1）
- 搜索记录：不适用（调整项）
- 复用位置：不适用（调整项）
- 回归契约：REG-01（既有导出项与行为不变）
- 回归验证：基线 3 条测试须仍 PASS（test_interval_rejects_inverted_bounds / test_contains_inclusive_bounds / test_overlaps_touching_endpoints_count）

### Blast Radius（调整项必填，六层逐层写）

- R1 直接调用方：0 处内部调用 — 依据：`grep -rn "from intervals import" .` 仅 tests/ 内自用 — 回归点：REG-01
- R2 协议/继承：无 — 依据：无 Protocol / ABC 定义 — 回归点：不需
- R3 状态/事件：无 — 依据：纯函数模块，无状态 — 回归点：不需
- R4 数据：无持久化 — 依据：包内无 IO 代码 — 回归点：不需
- R5 构建/接口：公开导出面新增一项 — 依据：src/intervals/__init__.py:4 — 回归点：REG-01
- R6 测试：tests/test_core.py 现有 3 条 — 依据：baseline_tests.txt — 回归点：基线测试须仍 PASS

---

## Regression Invariant 清单

| REG | 变更项 | 保护的老行为 | 证据钩子 | 证据强度要求 |
|---|---|---|---|---|
| REG-01 | C-03 | 既有 contains/overlaps 判定语义与导出不变 | test_contains_inclusive_bounds | auto |

## 改动后核对

- [ ] 全量测试命令与基线快照一致
- [ ] 全量测试结果：{__ passed, __ failed}，与基线对比无新增 FAIL
- [ ] 每个调整项的 Blast Radius 六层齐全，每层有依据
- [ ] Blast Radius 内所有"有"的点都有 REG 或既有测试引用
- [ ] 每个 REG 在 evidence.md 中有 auto/review 强度的证据
- [ ] `check_reality.py reality-audit.md gwt.md` 通过

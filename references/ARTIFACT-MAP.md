# 工件索引：阶段 × 层 × 门禁

> 表格由 `python3 scripts/paths.py --write-artifact-map` 生成，**不要手改**——
> `check_release.py` 会逐行比对，改了下一次自检就红。
> 判断依据在 `scripts/paths.py` 的三张表里：`STAGE_OF`（目录命名）、`LAYER_OF`（写入属性）、
> `GATE_OF`（门禁归属）。

## 为什么要这张表

层与阶段是多对多，不能靠同一套名字同时表达：

- `DESIGN` 一个阶段产两层工件——`workorders.md`(L2) 与 `gwt.md`(L3)
- `CHARTER` 是横切契约，不属于 L0–L4 任何一层
- `SURVEY` 产出的是与 L0 并列的第二只读锚（AS-IS 事实），不在五层之内
- 返工不是阶段：`rework <目标>` 只是重新进入已有阶段，不产新工件、不建新目录

因此目录只按**阶段**命名（与 `loopctl.py` 的状态名逐字一致，检索零映射成本），
层的归属作为**工件属性**收录在本表。ID 前缀、追溯矩阵、`check_granularity.py`
的层位错配判定都以层为轴——它们查这张表，不查目录名。

## 总表

<!-- table:begin 由 paths.py --write-artifact-map 生成 -->
| 阶段 | 工件 | 层 | 门禁 |
|---|---|---|---|
| CHARTER | `change-log.md` | L0 | `toolchain-probe.py` |
|  | `charter.md` | 横切 |  |
|  | `constraints.md` | 横切 |  |
|  | `intake.md` | L0 |  |
|  | `raw.md` | L0 |  |
| SPEC | `convergence-spec.md` | L1 | `check_spec.py` + `check_granularity.py` + `check_l0.py` |
|  | `human-cards.md` | 人轨 |  |
|  | `requirements-checklist.md` | L1 |  |
|  | `spec.md` | L1 |  |
|  | `traceability.md` | L1→L4 |  |
| SURVEY | `baseline_tests.txt` | AS-IS | `check_reality.py` + `verify_evidence.py` |
|  | `reality-audit.md` | AS-IS |  |
| DESIGN | `gwt.md` | L3 | `check_units.py` + `check_granularity.py` |
|  | `workorders.md` | L2 |  |
| IMPLEMENT | `diff-audit.md` | L4 | `replay_gate.py` |
| VERIFY | `backcheck.md` | L0 | `check_evidence.py` + `rollup_coverage.py` + `check_convergence.py` + `check_backcheck.py` + `replay_gate.py` |
|  | `convergence.md` | L4 |  |
|  | `current_tests.txt` | AS-IS |  |
|  | `evidence.md` | L4 |  |
|  | `review.md` | L4 |  |

<!-- table:end -->

## 布局代际与回退顺序

| 代 | 布局 | 现状 |
|---|---|---|
| v3 | `.trustee/<阶段>/<工件>`，含 `.trustee/state.json` | 当前代，写入只认这里 |
| v2 | `.trustee/L0..L4/<工件>`，状态在 `.ai-workflow/` | 已发布过，读取继续回退、可搬迁 |
| v1 | 工件全部堆在项目根 | 最早期，读取继续回退、可搬迁 |

读取顺序固定为 v3 → v2 → v1（`paths.resolve()`），因此"新布局优先"是确定的：
不会因为旧位置存在一份副本，就静默改变 loop 的输入。
搬迁用 `python3 scripts/migrate_layout.py --dry-run` 先看，再去掉 `--dry-run` 执行。

# 工件索引：读者 → 层 → 阶段

<!-- 读者：机器 / 维护者；生成器：python3 scripts/paths.py --write-artifact-map；不要手改 -->

> **读者：机器 + 维护者**（脚本按它核对，人只在查「这份文件谁读、归哪道门禁」时翻）。表格由 `python3 scripts/paths.py --write-artifact-map` 生成，**不要手改**——
> `check_release.py` 会逐行比对，改了下一次自检就红。
> 判断依据在 `scripts/paths.py` 的表里：`STAGE_OF`（目录命名）、`LAYER_OF`（写入属性）、
> `READER_OF`（读者）、`GATE_OF` + `STATE_GATE_EXTRA`（门禁归属）。
>
> 排序即主序：**读者**决定要不要打开，**层**决定出问题回到哪一层改，**阶段**只决定它落在哪个目录。
> 项目里同一份数据投影成 `.trustee/README.md` 的工件表（`loopctl.py view` 渲染），两处同源。

## 为什么要这张表

层与阶段是多对多，不能靠同一套名字同时表达：

- `DESIGN` 一个阶段产两层工件——`workorders.md`(L2) 与 `gwt.md`(L3)
- `CHARTER` 是横切契约，不属于 L0–L4 任何一层
- `SURVEY` 产出的是与 L0 并列的第二只读锚（AS-IS 事实），不在五层之内
- 返工不是阶段：`rework <目标>` 只是重新进入已有阶段，不产新工件、不建新目录

因此目录按 **`层/阶段/`** 命名（v4 起）：第一级是 `LAYER_OF`（层，同时回答「回哪一层改」），
第二级是阶段名（与 `loopctl.py` 的状态名逐字一致，检索零映射成本）。层的归属既写在目录上，
也作为**工件属性**收录在本表。ID 前缀、追溯矩阵、`check_granularity.py`
的层位错配判定都以层为轴——它们查这张表与 `LAYER_OF`，不凭文件名猜。

## 总表

<!-- table:begin 由 paths.py --write-artifact-map 生成 -->
| 读者 | 层 | 阶段 | 工件 | 位置 | 阶段门禁 |
|---|---|---|---|---|---|
| human | 横切 | 全阶段 | `README.md` | `.trustee/` | — |
| machine | L0 | CHARTER | `change-log.md` | `.trustee/L0/CHARTER/` | `toolchain-probe.py` + `check_sources.py` + `check_l0_anchor（原文指纹）` |
| machine | L0 | CHARTER | `impact.md` | `.trustee/L0/CHARTER/` | `toolchain-probe.py` + `check_sources.py` + `check_l0_anchor（原文指纹）` |
| machine | L0 | CHARTER | `intake.md` | `.trustee/L0/CHARTER/` | `toolchain-probe.py` + `check_sources.py` + `check_l0_anchor（原文指纹）` |
| machine | L0 | CHARTER | `raw.md` | `.trustee/L0/CHARTER/` | `toolchain-probe.py` + `check_sources.py` + `check_l0_anchor（原文指纹）` |
| machine | L0 | VERIFY | `backcheck.md` | `.trustee/L0/VERIFY/` | `check_evidence.py` + `check_review.py` + `rollup_coverage.py` + `check_convergence.py` + `check_backcheck.py` + `check_survey.py` + `replay_gate.py` + `verify_evidence.py` |
| machine | L1 | SPEC | `spec.md` | `.trustee/L1/SPEC/` | `check_spec.py` + `check_granularity.py` + `check_l0.py` + `check_l0_anchor（原文指纹）` |
| machine | L1 | SPEC | `traceability.md` | `.trustee/L1/SPEC/` | `check_spec.py` + `check_granularity.py` + `check_l0.py` + `check_l0_anchor（原文指纹）` |
| machine | AS-IS | SURVEY | `baseline_tests.txt` | `.trustee/AS-IS/SURVEY/` | `check_reality.py` + `check_survey.py` + `verify_evidence.py` |
| machine | AS-IS | SURVEY | `build-baseline.txt` | `.trustee/AS-IS/SURVEY/` | `check_reality.py` + `check_survey.py` + `verify_evidence.py` |
| machine | AS-IS | SURVEY | `lint-baseline.txt` | `.trustee/AS-IS/SURVEY/` | `check_reality.py` + `check_survey.py` + `verify_evidence.py` |
| machine | AS-IS | SURVEY | `reality-audit.md` | `.trustee/AS-IS/SURVEY/` | `check_reality.py` + `check_survey.py` + `verify_evidence.py` |
| machine | AS-IS | SURVEY | `survey-ledger.md` | `.trustee/AS-IS/SURVEY/` | `check_reality.py` + `check_survey.py` + `verify_evidence.py` |
| machine | AS-IS | VERIFY | `current_tests.txt` | `.trustee/AS-IS/VERIFY/` | `check_evidence.py` + `check_review.py` + `rollup_coverage.py` + `check_convergence.py` + `check_backcheck.py` + `check_survey.py` + `replay_gate.py` + `verify_evidence.py` |
| machine | L2 | DESIGN | `workorders.md` | `.trustee/L2/DESIGN/` | `check_units.py` + `check_granularity.py` |
| machine | L3 | DESIGN | `gwt.md` | `.trustee/L3/DESIGN/` | `check_units.py` + `check_granularity.py` |
| machine | L4 | VERIFY | `build.txt` | `.trustee/L4/VERIFY/` | `check_evidence.py` + `check_review.py` + `rollup_coverage.py` + `check_convergence.py` + `check_backcheck.py` + `check_survey.py` + `replay_gate.py` + `verify_evidence.py` |
| machine | L4 | VERIFY | `changed.txt` | `.trustee/L4/VERIFY/` | `check_evidence.py` + `check_review.py` + `rollup_coverage.py` + `check_convergence.py` + `check_backcheck.py` + `check_survey.py` + `replay_gate.py` + `verify_evidence.py` |
| machine | L4 | VERIFY | `convergence.md` | `.trustee/L4/VERIFY/` | `check_evidence.py` + `check_review.py` + `rollup_coverage.py` + `check_convergence.py` + `check_backcheck.py` + `check_survey.py` + `replay_gate.py` + `verify_evidence.py` |
| machine | L4 | VERIFY | `evidence.md` | `.trustee/L4/VERIFY/` | `check_evidence.py` + `check_review.py` + `rollup_coverage.py` + `check_convergence.py` + `check_backcheck.py` + `check_survey.py` + `replay_gate.py` + `verify_evidence.py` |
| machine | L4 | VERIFY | `lint.txt` | `.trustee/L4/VERIFY/` | `check_evidence.py` + `check_review.py` + `rollup_coverage.py` + `check_convergence.py` + `check_backcheck.py` + `check_survey.py` + `replay_gate.py` + `verify_evidence.py` |
| machine | L4 | VERIFY | `review-input.md` | `.trustee/L4/VERIFY/` | `check_evidence.py` + `check_review.py` + `rollup_coverage.py` + `check_convergence.py` + `check_backcheck.py` + `check_survey.py` + `replay_gate.py` + `verify_evidence.py` |
| machine | L4 | VERIFY | `review.md` | `.trustee/L4/VERIFY/` | `check_evidence.py` + `check_review.py` + `rollup_coverage.py` + `check_convergence.py` + `check_backcheck.py` + `check_survey.py` + `replay_gate.py` + `verify_evidence.py` |
| machine | L4 | DONE | `acceptance.md` | `.trustee/L4/DONE/` | `check_acceptance.py` |
| machine | 横切 | CHARTER | `commands.md` | `.trustee/crosscut/CHARTER/` | `toolchain-probe.py` + `check_sources.py` + `check_l0_anchor（原文指纹）` |
| machine | 横切 | CHARTER | `sources.md` | `.trustee/crosscut/CHARTER/` | `toolchain-probe.py` + `check_sources.py` + `check_l0_anchor（原文指纹）` |
| ai | L1 | SPEC | `requirements-checklist.md` | `.trustee/L1/SPEC/` | `check_spec.py` + `check_granularity.py` + `check_l0.py` + `check_l0_anchor（原文指纹）` |
| ai | 横切 | CHARTER | `charter.md` | `.trustee/crosscut/CHARTER/` | `toolchain-probe.py` + `check_sources.py` + `check_l0_anchor（原文指纹）` |
| ai | 横切 | CHARTER | `constraints.md` | `.trustee/crosscut/CHARTER/` | `toolchain-probe.py` + `check_sources.py` + `check_l0_anchor（原文指纹）` |
| — | — | IMPLEMENT | （无独立工件：代码在项目里） | — | `replay_gate.py` + `设计申报对账` + `暂存区检查（git 仓）` + `git 红线（git 仓）` + `生成 review-input.md` |

<!-- table:end -->

### 读这一列怎么用

| 值 | 含义 | 由什么兑现 |
|---|---|---|
| `machine` | 脚本读它的内容，不合规就拒绝 | `check_release.py` 核对确有脚本提到它 |
| `ai` | 下一轮 AI 落笔前必须读 | 必须出现在 `loopctl.STAGE_READS`，`next` 会点名 |
| `human` | 人只看这一份 | `render_view()` 从 `state.json` 现算，每次 `save` 重写、删掉自动重建 |

`human` 只有一行（`.trustee/README.md`）：它是 state 的视图，不是需要维护的工件，
所以不进门禁。`—` 也只出现在 IMPLEMENT 行——那个阶段只产代码，没有工件。

**「阶段门禁」是该阶段全部裁决脚本的并集，不是这一份产物的裁决者**：`backcheck.md` 只由
`check_backcheck.py` 判，验收时却要和同阶段其它产物一起过整组门禁。逐份对应关系见
`DOC-MAP.md` 表 A 与各层方法文档，不在这张表里重复。

出现一份"脚本不读、`next` 也不点名"的工件，即应删除：

- `convergence-spec.md` → 并进 `convergence.md` 的三视角比对；
- `diff-audit.md` → 并进 `evidence.md` 的「改动边界」一节；
- `human-cards.md` → 改由视图现算（三张卡的内容与 `.trustee/README.md` 逐格重复，
  且从未有任何脚本刷新它）。

## 布局代际与回退顺序

| 代 | 布局 | 现状 |
|---|---|---|
| v4 | `.trustee/<层>/<阶段>/<工件>`，含 `.trustee/state.json` | 当前代，写入只认这里 |
| v3 | `.trustee/<阶段>/<工件>` | 已发布过，读取继续回退、不搬迁 |
| v2 | `.trustee/L0..L4/<工件>`，状态在 `.ai-workflow/` | 已发布过，读取继续回退、不搬迁 |
| v1 | 工件全部堆在项目根 | 最早期，读取继续回退、不搬迁 |

为什么要两级：层回答「出问题回哪一层改」，阶段回答「谁产出的」。同一个阶段跨层时
产物不同（`VERIFY` 在 L4 留证据、在 L0 记欠账、在 AS-IS 存测试日志），所以目录必须是
`层/阶段/` 两级——只按阶段分目录会使这个事实被隐藏在索引表的注解里。

读取顺序固定为 v4 → v3 → v2 → v1（`paths.resolve()`），因此"新布局优先"是确定的：
不会因为旧位置存在一份副本，就静默改变 loop 的输入。
搬迁工具已移除：旧代工件只读不搬，写入一律落 v4。老项目因此会同时留着新旧两份同名工件，
读取按上面的顺序取新的那份——不矛盾，只是磁盘上多一份。想把旧代收干净，就按
`.trustee/<层>/<阶段>/` 把还在用的工件重写一遍。

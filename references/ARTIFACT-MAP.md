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
| 读者 | 阶段 | 声明 | 槽位 | 落点 | 判据 | 必过 |
|---|---|---|---|---|---|---|
| human | 全阶段 | — | `README.md` | `.trustee/` | `—` | 否 |
| machine | CHARTER | contract | `commands.md` | `.trustee/CHARTER/` | `toolchain_probe` | 是 |
| machine | CHARTER | contract | `intake.md` | `.trustee/CHARTER/` | `exists` | 是 |
| machine | CHARTER | anchor | `raw.md` | `.trustee/CHARTER/` | `l0_anchor` | 是 |
| machine | CHARTER | contract | `sources.md` | `.trustee/CHARTER/` | `check_sources` | 是 |
| machine | CHARTER | contract | `change-log.md` | `.trustee/CHARTER/` | `none` | 否 |
| machine | CHARTER | contract | `impact.md` | `.trustee/CHARTER/` | `none` | 否 |
| machine | SPEC | view | `SPEC-perspective-a.md` | `.trustee/SPEC/` | `perspective` | 是 |
| machine | SPEC | view | `SPEC-perspective-b.md` | `.trustee/SPEC/` | `perspective` | 是 |
| machine | SPEC | view | `SPEC-perspective-c.md` | `.trustee/SPEC/` | `perspective` | 是 |
| machine | SPEC | spec | `perspective-merge.md` | `.trustee/SPEC/` | `perspective_merge` | 是 |
| machine | SPEC | spec | `spec.md` | `.trustee/SPEC/` | `check_spec` | 是 |
| machine | SPEC | spec | `traceability.md` | `.trustee/SPEC/` | `check_l0` | 是 |
| machine | SURVEY | evidence | `baseline_tests.txt` | `.trustee/SURVEY/` | `log_provenance` | 是 |
| machine | SURVEY | current | `reality-audit.md` | `.trustee/SURVEY/` | `check_reality` | 是 |
| machine | SURVEY | current | `survey-ledger.md` | `.trustee/SURVEY/` | `check_survey` | 是 |
| machine | SURVEY | evidence | `build-baseline.txt` | `.trustee/SURVEY/` | `log_provenance` | 否 |
| machine | SURVEY | evidence | `lint-baseline.txt` | `.trustee/SURVEY/` | `log_provenance` | 否 |
| machine | DESIGN | acceptance | `gwt.md` | `.trustee/DESIGN/` | `check_gwt` | 是 |
| machine | DESIGN | design | `workorders.md` | `.trustee/DESIGN/` | `check_workorders` | 是 |
| machine | IMPLEMENT | record | `IMPLEMENT-<DS>.md` | `.trustee/IMPLEMENT/` | `coder_unit` | 是 |
| machine | VERIFY | review | `backcheck.md` | `.trustee/VERIFY/` | `check_backcheck` | 是 |
| machine | VERIFY | review | `convergence.md` | `.trustee/VERIFY/` | `check_convergence` | 是 |
| machine | VERIFY | evidence | `current_tests.txt` | `.trustee/VERIFY/` | `log_provenance` | 是 |
| machine | VERIFY | evidence | `evidence.md` | `.trustee/VERIFY/` | `check_evidence` | 是 |
| machine | VERIFY | review | `review.md` | `.trustee/VERIFY/` | `check_review` | 是 |
| machine | VERIFY | evidence | `build.txt` | `.trustee/VERIFY/` | `log_provenance` | 否 |
| machine | VERIFY | evidence | `changed.txt` | `.trustee/VERIFY/` | `exists` | 否 |
| machine | VERIFY | evidence | `lint.txt` | `.trustee/VERIFY/` | `log_provenance` | 否 |
| machine | VERIFY | record | `review-input.md` | `.trustee/VERIFY/` | `exists` | 否 |
| machine | DONE | review | `acceptance.md` | `.trustee/DONE/` | `check_acceptance` | 否 |
| ai | CHARTER | contract | `charter.md` | `.trustee/CHARTER/` | `exists` | 是 |
| ai | CHARTER | contract | `constraints.md` | `.trustee/CHARTER/` | `none` | 否 |
| ai | SPEC | spec | `requirements-checklist.md` | `.trustee/SPEC/` | `none` | 否 |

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

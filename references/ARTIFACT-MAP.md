# 槽位索引：读者 → 阶段 → 槽位

<!-- 读者：机器 / 维护者；生成器：python3 scripts/paths.py --write-artifact-map；不要手改 -->

> **读者：机器 + 维护者**（脚本按它核对，人只在查「这份文件谁读、归哪道判据」时翻）。表格由
> `python3 scripts/paths.py --write-artifact-map` 生成，**不要手改**——`check_release.py`
> 会逐行比对，改了下一次自检就红。
> 唯一真相是 `scripts/model/slots.py` 的槽位表（33 个槽位）；本表是 `paths.artifact_rows()`
> 的投影。判据列是槽位的 `gate` 键，落点列由 `stage` 派生；必过列标出「是」或不可选的来源
> （`optional`：`advisory` 无裁决器的辅助自检 / `event` 事件触发才落盘 / `policy` 策略或命令契约决定）。
>
> 排序即主序：**读者**决定要不要打开，**阶段**只决定它落在哪个目录与推进顺序，
> **槽位**才是流程的一等对象。项目里同一份数据投影成 `.trustee/README.md` 的槽位表
> （`loopctl.py view` 渲染），两处同源。

## 槽位是什么

3.0 不再维护「层 → 阶段」两套坐标系，只留**槽位**：

- 一个槽位 = 一次落盘的一份产物；它的产出者、上游输入、判据、模板、读者、形态都写在
  `slots.py` 的一行里。目录、`next` / `brief` / `gate` / 视图 / 本表都从这一行派生。
- **阶段只是槽位的分组标签**：`.trustee/<阶段>/<产物>` 一级目录，与 `loopctl` 的阶段名
  （`CHARTER / SPEC / SURVEY / DESIGN / IMPLEMENT / VERIFY / DONE`）逐字一致，检索零映射成本。
- **返工、派单、交接都不是目录**：`rework <槽位|阶段>` 只重开已有槽位；`brief` 按槽位
  `inputs` 给出必读清单；交接写在产物末尾的 `## 交接` 四节（视角槽位以 `## 理解条目` 表
  为交接体，见 `handoff` 标记）。
- **形态由 `block` 决定**：`once` 每需求一份；`per_unit` 每个设计单元一份
  （模板槽位 `IMPLEMENT-<DS>.md`，表内按模板槽位列一行；实际落盘文件名把 `<DS>` 换成
  `workorders.md` 的单元号，如 `DS-01`）；`per_repo` 日志/证据类按端仓各记一份。
- **返工落点由阶段表派生**：`STAGE_TABLE` 的 `reworkable` 标出可作 `rework` 目标的阶段
  （`SPEC / SURVEY / DESIGN / IMPLEMENT`），`back_to()` 按阶段序取前一阶段；例外
  （`CHARTER` 立项锚不可回退、`VERIFY` 复核不是重跑目标、`DONE` 本轮终点）连同理由写在表里。

阶段之外没有「层」这一维需要查：追溯层（L0–L4）与 AS-IS 只留在需求追溯的语义里，
不再给每份产物贴层号，也就不存在层与阶段的多对多。三套说法的边界与对照表见
`crosscut/slots-vs-layers.md`。

## 槽位总表

<!-- table:begin 由 paths.py --write-artifact-map 生成 -->
| 读者 | 阶段 | 声明 | 槽位 | 落点 | 判据 | 必过 |
|---|---|---|---|---|---|---|
| human | 全阶段 | — | `README.md` | `.trustee/` | `—` | 否 |
| machine | CHARTER | contract | `commands.md` | `.trustee/CHARTER/` | `toolchain_probe` | 是 |
| machine | CHARTER | contract | `intake.md` | `.trustee/CHARTER/` | `exists` | 是 |
| machine | CHARTER | anchor | `raw.md` | `.trustee/CHARTER/` | `l0_anchor` | 是 |
| machine | CHARTER | contract | `sources.md` | `.trustee/CHARTER/` | `check_sources` | 是 |
| machine | CHARTER | contract | `change-log.md` | `.trustee/CHARTER/` | `none` | 否（event） |
| machine | CHARTER | contract | `impact.md` | `.trustee/CHARTER/` | `none` | 否（event） |
| machine | SPEC | view | `SPEC-perspective-a.md` | `.trustee/SPEC/` | `perspective` | 是 |
| machine | SPEC | view | `SPEC-perspective-b.md` | `.trustee/SPEC/` | `perspective` | 是 |
| machine | SPEC | view | `SPEC-perspective-c.md` | `.trustee/SPEC/` | `perspective` | 是 |
| machine | SPEC | spec | `perspective-merge.md` | `.trustee/SPEC/` | `perspective_merge` | 是 |
| machine | SPEC | spec | `spec.md` | `.trustee/SPEC/` | `check_spec` | 是 |
| machine | SPEC | spec | `traceability.md` | `.trustee/SPEC/` | `check_l0` | 是 |
| machine | SURVEY | evidence | `baseline_tests.txt` | `.trustee/SURVEY/` | `log_provenance` | 是 |
| machine | SURVEY | current | `reality-audit.md` | `.trustee/SURVEY/` | `check_reality` | 是 |
| machine | SURVEY | current | `survey-ledger.md` | `.trustee/SURVEY/` | `check_survey` | 是 |
| machine | SURVEY | evidence | `build-baseline.txt` | `.trustee/SURVEY/` | `log_provenance` | 否（policy） |
| machine | SURVEY | evidence | `lint-baseline.txt` | `.trustee/SURVEY/` | `log_provenance` | 否（policy） |
| machine | DESIGN | acceptance | `gwt.md` | `.trustee/DESIGN/` | `check_gwt` | 是 |
| machine | DESIGN | design | `workorders.md` | `.trustee/DESIGN/` | `check_workorders` | 是 |
| machine | IMPLEMENT | record | `IMPLEMENT-<DS>.md` | `.trustee/IMPLEMENT/` | `coder_unit` | 是 |
| machine | VERIFY | review | `backcheck.md` | `.trustee/VERIFY/` | `check_backcheck` | 是 |
| machine | VERIFY | review | `convergence.md` | `.trustee/VERIFY/` | `check_convergence` | 是 |
| machine | VERIFY | evidence | `current_tests.txt` | `.trustee/VERIFY/` | `log_provenance` | 是 |
| machine | VERIFY | evidence | `evidence.md` | `.trustee/VERIFY/` | `check_evidence` | 是 |
| machine | VERIFY | review | `review.md` | `.trustee/VERIFY/` | `check_review` | 是 |
| machine | VERIFY | evidence | `build.txt` | `.trustee/VERIFY/` | `log_provenance` | 否（policy） |
| machine | VERIFY | evidence | `changed.txt` | `.trustee/VERIFY/` | `exists` | 否（event） |
| machine | VERIFY | evidence | `lint.txt` | `.trustee/VERIFY/` | `log_provenance` | 否（policy） |
| machine | VERIFY | record | `review-input.md` | `.trustee/VERIFY/` | `exists` | 否（event） |
| machine | DONE | review | `acceptance.md` | `.trustee/DONE/` | `check_acceptance` | 否（policy） |
| ai | CHARTER | contract | `charter.md` | `.trustee/CHARTER/` | `exists` | 是 |
| ai | CHARTER | contract | `constraints.md` | `.trustee/CHARTER/` | `none` | 否（event） |
| ai | SPEC | spec | `requirements-checklist.md` | `.trustee/SPEC/` | `none` | 否（advisory） |

<!-- table:end -->

### 读这一列怎么用

| 值 | 含义 | 由什么兑现 |
|---|---|---|
| `machine` | 脚本读它的内容，不合规就拒绝 | 本表「判据」列给出裁决器；`check_release.py` 核对确有脚本消费它 |
| `ai` | 下一轮 AI 落笔前必须读 | `slots.py` 的 `inputs` 关系（`brief` 据此点名）与 `reader` 字段 |
| `human` | 人只看这一份 | `render_view()` 从 `state.json` 现算的 `.trustee/README.md`，删掉自动重建 |

`human` 只有一行（`.trustee/README.md`）：它是 state 的视图，不是需要维护的产物，
所以不进门禁，判据列写 `—`。`ai` 槽位全部可选（`advisory` 或 `event`）：它们是辅助阅读
材料或事件记录，不卡阶段完成。

**「判据」是这一份槽位的裁决器，不是整个阶段的门禁**：一次 `gate <阶段> pass` 会
逐一裁决该阶段全部待过的必过槽位（`loopctl.py` 按 `gate` 键分发），阶段归属看本表第二列。

出现一份「脚本不读、`next` 也不点名」的槽位，即应删除或并入已有槽位，不另设目录：

- 交接单不再落独立文件：并进产物末尾的 `## 交接`；
- 三视角比对结论并进 `perspective-merge.md`，主规格并进 `spec.md`；
- 改动边界并进 `evidence.md`，验收结论文档并进 `acceptance.md`。

## 布局代际

| 代 | 布局 | 现状 |
|---|---|---|
| 3.0 | `.trustee/<阶段>/<产物>` + `.trustee/state.json` | 唯一支持的布局，写入只认这里 |
| 2.x 及更早 | `.trustee/<层>/<阶段>/`、`.trustee/<阶段>/`、`.trustee/L0..L4/`、根级散落 | **不读、不迁移、不兼容** |

3.0 不做向下兼容：目录结构、`state.json` 结构与命令面（无 `enter`；`gate` 不再带
`--artifact`，只有 `accept --artifact` 仍按产物登记验收）都是新设计，旧项目需重新
`kickoff` 走一遍流程，而不是在旧状态上打补丁。`paths.resolve()` 只查
`.trustee/<阶段>/<产物>` 一处（唯一保留的旧口径：工件摊在项目根的项目按「无基线」
处理，改动清单写 `- 改动清单：不可用`）。

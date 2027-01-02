# Loop 控制器：让状态活过上下文，让 loop 不靠人复述

## 为什么 SDD 做不到"全交给 AI + 持续 loop"

Spec Kit / Kiro 这类 SDD 工具把流程拆得很清楚（constitution → spec → plan → tasks → implement），但有两个结构性限制：

1. **状态留在对话里。** 换会话、压缩上下文、隔天继续，AI 就不知道"上一轮卡在哪、试了几次、哪个门禁没过"，只能靠人复述。loop 一旦断线就不能续跑。
2. **门禁是人的节点。** 每个 phase 结束都要人点确认。人不在，流程就停。对 AI 来说，这不是"需要判断"，而是"需要许可"——两者应当分开。

本控制器把这两件事拆开：**状态外置成文件，许可外置成脚本结果**。人只在脚本判定为异常时被请出来做选择题。

## 三个外置

| 外置对象 | 载体 | 解决什么 |
|---|---|---|
| 流程状态 | `.trustee/state.json`（槽位结果 `slots[...]` + 计数 + 历史） | 断点续跑：新会话跑 `next` 即恢复 |
| 门禁结论 | 脚本 exit code（`gate <槽位\|阶段> pass/fail`） | 许可不需要人：脚本过即放行 |
| 尝试预算 | `attempts[阶段]` 上限 3（记 pass 被拦另有 `deny`，上限 5）；上次人介入后 AI 自驱 `rework` 总数上限 6 | 防止无限自愈烧上下文；到顶强制升级 / 整轮止损 |

**关键纪律：状态只能由 `loopctl.py` 改，门禁结果只能来自脚本。** AI 可以写代码、写文档、跑脚本，但不能手改 `state.json` 把 `fail` 改成 `pass`——那等于自己给自己发许可证。

**失败预算**：同一阶段连续 `fail` 3 次，或记 `pass` 被门禁拦下 5 次 → `BLOCKED`；两条路径各自计数，任一次`gate pass`通过都清零，同阶段反复换归因不重置（计的是「这一阶段卡了多久」）。这两个数字是当前校准值，不是方法论——约束是「连续到上限就停、把决策交还给人」。

**整轮止损**：阶段间来回 `rework` 会清掉目标及下游的失败计数，同阶段预算管不住整轮打转。所以另计「上次人介入（`answer` / `veto` / `amend` / `constrain`）之后 AI 自驱回退」次数，上限 `MAX_REWORKS = 6`；到顶后下一次 `rework` 被拒并进 `BLOCKED`（`escalation.kind=budget`），打出「未完成交付」失败面（卡在哪阶段 / 未通过的验收项 / 已试回退与失败次数 / 下一步），`next` 与 `.trustee/README.md` 同步露出；人 `answer` 给新方向后回到原阶段、预算重新计。

**预检不计数**：`gate <槽位|阶段> pass --dry-run` 跑与正式 `gate` 相同的一套裁决，但不写 state、不计 `attempts` / `deny`、不落 `changed.txt` / `review-input.md`——通过 exit 0，会被拦 exit 1 并列出原因。拿不准产物过不过就先预检，修到预检通过再去掉 `--dry-run` 正式记。

## 状态机

```
CHARTER → SPEC → SURVEY → DESIGN → IMPLEMENT → VERIFY → DONE
                                     ↑            │
                                     │            ├─ fail ─┐
                                     └──────────────────┘ │
                                        rework <目标> ────┘
                                                          ↓
                                      BLOCKED ← 同阶段连续失败到上限 / 不可逆取舍
                                         │
                    人工选择题 → answer ─┼─ stay    → 回到原状态（预算清零）
                                        ├─ rework  → 回退到上游（作废目标及下游放行）
                                        └─ handoff → 停在 BLOCKED，由人接管
```

阶段**不存状态**：当前阶段 = 第一个仍有必过槽位未通过的阶段，由槽位结果派生（`current_stage(state)`）。`DONE` 由 `gate VERIFY pass` 收口（或 `acceptance` 可选槽位登记后仍属 DONE）。

另一条不进 BLOCKED 的路：**可逆取舍**登记成 `pendings` 的一项，带着默认值继续跑。`veto <ID> --choose B` 或窗口到期二选一，前者回退到提出它的那个槽位。

- 门禁 fail 之后的**唯一出口是 `rework <目标>`**：先归因（写进 `--reason`），再回到出问题的那个阶段，
  不许在当前阶段直接改代码。从 VERIFY 回退**不要求** evidence/convergence 已放行——测试挂了恰是
  它们还不存在的时候，在这里查产物齐全会把唯一的归因通道锁死。
  归因不需要一个中间状态来装：`--reason` 就是归因记录，`history` 里可查。
- `BLOCKED` 不是失败，是**交还控制权**：预算耗尽或越红线时进入，等人回答。
  每个选项都绑定一个 `action`，选"回退上游"就必须真的回退，选项文字不能只是装饰。
- `DONE` 是本轮终点（之后可用 `evolve` 开下一轮）：只能由最后一个必过槽位（VERIFY 收口）通过后到达，不能 `gate DONE` 写状态；`accept` 只登记可选的 `acceptance.md`。

## 命令

> 全局约定：`--root <项目根>` 可放在**任意位置**；参数敲错时不只报 `unrecognized arguments`，还会打出当前状态与**现在能用的三条命令**——`BLOCKED` 下尤其重要。

| 命令 | 作用 |
|---|---|
| `init <feature> [--mode multi\|single] [--acceptance yes\|no]` | 建状态文件，初始 CHARTER；`--mode` / `--acceptance` 记录启动时用户选择（未显式选择取保守侧 `single` / `no`） |
| `status [--json]` | 当前阶段、**执行模式（`policy.mode`）**、**验收选择（`policy.acceptance`）**、尝试次数、整轮回退计数、四个度量数、独立性未保证项、交付验收记录、已通过的槽位、待答问题、已沉淀规则 |
| `mode [multi\|single] [--acceptance yes\|no] [--note ...]` | 查看或设置工作方式：执行模式（`multi` 多身份 subagent / `single` 单 agent）与 DONE 后独立验收（`yes` / `no`）。可只传其一；改动记 history，决定独立性声明怎么算与 DONE 后验收走法 |
| `brief <角色键> [--unit DS-xx]` | 按槽位表生成固定五段派单 brief（角色卡 / 目标 / 输入清单 / 产物与契约 / 完成判据）；阶段不符、`BLOCKED`、当前槽位已过、或前置槽位尚未产出合规产物时拒绝（顺序闸，两种模式同一规则）；`coder --unit` 必填，拒绝已完成单元与依赖未完成单元，并把当前单元记进 `slots["IMPLEMENT-<DS>.md"].units`；`code-reviewer --unit` 以 Coder 已写完的单元记录为前置，审查闭环后拒绝再派；`coder --unit DS-xx --fix` 用于按 `## 代码审查` 的发现返修未放行单元；`--help` 列全部角色键 |
| `next` | **恢复入口**：输出下一个待过槽位（按阶段分组）、该跑的命令与角色卡、本阶段清单、已沉淀的规矩、`sources.md` 里可用的外部能力与中途补充的归位入口；IMPLEMENT 打印设计单元进度 |
| `view` | 打印人那一页视图（`.trustee/README.md`，现算），并顺带重写它 |
| `gate <槽位\|阶段> [pass\|fail] [--test-log] [--repo] [--run-checks] [--run-tests] [--trust-log] [--note] [--dry-run]` | 记 pass 时**自己跑该槽位（或该阶段全部待过必过槽位）的裁决脚本**，任一 exit≠0 即拒绝；没有 `--artifact`——槽位即产物，脚本记其 sha。`--run-checks` 先真跑 build 与 test 并各盖来源戳（`--run-tests` 只跑测试）；测试非零退出不直接拒：日志照样留下，打 WARN 交给 `replay_gate` 相对基线裁决；`--trust-log --note` 是显式降级；`--repo` 限定本轮端仓，`--test-log` 可写 `<仓>=<路径>`。fail 累计尝试，连败超限进 BLOCKED。`--dry-run` 同套裁决但不写 state、不落清单 |
| `accept --artifact <acceptance.md> [--note ...]` | **DONE 之后**登记可选独立验收：跑 `check_acceptance.py` 裁决（独立性、五小节、逐条验收表、独立执行、发现、结论自洽），通过后把结论（通过 / 有保留 / 不通过）与 artifact + sha 记进 `slots["acceptance.md"]`；结论「不通过」也登记并按提示 `rework <SPEC\|SURVEY\|DESIGN\|IMPLEMENT>` 开回退。不阻塞交付 |
| `accept --skip [--note ...]` | 显式跳过可选交付验收并记下理由（不落 `acceptance.md`） |
| `escalate "问题" --one-way --option "A\|做法（含代价）\|rework" [--recommend A]` | 不可逆取舍：进 `BLOCKED` 停下等人。第三段 `action` = stay / rework / handoff |
| `escalate "问题" --reversible --option "A\|默认做法" [--default A] [--window 4h]` | 可逆取舍：登记默认值后**继续跑**，窗口内可推翻，超时自动采纳。`--reversible` / `--one-way` 必填 |
| `veto <Q-01> --choose B [--reason ...]` | 推翻可逆取舍的默认值：回到提出它的那个槽位，该槽位及下游作废 |
| `confirm <Q-01> [--note ...]` | 提前确认默认值，关掉窗口；不阻塞、不改状态 |
| `answer <字母\|序号> --rule "..."` | 回答 `BLOCKED` 的选择题并执行该选项绑定的动作，答案可沉淀为规则 |
| `rework <槽位\|阶段> --reason` | 门禁 fail 后定向回退，**作废目标及下游全部槽位放行**，`--reason` 即归桶结论；目标只能是 `STAGE_TABLE` 中 `reworkable` 的阶段（`SPEC / SURVEY / DESIGN / IMPLEMENT`；槽位目标按其 `stage` 派生；`CHARTER` 是立项锚、`VERIFY` 是复核、`DONE` 是本轮终点（之后可 `evolve`），例外与理由写在表里）；自驱回退到整轮上限（6）时拒绝并整轮止损进 BLOCKED；DONE 后验收不通过同样用它回到回退回合（同时作废旧验收记录） |
| `amend "新需求" [--reason ...]` | 把追加的需求写进 `.trustee/CHARTER/change-log.md`，并强制回到 SPEC 重跑门禁；同时生成 `impact.md`（已有工件清单），VERIFY 的回看要求逐项处置 |
| `evolve "<方向>" --from <产物>:<锚点>` | **只在 DONE 之后可用**的自主演进：方向须来自已落盘残差（`另一轮` 切片 / 目标复核处理去向 / 残余风险 / P2 / 验收发现 / feedback），锚点须在产物里找得到；写 change-log（来源 `ai-evolve` + 出处）、重置 `impact.md` 为待确认、作废 SPEC 及下游并清旧验收，回到 SPEC 重跑；不记 `rework`、不吃返工预算；原文外新需求仍走 `amend` 或升级 |
| `rule "项目规范" [--scope commands]` | 项目/工具约定沉淀到 state，并出现在 `.trustee/README.md`。不写项目根 AGENTS.md，不回退状态 |
| `constrain "新约束" [--reason ...]` | 约束变化写入 `.trustee/CHARTER/constraints.md`，**发一个 `C-xx` 编号**，并回到 SPEC 重跑 |
| `advice "执行建议" [--scope ...]` | loop 改进建议写入 `.trustee/feedback.md`，不改交付物、不回退；DONE 时会报出累计条数 |
| `source "用户原话" --name X [--type skill\|mcp\|tool\|cli] [--provides ...] [--boundary ...] [--availability 可用\|不可用] [--id SRC-xx]` | 用户途中提到外部能力或信息源：在 `sources.md` 追加或更新 `SRC-xx`（标「用户补充」+ 原话留痕）；`--id` 在原项补细节 / 改可用性；`next` 之后每阶段点名可用项，取用后记 `U-xx`。不回退状态 |
| `archive <路径> [--label 名字]` | 把上一轮留下的一整套产物收进 `.trustee/archive/<名字>/`。阶段目录、`state.json`、越界路径、重名一律拒绝 |
| `reset` | 状态被改坏或要重来时的**唯一出口**：回到 CHARTER、清空槽位结果与尝试次数，并记一条 reset 事件（不验链，因为链正是坏的那部分） |

用户补充是随机、逐句来的：任何一句先按「改变了什么」归类——需求→`amend`、约束→`constrain`、长期规范→`rule`、外部能力/信息源→`source`、只改进 loop→`advice`、术语/取舍/边界理由→`charter.md` 对应节；一句跨多类拆开分别落位，拿不准用选择题问人，不能静默丢弃。`next` 每次都会把这套归位入口再打一遍。

`.trustee/` 根下只有六种东西：`state.json`、`README.md`、`feedback.md`、阶段目录（`CHARTER/ SPEC/ SURVEY/ DESIGN/ IMPLEMENT/ VERIFY/ DONE/`）、`archive/`、`.snapshots/`（非 git 项目的文件快照基线）。前三种是运行态（状态源、人的视图、执行建议）；`archive/` 是**上一轮的唯一去处**——没有这个位置时，agent 会自己发明 `_previous_run_v2/` 之类的新目录，把整套旧工件混进运行目录。

工件路径按 `.trustee/<阶段>/<产物>` 一级组织，由 `scripts/paths.py` 与槽位表（`scripts/model/slots.py`）统一解析，不再读任何旧代布局。状态文件只有一个：`paths.state_file()` → `.trustee/state.json`（v4）。用户只需要看 `.trustee/README.md`——它是 `state.json` 的视图，每次状态变更自动重写。

选项写法：`--option "A|改契约：代价一|rework"` ——分隔符前只认**单个字母/数字**作编号，最后一段可写 `stay` / `rework` / `handoff`。

## 一个新会话怎么续跑

```bash
python3 "$TRUSTEE/scripts/control/loopctl.py" status   # 我在哪、试了几次、卡在哪
python3 "$TRUSTEE/scripts/control/loopctl.py" next     # 下一步跑什么
python3 "$TRUSTEE/scripts/control/loopctl.py" gate DESIGN pass
python3 "$TRUSTEE/scripts/control/loopctl.py" next
```

`gate <槽位|阶段> pass` 不是登记处，它真的跑裁决：

1. **槽位级**：该槽位对应的判据（`spec.md → check_spec + check_granularity`、`workorders.md → check_units + check_granularity`、`evidence.md → check_evidence`、日志槽位 → `log_provenance` 等），任一 exit≠0 就拒绝放行并打出原因。
2. **阶段收口**：`gate <阶段> pass` 按槽位表顺序一次裁决该阶段全部待过必过槽位；已通过的槽位重核 sha，缺一份就列出来。最后一个必过槽位通过即转入下一阶段。

**「AI 说它跑过了」不再是可接受的输入**——否则整套门禁只是给人看的装饰。

## 与门禁脚本的绑定（`gate <槽位|阶段> pass` 实际执行什么）

| 阶段 / 槽位 | 判据（槽位 `gate` 字段） | 要点 |
|---|---|---|
| CHARTER | `l0_anchor` · `exists` · `toolchain_probe` · `check_sources` | `raw.md` 指纹未变；`toolchain-probe.py --root .` 五槽位各实测一遍（`test` 还要求能解析出用例；空项目 exit 2 → 警告后放行，硬门槛留给 SURVEY）；`sources.md` 外部能力清点与取用记录 |
| SPEC | `perspective`（三视角）· `perspective_merge`（消解）· `check_spec` · `check_l0` | `perspective-merge.md` 三视角逐条比对，分叉未消解不能进；`check_spec` 含链路三表 / Contract Edge / 端到端验收 / Flow Views / RS 归属；`check_l0.py traceability.md --source <raw.md> --spec spec.md` 条款覆盖；情态/量词缺失只 `[WARN]` |
| SURVEY | `check_reality`（reality-audit.md）· `check_survey`（survey-ledger.md）· `log_provenance`（基线日志） | 现状语义 / 行为证据 / 意图判定 / 活跃性；13 类覆盖 / 原始输出行数 / 100% 处置 / 锚点 / 独立挑战 / 双向对账；`verify_evidence.py` 回译；基线日志来源戳的基线标识记入 `policy.survey_base` |
| DESIGN | `check_workorders`（workorders.md）· `check_gwt`（gwt.md） | 每份各跑 `check_units` + `check_granularity`；`gwt.md` 另跑 `check_reality.py reality-audit.md gwt.md`（调整项的 `- 回归契约：REG-xx` 与 REG 块双向对齐）；收口时钉 `policy.implement_base` = `survey_base`（多仓按仓） |
| IMPLEMENT | `coder_unit`（逐设计单元 `IMPLEMENT-<DS>.md`） | `workorders.md` 的 `## DS-xx` 逐个展开为槽位；每份核 `## 交接` 四节、改动边界申报、`## 代码审查` 节（独立性 / 发现 / 每条 Q 有处置 / 复核通过）；出口另写 `changed.txt` 与 `review-input.md`；`replay_gate.py` 相对基线裁决 |
| VERIFY | `check_evidence` · `check_review` · `check_convergence` · `check_backcheck` · `log_provenance`（当前日志） | 四份产物 + 现算日志全过；`rollup_coverage` / `verify_evidence` / `check_survey` 复核；`--run-checks` 跑 build、test-log（配了 `lint` 时加跑）并写 `build.txt` / `current_tests.txt` / `lint.txt` 及来源戳；`gate VERIFY pass` 收口即进 DONE |
| DONE | `check_acceptance`（仅 `accept --artifact` 时执行） | 可选：交付后独立 subagent 的验收记录 `acceptance.md`（或自动 / `--skip` 跳过）；不阻塞交付 |

**槽位状态（`state.json` v4）**：`slots[<槽位 id>] = {result, at, note, sha, provenance, sections, repos, units}`；逐单元槽位的进度记在 `slots["IMPLEMENT-<DS>.md"].units[DS-xx]`；逐仓槽位的日志来源在 `provenance.repos`。策略在 `policy = {mode, acceptance, survey_base, implement_base}`；预算是 `attempts[阶段]` / `deny[阶段]`。没有 `state` / `mode` / `gates` / `units` 顶层字段。

**可选槽位（`optional`）带来源**：`None` = 必过；`advisory` = 无裁决器的辅助自检；`event` = 事件触发才产出（`amend` / `constrain` / IMPLEMENT 出口现算）；`policy` = 由策略或命令契约决定（`acceptance.md` 看 `policy.acceptance`，build/lint 日志看 `commands.md` 是否配置）。非必过槽位不参与阶段完成判定。

**返工落点由阶段表派生**：`slots.STAGE_TABLE` 一行一个阶段（`reworkable` + 理由）；`REWORK_TARGETS` 取可返工阶段，`back_to()` 按阶段序取前一阶段；`loopctl` 不再定义 `BACK_LAYER` / `REWORK_TARGETS` 常量。

**角色卡**：每个 subagent 角色一张卡（`references/roles/`，11 张），是角色职责的唯一权威；`next` 在每个阶段头部打印本阶段角色卡路径。派单固定五段 brief，由 `loopctl.py brief <角色键> [--unit DS-xx]` 生成并卡顺序；带 `handoff=True` 的槽位交回前在**产物末尾**写 `## 交接` 四节（产出与落点 / 关键发现 / 未决与风险 / 对下游的约束；三视角槽位以 `## 理解条目` 表作交接体；Coder 每个 DS 一份 `IMPLEMENT-<DS>.md`），`gate` 核本阶段交接槽位齐全且四节完整，缺一份不放行；`mode` 只决定谁承担角色与独立性声明怎么写。卡与 `loopctl.MODE_ROLES`、`paths.ROLE_CARDS` 由 `check_release.py` 对拍。

**执行模式（`policy.mode`，封印字段）与验收选择（`policy.acceptance`，封印字段）**：两项都在启动时由用户选定、不预设推荐（`kickoff.py --mode/--acceptance`、`init` 同名参数）；未选或无法问取保守侧 `single` / `no`。`multi` 下各角色由独立 subagent 身份承担，独立角色产物须声明 `独立 — 载体：<subagent 标识>`；`single` 下同一个 agent 依次承担全部角色，声明 `降级 — 原因：单 agent 模式` 是如实记录、不标告警。运行中 `loopctl.py mode [multi|single] [--acceptance yes|no]` 查看 / 重设。

**交付后的可选独立验收**：`policy.acceptance=yes` → `gate VERIFY pass` 后让未参与实现的 subagent 按 `references/VERIFY/acceptance-card.md` 写 `.trustee/DONE/acceptance.md`，再 `loopctl.py accept --artifact .trustee/DONE/acceptance.md`；`no`（或未选）→ 收口时自动记为跳过，仍可随时补做，也可 `accept --skip --note '<理由>'`。它不阻塞交付；结论、artifact 与 sha 记进 `slots["acceptance.md"]`（封印保护），被改动会标失效；结论 `不通过` 时按提示 `loopctl.py rework <SPEC|SURVEY|DESIGN|IMPLEMENT> --reason '<根因>'` 回到回退回合。

**多端 / 多仓（需求工作区根下 `server/`、`app/` 各一个代码仓）**：

- **交付仓从 SL 表推导**：`本轮改动` 片「端/仓库」列里的仓路径去重排序（`paths.delivery_repos`）；单仓退化成一个 `.`。
- **`--run-checks` 逐仓跑**：日志按仓带键——`build.<仓>.txt`、`baseline_tests.<仓>.txt`、`current_tests.<仓>.txt`、`lint.<仓>.txt`（同一阶段目录；来源戳 `.meta.json` 里记 `repo`）。
- **全仓日志门槛**：SURVEY / IMPLEMENT / VERIFY 记 pass 时，每个交付仓都要有一份当前日志——只交一个仓会被拒并点名「还缺端仓: …」。`--test-log` 可重复。
- **按仓记账**：`slots["baseline_tests.txt"].repos` / `slots["current_tests.txt"].repos` 的 `provenance`、`policy.survey_base` / `policy.implement_base`（多仓为 `{仓: sha}`，单仓为字符串）；`status` 多仓时逐仓打印来源。
- **VERIFY 多仓产物**：`evidence.md` 的「必要检查」按端仓各一行、Contract Edge 按侧给结果；`verify_evidence.py` 用 `--at server=<基线标识>` 逐仓铺快照核对；`review-input.md` 的改动清单与热点逐仓算。

**暂存区检查、提交范围检查与「上游祖先」检查只对 git 仓生效。** 非 git 项目（hg / jj / svn / 无版本管理目录）没有暂存区与可改写的历史——基线靠 `.trustee/.snapshots/<snap-…>/` 文件快照。

**暂存区在每一次 `gate pass` 与 `gate VERIFY pass` 都核**，不再只挂 IMPLEMENT 出口：`.trustee/` 产物、被 `.gitignore` 命中仍被 `add`、设计未申报的文件，一律拒。**暂存区为空时不拦，但也不装作查过**：只要这一轮真有改动就报一句「此刻没有可核对象」。

**技能自己的家目录不算这一轮改动**：`.workbuddy/`、`.claude/`、`.codex/`、`.cursor/`、`.agents/` 从 `changed.txt` 与提交范围里一并排除。

`--require-green` 的含义是"**现有通过项零回归且不新增失败**"：不在基线既有失败中的 FAIL 一律否决；基线里本就失败的用例仍 FAIL 不算本轮回归，但会逐条列出且不算全绿，删/改名/跳过它照样否决。`replay_gate` 的 `--allow-changed` 清单由 `loopctl` 每次从 `gwt.md` 的 `基线变更：<case> — 理由/决策人/依据` 读出，不接受命令行临时豁免。

`gate` 记录的是**脚本 exit code 的结论**，不是 AI 的判断。槽位产物在记 pass 时按其内容记 sha：**产物不存在、或放行后被改过，`next` / `status` 标 `STALE` 并要求重跑门禁**。

| 情况 | 行为 |
|---|---|
| `gate <槽位>` 时该槽位的产物不存在 | 拒绝——为不存在的产物放行是最隐蔽的伪造 |
| `gate <阶段> pass` 时有必过槽位未通过 | 拒绝，并列出还缺哪些槽位、该跑什么命令 |
| SURVEY 记 pass 没带基线日志（`--test-log` / `--run-checks`） | 拒绝——基线是后面所有回归裁决的唯一输入 |
| 日志旁边没有 `<日志>.meta.json` | 拒绝——没有来源戳的日志无法证明来自一次真实执行 |
| sidecar 的 `log_sha` 与日志不符 / 那次 `exit≠0` 且日志里解析不到任何失败用例 | 拒绝——日志在执行后被改过，或那次命令根本没跑对 |
| IMPLEMENT/VERIFY 记 pass 不带 `--test-log`，但上次登记的那份日志内容变了 | 拒绝——这次没有新执行，裁决依据只能是登记时那份 |
| `--trust-log` 没配 `--note` | 拒绝——降级可以，但要留下可复查的理由 |
| 「改动边界」列的文件与 `changed.txt` 对不上 | 拒绝——改了没申报是夹带，申报了没改是谎报 |
| 质量维度标了 `OK(tool: …)`，但本轮日志里没有那条命令/测试 | 拒绝——没跑过的检查写成跑过 |
| 暂存区里有 `.trustee/` 产物 / 被 ignore 仍强加 / 设计未申报的文件（仅 git 仓） | 拒绝 |
| 上游分支不再是 HEAD 的祖先（rebase / amend 已推送提交 / force push；仅 git 仓） | 拒绝——用户明确同意后写 `rule "…" --scope git` 才放行 |
| 手改 `state.json` | `status` 报「chain 校验失败」，`gate`/`next` 一律拒绝，只能 `reset` |
| IMPLEMENT/VERIFY 拿不到基线或当前日志 | 拒绝，并提示日志槽位导出命令 |
| 放行后产物又被修改 | `status` / `next` / `view` 标 `STALE`，要求重跑门禁 |

## 什么仍然必须人

|  | 有锚 / 能回滚 | 无锚 / 不可回滚 |
|---|---|---|
| **处置** | AI 定默认值直接做，记一次否决窗口 | `BLOCKED`，停下等人 |
| **典型** | 排序口径、空值归类、字段命名、错误码选择 | 数据迁移、对外契约、删数据、计费、法务口径 |

人的介入形式固定为选择题：`问题 + 已尝试 + 根因假设 + 2–3 选项及代价 + 推荐项`。回答必须带 `--rule`，否则同类问题会再问一次。可逆项的默认值也要在交付时逐条列出。

**「越授权红线」的典型**：用户当次明令的禁区（`constraints.md` 的 `C-xx`）、版本管理红线（下节）、改弱受保护契约（测试与期望、测试发现规则、验证命令、CI 配置、边界/lint 规则文件，见 `references/CHARTER/agents-contract.md`「受保护契约」）。

## 版本管理红线：写历史是本流程唯一回滚不了的动作

**本流程不绑定 git。** 门禁只要求两件事：有一个能复算的**基线**（`policy.survey_base` / `policy.implement_base`），以及一份由基线现算的**改动清单**（`changed.txt`）。git 仓直接用 `git diff` + 未跟踪文件；非 git 项目由 `loopctl` 在 `gate SURVEY pass` / `gate DESIGN pass` 收口时建一份文件快照——`snap-<12位>`，放在 `.trustee/.snapshots/<snap-…>/`，改动清单由快照清单与当前文件清单比对得出。不再被 `policy.*_base` 引用的快照随 `save()` 自动清理。

| 档 | 命令 | 默认 |
|---|---|---|
| 可自行做 | `add` / `commit` / `status` / `diff` / `log` | 允许 |
| 要问 | `push`、`reset --hard`、`checkout --`、删分支、装 hook | 除非用户当次明确要求，否则不做 |
| 红线 | `push --force`、rebase / `amend` 已推送的提交、改写别人的分支 | 一律不做；检测到就停下 |

`gate` 每次 pass 都对 git 仓核一次「上游是否仍是 HEAD 的祖先」：amend 掉已推送提交、rebase、force push 之后它不再是，门禁当场 DENY。要越过这条线，只能由用户明确同意后写下 `loopctl.py rule "允许改写已推送历史：<原因>" --scope git`。

## 反模式

| 反模式 | 后果 | 拦截 |
|---|---|---|
| 手改 `state.json` 跳过门禁 | 假收敛，证据链断裂 | 封印校验 + 槽位 sha 记录 |
| 失败后直接 `rework` 不归因 | 同类返工反复出现 | `rework` 必须带 `--reason`；归桶表见 `VERIFY/rework-routing.md` |
| 无限重试同一假设 | 烧上下文、污染状态 | 连败超限即停，进 BLOCKED |
| `answer` 不沉淀规则 | 人工成本不下降 | 输出显式警告，metrics 统计无规则回答占比 |
| 用 `reset` 掩盖失败 | 历史被稀释 | `reset` 保留 history，metrics 计入重置次数 |

## 度量（证明 loop 真的在收敛）

从 `state.json` 的 `history` 现算，`status` 与 `view` 固定输出其中四个（`metrics :` 行）：

- **门禁次数**：`gate_pass` + `gate_fail` + `gate_deny` 事件总数
- **一次通过率**：首次门禁事件即 `gate_pass` 的阶段数 / 有过 `gate_pass` 的阶段数
- **升级次数**：`blocked` + `escalate` 事件数
- **回退分布**：`rework` 事件的目标阶段分布（含 `amend` / `constrain` 触发的强制重跑）

`status` 另有 `reworks : k/6`——整轮止损计数。

## 与 state-machine.md 的分工

- `control/state-machine.md`：**语义**——每个阶段的进入/退出条件、角色、动作、失败路径（人读）
- 本文件 + `loopctl.py`：**持久化**——把同一套语义落成可恢复的文件与命令（机读）

两者冲突时以 `control/state-machine.md` 的语义为准，`loopctl.py` 负责实现；改语义必须同步改脚本。

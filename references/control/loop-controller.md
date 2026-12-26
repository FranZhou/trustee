# Loop 控制器：让状态活过上下文，让 loop 不靠人复述

## 为什么 SDD 做不到"全交给 AI + 持续 loop"

Spec Kit / Kiro 这类 SDD 工具把流程拆得很清楚（constitution → spec → plan → tasks → implement），但有两个结构性限制：

1. **状态留在对话里。** 换会话、压缩上下文、隔天继续，AI 就不知道"上一轮卡在哪、试了几次、哪个门禁没过"，只能靠人复述。loop 一旦断线就不能续跑——这是"没法持续 loop"的机械原因，不是模型能力问题。
2. **门禁是人的节点。** 每个 phase 结束都要人点确认。人不在，流程就停。对 AI 来说，这不是"需要判断"，而是"需要许可"——两者应当分开。

本控制器把这两件事拆开：**状态外置成文件，许可外置成脚本结果**。人只在脚本判定为异常时被请出来做选择题。

## 三个外置

| 外置对象 | 载体 | 解决什么 |
|---|---|---|
| 流程状态 | `.trustee/state.json` | 断点续跑：新会话跑 `next` 即恢复 |
| 门禁结论 | 脚本 exit code（`gate pass/fail`） | 许可不需要人：脚本过即放行 |
| 尝试预算 | `attempts[state]` 上限 3（记 pass 被拦另有 `deny`，上限 5）；上次人介入后 AI 自驱 `rework` 总数上限 6 | 防止无限自愈烧上下文；到顶强制升级 / 整轮止损 |

**关键纪律：状态只能由 `loopctl.py` 改，门禁结果只能来自脚本。** AI 可以写代码、写文档、跑脚本，但不能手改 `state.json` 把 `fail` 改成 `pass`——那等于自己给自己发许可证。

**失败预算**：同层连续 `fail` 3 次，或记 `pass` 被门禁拦下 5 次 → `BLOCKED`；两条路径各自计数，任一次 `gate pass` 通过都清零，同一层反复换归因不重置（计的是「这一层卡了多久」）。这两个数字是当前校准值，不是方法论——约束是「连续到上限就停、把决策交还给人」。

**整轮止损**：层间来回 `rework` 会把目标层及下游的连败计数清零，同层预算管不住整轮打转。所以另计「上次人介入（`answer` / `veto` / `amend` / `constrain`）之后 AI 自驱回退」次数，上限 `MAX_REWORKS = 6`；到顶后下一次 `rework` 被拒并进 `BLOCKED`（`escalation.kind=budget`），打出「未完成交付」失败面（卡在哪层 / 未通过的验收项 / 已试回退与失败次数 / 下一步），`next` 与 `.trustee/README.md` 同步露出；人 `answer` 给新方向后回到原层、预算重新计。同样，6 是当前校准值，不是方法论。

**预检不计数**：`gate <STATE> pass --dry-run` 跑与正式 `gate` 相同的一套裁决，但不写 state、不计 `attempts` / `deny`、不落 `changed.txt` / `review-input.md`——通过 exit 0，会被拦 exit 1 并列出原因。拿不准产物过不过就先预检，修到预检通过再去掉 `--dry-run` 正式记——连败预算是留给「真试过还不过」的，不是用来赌的。

## 状态机

```
CHARTER → SPEC → SURVEY → DESIGN → IMPLEMENT → VERIFY → DONE
                                     ↑            │
                                     │            ├─ fail ─┐
                                     └──────────────────┘ │
                                        rework <目标> ────┘
                                                          ↓
                                      BLOCKED ← 同层连续失败到上限 / 不可逆取舍
                                         │
                    人工选择题 → answer ─┼─ stay    → 回到原状态（预算清零）
                                        ├─ rework  → 回退到上一层（清空该层及之后的门禁）
                                        └─ handoff → 停在 BLOCKED，由人接管
```

另一条不进 BLOCKED 的路：**可逆取舍**登记成 `pendings` 的一项，带着默认值继续跑。
`veto <ID> --choose B` 或窗口到期二选一，前者回退到提出它的那一层。

- 门禁 fail 之后的**唯一出口是 `rework <目标>`**：先归因（写进 `--reason`），再回到出问题的那一层，
  不许在当前层直接改代码。从 VERIFY 回退**不要求** evidence/convergence 已放行——测试挂了恰是
  它们还不存在的时候，在这里查产物齐全会把唯一的归因通道锁死。
  归因不需要一个中间状态来装：`--reason` 就是归因记录，`history` 里可查。
- `BLOCKED` 不是失败，是**交还控制权**：预算耗尽或越红线时进入，等人回答。
  每个选项都绑定一个 `action`，选"回退上层"就必须真的回退，选项文字不能只是装饰。
- `DONE` 只能从 VERIFY 门禁通过后进入；`enter DONE` 不能跳过任何一层。

## 命令

> 全局约定：`--root <项目根>` 可放在**任意位置**（与 `check_*.py` / `kickoff.py` 一致）；参数敲错时不只报 `unrecognized arguments`，还会打出当前状态与**现在能用的三条命令**——`BLOCKED` 下尤其重要：那里唯一的出路是 `status` / `answer` / `escalate`，而 agent 常常在 `gate --note` 上来回试。

| 命令 | 作用 |
|---|---|
| `init <feature> [--mode multi\|single] [--acceptance yes\|no]` | 建状态文件，初始 CHARTER；`--mode` / `--acceptance` 记录启动时用户选择（未显式选择取保守侧 `single` / `no`） |
| `status [--json]` | 当前状态、**执行模式（mode）**、**启动验收选择（plan）**、尝试次数、整轮回退计数、四个度量数（门禁次数 / 一次通过层数 / 升级次数 / 回退分布）、独立性未保证项、交付验收记录（DONE 后）、门禁结果、待答问题、已沉淀规则 |
| `mode [multi\|single] [--acceptance yes\|no] [--note ...]` | 查看或设置工作方式：执行模式（`multi` 多身份 subagent，各角色独立上下文、互相比对、发现问题上报 / `single` 单 agent，保守默认）与 DONE 后独立验收（`yes` 要 / `no` 不做，保守默认）。可只传其一；改动记 history，决定独立性声明怎么算与 DONE 后验收走法 |
| `brief <角色键> [--unit DS-xx]` | 按 `TASK_SPECS` 生成固定五段派单 brief（角色卡 / 目标 / 输入清单含上游交接单 / 产物与契约 / 完成判据）与交接单落点；阶段不符、`BLOCKED`、当前门禁已过、或前置角色交接单未落盘时拒绝（顺序闸，两种模式同一规则）；`coder --unit` 还会拒绝已完成单元/依赖未完成单元，并把当前单元记进 `state.units`（`status` / `next` 显示单元进度）；`--help` 列全部角色键 |
| `next` | **恢复入口**：输出下一步该跑什么、卡在哪，并打印当前模式与阶段角色、本阶段清单、已沉淀的规矩、`sources.md` 里可用的外部能力与「中途补充先分类再落盘」的归位入口 |
| `view` | 打印人那一页视图（`.trustee/README.md`，现算），并顺带重写它；不用记路径 |
| `enter <STATE>` | 推进；校验转移合法 + 当前层门禁已 pass。`enter DONE` 时结算未到期默认值；启动选择 `--acceptance no` 则直接记为跳过，`yes` 则提示做独立验收 |
| `accept --artifact <acceptance.md> [--note ...]` | **DONE 之后**登记可选独立验收：先核独立验收者交接单 `.trustee/handoff/DONE-acceptor.md`（四节齐全），再跑 `check_acceptance.py` 裁决记录（独立性、五小节、逐条验收表、独立执行、发现、结论自洽），通过后把结论（通过 / 有保留 / 不通过）与 artifact + sha 记进 state 封印；结论「不通过」也登记并按提示 `rework <SPEC|SURVEY|DESIGN|IMPLEMENT>` 开回退。不阻塞交付、不写 gates |
| `accept --skip [--note ...]` | 显式跳过可选交付验收并记下理由（不落 `acceptance.md`、不影响交付结论） |
| `gate <STATE> pass\|fail [--artifact] [--test-log] [--repo] [--run-checks] [--run-tests] [--trust-log] [--note] [--dry-run]` | 记 pass 时**自己跑产物校验器 + 状态级裁决脚本**，任一 exit≠0 即拒绝；`--run-checks` 先真跑 build 与 test 并各盖来源戳（`--run-tests` 是它的子集，只跑测试）；测试命令非零退出不直接拒：日志照样留下并登记，打 WARN 交给 `replay_gate` 相对基线裁决（只放过基线既有失败）；`--trust-log --note` 是显式降级；`--repo`（可重复）限定本轮端仓，`--test-log`（可重复）可写 `<仓>=<路径>`。fail 累计尝试，连败超限进 BLOCKED。`--dry-run` 预检：同一套裁决但不写 state、不计 `attempts` / `deny`、不落 `changed.txt` / `review-input.md`（`--run-checks` 仍真跑测试并留日志，只是不记状态）；通过 exit 0，会被拦 exit 1 并逐条列出原因 |
| `escalate "问题" --one-way --option "A\|做法（含代价）\|rework" [--recommend A]` | 不可逆取舍：进 `BLOCKED` 停下等人。第三段 `action` = stay / rework / handoff |
| `escalate "问题" --reversible --option "A\|默认做法" [--default A] [--window 4h]` | 可逆取舍：登记默认值后**继续跑**，窗口内可推翻，超时自动采纳。`--reversible` / `--one-way` 必填，没有默认路径 |
| `veto <Q-01> --choose B [--reason ...]` | 推翻可逆取舍的默认值：回到提出它的那一层，该层及之后的门禁全部作废（默认值已被下游用过） |
| `confirm <Q-01> [--note ...]` | 提前确认默认值，关掉窗口；不阻塞、不改状态 |
| `answer <字母\|序号> --rule "..."` | 回答 `BLOCKED` 的选择题并执行该选项绑定的动作，答案可沉淀为规则 |
| `rework <SPEC\|SURVEY\|DESIGN\|IMPLEMENT> --reason` | 门禁 fail 后定向回退，**清空该层及之后每一层的门禁**（一次 pass 是对当时那一版上游的裁决，上游改了就得逐层重跑）；`--reason` 即归桶结论；自驱回退到整轮上限（6）时拒绝并整轮止损进 BLOCKED；DONE 后验收不通过同样用它回到回退回合（同时作废旧验收记录） |
| `amend "新需求" [--reason ...]` | 把追加的需求写进 `.trustee/L0/CHARTER/change-log.md`，并强制回到 SPEC 重跑门禁；同时生成 `impact.md`（已有工件清单），VERIFY 的回看要求逐项处置 |
| `rule "项目规范" [--scope commands]` | 项目/工具约定沉淀到 state，并出现在 `.trustee/README.md`。不写项目根 AGENTS.md，不回退状态 |
| `constrain "新约束" [--reason ...]` | 约束变化写入 `.trustee/crosscut/CHARTER/constraints.md`，**发一个 `C-xx` 编号**，并回到 SPEC 重跑。编号是后来能否被裁决的唯一抓手：SPEC 必须转成 CON 挂到 RS，审查必须逐条表态 |
| `advice "执行建议" [--scope ...]` | loop 改进建议写入 `.trustee/feedback.md`，不改交付物、不回退；`enter DONE` 会报出累计条数 |
| `source "用户原话" --name X [--type skill\|mcp\|tool\|cli] [--provides ...] [--boundary ...] [--availability 可用\|不可用] [--id SRC-xx]` | 用户途中说「可以用 codegraph / 某 MCP / 某 skill 查 Y」等外部能力或信息源：自动在 `sources.md` 追加或更新 `SRC-xx`（标「用户补充」+ 原话留痕，缺省 `--type tool`、`--provides` 取原话、`--boundary` 写只读；写盘前过 `check_sources`）；`--id` 在原项补细节 / 改可用性，不新增编号；`next` 之后每阶段点名可用项，取用后记 `U-xx`。长期约定另用 `rule --scope tools`；不回退状态 |
| `archive <路径> [--label 名字]` | 把上一轮留下的一整套产物收进 `.trustee/archive/<名字>/`。层目录或 `层/阶段/` 目录、`state.json`、越界路径、重名一律拒绝 |
| `reset` | 状态被改坏或要重来时的**唯一出口**：回到 CHARTER、清空门禁与尝试次数，并记一条 reset 事件（不验链，因为链正是坏的那部分） |

用户补充是随机、逐句来的（一开始说不全很常见）：任何一句先按「改变了什么」归类——需求→`amend`、约束→`constrain`、长期规范→`rule`、外部能力/信息源→`source`、只改进 loop→`advice`、术语/取舍/边界理由→`charter.md` 对应节；一句跨多类拆开分别落位，拿不准用选择题问人，不能静默丢弃。`next` 每次都会把这套归位入口再打一遍，跨会话的 AI 不靠记忆也能接上。

`.trustee/` 根下只有七种东西：`state.json`、`README.md`、`feedback.md`、层目录、`archive/`、`.snapshots/`（非 git 项目的文件快照基线，见「版本管理红线」）、`handoff/`（角色交接单，两种模式都必写，`gate` 核本阶段齐全、DONE 的由 `accept` 核）。前三种是运行态（状态源、人的视图、执行建议），`archive/` 是**上一轮的唯一去处**——没有这个位置时，agent 会自己发明 `_previous_run_v2/` 之类的新目录，把整套旧工件混进运行目录，同一个 `spec.md` 出现两份，改错版本就是整轮返工。

工件路径按 `.trustee/<层>/<阶段>/` 组织（层决定回哪一层改，阶段决定谁产出），由 `scripts/paths.py` 统一解析；旧项目根目录与 `.ai-workflow/` 里的文件继续可读——只读回退，没有搬迁工具，新写入一律落 v4。状态文件同理，且读与写是两个入口：读 `paths.state_read_file()`（v4 优先，旧代 `.ai-workflow/state.json` 认），写只落 `paths.state_file()`——只认写入位的话，v1/v2 项目连 `status` 都起不来；写跟着读到哪写到哪的话，旧代项目永远升不到 v4。老项目第一次写入就在 `.trustee/state.json` 建出新基线，旧文件留在原地不再被读。用户只需要看 `.trustee/README.md`——它是 `state.json` 的视图，每次状态变更自动重写。

选项写法：`--option "A|改契约：代价一|rework"` ——分隔符前只认**单个字母/数字**作编号，
最后一段可写 `stay` / `rework` / `handoff` 绑定选后行为（省略即 `stay`）；
`"改|代价一"` 这种中文短标签会被当成说明文字并自动分配 A/B，界面上不会出现第二套编号。
`answer A`、`answer 1` 等价；`--recommend` 必须指向一个真实选项，越界直接报错；
`answer` 越界会列出可用选项，且状态留在 BLOCKED 等人重答，不忽略这次中断。

## 一个新会话怎么续跑

```bash
python3 "$TRUSTEE/scripts/control/loopctl.py" status   # 我在哪、试了几次、卡在哪
python3 "$TRUSTEE/scripts/control/loopctl.py" next     # 下一步跑什么
python3 "$TRUSTEE/scripts/control/loopctl.py" gate DESIGN pass --artifact workorders.md
python3 "$TRUSTEE/scripts/control/loopctl.py" gate DESIGN pass --artifact gwt.md
python3 "$TRUSTEE/scripts/control/loopctl.py" enter IMPLEMENT
```

`gate pass` 不是登记处，它跑两遍裁决：

1. **产物级**：该产物对应的校验器（`spec.md → check_spec + check_granularity`、
   `workorders.md → check_units + check_granularity`、`evidence.md → check_evidence` 等），
   任一 exit≠0 就拒绝放行并把失败原因打出来。没有登记校验器的产物名一律拒绝。
2. **状态级**：项目真实状态（见下表）。只验产物的话，VERIFY 可以在"测试全红"的代码上放行。

一个状态可以由多份产物共同担保，`enter` 时逐份核对 `GATE_REQUIRED_ARTIFACTS`，
只记了一份不放行。**「AI 说它跑过了」不再是可接受的输入**——否则整套门禁只是给人看的装饰。

这就是"持续 loop"的全部操作面。AI 不需要记住上一轮对话，只需要读状态文件。

## 与门禁脚本的绑定（`gate <STATE> pass` 实际执行什么）

| 状态 | 产物校验器（按 `--artifact`） | 状态级裁决（无条件执行） | 额外硬性要求 |
|---|---|---|---|
| CHARTER | — | `check_l0_anchor`（`raw.md` 指纹未变）+ `check_sources.py sources.md`（外部能力清点与取用记录，没有可用能力也要显式写）+ `toolchain-probe.py --root .`（五槽位各实测一遍，`test` 还要求能解析出用例） | 空项目 `exit 2` → 警告后放行，硬门槛留给 SURVEY |
| SPEC | `check_spec`（含链路分片 / Contract Edge / 端到端验收三表与 RS 归属、D-DATA 显式 `- 迁移：` / `- 查询范围：`、`## 歧义狩猎记录`）+ `check_granularity`（spec.md） | `check_l0_anchor` + `check_l0.py traceability.md --source <raw.md> --spec spec.md`（条款覆盖与 L0 承接；情态/量词缺失只打 `[WARN]` 不阻断） | `--artifact spec.md`，且 `traceability.md` 必须已产出 |
| SURVEY | `check_reality`（reality-audit.md：格式 + 现状语义 / 行为证据 / 意图判定 / 活跃性）+ `check_survey`（survey-ledger.md：13 类覆盖 / 原始输出行数 / 100% 处置 / 行为证据锚点 / 独立挑战 / 与 reality-audit 双向对账） | `verify_evidence.py reality-audit.md . --test-log <基线>`（声称的行号/命中数/基线数字回译核对） | 两份产物都要记 pass（`reality-audit.md` + `survey-ledger.md`）；必须有基线日志（`--run-checks` 或带来源戳的 `--test-log`），路径+指纹钉进 state；基线日志来源戳的 `git_head` 记为 `survey_base`（git 仓记 commit，非 git 项目记文件快照 `snap-…`；SURVEY 门禁复核与 VERIFY 的 `verify_evidence --at` 绑定这个基线） |
| DESIGN | 每份产物各跑 `check_units` + `check_granularity` | — | `workorders.md` **和** `gwt.md` 都要记 pass |
| IMPLEMENT | — | `replay_gate.py <基线> <当前> --require-green`；出口另写 `changed.txt`（git 仓用 `git diff --name-only <implement_base>` + 未跟踪文件，非 git 项目用 `snap-…` 文件快照与当前文件清单比对，带来源戳；`implement_base` 在 `enter IMPLEMENT` 时钉住为 `survey_base`，git 仓回退当前 HEAD，使实现轮内的修复提交仍计入清单）与 workorders 声明的文件对账（源码改了没声明 → 拒；测试/文档/工程文件不在源码对账里，但提交时仍须在「改动边界」或「测试分层」里申报，否则暂存区核对会拒），并生成 `review-input.md`（改动规模按 200/400 分档；测试缺口；返工热点；申报偏差；已有同名实现；结构原语分散；本轮约束 `C-xx`） | 当前日志须由 `--run-checks` 产出、或带来源戳（`<日志>.meta.json`） |
| VERIFY | 每份产物各跑对应校验器：`check_evidence`（evidence.md，含与 `changed.txt` 双向对账）、`check_review`（review.md，`OK(tool: …)` 要能在本轮日志里找到）、`check_convergence`（convergence.md）、`check_backcheck`（backcheck.md） | `replay_gate --require-green` + `rollup_coverage` + `verify_evidence` + `check_survey`（候选账本与 reality-audit 存在时复核双向对账） | 四份产物全要记 pass，缺一份 `enter` 即拒；`--run-checks` 跑 `build`、`test-log`（契约配置了 `lint` 时加跑 `lint`）并写 `build.txt` / `current_tests.txt` / `lint.txt` 及来源戳——`evidence.md` 的 build/test-log/lint 结论按来源戳与 SURVEY 基线判新增（build 告警新增 0、lint 新增 0），不能靠手写 PASS |
| DONE | `check_acceptance.py`（仅 `accept --artifact` 时执行） | — | 可选：交付后独立 subagent 的验收记录 `acceptance.md`（或 `accept --skip` 显式跳过）；它不是第七道门禁，不阻塞交付、不写 `gates` |

**角色卡**：每个 subagent 角色一张卡（`references/roles/`，10 张），是角色职责的唯一权威；`next` 在每个阶段头部打印本阶段角色卡路径。派单固定五段 brief（角色卡 / 目标 / 输入 / 产物契约 / 完成判据），由 `loopctl.py brief <角色键> [--unit DS-xx]` 生成并卡阶段内顺序；角色交回前自己写 `.trustee/handoff/<文件>.md`（四节：产出与落点 / 关键发现 / 未决与风险 / 对下游的约束；Perspective Writer 另含 `## 理解条目`；Coder 每个 DS 一份 `IMPLEMENT-<DS>.md`），`gate` 核本阶段交接单齐全（`check_handoffs`，两种模式同一规则），缺一份不放行；`mode` 只决定谁承担角色与独立性声明怎么写。卡与 `loopctl.MODE_ROLES`、`paths.ROLE_CARDS` 由 `check_release.py` 对拍。

**执行模式（`state.mode`，封印字段）与验收选择（`state.acceptance_plan`，封印字段）**：两项都在启动时由用户选定、不预设推荐（`kickoff.py --mode/--acceptance`、`init` 同名参数）；未选或无法问取保守侧 `single` / `no`，旧 state 缺字段同此。`multi` 下各角色由独立 subagent 身份承担，独立角色产物须声明 `独立 — 载体：<subagent 标识>`；`single` 下同一个 agent 依次承担全部角色，声明 `降级 — 原因：单 agent 模式` 是如实记录、不标告警。运行中 `loopctl.py mode [multi|single] [--acceptance yes|no]` 查看 / 重设（记 history；用户要改时 AI 重出选择框再执行它）；`status` / `next` / `view` 都露出当前模式、验收选择与「本阶段角色」。

**交付后的可选独立验收**：启动选择 `--acceptance yes` → `enter DONE` 后让未参与实现的 subagent 按 `references/L4/acceptance-card.md` 写 `.trustee/L4/DONE/acceptance.md`，再 `loopctl.py accept --artifact .trustee/L4/DONE/acceptance.md`（`check_acceptance.py` 裁决）；`--acceptance no`（或未选）→ `enter DONE` 直接记为跳过，仍可随时补做成 `accept --artifact`，也可 `accept --skip --note '<理由>'`。它不阻塞交付、不写 `gates`；结论、artifact 与 sha 记进 `state.acceptance`（封印保护），记录被改动会标失效；结论 `不通过` 时按提示 `loopctl.py rework <SPEC|SURVEY|DESIGN|IMPLEMENT> --reason '<根因>'` 回到回退回合（返工作废对应层及下游放行并清掉旧验收记录）。

**多端 / 多仓（需求工作区根下 `server/`、`app/` 各一个代码仓，可以是 git、其他版本管理工具或不带版本管理的普通目录）**：

- **交付仓从 SL 表推导**：`本轮改动` 片「端/仓库」列里的仓路径去重排序（`paths.delivery_repos`），不另记清单；`--repo` 不给时就是这些仓。单仓退化成一个 `.`，行为与老流程完全一致。
- **`--run-checks` 逐仓跑**：外层端仓、内层槽位，写出的日志按仓带键——`build.<仓>.txt`、`baseline_tests.<仓>.txt`、`current_tests.<仓>.txt`、`lint.<仓>.txt`（同一阶段目录；来源戳 `.meta.json` 里记 `repo`）。逐仓的 build/test 独立跑，命令取该端仓节的命令契约、cwd 是该端仓目录。
- **全仓日志门槛**：SURVEY / IMPLEMENT / VERIFY 记 pass 时，每个交付仓都要有一份当前日志——只交一个仓的会被拒并点名「还缺端仓: …」，不能拿一个仓的回归裁决顶另一个仓。`--test-log` 可重复；日志归属依次认 `<仓>=<路径>`、来源戳的 `repo`、按位置与 `--repo` 一一对应。
- **state 按仓记**：`baseline_log` / `current_log` 为 `{"repos": {"<仓>": {path, sha}}}`，`survey_base` / `implement_base` 为 `{"<仓>": "<基线标识>"}`（git 仓是 commit sha，非 git 项目是 `snap-…`）；provenance 多仓同样收在 `repos` 下（顶层 `verified` 为各仓全通过）。单仓仍写老格式，`status` 多仓时逐仓打印来源（`[server] 日志来源: 已验证`）。
- **VERIFY 多仓产物**：`evidence.md` 的「必要检查」按端仓各一行（`build@server` / `build@app`）、Contract Edge 按侧给结果；`verify_evidence.py` 用 `--at server=<基线标识> --at app=<基线标识>` 逐仓铺快照叠成需求根视图、`--test-log` 可重复并按各仓通过数之和核对基线总数；`review-input.md` 的改动清单与热点逐仓算。

**暂存区检查、提交范围检查与「上游祖先」检查只对 git 仓生效。** 非 git 项目（hg / jj / svn / 无版本管理目录）没有暂存区与可改写的历史——`check_commit_scope` 在没有 git 仓时直接跳过，基线靠 `.trustee/.snapshots/<snap-…>/` 文件快照（见下节「版本管理红线」）；改动清单、申报对账、review-input 里除历史返工外的一切照常工作。

**暂存区在每一次 `gate pass` 与 `enter DONE` 都核**，不再只挂 IMPLEMENT 出口：那时暂存区往往还是空的，
AI 先过门禁、事后再 `git add`，检查就永远看不到那一步。`.trustee/` 产物、被 `.gitignore` 命中仍被 `add`、
设计未申报的文件，一律拒——diff 只证明工作区改过什么，暂存区才决定哪些行进历史。

**暂存区为空时不拦，但也不装作查过**：只要这一轮真有改动（workorders 声明过文件，或 `changed.txt` 非空），
就报一句「此刻没有可核对象」。空集恒真的检查给出的绿灯是虚假通过——实测现场全程没 `git add`，
十几次门禁一路全绿，而那正是最需要看一眼的情形。

**技能自己的家目录不算这一轮改动**：`.workbuddy/`、`.claude/`、`.codex/`、`.cursor/`、`.agents/`
从 `changed.txt` 与提交范围里一并排除。`install.sh --project` 会把整个技能装进项目（实测 588 个文件），
否则 IMPLEMENT 出口立刻 DENY「改了 217 个设计没声明的源码文件」——一条由安装行为触发、与需求无关的拒绝。

`--require-green` 的含义是"**现有通过项零回归且不新增失败**"：不在基线既有失败中的 FAIL 一律否决；基线里本就失败的用例仍 FAIL 不算本轮回归，但会逐条列出且不算全绿，删/改名/跳过它照样否决。
`replay_gate` 的 `--allow-changed` 清单由 `loopctl` 每次从 `gwt.md` 的
`基线变更：<case> — 理由/决策人/依据` 读出，不接受命令行临时豁免，也不接受基线里不存在的用例。

`gate` 记录的是**脚本 exit code 的结论**，不是 AI 的判断。没有跑脚本就 `gate pass`，等于伪造许可证——返工诊断里单列一类"伪造门禁"。

**仅靠这句声明拦不住伪造**，所以它被做成了机制：SPEC / SURVEY / DESIGN / VERIFY 记 `pass` 时必须带 `--artifact <产物>`，且该文件必须存在；脚本记录它的 SHA-256 前 16 位。

| 情况 | 行为 |
|---|---|
| 无 `--artifact` 记 pass（SPEC/SURVEY/DESIGN/VERIFY） | 拒绝，并给出该层应放的产物名 |
| `--artifact` 指向不存在的文件 | 拒绝——为不存在的产物放行是最隐蔽的伪造 |
| `gate` 产物名没登记校验器 | 拒绝——未知产物不能获得放行 |
| SURVEY 记 pass 没带 `--test-log` | 拒绝——基线是后面所有回归裁决的唯一输入 |
| 日志旁边没有 `<日志>.meta.json` | 拒绝——没有来源戳的日志无法证明来自一次真实执行，复制基线成当前即可通过 |
| sidecar 的 `log_sha` 与日志不符 / 那次 `exit≠0` 且日志里解析不到任何失败用例 | 拒绝——日志在执行后被改过，或那次命令根本没跑对（输出不是逐 case 日志）。`exit≠0` 但日志里确有失败用例是合法的：基线带既有失败是常态，是否放行由 `replay_gate` 相对基线裁决（只放过基线既有失败；新增失败一律否决，删除/改名/跳过既有失败也否决） |
| IMPLEMENT/VERIFY 记 pass 不带 `--test-log`，但上次登记的那份日志内容变了 | 拒绝——这次没有新执行，裁决依据只能是登记时那份；改了它就不再是那次执行的产物（连 sidecar 一起伪造也拦得住） |
| `--trust-log` 没配 `--note` | 拒绝——降级可以，但要留下可复查的理由，且会长期显示在 `status` |
| 「改动边界」列的文件与 `changed.txt` 对不上 | 拒绝——改了没申报是夹带，申报了没改是谎报；既不在 git 仓、也建不了文件快照（旧布局项目）时只告警，不生成清单 |
| 质量维度标了 `OK(tool: …)`，但本轮日志里没有那条命令/测试 | 拒绝——没跑过的检查写成跑过，比不写更糟 |
| 暂存区里有 `.trustee/` 产物 / 被 ignore 仍强加 / 设计未申报的文件（仅 git 仓） | 拒绝——源码对账看不见它们，`git add` 那一步正是它们进来的地方 |
| 上游分支不再是 HEAD 的祖先（rebase / amend 已推送提交 / force push；仅 git 仓） | 拒绝——这是本流程唯一回滚不了的操作；用户明确同意后写 `rule "…" --scope git` 才放行 |
| 手改 `state.json` | `status` 报「chain 校验失败」，`enter`/`gate`/`next` 一律拒绝，只能 `reset` |
| `enter` 时该层多份产物只记了一份 | 拒绝，并逐份列出该跑的 `gate ... pass --artifact` |
| IMPLEMENT/VERIFY 拿不到基线或当前日志 | 拒绝，并提示 `test-log` 槽位导出命令 |
| 放行后产物又被修改 | `status` / `next` 标 `STALE`，`enter` 拒绝推进，要求重跑门禁 |

第三条是关键：没有它，"门禁 pass"只证明"某一刻某次运行通过过"，而文档在那之后可以被随意修改，旧绿灯继续为新版本背书——这正是 OpenFastTrace 用 `predated` / `outdated` 想解决的问题，我们把同一原则下沉到了状态机层。

## 什么仍然必须人

自动化边界由"能否被脚本确定性判定"划：

判据不是「AI 有多不确定」，而是**改错了收不收得回来**：

|  | 有锚 / 能回滚 | 无锚 / 不可回滚 |
|---|---|---|
| **处置** | AI 定默认值直接做，记一次否决窗口 | `BLOCKED`，停下等人 |
| **典型** | 排序口径、空值归类、字段命名、错误码选择 | 数据迁移、对外契约、删数据、计费、法务口径 |

- **可自动**：格式、覆盖、模糊词、依赖环、回归、完成度反推、证据强度、一切可回滚的取舍
- **必须人**：不可逆的高风险决策（删数据/改协议/计费口径）、L0 内部矛盾、预算耗尽的 BLOCKED、连败触顶的机制失效

为什么不是「不确定就问」：可逆的当不可逆问，人会被打断到不再看；不可逆的当可逆自己定，就没人批准过。
两种错法代价不对称，所以 `escalate` 必须当场表态，没有默认路径。

人的介入形式固定为选择题：`问题 + 已尝试 + 根因假设 + 2–3 选项及代价 + 推荐项`。回答必须带 `--rule`，否则同类问题会再问一次——这是人工成本单调下降的唯一机制。可逆项的默认值也要在交付时逐条列出，理由相同：没人反对不等于没人知道。

## 版本管理红线：写历史是本流程唯一回滚不了的动作

**本流程不绑定 git。** 门禁只要求两件事：有一个能复算的**基线**（`survey_base` / `implement_base`），以及一份由基线现算的**改动清单**（`changed.txt`）。git 仓直接用 `git diff` + 未跟踪文件；非 git 项目（hg / jj / svn，或完全不用版本管理工具的普通目录）由 `loopctl` 在 `enter SURVEY` / `enter IMPLEMENT` 时建一份文件快照——`snap-<12位>`（由仓名与文件 sha256 清单哈希得出），放在 `.trustee/.snapshots/<snap-…>/`（清单 `<sid>.manifest.json` + 文本文件副本），改动清单由快照清单与当前文件清单比对得出（新增 / 修改 / 删除都算）。快照不是版本历史，只服务门禁；不再被 `survey_base` / `implement_base` 引用的快照随 `save()` 自动清理。

以下三档针对 git 仓（其他版本管理工具按同样的不可逆性理解）；非 git 项目没有可改写的历史，这块检查自然跳过：

| 档 | 命令 | 默认 |
|---|---|---|
| 可自行做 | `add` / `commit` / `status` / `diff` / `log` | 允许 |
| 要问 | `push`、`reset --hard`、`checkout --`、删分支、装 hook | 除非用户当次明确要求，否则不做 |
| 红线 | `push --force`、rebase / `amend` 已推送的提交、改写别人的分支 | 一律不做；检测到就停下 |

`gate` 每次 pass 都对 git 仓核一次「上游是否仍是 HEAD 的祖先」：amend 掉已推送提交、rebase、force push 之后它不再是，门禁当场 DENY。要越过这条线，只能由用户明确同意后写下 `loopctl.py rule "允许改写已推送历史：<原因>" --scope git`——一句话、留痕、下次还生效。

## 反模式

| 反模式 | 后果 | 拦截 |
|---|---|---|
| 手改 `state.json` 跳过门禁 | 假收敛，证据链断裂 | 门禁记录含 `at`/`artifact`，审计可查 |
| 失败后直接 `rework` 到上一层，不归因 | 同类返工反复出现 | `rework` 必须带 `--reason`；归桶表见 `L4/rework-routing.md` |
| 无限重试同一假设 | 烧上下文、污染状态 | 连败超限即停，进 BLOCKED |
| `answer` 不沉淀规则 | 人工成本不下降 | 输出显式警告，metrics 统计无规则回答占比 |
| 用 `reset` 掩盖失败 | 历史被稀释 | `reset` 保留 history，metrics 计入重置次数 |

## 度量（证明 loop 真的在收敛）

从 `state.json` 的 `history` 现算，`status` 与 `view` 固定输出其中四个（`metrics :` 行）：

- **门禁次数**：`gate_pass` + `gate_fail` + `gate_deny` 事件总数
- **一次通过率**：首次门禁事件即 `gate_pass` 的层数 / 有过 `gate_pass` 的层数
- **升级次数**：`blocked` + `escalate`（不可逆提问）事件数
- **回退分布**：`rework` 事件的目标层分布（含 `amend` / `constrain` 触发的强制重跑；SPEC 多＝理解问题；DESIGN 多＝拆解问题；IMPLEMENT 多＝实现问题）

`status` 另有 `reworks : k/6`——整轮止损计数（上次人介入后 AI 自驱回退）。还没落进自动输出的：规则沉淀率（带 `--rule` 的 `answer` / 总 `answer`）、跨 feature 的升级率、五维评分——这些是人工采集/评审口径（见 `control/metrics.md`），别当成已自动统计。

## 与 state-machine.md 的分工

- `control/state-machine.md`：**语义**——每个状态的进入/退出条件、角色、动作、失败路径（人读）
- 本文件 + `loopctl.py`：**持久化**——把同一套语义落成可恢复的文件与命令（机读）

两者冲突时以 `control/state-machine.md` 的语义为准，`loopctl.py` 负责实现；改语义必须同步改脚本，否则状态机会说谎。

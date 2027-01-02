# CHANGELOG — trustee

给**从上一版升上来的人**看：这一版为什么改、你要动什么、怎么确认改对了。

设计理由与判据全文在 `README.md`（是什么、怎么用）、`SKILL.md`（执行协议）与 `references/`（规格正文）。
这里只写变化与代价。版本号随合并提交递增：一次合并涨一个 minor。
没做的事不进本文件：未采纳的方案、放弃的选项只留在 commit message 里。

## [3.1.0] — 2027-01-01

修 3.0 全流程真实验证暴露的缺陷：共享账本按节记账、SURVEY 基线复用、设计出口补齐 rollup 与
证据钩子路径校验，以及门禁重记与多端暂存路径的边界修正；并在 IMPLEMENT 单元出口补上由独立上下文
执行的代码审查，让代码质量问题在写码时被发现与处置，不拖到验收之后；不改变门禁判定口径与阈值。

### 为什么改

- **共享账本按整文件判过期，下游一追加就死锁**：`traceability.md` 由 SPEC / DESIGN / VERIFY
  三个阶段的写者按节追加，整文件 sha 会把下游追加 L2/L3/L4 判成上游被改，阶段退回、重跑又不收敛。
- **重记阶段门禁会连带作废下游**：槽位内容其实没变（只重记账本或重过同内容槽位）也会
  `invalidate_from` 下游全部放行，已通过的实现单元和证据被迫重做。
- **重记 SURVEY 会拿实现后的代码覆盖基线**：`--run-checks` 在重记 SURVEY 时重跑测试并写回
  `baseline_tests.txt`，基线从此不再代表动手前的源码。
- **设计出口漏裁决**：DESIGN 门禁没接 `rollup_coverage`（挂错上游/覆盖缺口拖到 VERIFY 才暴露）；
  证据钩子点名的带路径文件既不核存在也不核改动边界，拼错文件名一路漏到实现期。
- **几处门禁盲区与噪音**：带 docstring 的 unittest 用例分行输出被解析器静默漏计；测试文件里
  注释提到 `XCTSkip` 等词被当成新增跳过标记；共仓多端（monorepo）的暂存路径被重复加端仓前缀；
  `next` 按文档顺序而非依赖顺序列单元，且把 `IMPLEMENT-<DS>.md` 当缺失文件原名报出。
- **代码质量在 loop 里没有 owner**：唯一一次独立审查在 VERIFY 末尾，对着契约与原文审——
  命名、重复、死代码、错误处理、边界这类问题只能落 P2；而 P2 又「不需要进处置表」，
  等于被制度性放过，事后另起一轮 code review 才能找到，而且那时 diff 已经堆完、修起来最贵。
- **P2 的「可留空」不是分级，是漏网**：P2 恰恰是代码质量问题的主要形态；不处置，
  审查者写了也没有任何人接。

### 改了什么

- **共享账本按节判**：`ledger_section_sha` 分节时剥掉节尾空行、节间互不影响；
  `ledger_section_present` / `ledger_pending` / `ledger_gate_reasons` 按节核存在与变更；
  `current_stage` 把账本待重记算入阶段未完成；`record_ledger_sections` 只记 `sections` 不记整文件
  `sha`，缺节不记空哈希；`gate <阶段>` 在槽位已过但账本节待重记时借道本阶段产物槽位触发阶段级刷新；
  `status` / `next` / `render_view` 显示「共享账本某节待重记」与重跑命令，`next` 返回 1。
- **下游失效只在内容真变时发生**：`_slot_pass_changed` 按槽位类型比较 sections / 逐仓 sha / 整文件
  指纹，内容未变的重记不再 `invalidate_from` 下游。
- **SURVEY 复用已登记基线**：`baseline_log` 已登记时重记 SURVEY 跳过自动 checks 并打 NOTE，
  日志走「上次登记的那份」回填，不覆盖基线日志。
- **DESIGN 门禁接 `rollup_coverage`**：`gwt.md` 的产物检查增 `workorders.md` 输入并执行
  `rollup_coverage.py traceability.md --units workorders.md --gwt gwt.md`。
- **证据钩子文件路径校验**：`check_units.py` 对 `gwt.md` 证据钩子字段（含续行）里带路径的文件名，
  要求仓库中已存在或在某个 DS 的『会改的模块』里申报过，否则在设计出口拦下。
- **门禁解析与提示修正**：`replay_gate.py` 的 unittest 解析按行回看下一行（覆盖带 docstring 的用例）；
  跳过标记识别忽略 `#` / `//` / `/*` 注释里的词；`staged_files` 按 git 仓根换算需求根相对路径并去重；
  新增 `ordered_units` 依赖拓扑排序（`next` / `units_progress` / 阶段槽位顺序），`next` 把逐单元
  占位符展开为真实单元与缺失清单。
- **IMPLEMENT 单元出口的代码审查**：新增角色卡 `references/roles/code-reviewer.md`（IMPLEMENT
  第二个角色，`MODE_ROLES` 与 `ROLE_CARDS` 登记）；每个改源码的单元在 gate 前由独立上下文只审
  本单元 diff（只读代码、不看契约；契约合规仍归 VERIFY 的 Reviewer）。`brief code-reviewer --unit`
  以 Coder 已写完的单元记录为前置、闭环后拒绝再派；`brief coder --unit DS-xx --fix` 按发现的处置
  返修未放行的单元。检查表复用 VERIFY 已收的八维与八类（只取代码语境）+ 两条机械核对（新增定义
  符号全仓同名 / 测试改动删弱断言），分级与 `verify.md` 同一张表；`single` 模式下该步只是按卡
  自查（声明写降级），不冒充换人审；两层审查分工写进 `verify.md` 与 Reviewer 卡。
- **`## 代码审查` 节的结构保底**（`gate coder_unit` 核）：`- 独立性：` 声明 → `### 发现`
  （`| Q-n | 文件:行 | 级别 | 现象与依据 |` 表，或无 `- 无实质发现 — <理由>`）→ 每条 Q 在
  `### 处置` 有 `已修 / 不修：理由 / 关掉：理由` 与依据（P0/P1 不能写「不修」）→ `- 复核：通过`。
  `next` 按单元状态给出派审 / 返修 / 复核命令。脚本判不了代码质量本身，只判这一层有没有发生、
  发现有没有被接住。
- **预算与止损**：1 轮审查 + 1 轮修复 + 只复核原发现；新发现进 `## 交接` 的未决与风险（evolve
  候选）、不开下一轮；只修能说出「改了什么、怎么证明」的条目。
- **VERIFY 的 P2 不再可留空**：`check_review.py` 要求 P0/P1/P2 全部在 `## 处置` 有行
  （已改 / 不修：理由 / 关掉：理由；P0/P1 不能「不修」），裁决仍只被 P0/P1 抬为 NEEDS CHANGES；
  模板、`verify.md`、`verify-card.md`、Reviewer 卡同步。
- **自测矩阵**：新增 8 个用例集 / 9 条检查（`ledger-sections`、`survey-reuse`、`design-hook-paths`、
  `replay-docstring`、`monorepo-staged`、`units-order`、`skip-comment`、`code-review-unit`）；
  `selftest --seed-handoffs` 为单元记录铺合规的代码审查节；现为 631 条检查 / 181 个用例集。

### 升级要做什么

- **对已有 3.0 项目重记一次共享账本**：分节哈希改为剥节尾空行后，已登记的 `sections` 会先判失效一次。
  按 `loopctl.py status` 提示在对应阶段执行 `loopctl.py gate <阶段> pass` 重记即可；工单、代码与产物内容不用改。
- **正在 IMPLEMENT 的项目**：每个单元的 `IMPLEMENT-<DS>.md` 要有 `## 代码审查` 节才能过 `gate`。
  已实现但未放行的单元先派一次 `loopctl.py brief code-reviewer --unit DS-xx`（无发现写
  `- 无实质发现 — <理由>`，节内含 `- 独立性：`）；已放行的单元不用回填。
- **review.md 的 P2**：已写好的 `review.md` 里若有 P2 发现而 `## 处置` 没对应行，需补行
  （已改 / 不修：理由 / 关掉：理由）。
- 其余脚本与命令用法不变。

### 验证

- `python3 scripts/dev/selftest.py --strict-tools`：631 checks, 0 unexpected。
- `python3 scripts/meta/check_release.py --root .`、`check_doc_commands.py --root .`：全部通过（232 条文档命令）。

## [3.0.0] — 2026-12-26

流程对象收敛为**槽位**：33 个槽位写在 `scripts/model/slots.py` 一张表里，阶段只是槽位的分组标签；
目录改为 `.trustee/<阶段>/<产物>` 一级布局，状态文件升到 v4，命令面去掉 `enter` 与 `--artifact`，
交接并入产物末尾。这是一次不做向下兼容的结构重排：旧项目的状态与工件不会被读取。

### 为什么改

- **流程描述有三份，彼此对不上**：阶段清单、层归属、门禁脚本各维护一份「有哪些产物、谁裁决」，
  改一处就要追另外两处；产物新增或合并时最常漏的是视图、索引与门禁分发。
- **两套坐标系同时存在**：「五层」回答改哪里，「阶段」回答什么时候做，但目录、ID 前缀、追溯矩阵
  和门禁在不同地方各用其中一套，读一份产物要先做一次心算映射（同一个阶段可能产两层工件）。
- **交接单是独立文件却与产物同生命周期**：`.trustee/handoff/` 让「一次写入」变成两处落盘，
  角色交回时容易忘写、重跑时容易留旧单，门禁还要额外核一份不承载内容的清单。
- **状态记录的是「走到哪」的结果，不是「凭什么走到这」的证据**：顶层 `state` / `mode` / `gates`
  与产物互不校验，手改状态或重跑旧的 `enter` 就能越过尚未裁决的产物。
- **命令面要求人给出行动目标**：`enter <阶段>` 与 `gate … --artifact <路径>` 把「阶段推进」
  变成需要额外维护的状态位，而不是从槽位结果自动派生的事实。

### 改了什么

- **槽位单表（`scripts/model/slots.py`）**：33 个槽位，每个槽位一行定义 `stage / kind / producer /
  inputs / gate / template / reader / block / optional / handoff / shared_ledger`；目录、`next` /
  `brief` / `gate` / 视图 / 两张索引表全部由这张表现算，不再另存映射表。
- **`.trustee/<阶段>/<产物>` 一级布局**：`CHARTER / SPEC / SURVEY / DESIGN / IMPLEMENT / VERIFY / DONE`
  七个阶段目录，根下只留 `state.json`、`README.md`、`feedback.md`、阶段目录、`archive/`、`.snapshots/`；
  删除 `.trustee/handoff/` 与旧层目录；`paths.py` 只解析这一处，不再回退旧代布局。
- **状态文件 v4**：`slots[<槽位 id>] = {result, at, note, sha, provenance, sections, repos, units}`、
  `policy = {mode, acceptance, survey_base, implement_base}`、`attempts[阶段]` / `deny[阶段]`；
  删除顶层 `state` / `mode` / `gates` / `units` / `acceptance_plan` 等字段。
- **阶段由槽位结果派生**：`current_stage(state)` = 第一个仍有必过槽位未通过的阶段；`gate <阶段> pass`
  一次裁决该阶段全部待过必过槽位，`gate <槽位> pass` 只记该槽位；`gate VERIFY pass` 收口进 `DONE`；
  `DONE` 是终点，`gate DONE` 被拒；移除 `enter` 与 `gate --artifact`。
- **交接并入产物**：`handoff=True` 的槽位在产物末尾写 `## 交接` 四节（产出与落点 / 关键发现 /
  未决与风险 / 对下游的约束），视角槽位以 `## 理解条目` 表为交接体；`gate` 核本阶段交接槽位的节完整。
- **流程对象调整**：`perspective-merge.md` 进 SPEC 槽位（`perspective_merge` 判三视角消解）；
  `IMPLEMENT-<DS>.md` 为逐设计单元槽位（`block=per_unit`，进度记在
  `slots["IMPLEMENT-<DS>.md"].units`）；基线/测试日志为逐仓槽位。
- **`optional` 拆成三种来源**：不再是布尔——必过写 `None`；`advisory`（无裁决器的辅助自检，
  `requirements-checklist.md`）、`event`（事件触发才落盘：`change-log.md` / `constraints.md` /
  `impact.md` 与 IMPLEMENT 出口现算的 `changed.txt` / `review-input.md`）、`policy`（策略或命令契约
  决定：`acceptance.md` 看 `policy.acceptance`，build/lint 日志看 `commands.md` 是否配置）。
  `check_release.py` 校验枚举合法性，`ARTIFACT-MAP.md` 的必过列直接标出来源。
- **返工落点由阶段表派生**：`slots.STAGE_TABLE` 逐阶段声明 `reworkable` 与例外理由；
  `REWORK_TARGETS` 只含 `SPEC / SURVEY / DESIGN / IMPLEMENT`，`back_to()` 按阶段序取前一阶段；
  `CHARTER` 是立项锚不可回退、`VERIFY` 是终点前复核不是可重跑目标、`DONE` 是终点。`loopctl`
  删除 `BACK_LAYER` / `REWORK_SOURCES` / `REWORK_TARGETS` 常量，指令与升阶文案同源。
- **命令面**：`brief <角色键> [--unit DS-xx]` 按槽位 `inputs` 生成派单；`gate <槽位|阶段>`
  `accept --artifact|--skip`、`mode`、`status` / `next` / `view` 全部按 v4 状态与槽位表渲染；
  角色卡 10 张重写为槽位产物与 `## 交接` 口径。
- **文档与模板按阶段分桶**：`references/<阶段>/` 与 `assets/<阶段>/`（`CHARTER / SPEC / SURVEY / DESIGN /
  IMPLEMENT / VERIFY`），跨界文档留 `crosscut / control / roles / meta`；`DOC-MAP.md` 表 A/B/C 与
  `ARTIFACT-MAP.md` 槽位总表由 `paths.py --write-doc-map` / `--write-artifact-map` 重生成；
  `README.md`、`SKILL.md` 与 `references/` 全部同步为槽位 / 阶段口径。
- **`scripts/` 也按阶段分桶**：判据脚本从 `L0 / L1 / L2 / L4 / AS-IS` 移到
  `CHARTER / SPEC / SURVEY / DESIGN / VERIFY`（`paths.SCRIPT_BUCKET` 登记，桶名与 `references/` 同名；
  跨界工具留 `crosscut / control / dev / meta` 与 `model/`），仓库路径里不再有层号目录；文档、模板、
  自测与 `README.md` 里的脚本路径同步，`check_release.py` 补「脚本登记不落后于目录 + 声明桶与文件位置
  一致」两项自检。
- **槽位 / 阶段 / 追溯层三者边界单独成文**：新增 `references/crosscut/slots-vs-layers.md`——
  槽位是唯一对象、阶段是槽位的分组与推进单位、追溯层（L0–L4）只剩需求链语义；给出对照表
  （追溯层 ↔ 承载槽位 ↔ 阶段 ↔ 门禁）、旧说法迁移表、仍保留 `L0–L4` 字面的契约位置
  （`traceability.md` 固定节标题、ID 前缀、完成度公式），并说明 `G1/G2/G3`
  只是阶段出口代号。登记进 `paths.CROSS_DOCS` 并重生成 `DOC-MAP.md` / `ARTIFACT-MAP.md`。
- **全量文档按槽位口径复核**：跨阶段规则、状态机、loop、度量、阶段方法、角色卡与模板中把
  「层」当阶段 / 目录 / 返工目标的写法统一改为槽位或阶段名（回写 `spec.md`、`rework DESIGN`、
  同一阶段连败等），追溯层只在需求链语义处出现；`layer-model.md` 的断链与位置、`naming-system.md`
  的「唯一事实来源」职责表、`rework-routing.md` 的判定表表头同步更新。
- **一致性核对与瘦身**：`README.md` 重排为「为什么值得用 → 全貌 → 五条追溯层 → 槽位 → 一条需求怎么走完 →
  快速开始 → 运行中补充 → 何时找人 → 产物与目录 → 三类读者 → 资料怎么找 → 验证 → 常见问题」，
  与 `SKILL.md` 去重（仓库结构并入「资料怎么找」）；`convergence.md` 模板与 golden 夹具删去已迁往
  SPEC 的「理解视角比对」节；角色卡、`state-machine.md`、`verify.md` / `verify-card.md` 统一
  `perspective-merge.md` 与 `--part merge` 的归属、`convergence.md` 的 loop 持有者口径，以及
  「独立性产物」与 `INDEP_ARTIFACTS` 的同一份清单；旧层号 / 旧路径 / 旧命令引用按槽位与阶段重述。
- **旧名兼容分支清掉**：3.0 既不读旧布局也不读旧格式，脚本里还认旧名的读取分支一并删除——
  `rollup_coverage.py` 的四层追溯模式与旧节名、`check_spec.py` / `check_units.py` 的旧 ID 前缀
  （`R-` / `W-` / `U-` / `T-` / `G-` / `N-`）与旧维度别名（`D-DESIGN` / `D-UI` / `D-LOGIC`）、旧中文视角名，
  `check_evidence.py` 的旧 `sha256` 字段，`toolchain-probe.py` 的 `--emit-agents`；`naming-system.md`
  迁移表由「旧 → 新 → 兼容」改为两列对照。
- **`SKILL.md` 瘦身**：把已在 references 逐字存在的说明（独立性矩阵、Flow Views 四视角定义、brief 五段
  与交接细节、SURVEY/VERIFY 细目）压成结论加指针，35.2 KB → 30.3 KB（行 236 → 222）；数字锚点与
  命令示例不变。
- **角色卡必读加方法论、设计卡给正例**：10 张 `references/roles/*.md` 的 `## 必读输入` 补
  `references/crosscut/methodology.md`（开工前对齐四条工作立场、风险优先、何时自己定 / 何时停）；
  `references/DESIGN/design-card.md` 新增「写得好是什么样」两段正例（DS 块、AC 块，取自 golden 夹具，
  可整份看），把「常见被拒 → 修法」的避坑表配上正向范本。
- **链接 L1→L2 / L2→L3 改由块头派生，不再手写**：`traceability.md` 删掉 `## 链接 L1→L2` /
  `## 链接 L2→L3` 两节（仍在原文件的是 `## 链接 L0→L1` 与 L4 实现证据表）；`rollup_coverage.py` 新增
  必传参数 `--units <workorders.md> --gwt <gwt.md>`，链接由 DS 块的 `parent` / `关系` 与 AC/REG 块的
  `parent` / `类型` 直接派生，判定口径不变（挂错上游、漂移、孤儿、缺口、传递缺陷照旧）。
  `check_units.py` 删 `check_relations()`，关系枚举与「标 `[新增]` 须在块内写 `- 回写：<哪条 + 来源>`」
  并入 DS 块校验；`slots.LEDGER_PARTS["DS+AC"]` 去两张链接表节名；`loopctl` 门禁命令、模板、
  designer 卡、`layered-traceability.md` / `verify.md` / `tooling-map.md` / `document-architecture.md`
  与夹具、e2e 脚本同步；新增 `links-derived` 用例（3 条检查：挂错上游、`[新增]` 缺回写来源、缺
  `--units`/`--gwt` 被拒）。
- **交付后自主演进（`loopctl.py evolve`）**：一轮 = 一个可验收增量，轮内门禁不放松，
  演进发生在轮之间——`DONE` 之后可从已落盘残差选方向开下一轮：`evolve "<方向>"
  --from <产物>:<锚点>`，只认 `另一轮` 切片 / 目标复核处理去向 / 残余风险 / P2 /
  验收发现 / `feedback.md` 建议，锚点须在产物里找得到；写 change-log（来源
  `ai-evolve` + 出处）、把 `impact.md` 处置退回待确认、作废 SPEC 及下游并清旧验收，
  回到 SPEC 重跑；不记 `rework`、不吃返工预算，原文之外的新需求仍走 `amend` 或升级。
  `next` 在 DONE 列出候选取向；新增 `evolve` 用例。口径见
  `references/crosscut/methodology.md`「持续演进：每一轮都是下一轮的起点」。
- **方法论层面引导持续演进**：`methodology.md` 工作立场从三条加到四条——新增「持续演进，小步复利」
  （每轮交付可验收增量、把已看见的改进落进产物去处、每轮至少一个可观察维度变好、经验沉淀复利）；
  「轮间演进」重写为「持续演进：每一轮都是下一轮的起点」，给出四类改进维度（需求/结果、风险、
  结构与成本、验证强度）与「什么算有效演进 / 什么时候停 / 演进要有复利」；「怎么算完成」补
  「完成是按轮的」（范围外写去处不算欠账，范围内不许拿「下一轮再说」开缺口）；反模式补
  「把一次交付当最终版」「把演进做成原地打磨」。README 工作立场、10 张角色卡的必读说明、
  SKILL 与 `state-machine.md` 同步。
- **文档一致性收口**：README / SKILL 脚本清单补上 `slots.py`（4 + 17 + 7 = 28）；SKILL 内链
  锚点修正；「`DONE` 是终点」统一为「本轮终点（之后可用 `evolve` 开下一轮）」并补进 README 流程说明；
  `rollup_coverage.py` 与 `tooling-map.md` 残留的「链接表」措辞改指块头派生；方法论第 4 条立场收紧，
  不再与「持续演进」整节重复。
- **方法论在阶段之间贯通**：`IMPLEMENT` 决策授权改回方法论口径（按「改错了收不收得回来」判，
  不再写「约定未覆盖才上报」）；`SURVEY` 卡补限时 spike / 探针边界；`DESIGN` 卡补
  `## 实施顺序（会话切片）`、pre-mortem 与 spike 指针，模板的实施顺序改为「按依赖与风险降序」，
  并把 pre-mortem 落进 `workorders.template.md` 的「风险触发的设计补充」；
  `VERIFY` 卡补交付前 pre-mortem 与「残余风险 / P2 是下一轮演进候选」（`review.template.md` 加
  `## 交付前 pre-mortem` 节，`verify.md` 按风险加查同步）；验收卡的发现标明是 `evolve` 候选；
  `DONE` 的必读补上 `methodology.md`；10 张角色卡修小节空行。全文中文译名「预演失败」统一为专业术语 `pre-mortem`。`DESIGN` 门禁为 `gwt.md` 增跑
  `check_reality.py reality-audit.md gwt.md`，把 SURVEY 的 `- 回归契约：REG-xx` 与 `gwt.md` 的
  REG 块做双向对账（`gate-dry-run` 用例补一条断言）。
- **补软件工程判据**：`methodology.md` 新增「软件工程判据：让下一次改动更便宜」——
  优先复用与删除（新增要有「不做的代价」）、边界显式 / 归属唯一、改动局部化与先保住现状、
  失败面可观察与不可逆步骤先解决；验收分落两处：现状闭合查重复实现与回归，独立审查质量维度
  查复杂度转嫁（无声明的新依赖、绕开边界的直连、只加不删的死代码要落发现或残余风险）；反模式补
  「绕过边界走捷径」「只加不删」。README 工作立场下补一条判据摘要与全貌表一行，`SKILL.md` 第 8 条
  原则、Reviewer 角色卡、`verify-card` / `verify.md` 与 `review.template.md` 的可维护性维度同步。
- **可信交付的六处补强**：`CHARTER/agents-contract.md` 新增「受保护契约」——测试与期望、测试发现规则、
  验证命令、CI 配置、边界/lint 规则文件不得为通过检查而改弱（改弱属越授权红线，停下问人并留痕），
  `verify.md` / `verify-card.md` / Reviewer 卡与 README 全貌表、`SKILL.md` 第 10 条同步；
  `understanding-fidelity.md` 补「有权威上游或旧系统时取其测试与真实行为作外生参照」与行为不变类
  改动的新旧对照、假覆盖核对（`debug-fix.md` 重构与迁移行同步）；界面验收补「界面状态变化不等于
  底层副作用发生」（输入 / 采集 / 提交 / 持久化要证明真实副作用）；`design.md` 适应度函数补合规入口、
  报错指向与新增规则先在旧违规上确认「旧红」；Reviewer 落条目前先证伪再报；持续演进「结构与成本」
  维度补「清理被当作惯例模仿的历史坏范例」。
- **verify_evidence 多仓快照修复**：端仓是同一个 git 仓的子目录（monorepo 式多仓）时，`--at` 按仓快照不一致——`ls-tree` 默认路径相对 cwd 而 `rev:path` 取对象按仓库根解析，会取到父仓同名文件或缺对象，导致 SURVEY 门禁重验（上游改动后）把诚实的勘察判成「文件不存在 / 命中 0 处」；改为 `--full-name` + `show-prefix` 对齐；新增 `selftest/cases/verify-at-nested`（622 checks / 173 用例集）。
- **体系一致性复核**：README 证据强度改为与实值一致（`auto` 1.0 > `manual` 0.8 > `review` 0.7 > `self` 0）；
  `understanding-fidelity.md` 把外生参照归为第 3 个锚点的现成来源，注明「外部能力是输入不是证据」，
  并给行为不变任务补「先红」例外（`granularity-ladder.md` L4 同步）；`harness-discipline.md` 的
  trajectory 例外落点改指本轮产物；`state-machine.md` 写明沉淀前批准闸门即 `gate VERIFY pass` 内的
  `replay_gate`；`loop-controller.md` 补「越授权红线」典型清单（含受保护契约）；`execution-flows.md`
  补 review 小节与界面副作用判据；`design.md` / `design-card.md` 给最薄垂直切片松绑 3 文件信号；
  `methodology-map.md` 原则 2 改为「每行对标都要有落点」；Coder 卡与 `implement.md` 补受保护契约；
  `state-machine.md` 的 VERIFY 退出条件把「回归缺口」从需求闭合挪回现状闭合、补兑现缺口，与
  `verify.md` / `verify-card.md` / `codebase-reality.md` 的唯一版本对齐。

### 升级要做什么

- **3.0 不读旧布局与旧状态**：从 2.x 升上来不要原地复用 `.trustee/`。把旧的 `.trustee/` 移走备份后
  用 3.0 重新 `kickoff`；或在新布局下从 `CHARTER` 重新走（`loopctl.py reset` 回到 CHARTER）。
- **命令替换**：`enter <阶段>` → `gate <阶段> pass`；`gate … --artifact <文件>` → `gate <槽位|阶段> pass`；
  `state.mode` / `state.acceptance_plan` → `policy.mode` / `policy.acceptance`。
- **交接单**：不再写 `.trustee/handoff/*.md`，改为在对应槽位产物末尾写 `## 交接`（视角槽位为
  `## 理解条目`）；旧交接文件不作为输入。
- **文档、模板与脚本路径**：`references/L0..L4` 改为 `references/<阶段>/`（如 `references/SPEC/spec.md`），
  模板 `assets/<阶段>/`，判据脚本 `scripts/L0..AS-IS` 改为 `scripts/<阶段>/`；README、SKILL 与
  自测里的路径一并更新。
- **追溯矩阵不再写链接表**：`traceability.md` 不再有 `## 链接 L1→L2` / `## 链接 L2→L3`（保留
  `## 链接 L0→L1` 与各层摘要表）；调 `rollup_coverage.py` 必带 `--units <workorders.md> --gwt <gwt.md>`；
  DS 块标 `[新增]` 要在块内写 `- 回写：<哪条 + 来源>`。
- **DESIGN 门禁加强**：`gwt.md` 收口时还会拿 `reality-audit.md` 的 `- 回归契约：REG-xx` 与
  `gwt.md` 的 REG 块双向对账（缺 REG 块或挂到别的 `C-xx` 都会被拒）；已有项目两处不一致先对齐。

### 验证

- `python3 scripts/dev/selftest.py --jobs 8 --strict-tools`：**172 个用例集 / 621 条检查，0 unexpected**；
  `python3 scripts/meta/check_release.py --root .` 与 `python3 scripts/meta/check_doc_commands.py --root .`
  全绿。
- 布局、状态机与命令面按槽位表逐项对拍：夹具覆盖槽位单表自校验、逐单元 `IMPLEMENT-<DS>.md`、
  逐仓日志、`gate <阶段> pass` 收口、`accept --artifact|--skip`、`mode` 切换与旧状态拒绝。

## [2.3.0] — 2026-12-26

加入执行模式与交付后的独立验收选择：启动时先让用户选两项——执行模式（`multi` 多身份 subagent /
`single` 单 agent）与 DONE 后要不要由未参与实现的独立 subagent 再做一次工作验收；选完再开始，
不预设推荐（未选或无法问取保守侧 `single` / 不做验收）。运行中用户说要改，AI 识别后重出选择框。

### 为什么改

- **角色分工只写在文档里，谁承担没有落点**：`state-machine.md` 列了十来个角色，但「这些角色
  是不是真的由不同上下文执行」只靠产物头部的独立性声明；没有执行模式可以声明，也就没有
  依据在 `status` / `next` / `view` 标出「声明降级」与「当前模式」的冲突。
- **单 agent 模式被当成降级告警**：用户为省成本指定一个 agent 跑完全程时，产物如实写
  `降级 — 原因：…`，系统却一直标「独立性未保证」；反过来单 agent 下写「独立」也没人发现。
- **交付后没有复验收口**：VERIFY 的独立审查与回看都在交付前；用户想在跑完之后再让一个
  没参与实现的 subagent 复核一遍，没有产物、没有校验、也没有「不做」的显式记录。
- **默认替用户做了成本决定**：多身份 subagent 明显更费 agent，把 `multi` 设成默认等于
  不声不响地替用户选了贵的那条；启动时把两项摆出来让用户选，未答时才落到便宜的 `single`。
- **跨 agent 转述会丢信息，阶段内先后只靠对话约定**：主 Agent 在 `multi` 里充当信息通道时，
  关键发现、未决风险与对下游的约束可能漏转；三视角 → Spec Writer、Surveyor → 挑战者、
  Designer → Coder 的先后没有机制保证。
- **现状识别停在按需求词搜**：不知道代码里实际叫什么、哪些需求已实现 / 可复用 / 需开发，
  设计与编码阶段认不出既有能力，重复造轮子。
- **大仓与大需求让现状勘察失控**：不先圈范围，13 类检索与 H 处置在大仓全仓扫会失控；
  多个大需求切片一次塞进 spec，超 2000 字没有「下沉 / 拆下一轮」的落点。
- **两种模式的文档与门禁不同步**：交接单与 `brief` 只写在 `multi`，`single` 下前置交接单缺失
  `brief` 不拦、`gate` 不核；`DONE-acceptor.md` 从未被核；根目录清单漏 `handoff/`、`.snapshots/`；
  角色卡、模板与清单里仍留着旧口径（「六字段」、SPEC 产物写 `convergence.md` 等）。
- **`multi` 的角色只有名字，没有可执行契约**：`state-machine.md` 写着「Perspective Writer /
  Surveyor / Reviewer…」，但派单时每个角色该读什么、禁止看什么、能跑什么命令、写到哪、什么算
  完成，全凭主 Agent 现场口头组织——角色越专业，越依赖把边界写死而不是靠人设。

### 改了什么

- **启动第 0 步：两项选择（不预设推荐）**：收到触发后先用平台选择题工具问「执行模式
  （`multi` / `single`）」与「DONE 后要不要独立验收（`yes` / `no`）」，选完才 `kickoff`；
  未明确选择或无法问时取保守侧 `single` / `no`（`--mode`、`--acceptance` 省略时的取值）。
- **执行模式（`policy.mode`，封印字段）**：`multi`（用户选择：各角色独立 subagent、互不可见输入、
  交叉比对、问题写进本角色产物或 `escalate` 上报）/ `single`（单 agent 依次承担全部角色）。
  `kickoff.py --mode` / `loopctl.py init --mode` 启动指定，`loopctl.py mode [multi|single]`
  查看 / 切换（记 history）；`status` / `next` / `view` 露出当前模式与阶段角色。
- **独立性按模式判定**：`multi` 下独立角色产物声明降级或缺声明 → 标「独立性未保证」；
  `single` 下降级是如实声明、不告警，声明「独立」因与模式不符被标出；`STAGE_CHECKLIST`
  与 `verify-card.md` 同步写法。
- **验收选择（`policy.acceptance`，封印字段）**：`yes` / `no`，启动时由 `--acceptance`
  写入；运行中 `loopctl.py mode --acceptance yes|no` 可只改这一项（记 history）。`yes` →
  `gate VERIFY pass` 收口后提示让独立 subagent 验收；`no`（含旧 state 缺字段）→ 收口时直接
  记为跳过（`slots["acceptance.md"].result=skipped`），仍可随时补做。
- **用户要改模式 / 验收选择**：`SKILL.md` 新增「用户要改模式或验收选择」一节，列出词面与语义
  命中（换模式 / 改单 agent / 用 subagent / 重新选 / 不用独立验收了等）；命中后停下手上的推进，
  重出同一选择框，再用 `loopctl.py mode <single|multi> --acceptance <yes|no> --note "用户切换：<原话>"`
  落盘，不重跑已过的门禁、不清已有产物。
- **交付后的可选独立验收**：新增 DONE 槽位 `acceptance.md`（落 `.trustee/DONE/`）、模板
  `assets/VERIFY/acceptance.template.md`、校验器 `scripts/VERIFY/check_acceptance.py`、操作卡
  `references/VERIFY/acceptance-card.md`；`loopctl.py accept --artifact <acceptance.md>` 跑校验并
  把结论（通过 / 有保留 / 不通过）+ artifact + sha 记进 `slots["acceptance.md"]`（封印保护），
  `accept --skip --note` 显式跳过。不阻塞交付、不参与阶段门禁结果；结论「不通过」按发现
  `loopctl.py rework <SPEC|SURVEY|DESIGN|IMPLEMENT> --reason` 从 DONE 回到回退回合，返工与 `amend` / `constrain`
  会清掉旧验收记录；记录被改动在 `status` / `view` / `next` 标失效。
- **角色卡（`references/roles/`，10 张）**：每个 subagent 角色一张卡，固定八节——唯一职责 /
  三条最容易犯的错 / 必读输入 / 禁读输入（独立性）/ 工具权限 / 作业程序 / 输出契约 /
  完成判据与上报出口；头部元数据含 `- 角色：`、`- 阶段：`、产物、校验器、建议模型档位。
  `multi` 派单固定五段 brief（角色卡 / 本次目标 / 输入清单 / 产物契约 / 完成判据），卡是
  角色职责的唯一权威，主 Agent 不得口头改写；平台 subagent 定义按卡的「工具权限」「建议模型
  档位」映射，不支持指定模型时忽略档位、不改契约。`single` 下同一 agent 依次按卡执行。
  `next` 在每阶段头部打印本阶段角色卡路径；各阶段操作卡与 `acceptance-card.md` 同步挂卡指针。
  专业性靠角色边界 + 最小工具权限 + 可校验产物，不靠人设：卡与 `loopctl.MODE_ROLES`、
  `paths.ROLE_CARDS` 由 `check_release.py` 三方对拍（缺卡 / 缺固定小节 / 角色名漂移 / 多出未登记卡
  都拦）。`paths.py` 新增 `roles/` 桶并重生成 `DOC-MAP.md`（表 B / 表 C）。
- **multi 模式实跑一轮暴露并修掉的四处**：`loopctl.py answer --rule` 沉淀的规矩与 `rule` 命令
  字段不同，`next` / 视图只认 `text`，显示成空文本（`· [general] `）→ 统一按 `text` / `rule` /
  `choice` 取；`traceability.md` 的 `## L4 实现证据` 段此前没有角色负责回填，`rollup_coverage.py`
  恒报 `证据=0、兑现缺口=全部 AC` → 归 Verifier（角色卡可写清单 / 作业程序 / 完成判据与
  `verify-card.md` 同步）；`convergence.md` 的「回写记录 / Loop 轮次 / 收敛签字」归主 Agent
  （loop 持有者）在记 `gate VERIFY` 前填；回看者卡上的预检命令补 `spec.md` 参数（原先照卡跑必报
  缺参数）、Perspective Writer 的 `P-xx` 编号改为本视角内序号（三份互不可见不可能彼此对齐，靠
  锚点对齐、Spec Writer 归一）、Coder 卡明确持久用例归其他设计单元时可用临时探针留红→绿记录。
- **交接单与派单顺序闸（两种模式同一规则）**：每个角色交回前写 `.trustee/handoff/<文件>.md`
  （`SPEC-perspective-{a,b,c}.md`、`SPEC-spec-writer.md`、`SURVEY-surveyor.md`、`SURVEY-challenger.md`、
  `DESIGN-designer.md`、`IMPLEMENT-<DS>.md`、`VERIFY-*.md`、`DONE-acceptor.md`），四节固定（产出与落点 /
  关键发现 / 未决与风险 / 对下游的约束），Perspective 另含 `## 理解条目` 表；`single` 与 `multi`
  同一规则：都按角色落盘，`gate` 都核本阶段交接单齐全（`check_handoffs`；DONE 的
  `.trustee/handoff/DONE-acceptor.md` 由 `accept` 登记时核），`brief` 没有模式分支，`mode` 只决定
  谁承担角色与独立性声明怎么写。新增 `loopctl.py brief <角色键> [--unit DS-xx]`，按 `TASK_SPECS`
  生成五段派单并卡阶段与前置交接单（阶段不符、`BLOCKED`、当前门禁已过或前置交接单未落盘均拒绝），
  `next` / 角色卡同步提示；Spec Writer 直读三份视角交接单，不由主 Agent 转述。`view` 露出
  `handoff/` 与单元交接单进度，`stray_files` 豁免 `handoff/`；`paths.HANDOFF_DIR` 收口目录名。
- **IMPLEMENT 逐单元进度（`state.units`，封印字段）**：`enter IMPLEMENT` 置
  `{"plan": [DS…], "current": null, "done": []}`；`brief coder --unit DS-xx` 拒绝已完成单元与
  依赖未完成单元，派出时记 `current` 与 `unit-start` 事件；`gate IMPLEMENT` 逐单元核
  `IMPLEMENT-<DS>.md` 交接单，全部完成才放行并结算 `done`；`next` / `status` / `view` 显示
  进度与下一单元派单命令；`rework` 回退到 IMPLEMENT 及以上时清空 `units`。`SEALED_FIELDS` 增
  `units`，旧封印按 2.2 / 2.3.0 早期 / 1.6 三档认一次并自动重封。
- **SURVEY 先圈勘察范围再检索**：`reality-audit.md` 新增 `## 勘察范围`（按 SL 的 `本轮改动` 片 →
  端仓/目录/入口 + 排除项与理由；`本轮沿用` 只查接口面、`另一轮` / `不做` 不盘）；`check_reality.py`
  必填核验（≥15 非空白字、带可核对锚点、`本轮改动片` 值 ≥8 字），模板与流程夹具同步。大需求按 SL
  切片拆轮：跨轮片标 `另一轮`，下一轮用同一份 `raw.md` 重跑（从 CHARTER 重新走）；`spec-card.md` /
  `spec.md` / `survey-card.md` / `codebase-reality.md` 写清三档深度与方法。`survey-ledger` 大仓口径：
  `Q` 输出是全量分母、`H` 只登记进入判断的候选、同范围大量无关命中可合并为一条 `无关` 行。
  `check_spec.py` 超 2000 字 WARN 指向「下沉重细节到 `workorders.md`（L2），或按 SL 切片拆下一轮
  （同一份 `raw.md` 重跑）」。
- **SURVEY 现状两块必填**：`reality-audit.md` 新增 `## 现有能力地图`（能力 / 代码叫法/别名 / 位置 /
  现状语义 / 判定 ∈ 已实现·可复用·需调整·无关）与 `## 需求现状盘查`（逐条 RS：需求 / 需求点 /
  结论 ∈ 已实现·可复用·需开发 / 依据）；`check_reality.py` 接受 `--spec spec.md` 并核 spec 的每条
  RS 都有结论；SURVEY 校验命令统一带 `--spec spec.md`。`已实现` 仍归 `复用` 分类（零改动，只补验证）。
- **新增项反证与设计复用检查**：`check_survey.py` 提取 `变更分类：新增` 的 C-xx，要求 `## 独立挑战`
  含 `- 新增项反证：` 并逐个点名、带 C-xx 之外的检索/入口锚点（无新增写 `无（本轮无新增项）`）；
  `check_units.py` 要求带 `现状勘察` 的 DS 写 `- 复用检查：`（带锚点）；Designer / Coder 角色卡
  明确落笔前查现成实现，发现 SURVEY 漏报可回退，不另造轮子。
- **两种模式的文档与门禁对齐**：`state-machine.md` 的 SPEC 行「独立上下文产物」改为三视角交接单
  `SPEC-perspective-{a,b,c}.md`（含 `## 理解条目`），根目录清单补 `handoff/` 与 `.snapshots/`；
  `STAGE_CHECKLIST` 补 `## 勘察范围`、能力地图/需求现状盘查、复用检查、单元交接单；`challenger.md`
  的「六字段」改为「七字段，含 新增项反证」；`one-shot.md` 补 `brief` 与交接单在两种模式下共用；
  4 个 L4 模板（convergence / evidence / review / backcheck）的 `- 独立性：` 行补 `single` 的降级
  写法；`reality-audit` / `survey-ledger` 模板补 `## 勘察范围` 与大仓口径。
- **文档、模板与自测**：10 张角色卡、`reality-audit` / `survey-ledger` / `workorders` 模板、
  `survey-card.md`、`codebase-reality.md`、`design-card.md`、`state-machine.md`、`loop-controller.md`、
  `SKILL.md` 同步；自测新增 `multi-handoff` 与 `units-progress` 用例，`reality-semantics` 补
  `## 勘察范围`（缺失 / 太空 / 无锚点 / 本轮改动片太短）、能力地图、现状盘查的负向断言，
  `survey-ledger` / `neg-existing` 补新增项反证与复用检查负向断言，`acceptance` 补缺
  `DONE-acceptor.md` 被拒；`selftest.py` 给隔离夹具默认铺合规交接单（`seed_handoffs`，
  `expect.json` 可用 `"seed_handoffs": false` 关闭），流程夹具自建目录时用
  `--seed-handoffs <dir>`（627 条检查 / 174 个用例集）。
- **状态封印升级兼容**：新增 `mode` / `acceptance_plan` / `acceptance` / `units` 四个封印字段；
  读取 2.2、2.3.0 早期（无 `units`）与 1.6 及更早版本写下的中途状态时按对应旧口径认一次并打
  NOTE，下一次写入自动重封。
- **文档与索引**：`SKILL.md` 启动第 0 步、「执行模式与交付后的可选验收」「角色卡与派单」
  「用户要改模式或验收选择」；`state-machine.md` 补执行模式、角色卡与派单五段、验收选择与
  跨身份比对 / 上报、DONE 的验收走法；`loop-controller.md` 命令表与门禁绑定表补
  `mode` / `accept` / DONE 行；`one-shot.md`、`verify-card.md`、`acceptance-card.md`、各阶段操作卡、
  `README.md` 同步；重生成 `ARTIFACT-MAP.md` 与 `DOC-MAP.md`。发布前再通读精简全部文档（统一
  操作卡与角色卡的「两种模式同一规则」措辞、对齐五步法 Step 编号、`document-architecture.md`
  根目录清单补 `handoff/`），并重绘 `assets/images/` 四张配图（修正全貌图「六阶段」与七个阶段
  节点不符，纳入 brief 顺序闸、四节交接单、`state.units` 逐单元进度与勘察范围 / 现状盘查）。

### 升级要做什么

- **旧状态免手工迁移，新门禁字段照补**：既有项目的 `state.json` 继续可读——缺 `mode` /
  `acceptance_plan` 字段时按保守侧 `single` / 不做验收处理（旧流程本来也只有一个 agent），旧封印在
  第一次写入时自动重封（`status` 打一行 NOTE），不需要 reset 或重跑。但已进入或准备重过 SURVEY
  及之后门禁的既有产物要补新门禁要求的字段（见下面「两种模式都写交接单」「已有项目补新字段」），
  缺了会被对应门禁拒绝。
- **新启动**：先问用户两项，再 `kickoff.py … --mode <single|multi> --acceptance <yes|no>`；
  老的 `kickoff.py` / `loopctl.py init` 不传时落 `single` / `no`，并提示当前取值。
- **运行中改**：`loopctl.py mode single|multi`、`loopctl.py mode --acceptance yes|no`，可只传一项；
  用户原话要想起重选时由 AI 重出选择框再执行它。
- **想用独立验收**：启动时选 `yes`，交付后按 `references/L4/acceptance-card.md` 起一个未参与实现的
  subagent 写 `.trustee/L4/DONE/acceptance.md`，再 `loopctl.py accept --artifact .trustee/L4/DONE/acceptance.md`；
  不做就 `loopctl.py accept --skip --note '<理由>'`。
- **两种模式都写交接单**：派角色前先跑 `loopctl.py brief <角色键>`（Coder 带 `--unit DS-xx`），
  按五段 brief 与角色卡执行；角色交回前把四节交接单写到 brief 指定路径（Perspective 另写
  `## 理解条目` 表），前置交接单未落盘时 `brief` 会拒绝、本阶段交接单不齐时 `gate` 会拒绝
  （`single` 也照此核验；DONE 的 `.trustee/handoff/DONE-acceptor.md` 由 `accept` 核）；Coder 每完成
  一个单元写一份 `IMPLEMENT-<DS>.md`，`next` / `status` 显示单元进度；各阶段卡由 `loopctl.py next`
  直接打出。存量中途 state 缺哪份交接单先 `brief` 补写再 `gate`，不需要 reset。
- **已有项目补新字段**：旧 `reality-audit.md` 需补 `## 勘察范围`（在现有能力地图前，写清本轮改动片
  → 端仓/目录/入口 + 排除项）与 `## 现有能力地图`、`## 需求现状盘查`；`workorders.md` 每个带
  `现状勘察` 的 DS 补 `- 复用检查：<带锚点>`；`survey-ledger.md` 有新增项时在 `## 独立挑战` 补
  `- 新增项反证：…`。SURVEY 校验改为带 `--spec spec.md`。
- **脚本直调**：`gate DONE ...` 现在会被拒并提示改用 `accept`；`rework` 允许从 `DONE` 发起。

### 验证

`selftest.py` 执行模式与交付验收用例覆盖：未选时落 `single` / `no`、显式 `--mode` / `--acceptance`
落 state、运行中只改验收选择、`status` / `next` / `view` 露出两项与阶段角色、SPEC 的 `next` 打印
本阶段角色卡路径与派单五段、旧口径 state 兼容、`accept` 登记通过与跳过 / 结论不通过与记录失效 /
`rework` from DONE 清旧记录；`release-guard` 增补角色卡负向场景（缺固定小节 / 角色名漂移 /
多出未登记卡都必须红）；`check_doc_commands.py` 核对新增文档与命令；`check_release.py` 核对
版本、数字、索引、门禁表与角色卡三方一致；新增 `multi-handoff` 用例验证 `brief` 阶段/前置交接单
拒绝与 `gate` 交接单核验，`units-progress` 用例验证 `state.units`（`enter IMPLEMENT` 初始化 /
`brief coder --unit` 记 `current` 与 `unit-start` / 已完成单元拒派 / `gate IMPLEMENT` 逐单元核与
结算 / `next`·`status`·`view` 进度 / `rework` 清空）与 `single` 下同一套交接单规则，
`reality-semantics` 补 `## 勘察范围` 与现状两块、`survey-ledger` / `neg-existing` 补新增项反证
（含无锚点）与复用检查负向断言，`acceptance` 补缺 `DONE-acceptor.md` 被拒。

另：用免费模型在玩具仓库（购物车优惠券，改动 30 行量级）把 `multi` 全流程实跑一轮——16 次
subagent 派单（3 Perspective Writer、Spec Writer、Surveyor、独立挑战者、Designer、5 Coder、
Reviewer、Verifier、回看者、独立验收者），6 层门禁一次通过 5 层、1 次升级（改公开 API 红线）、
0 次回退；主 Agent 在两处补位（`convergence.md` 的轮次与签字、`traceability.md` 的 L4 证据段），
即上面修掉的缺口。

## [2.2.0] — 2026-12-25

把「语义判断交给模型、脚本只守结构与锚点」落到每一层：词表直拦退役，改为显式字段 + 可核对
锚点；现状勘察补成带落盘输出的候选账本与独立挑战；加独立性声明、整轮止损、度量与退役原则；
Flow Views 接入四个流程视角；分母与回看加来源 / 目标锚点；全仓统一表述与专业术语原名并收口
方法论口径；并在存量项目（calcure 副本，真实 issue）跑到 DONE 后修正门禁与操作卡、退役两类
名不副实的判据。

### 为什么改

- **词表按字面猜语义两头错**：`must not` 被 `must` 命中、`entry` 命中 `test_limit_from_entry`；
  「令牌过期后被拒」认不出是失败、「同一笔回调又来一次」认不出是重复。硬拦只会逼 AI 堆类别词，
  判据退化成文字游戏。
- **「找全了」与分母、目标全靠自述**：没有落盘检索输出、逐项处置与抽查，漏掉的耦合点无从追问；
  Task Flow 与交付面控件清单说不清出处；逐条 RQ 成立不等于 charter 的 goal 成立。
- **独立、止损、度量、退役都缺位**：同上下文冒充独立没有成本；AI 可在层间无限回退不交账；
  门禁次数与一次通过率无人统计；机制只增不减，编码过期假设的判据没人删。
- **流程只有一个视角**：spec 只有 Task Flow（TF），改到 UI 时最先漏的「为什么改、合法多路径、哪些屏/状态与出口」
  没有落点；User Journey Map / Task Flow / User Flow / Screen Flow 混叫一个 flow，就分不清该写阶段、路径还是屏。
- **实跑才暴露的摩擦**：手工复制 `sources.md` 漏小节连败 5 次升级；`next` 叫 AI 直接记门禁、跳过
  预检；门禁拒绝只留前 12 行，结论在末行的报告被截成沉默；只补测试的设计单元被判无信息增量；
  模板末尾的自我证明式勾选复述的是脚本已裁决的内容，只证明 AI 读过清单。

### 改了什么

- **语言无关 + 语义交还模型**：新增 `scripts/crosscut/lexicon.py`（词边界与英文词形、中英枚举 /
  数字单位 / 切句归一）；`check_reality.py` 删词表提示，勘察 / 行为 / 意图依据改为「显式字段 +
  锚点」（`文件:行号` / 命令 / ID / commit / 测试名 / 计数），`check_units.py` 的「不做的代价」
  「为什么改」同理；模糊词、触发词、空断言、维度必含词等命中一律降 `[WARN]`；D-DATA 必填
  `- 迁移：` / `- 查询范围：` 与 `## 歧义狩猎记录`，P0 必填 `- 不可逆步骤：`。
- **SURVEY 现状识别完整版**：新增 `survey-ledger.md` 与 `check_survey.py`——检索记录（Q-xx 带锚点、
  落盘原始输出、命中数 = 行数、13 类耦合覆盖）、候选命中（H-xx 100% 处置、落点）、行为证据、
  独立挑战；`reality-audit.md` 每 `C-xx` 写 `- 账本依据：` 与 H-xx 双向对账；`gate SURVEY`
  两份产物都要 `--artifact`。
- **独立性 / 止损 / 度量 / 退役**：五份产物（review / evidence / convergence / survey-ledger /
  backcheck）头部必写 `- 独立性：独立 — 载体：…` 或 `降级 — 原因：…`，缺失 / 非法阻断，降级
  放行并标「独立性未保证」；上次人介入后自驱回退达 6 次转 `BLOCKED` 按未完成交付收尾；`status` /
  `view` 输出门禁次数、一次通过层数、升级与回退分布；`methodology-map.md` 加退役原则（消融：
  拿掉一个判据用真实任务重跑，不复发就降级或删）。
- **Flow Views：四个原始概念各归其位**：`spec.md` 新增 `## Flow Views` 四行声明表
  （User Journey Map / Task Flow / User Flow / Screen Flow；按改动选用，TF 必用，不用写清核对过什么）。
  UJM 写角色与阶段表（阶段 × 用户行为 × 触点 × 想法/感受 × 痛点 ×
  机会 × 本轮变化 × 收敛，每个 TF 必须落进某阶段）；UF 写挂回 TF 的多路径表（入口、角色与条件、
  决策/条件、走到哪、回退落点、承接 RS/BR，至少 2 条）；SF 写屏/浮层/状态节点表（出现条件、可见
  什么、出口 = 动作 → 去哪、挂回 TF/UF）。`check_spec.py` 校验声明与结构、收敛/挂回/承接/出口悬空；
  `check_units.py` 与 GWT AC 双向核对（AC 写 `- User Flow：UF-xx` / `- Screen Flow：SF-xx`）；带
  D-INTERACTION/D-VISUAL 却把 UF/SF 全写不用只给 `[WARN]`。Task Flow 正名 `TF-xx`（`J-xx` 不再
  识别）；模板、方法文档、操作卡、脚本提示与夹具同步（新增 `UJM-xx`/`UF-xx`/`SF-xx` 三个 ID 家族）；
  旧中文小节名与 AC 字段保留读取兼容（见 `naming-system.md` 迁移表）。
- **专业术语恢复英文原名**：有行业原词的术语不再译成中文——User Story、Acceptance Criteria、
  Happy Path、Blast Radius、Regression Invariant、Contract Edge 统一用于文档、模板、脚本提示与夹具；
  GWT 类型与 `reality-audit.md` / `evidence.md` 小节同步（`类型：Happy Path` / `类型：Regression Invariant`、
  `### Blast Radius`、`## Contract Edge 验证`）。脚本继续读取旧中文小节名与字段
  （`## 契约边`、`- 无契约边`、`- 契约边：`、`- 主路径：`、`### 影响半径`、`类型：回归不变式`、
  `## 契约边验证`、`| 契约边 |`），已发布项目无需改写。
- **分母来源与回看目标**：`spec.md` 每个 `TF-xx` 必填 `- 来源：`，交互闭环表加「来源」列
  （原文反查 `raw.md` 逐字命中 / 现有位置 / 推导 + 锚点）；`backcheck.md` 必填
  `- 目标复核：成立 | 部分成立 | 不成立 — <证据锚点>`，非成立须写 `- 处理：` 去向。
- **实跑修正**：`kickoff` 直接铺好 `sources.md` 三小节骨架（手工复制模板漏小节曾连拒 5 次，原位填即可）；
  `review-input` 符号探针按整词匹配（`UserEvent` 不算 `Event` 的出现，`Event.__init__` 不再误报「申报少 9 处」）；
  `next` 默认先预检、通过再正式记门禁；门禁拒绝保留输出头尾、通过整篇透传；
  IMPLEMENT 设计对账按完整改动清单比「声明了但没动」，无源码改动也落 `review-input.md`；
  `check_l0` 整行逐字引文判已覆盖、漏句全列；`check_spec` 契约源接受 `文件:行号`；
  `verify_evidence` 多条检索命令与命中数按顺序成对核对；操作卡补先落日志、`check_evidence`
  三位置参数与回看者的 assumed 枝干清单输入。
- **退役**：删模板末尾「门禁 / 门禁记录 / 改动后核对」自我证明式勾选与对应检查（evidence 必要检查
  仍由来源戳核对）；BR 触发类别覆盖硬拦降 `[WARN]`（「没有任何枝干」仍拦）；`debug-fix.md`
  新增「行为在当前代码已成立 → 补防复发测试，先红后绿」分流。
- **表述统一**：全仓文档、模板与脚本提示去除口语化与比喻性措辞（如「拍板」「兜底」「自证」「空转」
  改为「决定」「回退处理」「自我证明」「无信息增量」）；符号表第六列表头「谁会疼」改为「不做的代价」
  （模板、夹具、校验与提示同步）；命名迁移表按脚本实测行为重写，阶段旧名 `CONTRACT` 标注为不兼容。
- **方法论口径收口**：
  - 测试作者与独立复核：明确开发期测试由实现者按 AC 编写（可复现结果记 `auto`），验收独立复核由
    Verifier / Reviewer 在全新上下文执行，高风险或争议判据另由独立上下文补写测试；唯一权威在
    `L4/verify.md`「测试作者与独立复核」，`L2/design.md`、`L3/implement.md` 改为引用。
  - 证据强度与达标线：`PASS_FLOOR = 0.7`（`auto` 1.0 / `manual` 0.8 / `review` 0.7 / `self` 0）写进
    `crosscut/layered-traceability.md`「证据强度」；「每条 GWT 有 `auto` 证据」统一改为「有达标证据
    （强度 ≥ 0.7）」；`AS-IS/codebase-reality.md` 删去无定义的 `L0 完成度 ≥ 阈值`，三处闭合判定统一为
    同一文本。
  - 分母与需求发现锚点：`SKILL.md`、`methodology.md`、`L1/spec.md` 与模板统一——覆盖率分母只来自
    条款账本与追溯节点；Task Flow、交付面控件清单与 Flow Views 改称需求发现锚点，不进覆盖率分母。
  - 三视角比对的归属：从 SPEC 退出条件移除，明确 SPEC 产出 `convergence.md` 的「理解视角比对」表，
    未消解分叉在 G3 由 `check_convergence.py` 裁决（`state-machine.md`、`naming-system.md` 同步）。
  - 角色与门禁：`state-machine.md` 去掉未落盘的 Spec / Reality / Unit Auditor 行列，职责归门禁脚本；
    新增「角色 → 产物 → 门禁」矩阵；`autonomous-loop.md` 同步。
  - C ↔ DS 关联移到 DESIGN：SURVEY 不再要求预写 `对应设计单元：DS-xx`（`check_reality.py`、模板、操作卡、
    状态机），`check_units.py` 反向核对每个 C-xx 至少被一个 DS 的 `- 关联变更项：C-xx` 引用。
  - 操作卡与校验器同步：`check_evidence.py` 把「回归裁决」纳入必需小节（操作卡、模板与夹具一致）；
    `gwt` 模板与 `design-card` 的 `对应需求` 统一写 `RS-xx`；`evidence.template.md` 删除重复的
    「边界与红线」小节；明确 L1 `- AC：` Acceptance Criteria 陈述与 L3 `AC-xx` 验收契约的名称约定。
  - 人工介入：「我读到了什么」在 `SKILL.md`、`one-shot.md`、`naming-system.md` 统一为通知与否决窗口，
    不是签字门禁；`L1/spec.md` 去掉「十几分钟 review」的表述。
- **其他**：`raw.md` 保留原文结构；README 流程图改静态 PNG；`selftest` 的 Node 下限精确到 18.15；
  `review-input` 符号计数支持未跟踪新文件。

### 升级要做什么

- 版本号 `2.2.0`（`SKILL.md` / README 徽章 / `install.sh` 同步）；五份产物头部补 `- 独立性：`
  声明（模板与夹具已同步）。
- 新增 `survey-ledger.md`（模板在 `assets/AS-IS/`），`gate SURVEY pass` 带两份 `--artifact`；
  每条 `C-xx` 补 `- 账本依据：`，与 `处置=改` 的 H-xx 双向一致。
- `spec.md` 补 `TF-xx` 的 `- 来源：`、交互闭环表「来源」列、D-DATA 的迁移 / 查询范围与歧义狩猎
  记录；`backcheck.md` 补 `- 目标复核：`（非成立加 `- 处理：`）；P0 补 `- 不可逆步骤：`。
- 勘察 / 行为 / 意图依据与 `workorders.md` 的「不做的代价」「为什么改」都要带锚点，不再认词表；
  `[WARN]` 不阻断，不得为消警告改原文或堆类别词。
- 模板门禁勾选已删：旧产物里留着不影响；`evidence.md`「必要检查」仍按槽位勾并由来源戳核对。
- `evidence.md` 补 `## 回归裁决` 小节（`check_evidence.py` 必检）；`reality-audit.md` 可删
  `- 对应设计单元：DS-xx`（保留不报错），改为 `workorders.md` 每个 DS 写 `- 关联变更项：C-xx`，且每个
  C-xx 至少被一个 DS 引用；`gwt.md` 的 `- 对应需求：` 写 `RS-xx`。
- `state-machine.md` 的角色表与「角色 → 产物 → 门禁」矩阵取代原先的 Auditor 角色条目；三视角比对结果
  仍写在 `convergence.md`，门禁时点为 VERIFY（G3）。
- **术语原名与 Flow Views 写法**：`spec.md` 小节标题写 `## Contract Edge（CT）`、TF 内写
  `- Happy Path：…`，AC 写 `- Contract Edge：CT-xx`；`gwt.md` 类型写 `Happy Path` / `Regression Invariant`；
  `reality-audit.md` 写 `### Blast Radius` 与 `## Regression Invariant 清单`；`evidence.md` 写
  `## Contract Edge 验证` 与 `| Contract Edge | … |`。新产物写 `## Flow Views` 四行声明表 +
  `## Task Flow（TF）`、`### TF-01 — …`、`- 流程：` 与 `## 流程回放`；UI 改动按需写 `UJM-xx` /
  `UF-xx` / `SF-xx`，并在 GWT 的 AC 里用 `- User Flow：UF-xx` / `- Screen Flow：SF-xx` 引用。
  `J-xx` 不再识别；旧中文小节名与旧字段（`## 契约边`、`## 契约边验证`、`### 影响半径`、`## 流程视图`、
  `### 用户旅程图（UJM）`、`### 用户流（UF）`、`### 屏幕流（SF）`、`## 任务流程`、`- 无契约边`、
  `- 契约边：`、`- 主路径：`、`类型：回归不变式`、`| 契约边 |`、`- 用户流：`、`- 屏幕：`）仍可读，
  别名匹配见 `check_spec` / `check_units` / `check_reality` / `check_evidence`。

### 验证

- `selftest.py --jobs 8 --strict-tools` → **614 checks / 170 个用例集 / 0 unexpected**；
  `check_release.py` exit 0；`check_doc_commands.py` → 140 条（21 个脚本）全部对得上。
- 新增用例：`survey-ledger`（+21 负例）、`independence`、`loopctl-budget`、`source-anchor`、
  `kickoff-sources`、`flow-views`、`l0-clause-superset`、`gate-output`、`review-input-nonsource`、
  `br-trigger-warn`、`lang-bilingual`、`judgment-mutations`（24 处变异）、`evidence-regression-section`、
  `change-coverage` 等，并给 `loopctl-flow` 等追加检查。
- 真实项目实跑 calcure #135 从需求文档到 DONE：15 passed，五层追溯 100%、现状闭合 4/4。

## [2.1.0] — 2026-12-20

把 skill 从「绑在 git 与固定验证方式上」松绑为方法论指导 agent：不绑版本管理工具（非 git 项目
基线改用文件快照 `snap-…`），不改写项目自己的验证方式；文档按人 / AI / 机器三类读者分三套；
补上门禁预检 `--dry-run`、存量失败（known-red）语义、审查输入指纹、阶段操作卡与自检并行。

### 为什么改

- 使用方用什么版本管理工具是使用方的事（hg / jj / 普通目录）：硬依赖 git 时整条
  SURVEY / IMPLEMENT / VERIFY 链路要么走不动，要么「改动边界 ↔ 改动清单」静默蒸发。
- 验证方式被写死（走查、截图命名、测试分层），方法论只该要求「证据能观察到什么、留什么可复核产物」。
- 同一份内容同时服务人 / AI / 机器三种读者，阶段方法文档 50 KB 起步把关键字段稀释；
  AI 只能盲写产物赌一次 `gate`，失败三次转人工；存量失败把合法工程卡死；自检串行 153s。

### 改了什么

- **不绑定版本管理**：非 git 项目在 `enter SURVEY` / `enter IMPLEMENT` 自动建文件快照
  `snap-<12位>`（`.trustee/.snapshots/`），`changed_files()` 按快照清单比对，`verify_evidence.py --at`
  接受 `snap-…`，暂存区与历史检查在非 git 仓跳过，`review-input.md` 改为本地遍历。
- **文档按读者分三套**（README 门面 / SKILL 协议 / DOC-MAP 与 ARTIFACT-MAP 机器索引），阶段方法拆
  「操作卡（必读）+ 完整版（按需）」：新增 `spec-card` / `survey-card` / `design-card` / `verify-card`
  与 `L3/debug-fix.md`；README 五张流程图改为 Mermaid（2.2 再改静态 PNG），并写明重型 skill 无降级模式。
- **验收判据与验证方式分离**：各方法文档与模板只写证据要求；脚本词表放宽为近似提示。
- **门禁与自检**：`gate pass --dry-run` 预检（不计连败）；`review.md` 必写输入指纹；
  存量失败（known-red）由 `replay_gate` 区分既有失败与新增失败（删 / 改名 / 跳过藏绿一律拒）；
  原文 `raw.md` 保留结构；自检用例级并行（153s → 约 55s）、非 git 大仓缓存、依赖工具 SKIP
  （`--strict-tools` 把 SKIP 当失败）；新增 `vcs-agnostic`、`gate-dry-run`、`judgment-mutations`、
  `e2e-node`（Node ≥ 18.15）、`large-repo-e2e`（1500 文件非 git 仓）、`doc-command-guard`、
  `replay-known-fail`、`e2e-known-fail`、`help-guard`、`sources-hint`、`source-capture`、
  `reality-semantics`、`l0-norm-warn`、`review-input-fingerprint`、`kickoff-inline` 等用例；
  文档命令由 `check_doc_commands.py` 用真实 `argparse` 探针核对。

### 升级要做什么

- git 仓行为与 2.0.0 一致；非 git 项目自动生成 `.trustee/.snapshots/`（是否忽略由项目决定）。
- 「git 红线」改名「版本管理红线」，命令写法不变；`survey_base` / `implement_base` 按字符串处理。
- `review.md` 补 `- 输入指纹：<review-input.md 的 sha256 前 16 位>`；旧 `reality-audit.md` 每条
  `C-xx` 补 `现状语义` / `行为证据` / `意图判定`，`调整` 项补 `活跃性`。
- 验证方式按项目实际留可复核产物即可；`--dry-run` 可选，旧 `gate` 调用不用改。

### 验证

- `selftest.py --strict-tools` → **528 checks / 156 个用例集 / 0 unexpected**；`check_release` exit 0；
  `check_doc_commands.py` → 134 条文档命令（19 个脚本）全部对得上。

## [2.0.0] — 2026-12-18

以方法论驱动 AI 自主完成整件事：把方法论从各层方法文档提成开工必读的总纲，README 与 SKILL
改为方法论先行；需求模型从「单仓一端」改为「链路分片 / Contract Edge / 端到端验收」；支持多端多仓
（`.trustee/` 跟着需求走，端仓是子目录）；新增外部能力输入 `sources.md` 与 `check_sources.py`。

### 为什么改

- 1.x 把实跑个案反推成固定判据（凑可观测动词、删步骤、按词表堆关键词），AI 先猜门禁要什么
  而不是先想「这件事应该得到什么、怎么判断做对了」；SKILL 先讲步骤、方法论排在后面。
- 一人负责整条需求链路时「一个仓库的一端」模型不成立：跨片契约与端到端结果整块消失，
  各片 AC 分开看全绿，正是「AI 说做完了」的链路版本。
- 只认仓内证据，用户已经装好的其他 skill / MCP 不被识别，取到了什么、采信没有都不留痕。
- 2.0 目标是无人值守交付：AI 自己探查、定默认值继续跑、失败说真话，人只在不可逆取舍、
  意图冲突、连败超限、越红线四类情况下被叫醒。

### 改了什么

- **需求链路模型**：`spec.template.md` 用三张表取代「交付边界 / 链路步骤」——**链路分片
  （SL）**（ID / 链片 / 端·仓库 / 交付物 / 本轮状态：本轮改动|本轮沿用|另一轮|不做 / 依据·代价）、
  **Contract Edge（CT）**（生产片 / 消费片 / 交互形态 / 契约源 / 兼容·版本 / 验证方式）、
  **端到端验收（E2E）**。`check_spec.py` 的 `chain_model` 校验三表并派生
  `changed_slices` / `touched_cts` / `in_scope_e2es` / `repos`，下游共用一份。
  `check_units.py` 要求被触及 CT 两侧各有 AC（`验证侧：生产侧|消费侧` 单值）、本轮 E2E 至少
  一条 AC；`check_evidence.py` 按侧表核对 Contract Edge 与 E2E，结论不许盖过 FAIL/BLOCKED；
  `BLOCKED: 依赖 <SL-xx|CT-xx> 未就绪（说明）` 作为依赖未就绪的出口并计入残余风险。
  条款账本删除 `他端:`（别端条款同样承接成 RQ）。
- **多端多仓**：`paths.py` 新增 `norm_repo` / `parse_repo_cell` / `repo_dir` / `repo_key` /
  `repo_artifact_name` / `delivery_repos`；命令契约按 `## 仓库：<仓>` 分节（`commands.md`）
  并以端仓为 cwd 执行；`loopctl.py` 全流程支持 `--repo`、多份 `--test-log`、`--run-checks`
  逐仓跑与按仓来源戳；`check_evidence.py` / `check_review.py` / `verify_evidence.py` /
  `check_reality.py` 按仓对账与回译；`workorders.md` 文件列按需求根相对路径。
- **外部能力输入**：新增 `.trustee/crosscut/CHARTER/sources.md`（`SRC-xx` 可用能力、
  `U-xx` 取用记录、冲突与裁决）与 `check_sources.py`（登记合法、取用有落点且引用对应编号）；
  `gate CHARTER pass` 缺文件即拒。外部能力是输入不是证据。
- **方法论总纲与结构调整**：新增 `references/crosscut/methodology.md`（两个义务、三条立场、
  四类升级边界、反模式清单），加入全部阶段必读；`SKILL.md` 324 → 152 行，只留义务 / 原则 /
  入口 / 状态机骨架与定位索引；返工归桶表移入 `L4/rework-routing.md`，失败预算与 git 红线
  移入 `control/loop-controller.md`；`one-shot.md` 缩为 55 行。
- **方法论逐层补齐（只补方法层与模板提示，不新增门禁维度）**：CHARTER `charter.md` 新增
  长期沉淀区（`术语表` / `架构决策（ADR）` / `通用边界清单`）；L1 情态分级（RFC 2119）、
  INVEST 自检、SFDIPOT 风险扫描、`X-NFR` 改为 ATAM 式质量属性场景；需求清单 22 → 26 → 30 条；
  AS-IS 补环境指纹、非功能基线、flaky 清单、跨进程耦合五类、特征测试；L2 补并发/异常/
  测试分层/ADR 选型/按风险触发补充（STRIDE、ASVS、FMEA-lite 等）；L3/L4 补测试设计工具箱、
  测试确定性、环境事实与发布就绪、按风险加查、5 Whys 与沉淀去处；`meta/methodology-map.md`
  逐层标注对标来源。
- **检查器修复**：`check_spec.py` 的未勾选检查只扫「## 门禁」小节（避免正文讲任务列表语法被
  误判）；`check_reality.py` / `verify_evidence.py` 的 `文件:行号` 正则补 `.rst` 等后缀；
  `check_evidence.py` 的 `has_reason()` 按去空白后实质字符数 ≥6 判理由（不再惩罚带空格的中文）；
  `review-input` 的符号探针过滤文档 / 配置 / 数据文件；`survey_base` 取基线日志来源戳的
  `git_head`、`implement_base` 取 `survey_base` 回退；`kickoff.py` 移除 `--surface` /
  `--chain-scope`，`--accept` 写入 `charter.md` 的 `ACC-xx`，`check_spec.py` 要求「验收口径承接」。
  实跑 rich 的两个需求（`Status.transient`、GFM 任务列表）从 CHARTER 到 DONE 全通，
  独立审查与原文回看三轮发现的问题全部修复。

### 升级要做什么

- `spec.md` 补三张表：`SL`（单端写一行 `SL-01` + `- 无 Contract Edge：{理由}` + 覆盖 `J-01` 的
  `E2E-01`）、`CT`（没有写 `- 无 Contract Edge：{理由}`）、`E2E`；每条 RS 加 `- 链片：SL-xx`。
  条款账本里 `他端: <端名>` 改为承接成 `RQ-xx` 并标状态。
- `gwt.md`：被触及 CT 两侧各有 AC（`- Contract Edge：CT-xx` + `- 验证侧：生产侧|消费侧`），
  本轮 E2E 至少一条 AC（`- 端到端：E2E-xx`）；`evidence.md` 补「Contract Edge 验证」「端到端验收」。
- 新增 `sources.md`（没有可用能力也要写一行占位）；`charter.md` 补三节沉淀区（可先写「暂无」）；
  旧 `charter.md` 无「验收口径」时 G1 的承接检查不启用，重跑 kickoff 或手补后 `spec.md` 需
  写「验收口径承接」。
- `kickoff.py` 不再问 `--surface` / `--chain-scope`；多仓布局：`.trustee/` 放需求工作区根、
  端仓放其子目录，`commands.md` 按仓分节，`gate` 带 `--repo` / 多 `--test-log`。
- 2.0 不再靠数字阈值当判据；门禁拒绝时先判断是产物不满足约束还是检查器近似失效，
  不得为过检查反向改写产物。

### 验证

`selftest.py` → 509 checks / 142 个用例集 / 0 unexpected；`check_release` exit 0。
新增 `spec-chain`、`spec-chain-contracts`、`spec-repos`、`contract-repos`、`kickoff-chain`、
`l0-no-other-end`、`sources-check`、`repos-gate`、`gwt-chain-sides`、`evidence-chain-sides`、
`verify-at-repos`、`review-repos`、`repos-e2e` 等用例，删除 `end-name-consistency`；
实跑两个真实需求（`Status.transient`、GFM 任务列表）全通。

## [1.8.0] — 2026-12-16

补上交付端识别与 CR 的两类视角，修掉 VERIFY 最后一公里的三处失效；撤掉未经验证的布局
迁移器，状态读取位与写入位分离。

### 为什么改

- 需求原文默认按业务叙述，不按交付端分；只按原文写 AC 会把别端条款写成自己的验收，
  本端真正该做的事没人认领，覆盖统计却显示 0 缺口。原端信号词表漏了 Web / H5 / 前端 /
  设备 / JSBridge 等。
- 别端条款原写 `另一轮: <切片名>`（时间切片，下一轮还会做）或 `本轮不做`（抹掉「还得有人做」），
  没有「他端」这个去向。
- `convergence.md` 只读填写人自己写的 `有信息增量`，五项计数全 0 写 yes 也放行；
  三视角写同一句话也放行。依赖未就绪没有合法出口，只能写被拒的 `self`，直到连败升级。
- 非 git 项目里「承诺拒、实际只警告」：改动对账整体不存在。
- CR 只看需求 + diff + 自述，看不见业务归属与全局现状。

### 改了什么

- **交付端与链路（`kickoff.py` / `check_spec.py` / `check_l0.py`）**：端信号表补 Web 与客户端
  侧词（按词边界匹配）；多端信号时停下问人；`check_end_names` 核对 intake 端名与端表本仓端、
  `他端` 必须在端表；条款账本新增 `他端: <端名>`（须带契约依据）；`spec.md` 新增「交付边界」
  与「链路步骤」表（有他端必填，契约出处必须指向存在文件，不能只有调用没有本端实现）。
- **CR 输入补两类视角（`review-input.md`）**：业务坐标（文件 → DS → AC → RQ → 旅程，无归属标 ⚠）
  与全局现状（改动文件入度 + `HEAD..主干` 同期提交）。
- **收敛与依赖就绪（`check_convergence.py` / `check_evidence.py` / `rollup_coverage.py`）**：
  `有信息增量` 与五项计数对账；三视角逐字相同拒；新增 `BLOCKED` 结果并在覆盖率单列
  「未验证：依赖未就绪」；改动清单不存在时 git 项目拒、非 git 项目要求在证据里声明
  `- 改动清单：不可用（<为什么>）`。
- **测试有效性与零用例**：`review-input.md` 新增「测试改动」节，`review.md` 通用质量维度补
  「测试有效性」；`toolchain-probe.py` 对解析出 0 个用例判 `DEGRADED`；
  修 `replay_gate` 漏掉带空格 parametrize id、`verify_evidence` 把 SKIPPED 算进基线数、
  `workorders` 多设计单元只取第一处改动边界、`check_units` 多片申报等误报。
- **撤掉迁移器与状态读写分离**：删 `migrate_layout.py` 及三个用例；`paths.state_file()` 管写入位，
  新增 `paths.state_read_file()` 管读取回退（旧代 `.ai-workflow/state.json` 仍可读，首次写入落
  `.trustee/state.json`）；脚本总数 23 → 22。
- **方法论表述修正**：把「必须含可观测动词 / 3–7 步 / 必须出现迁移词」等实跑个案改回方法论约束，
  写明脚本词表与阈值只是近似检查；`SKILL.md` 新增「约束优先于脚本」。

### 升级要做什么

- 老 `spec.md` 补「交付边界」：单端写 `- 单端：{为什么只有一个端}`，多端补表并把别端条款改为
  `他端: <端名>`，再补「链路步骤」表。
- `convergence.md` 的 Loop 轮次表五项计数必须与 `有信息增量` 一致；`BLOCKED` 只能用在
  依赖别端契约未就绪且已登记残余风险的情形。
- 非 git 项目在 `evidence.md` 补 `- 改动清单：不可用（<为什么>）`；旧 `review.md` 补
  「测试有效性」行。
- 旧布局项目不需先搬：旧工件继续可读，新写入落 v4；`traceability.md` 的原文锚点按项目根写。

### 验证

`selftest.py` → 456 checks / 127 个用例集 / 0 unexpected；`check_release` exit 0。

## [1.7.0] — 2026-12-11

需求侧补「起始状态」，并把一次真实工程跑出的 12 处误报/盲区、状态机与路径归属缺陷、
文档漂移统一修掉。

### 为什么改

- 规格只有 Happy Path 与枝干（异常/边界），没有「从哪个状态进来」；同一按钮在未开始 / 进行中 /
  已结束结果不同，只写一条，实现对了也是错的。这类产品决策只能显式写下来。
- 首次用真实项目实跑暴露三类问题：**设计缺陷**（`rework` 只废目标层，回上游改一轮能绕过
  本该重跑的门禁）、**路径归属**（`root_of` / spec / 日志按 cwd 解析，找不到就静默跳过）、
  **环境触发**（全局 git 钩子让 7 个用例变红）。
- 文档漂移：同一事实多处写法不一，甚至承诺超过脚本能力。

### 改了什么

- **起始状态（S）**：`spec.md` 的每个 J 增「起始状态（S）」表（ID / 起始状态 / 与 Happy Path 差异 /
  差在第几步 / 承接），`check_spec.py` 的 `check_start_states` 校验（差异可观测、步骤在 Happy Path 内、
  两行差异完全相同即拒）；`gwt.md` 可写 `- 起始状态：S-xx`，`check_units.py` 双向核对。
- **实跑修正**：`.trustee` 之前截断项目根；排除技能自身家目录（`.workbuddy/` 等）的改动；
  阶段清单写落点；`runtests --out` 按项目根展开；`verify_evidence.py --at <rev>` 绑 SURVEY 快照；
  `gwt.md` 证据路径必须落地；符号表剥 `:行号`、测试缺口按 import 名认、点号符号退到成员名；
  触发面与「可用」等词只按语境近似。
- **状态机与路径**：`rework` 作废该层及其后每一层的放行；封印口径兼容旧版本
  （旧口径认一次并打 `[NOTE]` 后自动重封）；未标 `X-NFR` 只提示；`paths.root_of()` 收编
  工件→项目根；日志解析按 `paths.resolve()`。
- **环境隔离与自检**：selftest 钉 `GIT_CONFIG_GLOBAL` / `GIT_CONFIG_NOSYSTEM`、支持 `cwd`；
  `check_convergence.py` 只判原因与影响面。
- **文档去重与实话**：五处重复内容收敛到唯一出处；清掉第二人称与相对时间词；修正不存在的
  状态词与脚本能力承诺。

### 升级要做什么

- 旧工件不用改；旧 `state.json` 缺 `survey_base` 时 VERIFY 退回按当前源码核对，重跑一次 SURVEY
  即补上。中途升级会看到 `[NOTE] 封印按上一版口径核对通过`，照常推进、**不要 reset**。

### 验证

`selftest.py` → 423 checks / 113 个用例集 / 0 unexpected（全局 git 钩子环境下复跑同样通过）；
`check_release` exit 0。

## [1.6.0] — 2026-12-09

设计期、审查与收敛三端补上「可被反驳的判据」：片内结构、既有符号、build/lint 告警新增、
提交范围、约束台账、审查输入、流程单一权威。`selftest` 402 checks / 102 用例集。

### 为什么改

- 符号表只申报新增，改签名 / 改职责 / 改语义不在申报内；设计声明与 diff 没对过账。
- 审查输入全出自实现者，防得住「没写」防不住「看漏」；P0/P1 靠感觉定，没有级别依据。
- L2 没说清「文件内部怎么组织、并发/状态归谁」，跨层重复与竞态没人问；构建只看退出码；
  lint 槽位一直可空；暂存区检查挂在 IMPLEMENT 出口而那时通常还没 `git add`。
- 流程有四处等价描述、失败预算六处复述；用户追加的约束只有一行文字，门禁不读。

### 改了什么

- **设计期**：`workorders.md` 每个设计单元增加「既有符号」表、「设计意见」表（必须钉到符号，
  处置只有已改 / 不改：理由）、「片内结构」四行（归属与触达 / 不在这一层做 / 函数与错误 /
  依赖方向，写「按需 / 视情况」即拒）；`check_units.py` 校验跨片同族唯一持有者；
  `gate IMPLEMENT pass` 拿 workorders 声明文件与 `git diff` 源码改动双向对账。
- **验证与审查**：新增 `build-baseline.txt` / `lint-baseline.txt`，`gate VERIFY --run-checks`
  真跑 build / lint 并对基线判「新增必须 0」；生成 `review-input.md`（规模、测试缺口、
  历史返工、调用方数差、已有同名实现、约束台账）；`review.md` 每条 P0/P1 补 `- 级别依据`、
  新增八类缺陷（ODC）覆盖表并要求逐项处置外部输入；`check_review.py` 校验 `OK(tool:)` 在日志中
  可找到。
- **流程与机制**：`loopctl.py` 集中 `STAGE_CHECKLIST`，`next` 每次复述清单与已沉淀规矩；
  `constrain` 发 `C-xx` 编号并要求 `spec.md` 的 CON 表承接；暂存区检查移到每次 `gate pass`
  与 `enter DONE`；新增 git 红线（每次 pass 核上游祖先关系，改写已推送历史当场拒）；
  `amend` 生成 `impact.md` 由 `check_backcheck` 逐项追处置。
- **一致性**：文档数量、门禁表由 `paths.py` 生成/对齐；模板占位符检查剥掉代码块；
  入口文档去重只留指针；审查命中由 `hints/cases.jsonl` 真实说法驱动。

### 升级要做什么

- 存量 `workorders.md` 补「既有符号」表（没有写 `- 无新增符号：…`）与片内结构四行。
- 有 lint / build 的项目在 `commands.md` 配槽位；`gate SURVEY pass` 会顺手建基线。
- 存量 `review.md` 补级别依据与缺陷类型覆盖表；有 `review-input.md` 时补「外部输入」小节。
- `constraints.md` 旧三列格式继续可读；新约束用 `constrain` 登记才有编号与承接检查。

### 验证

`selftest.py` → 402 checks / 102 个用例集 / 0 unexpected；`check_release` exit 0。

## [1.5.0] — 2026-12-07

把「工程能不能编译」和「diff 有没有非业务问题」从事后会漏变成不写就过不了；改动边界有了
不由作者提供的分母。`selftest` 363 checks / 85 用例集。

### 为什么改

- build 只是证据里一行字，单测全绿但编译不过的现场没人拦；每轮 diff 的竞态、资源泄漏、
  `except: pass` 没有判据；改动边界与质量维度都出自作者自述。

### 改了什么

- `gate --run-checks` 真跑 build 与 test，写日志与来源戳（命令 / exit / HEAD / sha）；
  `check_evidence.py` 逐槽位判 build / lint，探测到构建描述文件就不能声明「未配置」。
- `review.md` 新增「通用质量维度」七维（并发与时序 / 资源生命周期 / 错误处理 / 数据与状态边界 /
  安全 / 性能 / 可维护性），结论只认 `OK(tool: …)` / `OK(code: 文件:行)` / `见 Pn-m` / `N/A：理由`；
  `check_review.py` 核对 `tool` 的测试名或命令确实在日志里。
- `gate IMPLEMENT pass` 生成 `changed.txt`（`git diff` + 未跟踪），`check_evidence.py` 与
  「改动边界」逐片双向对账（改了没申报 / 申报了没改都拒）；不在 git 仓时仅 `[WARN]`。
- `workorders.md` 每个设计单元新增「新增符号」表（含调用方数与「不做的代价」）；
  `evidence.md` 的改动边界改为逐片表并单列工程文件 / 生成物 / 本片自检。
- 上限类判据（字数、步数、枝长、设计规模）降为 `[WARN]`；`--root` 可放任意位置；
  参数敲错时输出当前状态与可用命令；`check_release.py` 全树遍历一次建索引。

### 升级要做什么

- `evidence.md` 的「必要检查」写 `build.txt` 来源戳或 `未配置：<理由>`；用 `--run-checks`
  跑一次即可生成。
- `review.md` 补「通用质量维度」七行并按新格式写结论；存量项目建设重跑一遍。
- 存量 `workorders.md` 补「新增符号」表；存量 `evidence.md` 改动边界改逐片表并覆盖所有改动文件。

### 验证

`selftest.py` → 363 checks / 85 个用例集 / 0 unexpected；`check_release` exit 0；
新增 8 个用例集（`checks-build-fail`、`neg-evidence-build`、`neg-review-quality`、`neg-log-swap`、
`neg-symbols`、`neg-boundary`、`cli-args`、`neg-evidence-diff`）。

## [1.4.0] — 2026-12-06

把「完成度」的分母从 AI 自己写的表换成原文的句子与用户这一趟的每一步；确立 `.trustee/`
分层布局 v4 与回看产物 `backcheck.md`。`selftest` 319 checks / 77 用例集。

### 为什么改

- 真跑一个 iOS 图片选择器暴露：所有门禁的分母来自 `spec.md` 自己，AI 切漏原文一句，
  覆盖缺口恒为 0；补出的枝干分支与幻觉同形；20 份工件里 11 份没有读者，产物散落。

### 改了什么

- **需求保真四道锚**：`traceability.md` 原文条款账本（`raw.md` 逐句去向：`RQ` / `本轮不做` /
  `另一轮` / `非需求`）；枝干清单 `BR`（来源 × 可逆性）；交互闭环表（触发 / 成功反馈 /
  取消离场 / 失败五列）；`backcheck.md`（VERIFY 产物，只看原文与可跑产物、不看 spec）；
  `review.md` 必须对着原文并登记「spec 没写的需求 N 条」。
- **用户旅程与 Happy Path**：`spec.md` 新增旅程 J（起点 / 中段 / 终点 / 中断）、影响面三行、
  候选需求逐条处置、元素生命周期；Happy Path F 增 3–7 步表（阶段 / 动作 / 期望可观测状态 / 去向）
  与九条判据。
- **布局 v4 与产物**：`.trustee/<层>/<阶段>/<工件>`（读取按 v4→v3→v2→v1 回退）；
  `.trustee/README.md` 是目录说明书（逐件写谁读、有没有、讲什么）；`loopctl archive` 归档。
- **命令契约两级**：`PROJECT`（`AGENTS.md`）与 `RUN`（`commands.md`），`RUN` 覆盖 `PROJECT`
  须在偏离表登记。统一五维变更维度、失败预算、ID 家族与归桶表。

### 升级要做什么

- `spec.md` 补用户旅程四段、影响面三行、候选需求账本与 Happy Path 表；`traceability.md` 补原文条款账本；
  `evidence.md` 补逐片改动边界；`review.md` 补原文与需求侧发现；`backcheck.md` 补旅程回放。
- `escalate` 必须带 `--reversible` 或 `--one-way`；`rule --write` 不再写项目根 `AGENTS.md`。
- 改名：`references/L0/contract.md` → `agents-contract.md`、
  `assets/L2/workorder.template.md` → `workorders.template.md`；旧目录用迁移器或继续可读。

### 验证

`selftest.py` → 319 checks / 77 个用例集 / 0 unexpected；`check_release` exit 0；`compileall` 通过。
真项目回放报出 4 处真实缺口，补齐后归零。

## [1.3.0] — 2026-12-04

删掉整个平台适配层，把「看起来在跑」的假门禁改成真裁决。`selftest` 234 checks / 53 用例集。

### 为什么改

- 回放真实项目发现：`state.json` 说只有 `loopctl` 能改但手写一份就能 `enter DONE`；
  测试日志是 AI 交的文本，复制基线就放行；证据判据是 `"test" in evidence`。
- 平台适配层「识别对了 ≠ 命令能跑」，参数、设备名仍要人给，多一层假安全感。

### 改了什么

- **状态封印**：history 哈希成链、可裁决字段摘要存 `seal`，手改即拒；`status` 可诊断坏处。
- **测试来源戳**：`runtests.py` 自己执行并写 `<日志>.meta.json`（命令 / exit / HEAD / sha），
  记 pass 必须有 sidecar；`--trust-log --note` 显式降级；`gate --run-tests` 一条命令完成。
- **删除平台适配层**：删 7 个适配包与 `detect_platform.py`；`toolchain-probe.py` 重写为只读
  `AGENTS.md` 五槽位并逐条真跑；`check_evidence.py` 按小节与表格列判；
  `record_deny()` 让失败预算真能触发；删除 `TRIAGE` 阶段；`.trustee/README.md` 改为现算视图。

### 升级要做什么

- 命令契约必须写进 `AGENTS.md`（五槽位 + 三个必答问题）；测试日志需来源戳或在 CI 用
  `--trust-log`；`evidence.md` 改按小节与表格列写；`TRIAGE` 改用 `rework --reason`。

### 验证

`selftest.py` → 234 checks / 53 个用例集 / 0 unexpected；`check_release` exit 0。
反向验证：去掉状态封印后手改用例立刻放行，改回关键词判据后空证据包立刻变绿。

## [1.2.0] — 2026-12-04

产物收进 `.trustee/` 单根、层号降为工件属性，并修掉替用户做决定的默认值。
`selftest` 154 checks / 0 unexpected。

### 为什么改

- 产物散在三处，`kickoff.py` 直接覆写 `STATE_FILE` 绕开 `paths.py`。
- 安装器替用户往 `.gitignore` 加行、`--help` 被当输入文件裁决、卸载只验有没有 `SKILL.md`
  所以 `--target` 指错即可整目录 `rm -rf`。

### 改了什么

- 全部产物只落 `.trustee/`（`paths.py` 唯一权威，`loopctl.set_root()`）；布局 v3 按阶段命名，
  读取 v3→v2→v1 回退；层与阶段多对多，`STAGE_OF` / `LAYER_OF` / `GATE_OF` 与 `ARTIFACT-MAP.md`。
- 不再改项目 `.gitignore`；去平台固化（示例改占位格式）；`scripts/cli.py` 统一 `--help` 短路；
  卸载校验收据的 name。

### 升级要做什么

- 旧产物用 `migrate_layout.py --root <项目>` 搬进 `.trustee/`（不搬也可读）；层号目录改阶段名；
  `.gitignore` 不再自动追加。

### 验证

`selftest.py` → 154 checks / 0 unexpected；`check_release` exit 0。
端到端在仓库外新建项目跑通；反向验证：`install.sh` 版本回退与伪造 `SKILL.md` 目录均被拦。

## [1.1.0] — 2026-12-02

让入口真的被命中，并让门禁不再接受「AI 的一句话」当许可证。`selftest` 78 checks。

### 为什么改

- 安装器默认装到 `~/.claude`（可能没人扫），`description` 是方法论自述检索不中；
  `gate pass` 只证明某一刻通过过，文件改几个字旧绿灯仍为新版本背书。

### 改了什么

- 安装器不设默认客户端，探测本机已装客户端并要求点名；`description` 重写为用户会说的话，
  `check_release.py` 加口语场景词门禁；新增 `agents_hook.py` 与 `install.sh --with-agents`。
- `gate pass` 必须带 `--artifact` 并记 SHA-256 前 16 位；放行后产物被改标 STALE；
  新增 `kickoff.py --from <需求原文>`；`TRIAGE` 只提示定向回退；用例隔离到临时目录。

### 升级要做什么

- `gate X pass` 必须带 `--artifact`（`next` 输出已自带）；常驻入口用
  `./install.sh --with-agents --agents-dir <项目>`；`escalate` 后需 `answer`。

### 验证

`selftest.py` → 78 checks / 0 unexpected；`check_release` exit 0。
反向验证：`--artifact` 接受不存在文件时 `loopctl-flow` 立刻放行并报错，`--with-agents` 指错目录被拒。

## [1.0.0] — 2026-12-02

首个公开版本。给 AI 编码代理用的开发方法论 skill：需求逐层下沉、每层凭什么算完成、谁来裁决。
两条判断：**AI 说「做完了」是陈述，不是证据**；**AI 现场要发明的东西越多，幻觉越多**。

五层工件：L0 原文 `CL` + 干系人需求 `RQ` → L1 规格 `RS` → L2 设计 `DS` → L3 验收 `AC` →
L4 证据 `EV`；SURVEY 的代码现状是第二只读锚；状态外置在 `state.json`，门禁 pass 才准推进。

### 验证

`selftest` 20 checks / 0 unexpected；`check_release` exit 0；`install.sh` 在 macOS 实跑，
重复安装、指向非技能目录 + `--force`、指定不存在的解释器三种情况均 exit 1 且未改动原目录。

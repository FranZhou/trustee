# CHANGELOG — trustee

给**从上一版升上来的人**看：这一版为什么改、你要动什么、怎么确认改对了。

设计理由与判据全文在 `README.md`（是什么、怎么用）、`SKILL.md`（执行协议）与 `references/`（规格正文）。
这里只写变化与代价。版本号随合并提交递增：一次合并涨一个 minor。
没做的事不进本文件：未采纳的方案、放弃的选项只留在 commit message 里。

## [2.1.0] — 2026-12-20

把 skill 从「绑在 git 与固定验证方式上」松绑为「方法论指导 agent」：不绑版本管理工具，不改写
项目自己的验证方式；文档按人 / AI / 机器三类读者分三套；脚本改为语言无关的近似提示；
并补上门禁预检、存量失败（known-red）语义、原文结构保真与并行自检。

### 为什么改

- **不是每个项目都用 git**：基线取 `git rev-parse`、改动清单取 `git diff`、暂存区与历史检查
  直接依赖 git；在 hg / jj / 普通目录里，SURVEY / IMPLEMENT / VERIFY 要么走不动，要么
  「改动边界 ↔ 改动清单」这条最贵的判据静默蒸发。
- **验证方式被写死**：维度与门禁规定了 UI 验收走查、截图命名、测试分层、TDD 起手式、
  「LSP 与 grep 都要」等具体做法——这些是项目自己的事。方法论只该要求「证据能观察到什么、
  留什么可复核产物」，怎么验、用什么工具、产物放哪由项目决定；写死会诱使 AI 凑关键词过检。
- **脚本把中文词表当语言前提**：切句只认中文标点、数字单位只认「天/秒/次」、枚举与同义判断
  只认中文字面。英文需求原文或中英混排时，数字核对、门禁、值枚举会整块漏判或误判。
- **同一份内容同时服务三种读者**：README 混着门禁细节，AI 协议夹着给人看的说明，
  机器索引与散文混排；阶段方法文档 50 KB 起步，关键字段被长上下文稀释。
- **门禁失败预算逼人赌一次过**：盲写产物后赌一次 `gate`，失败三次转人工；`review.md` 输入
  不绑本轮重算结果，旧审查能替新实现背书；暂存区检查只在 IMPLEMENT 出口，AI 先过门禁再
  `git add` 就永远碰不到它。
- **存量失败把合法工程卡死**：基线本来就有失败时，`runtests` / `gate --run-checks` /
  `replay_gate` 一律拒；既不能删、跳过藏成全绿，也没有合法出口。
- **原文结构在 `raw.md` 里丢失**：内联 Markdown 与多行段落被字段边界截断，复核时产生歧义。
- **自检串行 153s**；非 git 大仓每轮全量哈希与搜索把门禁拖慢到秒级甚至十秒级；
  判据漏报只靠手写负例，覆盖不到「字段在、值不对」。
- **独立性全靠自述**：同上下文冒充「独立审查」没有成本，也没人知道验证是在哪个上下文做的；
  单靠说「已独立验证」无法分辨。
- **回退没有整轮上限**：每层各自设了连败上限，但 AI 可以在层间来回回退无限次，一次任务能
  无限自驱消耗而不交账。
- **度量只有清单没有数**：门禁次数、一次通过率、升级与回退分布无人统计，改进无从衡量。
- **分母的出处仍是自述**：用户旅程与交付面控件清单由 AI 自己列，说不清哪一趟来自原文哪句、
  哪个控件来自现有哪个界面/角色，等于分母又回到自己写。
- **逐条 RQ 成立不等于 goal 成立**：交付前回看逐条核需求，却没人回答 charter 里最初要的
  那个结果现在是否成立。

### 改了什么

- **不绑定版本管理（`loopctl.py` / `verify_evidence.py` / `check_evidence.py`）**：
  非 git 项目在 `enter SURVEY` / `enter IMPLEMENT` 自动建文件快照 `snap-<12 位>`，落在
  `.trustee/.snapshots/`（清单 + 文本副本，不再引用自动清理）；`survey_base` / `implement_base`
  在 git 仓仍是 commit sha，其他项目为 `snap-…`，`changed_files()` 按快照清单比对
  （新增 / 修改 / 删除都算）；暂存区与已推送历史祖先检查在非 git 仓跳过；
  `verify_evidence.py --at` 接受 `snap-…`；`review-input.md` 的入度 / 定义探测 / 同名实现 /
  调用点计数在非 git 项目改本地遍历，历史返工如实写「无版本历史，不判」。
- **文档按读者分三套**：
  - 人：README 重排为「为什么值得用 → 总览图 → 五层工件 → 一条需求怎么走完 → 快速开始 →
    运行中补充与外部能力 → 何时找你 → 产物与目录 → 三类读者 → 验证 → FAQ → 资料 → 仓库结构」；
    流程示意图由 Mermaid 改为 2x PNG（部分设备预览不到 Mermaid）；给 AI 读的
    `references/control/one-shot.md` 改回纯文字流程块。
  - AI：`SKILL.md` 重排为十节，保留速查表与唯一权威指针；阶段方法拆成「操作卡（必读）+
    完整版（按需）」——新增 `L1/spec-card.md`、`AS-IS/survey-card.md`、`L2/design-card.md`、
    `L4/verify-card.md`，`paths.GUIDE_OF` 每阶段必读从 18–56 KB 降到约 15–18 KB；
    新增 `L3/debug-fix.md`（缺陷修复 / 重构 / 依赖升级 / 性能 / 数据迁移的起手式与完成口径）。
  - 机器：`references/DOC-MAP.md` / `ARTIFACT-MAP.md` 标注读者与生成方式（`paths.py --write-doc-map`）；
    新增 `check_doc_commands.py` 把文档里的示例命令用真实 `argparse` 探针核对（不靠自述）。
- **验收判据与验证方式分离（方法论去写死）**：`change-dimensions.md`、`L1/spec.md`、
  `L2/design.md`、`L3/implement.md`、`L4/verify.md`、`AS-IS/codebase-reality.md` 与各模板只写
  「证据必须观察到什么、要留什么可复核结果」；验证方式、工具、产物形态、命名与目录由项目决定。
  界面/交互验收给出「从判据到操作法」的步骤（AC × 状态矩阵、可复核产物、跨进程覆盖），
  OCR 回读只列为可选辅助。脚本同口径：`check_units.py` 视觉/交互证据词表放宽并读「形态」列，
  `check_spec.py` 维度词表放宽、`check_reality.py` 检索方式词表放宽且不按长度卡测试命令，
  `verify_evidence.py` 只回译可回译命令，`loopctl.py` 的 review-input 排除证据产物与表现层文件。
  `pass^k` 由硬要求收口为高风险/争议时的可选强化。
- **语言无关（脚本近似提示，语义理解交给模型）**：
  - 新增共享模块 `scripts/crosscut/lexicon.py`：`has_cjk` / `term_in` / `any_term`；
    拉丁词按词边界（`entry` 不命中 `test_limit_from_entry`、`must` 不命中 `mustard`、
    `can` 不命中 `can't`），英文常见词形（复数 / `-ed` / `-ing` / `-e` `-y` 变化）近似匹配，
    中文按子串。
  - `check_l0.py`：按 `。！？；!?` 与句点切句（放过 e.g./i.e./etc. 等缩写与小数）；
    数字单位支持 `days / seconds / ms / minutes / hours / times / items / % / MB…` 并与中文
    归一到同一组（`30 days` ≡ `30 天`、`200 ms` ≡ `200 毫秒`）；情态/量词/否定词表补英文。
  - `check_spec.py`：模糊词、八类触发词、弱/可观测断言、维度必含词、五类流程阶段
    （start/mid/end/interrupt ↔ 起/中/终/断）、英文用户故事、界面元素/生命周期词表、
    NFR 量化单位全部双语；判关键词前先 `strip_code(segment)`，避免行内代码
    （`--filter`、`test_limit_from_entry`）误触发维度或查询范围要求。
  - `check_units.py` / `check_granularity.py` / `check_reality.py` / `check_backcheck.py` /
    `check_review.py` / `verify_evidence.py` / `rollup_coverage.py` / `check_sources.py` /
    `check_evidence.py`：
    值枚举与同义（裁决结果、变更关系、是否、来源分类、意图/活跃性/行为分类）支持中英并归一
    到同一内部值；状态/处置/基线计数（`N passed` / `命中 N 处` / `matches`）双语；
    `check_reality.py` 的 `CMD_HINTS` 扩到 LSP / codegraph / ctags / pytest / npm / cargo 等；
    `check_evidence.py` 的 build / lint 槽位接受 `not configured` / `no new findings` 等英文结论。
  - 文档写明契约：`references/L0/agents-contract.md` 新增「语言与格式契约」，
    `references/L1/spec.md` 与 `references/meta/tooling-map.md` 说明词表只是近似提示，
    `[WARN]` 永不阻断、不得为消警告改原文或堆关键词。新增用例 `lang-bilingual` 与
    `l0-fidelity` 的两条英文声明。
- **语义判定交还模型（显式字段 + 可核对锚点）**：`check_reality.py` 删 `CMD_HINTS` /
  `BEHAVIOR_HINTS` / `INTENT_TRACE_HINTS`，勘察证据 / 行为证据 / 意图依据 / ADD 搜索记录
  要求带可核对锚点（`文件:行号`、反引号命令或符号、稳定 ID、commit、测试名、计数）；
  `check_units.py` 的「谁会疼」「为什么改」与片内结构四值同按锚点判，设计意见符号列须是标识符名；
  `check_spec.py` 的 D-DATA 改必填显式字段 `- 迁移：` 与 `- 查询范围：`、必填
  `## 歧义狩猎记录`；`check_review.py` 的 P0 改必填 `- 不可逆步骤：…`；
  `check_granularity.py` 不再按正文零星词嗅探层位。模糊词、系统动作目标、空断言、维度必含词、
  边界场景等词表直拦全部降为 `[WARN]` 提示。
- **SURVEY 现状识别完整版（候选账本 + 独立挑战）**：新增 SURVEY 第二份产物
  `survey-ledger.md`（模板 `assets/AS-IS/survey-ledger.template.md`）与校验器
  `scripts/AS-IS/check_survey.py`，`gate SURVEY` 两份产物都要 `--artifact`，`check_survey`
  也接入 VERIFY 复核账本与 audit 的双向对账。账本四节：`检索记录`（Q-xx：假设、检索方式带锚点、
  落盘原始输出、命中数=文件去空行与 `#` 注释后的行数、13 类耦合全覆盖）、`候选命中`（H-xx：
  位置带锚点、来源 Q-xx 存在、处置 100% 且只有 改/回归点/无关，落点可核对）、`行为证据`
  （每个 C-xx 至少一条锚点：基线日志 PASS 用例名或落盘非空输出文件）、`独立挑战`（新上下文
  反证：挑战者 / 挑战方式 / 抽查条目（至少 2 个真实 ID）/ 结论 / 缺口与回写）；`reality-audit.md`
  每个 C-xx 须写 `- 账本依据：` 且与 `处置=改` 的 H-xx 双向一致。脚本只做结构 / 锚点 / 计数 /
  存在性机械核对，不写死工具、语言或测试框架；`evidence/` 原始输出不算散落文件。
  `reality-audit.template.md` 与 golden 样例同步；新增用例 `survey-ledger`（正例 + 21 个负例）。
- **门禁与收敛**：新增 `gate <STATE> pass --dry-run` 预检（跑同一套裁决，不写状态、不计连败、
  不落改动清单）；`gate ... pass` 现在要求 `review.md` 写本轮 `review-input.md` 的输入指纹；
  暂存区检查移到每次 `gate pass` 与 `enter DONE`；`git` 红线与长期约束照旧走 `rule`。
  **独立性两级声明**：`review.md` / `evidence.md` / `convergence.md` / `survey-ledger.md` /
  `backcheck.md` 头部必写一行 `- 独立性：`——`独立 — 载体：<新会话/子代理/模型标识>` 或
  `降级 — 原因：<为什么只能同上下文>`；缺失/非法（开头不对、缺 `载体：` 或 `原因：`）阻断，
  降级放行不阻断但脚本打提醒，`loopctl.py status` / `next` / `view` / 进 DONE 时标「独立性未保证」；
  脚本只核声明格式，不判真假（`lexicon.parse_independence`，五个校验器接入）。
  **整轮止损**：上次人工介入之后 AI 自驱回退累计达 `MAX_REWORKS=6` 即停止自愈，转 `BLOCKED`
  并按「未完成交付」失败面收尾（`[UNFINISHED]` 列出卡在哪层、未通过的验收项、已试次数与最近原因、
  `answer` 选项 A 人工接手 / B 按未完成交付收尾），不写完成、不进 DONE；人工回答后预算清零重计。
  回退事件区分 `via=self`（AI 自驱）与 `via=user`（`amend` / `constrain` 触发的回退），`next`
  在余 1 次时提示 `[BUDGET]`。
  **度量落地**：`status` / `view` 固定输出四个从 `history` 现算的数——门禁次数与一次通过层数、
  升级次数、回退次数与目标层分布（`metrics_line`）；规则沉淀率、跨 feature 升级率、五维评分仍为
  人工/评审口径（`references/control/metrics.md` 标明）。
  存量失败（known-red）语义：`runtests.py` / `loopctl.py` 保留非零退出日志并登记来源戳；
  `replay_gate.py` 区分基线既有失败与新增失败（既有失败不算回归，但删 / 改名 / 跳过藏绿一律拒）；
  `verify_evidence.py` 把声称的 `N failed` 与日志逐条回译核对。
- **原文与需求输入**：`raw.md` 保留原始结构（多行段落、标题、列表、表格、内联 Markdown
  不再被字段边界截断，原文逐字节不丢）；SURVEY `reality-audit.md` 新增 `现状语义`（带 `→`
  的行为链）/ `行为证据` / `意图判定` / `活跃性`；L0 支持多来源与冲突裁决、L1 新增规范成分
  全遍与澄清访谈；`check_l0.py` 新增情态/量词漂移提示 `fidelity_drift`（`[WARN]` 不阻断）。
- **运行中输入归位**：`loopctl.py source "原话"` 当场登记外部能力到 `sources.md`（`SRC-xx`）
  并跑 `check_sources.py`；「运行中追加的话」按改变的对象分到 `amend / constrain / rule /
  source / advice / charter.md`；`next` 每次打印归位入口并点名可用外部能力。
- **真实项目实跑后的门禁修正（存量 Python 项目，从需求文档跑到 DONE）**：
  - `loopctl.py next` 的默认动作改为「先预检、预检通过再正式记门禁」（原来只说「直接记门禁」，
    AI 跳过预检去赌连败预算）；CHARTER 清单把 `sources.md` / `commands.md` 指到 `assets/L0/` 模板
    并点名「## 可用外部能力」小节；`constraints.md` / `requirements-checklist.md` 没产出时显示
    「本轮未产出（可选）」而不是「缺」；带来源戳的 `build|lint|current_tests|baseline_tests*.txt(.meta.json)`
    不再被 `status` 算成遗留文件。
  - 门禁拒绝时保留校验器输出的头尾（各约 30 行，中间标明省略），`rollup_coverage.py` 这类
    结论在最后一行的报告不再被截掉原因。
  - IMPLEMENT 设计对账：「声明了但没动」按完整改动清单比对，设计单元只改测试（补防复发测试）
    不再被判空转。
  - 没有源码改动时也生成 `review-input.md`（以改动文件为处置键），纯测试交付同样受
    `review.md` 输入指纹约束；一个文件都没改时不生成空表。
  - `check_l0.py`：条款「原文片段」整行逐字引用（比切句更长）时判为已覆盖，不再反向报漏句；
    漏句提示改为逐句完整列出。
  - `check_spec.py`：契约边「契约源」写 `文件:行号` 与裸路径同样放行。
  - `verify_evidence.py`：勘察证据里多条检索命令与各自命中数按出现顺序成对核对；原来只取
    第一条命令配全部命中数，诚实文档被判「差异超 3 倍」、第二条命令的凭空数字反被放过。
  - 操作卡 `L4/verify-card.md` 写明 VERIFY 动笔前先用 `runtests.py` 落带来源戳的当前日志
    （`--dry-run` 在产物齐之前直接退出）、`check_evidence.py` 的三个位置参数；回看者的输入
    补上「主 Agent 抄来的 assumed 枝干清单」，`backcheck.template.md` 与 `control/state-machine.md` 同步。
- **退役两类自证与关键词门禁（真实项目实跑中它们只制造返工）**：
  - 各产物模板（`spec` / `workorders` / `gwt` / `evidence` / `traceability` / `reality-audit`）末尾的
    「门禁 / 门禁记录 / 改动后核对」自检勾选删除，golden 样例同步；`check_spec.py` 与 `check_evidence.py`
    不再拦「未勾选的门禁项」。这些勾选复述的就是脚本已经裁决过的内容，勾选只证明 AI 读过清单。
    `evidence.md`「必要检查」里按槽位写的 `- [x] build：…` 不在此列，它仍由来源戳核对。
  - `check_spec.py` 对 BR「触发」列的类别覆盖（每条 RS 至少 2 类、按维度必答的类别）由硬拦降为
    `[WARN]`：类别靠词表近似识别，判不准语义，硬拦只会逼人往这一列堆类别词。「没有任何枝干」仍是硬拦。
    提示抬头由「N 项超限」改为「N 项提示」。
  - `references/L3/debug-fix.md` 分流表新增一行：报告的行为在当前代码里已经成立时，不回退、不改业务代码，
    把复现用例作为防复发测试交付，并用「修复前的版本上失败、当前通过」作为先红后绿的证据。
- **自检与回归矩阵**：`selftest.py` 用例级并行与长超时优先（153s → 约 55s）；缺工具用例
  标 SKIP，`--strict-tools` 把 SKIP 当失败；`e2e-node` 的 Node 最低版本精确到 **18.15**
  （18.1–18.14 只输出嵌套 TAP）；新增 `vcs-agnostic`、`gate-dry-run`、`judgment-mutations`、
  `e2e-node`、`large-repo-e2e`（1500 文件非 git 仓）、`doc-command-guard`、`replay-known-fail`、
  `e2e-known-fail`、`help-guard`、`sources-hint`、`source-capture`、`reality-semantics`、
  `l0-norm-warn`、`review-input-fingerprint`、`kickoff-inline`、`lang-bilingual`、
  `independence`、`loopctl-budget`、`source-anchor` 等用例；实跑修正另加 `l0-clause-superset`、`gate-output`、`review-input-nonsource`、`br-trigger-warn`，并给 `spec-chain-contracts`、`verify-evidence-scope`、`neg-design-scope`、`loopctl-flow` 追加对应检查；`survey-ledger` 追加独立性声明三种变异；
  `review-input` 的符号计数对未跟踪新文件改用 `git grep --untracked` 并过滤 `.trustee/`。
- **分母来源锚点（旅程 / 交付面控件清单）**：`spec.md` 每个 `### J-xx` 旅程加必填
  `- 来源：`，交互闭环表（交付面控件清单）加必填「来源」列——三种写法：`原文 — "<原句片段>"`
  （`check_spec.py` 反查它逐字出现在 `raw.md`＋变更记录里）、`现有 <路由/页面/接口/角色清单> — <位置>`、
  `推导 — <依据 + 锚点>`；脚本只核形式与锚点（`lexicon.parse_source` / `source_text_problems`），
  不判断推导是否合理，也不要求列全。`raw.md` 不在（孤立夹具）时只核形式。
- **回看目标复核**：`backcheck.md` 的「回看结论」加必填 `- 目标复核：成立 | 部分成立 | 不成立 — <证据锚点>`
  （对照 charter 的 goal 回答「最初要的那个结果现在成立吗」）；非「成立」必须写
  `- 处理：回写 <RS-xx@N / change-log 第 N 条>` 或 `- 处理：升级 <问题>`，只下结论不回流即拒。
  `check_backcheck.py` 只核格式、证据锚点与处理去向，不判结论真假。
- **退役原则（防止只增不减）**：`references/meta/methodology-map.md` 新增采纳与退役原则第 5 条——
  harness 组件编码的是对当前模型缺陷的假设，假设会过期；每次大版本评审跑消融（拿掉一个门禁 /
  字段 / 模板段用真实任务重跑，真实失败没有重新出现就降级或删），加机制前先问它在什么条件下被删掉。
- **性能**：非 git 大仓给文件清单加 `(size, mtime_ns)` 哈希缓存、搜索与文本读取加缓存，
  3000 文件项目重复 `changed_files` 约 1.7s → 0.09s；`check_release.py` 全树遍历一次建索引。

### 升级要做什么

- **行为大体不变**：git 仓里基线仍是 commit sha、改动清单仍走 `git diff`；
  非 git 项目自动生成 `.trustee/.snapshots/`（默认不进任何清单，是否忽略由你决定）。
- 脚本 / 外部工具若读 `state.json` 的 `survey_base` / `implement_base`，按字符串处理
  （可能是 `snap-…`）。`loopctl.py rule --scope git` 写法不变，文档里的小节名改为「版本管理红线」。
- **验证方式不再写死**：按项目实际验证方式留可复核产物即可；`check_units` / `check_spec` 等
  词表只是可观察内容的近似，不是必须凑的关键词清单；`[WARN]` 不阻断，不得为消警告改原文。
- AI 侧读取阶段方法改为先读同层 `*-card.md` 操作卡，完整版按需查（旧路径都还在）。
- **既有产物需要补独立性声明**：`review.md` / `evidence.md` / `convergence.md` /
  `survey-ledger.md` / `backcheck.md` 头部加一行 `- 独立性：独立 — 载体：…`（确实只能同上下文
  则写 `- 独立性：降级 — 原因：…`，不阻断但会被标「独立性未保证」）；不补会被对应校验器拦。
  模板与全部夹具已同步这条声明。
- **既有规格与回看需要补新字段**：`spec.md` 每个 `J-xx` 补 `- 来源：…`，交互闭环表加「来源」列
  （每行写清控件出处）；`backcheck.md` 的「回看结论」补 `- 目标复核：…`，非「成立」再补 `- 处理：…`。
  模板与夹具已同步。
- `review.md` 补一行 `- 输入指纹：<review-input.md 的 sha256 前 16 位>`（`check_review` 报缺时
  给出当前值）；旧审查补指纹或按新输入重审。
- 旧的 `reality-audit.md` 若要在 2.1.0 下过 SURVEY 门禁，每条 `C-xx` 需补
  `现状语义`、`行为证据`、`意图判定`，`调整` 项补 `活跃性`，且 `勘察证据` / `行为证据` /
  意图 `依据：` 须带可核对锚点（`文件:行号` / 反引号命令或符号 / ID / commit / 测试名 / 计数）；
  每条 `C-xx` 另补 `- 账本依据：`，并产出 `survey-ledger.md`（模板见 `assets/AS-IS/`，
  检索原始输出落 `.trustee/AS-IS/SURVEY/evidence/`），`gate SURVEY pass` 带
  `--artifact reality-audit.md --artifact survey-ledger.md`；
  `workorders.md` 的「谁会疼」「为什么改」同理；D-DATA 条目补 `- 迁移：` 与 `- 查询范围：`；
  P0 审查发现补 `- 不可逆步骤：…`（字段格式见 `assets/` 各模板）；`check_l0.py` 新增的
  `[WARN]` 与降级的词表提示均不阻断旧流程。
- `gate --run-checks` 的非零退出不再一律拒绝，由 `replay_gate` 相对基线裁决；
  `--require-green` 表示「现有通过项零回归且不新增失败」；证据里的失败数必须与日志一致
  （有失败写 `N passed, M failed`，写 `0 failed` 或漏写会判失实）。
- 自检的 `e2e-node` 需要 **Node ≥ 18.15**；没装时标 SKIP 并继续，CI 用 `--strict-tools`
  防止覆盖静默消失。`gate --dry-run` 是可选参数，旧调用不用改。
- `review-input.md` 的未跟踪文件符号计数依赖 `git grep --untracked`；非 git 项仍走本地遍历。

### 验证

- `python3 scripts/dev/selftest.py --jobs 4 --strict-tools` → **594 checks / 166 个用例集 /
  0 unexpected**
- `python3 scripts/meta/check_release.py --root .` → exit 0
- `python3 scripts/meta/check_doc_commands.py --root .` → **140 条**文档命令全部对得上（21 个脚本）
- 反向验证：`vcs-agnostic` 去掉快照或换 `--at` 立刻判「勘察失实」；`judgment-mutations`
  24 处变异全部被拦且命中预期原因；`e2e-node` 改错边界立刻判红、缺 Node 标 SKIP、
  `--strict-tools` 判失败；`large-repo-e2e` 全流程约 17s（预算 60s）、`changed.txt` 只含
  3 个真实改动；`e2e-known-fail` 的 4 个反证（谎报失败数、弄坏基线通过用例、新增失败、
  删掉既有失败）全部被拦；`doc-command-guard` 对错误参数 / 子命令 / 跨子命令错位全部命中；
  `lang-bilingual` 钉住中英切句、单位归一、词形与词边界、must not 不误判、backcheck 归一、
  命中数不重复、sources 英文枚举、`l0-fidelity` 的 8 条声明式用例全部符合期望。

## [2.0.0] — 2026-12-18

以方法论驱动 AI 自主完成整件事：把方法论从各层方法文档提成开工必读的总纲，README 与 SKILL
改为方法论先行；需求模型从「单仓一端」改为「链路分片 / 契约边 / 端到端验收」；支持多端多仓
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
  **契约边（CT）**（生产片 / 消费片 / 交互形态 / 契约源 / 兼容·版本 / 验证方式）、
  **端到端验收（E2E）**。`check_spec.py` 的 `chain_model` 校验三表并派生
  `changed_slices` / `touched_cts` / `in_scope_e2es` / `repos`，下游共用一份。
  `check_units.py` 要求被触及 CT 两侧各有 AC（`验证侧：生产侧|消费侧` 单值）、本轮 E2E 至少
  一条 AC；`check_evidence.py` 按侧表核对契约边与 E2E，结论不许盖过 FAIL/BLOCKED；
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

- `spec.md` 补三张表：`SL`（单端写一行 `SL-01` + `- 无契约边：{理由}` + 覆盖 `J-01` 的
  `E2E-01`）、`CT`（没有写 `- 无契约边：{理由}`）、`E2E`；每条 RS 加 `- 链片：SL-xx`。
  条款账本里 `他端: <端名>` 改为承接成 `RQ-xx` 并标状态。
- `gwt.md`：被触及 CT 两侧各有 AC（`- 契约边：CT-xx` + `- 验证侧：生产侧|消费侧`），
  本轮 E2E 至少一条 AC（`- 端到端：E2E-xx`）；`evidence.md` 补「契约边验证」「端到端验收」。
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

- 规格只有主路径与枝干（异常/边界），没有「从哪个状态进来」；同一按钮在未开始 / 进行中 /
  已结束结果不同，只写一条，实现对了也是错的。这类产品决策只能显式写下来。
- 首次用真实项目实跑暴露三类问题：**设计缺陷**（`rework` 只废目标层，回上游改一轮能绕过
  本该重跑的门禁）、**路径归属**（`root_of` / spec / 日志按 cwd 解析，找不到就静默跳过）、
  **环境触发**（全局 git 钩子让 7 个用例变红）。
- 文档漂移：同一事实多处写法不一，甚至承诺超过脚本能力。

### 改了什么

- **起始状态（S）**：`spec.md` 的每个 J 增「起始状态（S）」表（ID / 起始状态 / 与主路径差异 /
  差在第几步 / 承接），`check_spec.py` 的 `check_start_states` 校验（差异可观测、步骤在主路径内、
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
- `workorders.md` 每个设计单元新增「新增符号」表（含调用方数与「不做谁会疼」）；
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
- **用户旅程与主路径**：`spec.md` 新增旅程 J（起点 / 中段 / 终点 / 中断）、影响面三行、
  候选需求逐条处置、元素生命周期；主路径 F 增 3–7 步表（阶段 / 动作 / 期望可观测状态 / 去向）
  与九条判据。
- **布局 v4 与产物**：`.trustee/<层>/<阶段>/<工件>`（读取按 v4→v3→v2→v1 回退）；
  `.trustee/README.md` 是目录说明书（逐件写谁读、有没有、讲什么）；`loopctl archive` 归档。
- **命令契约两级**：`PROJECT`（`AGENTS.md`）与 `RUN`（`commands.md`），`RUN` 覆盖 `PROJECT`
  须在偏离表登记。统一五维变更维度、失败预算、ID 家族与归桶表。

### 升级要做什么

- `spec.md` 补用户旅程四段、影响面三行、候选需求账本与主路径表；`traceability.md` 补原文条款账本；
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

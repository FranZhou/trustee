# CHANGELOG — trustee

给**从上一版升上来的人**看：这一版为什么改、你要动什么、怎么确认改对了。

设计理由与判据全文不在本文件——`README.md` 讲它是什么、怎么用，`SKILL.md` 讲执行协议，
`references/` 是规格正文。这里只写变化与代价。版本号随合并提交递增：一次合并涨一个 minor。
没做的事不进本文件：未采纳的方案、放弃的选项只留在 commit message 里。

## [2.1.0] — 2026-12-20

不把 skill 绑在 git 上：基线标识与改动清单在非 git 项目里自动改用文件快照（`snap-…`），
暂存区与可改写历史这类 git 专属检查只在 git 仓生效；同时把 README 的两张流程示意图换成
Mermaid，给读文档的人看。另加两项「更准更快」：`gate ... pass --dry-run` 预检（不计连败）、
阶段方法拆成「操作卡（必读）+ 完整版（按需）」，并在 README 明确这是重型 skill、没有降级
模式，简单需求建议直接交给 agent。回归矩阵也补上了语言无关与大仓的全链路验证（Node.js
`node --test` 工程、1500 文件非 git 大仓、锁定 commit 重放与负向变异），并把自检并行化、
给非 git 大仓加缓存。另修掉门禁自身的一处反模式：基线允许带既有失败（known-red），既有失败
不算本轮回归、也不能靠删除/改名/跳过藏成「全绿」，必须如实登记；文档里每条示例命令也纳入
自检（真实 argparse 解析核对，不靠自述）；selftest 并发提交改为最长超时用例优先。

全部相对 2.0.0；相对 2.1 分支上早先的提交（`13cf417` 及之前）看，新增的是：预检模式、
四篇操作卡（`spec-card` / `survey-card` / `design-card` / `verify-card`）、`GUIDE_OF` 必读
瘦身、README 重型 skill 提示、`gate-dry-run` 用例；以及自检并行、非 git 大仓缓存、判据变异
用例、非 Python / 大仓端到端与 selftest 的依赖工具 SKIP 语义。

### 为什么改

- 使用方用什么版本管理工具是使用方的事：项目可能用 hg / jj / svn，也可能根本不带版本管理
  （普通目录）。原先基线直接取 `git rev-parse HEAD`、改动清单直接取 `git diff`，非 git 项目
  整条 SURVEY / IMPLEMENT / VERIFY 链路要么走不动，要么「改动边界 ↔ 改动清单」这条最贵的
  判据静默蒸发——git 应当是加速器，不是前提。
- README 是给人读的入口，原先的五层工件用 ASCII 流程图表达，扫读成本高且不好维护；Mermaid
  在 GitHub 上直接渲染，改一行图和文字一起走。
- 文档原先按「文件放哪」组织，没有按读者分开：README 里混着只有维护者才需要的门禁细节，
  AI 执行协议里夹着给人看的说明，机器索引与手写散文混排。同一份内容想同时服务人、AI、机器，
  结果三种读者都要在别人的段落里找自己的那一句。
- AI 只能盲写产物后赌一次 `gate`：失败一次就计一次连败，3 次直接 `BLOCKED` 转人工，
  于是倾向「少跑、赌一次过」，返工与升级反而更多。
- 每阶段必读文档太大（SPEC 56 KB、VERIFY 50 KB），真正的操作规则与原理、反例、出处混在
  一起；上下文越长越稀释指令，关键字段反而容易被漏。
- README 没有说清这是**重型** skill：它把边界、验收、证据的成本一次性付清，没有降级模式——
  简单需求按「一句话启动」走整套流程，成本比直接让 agent 做高得多。
- 自检矩阵串行跑约 153s，改一行脚本要等三分多钟才能看到全量结论；非 git 项目每轮出口反复
  全量 sha256 上千文件、审查输入又逐文件重读重搜，大仓一次门禁被拖慢到秒级甚至十秒级；
  判据漏报只靠手写负例，覆盖不到「字段在、值不对」的细处。

### 改了什么

- **快照基线（`loopctl.py`）**：非 git 项目在 `enter SURVEY` / `enter IMPLEMENT` 时自动建
  文件快照 `snap-<12位>`（由仓名与文件 sha256 清单哈希得出），落在
  `.trustee/.snapshots/`（`<sid>.manifest.json` + 文本文件副本）；`survey_base` /
  `implement_base` 在 git 仓里仍是 commit sha，在其他项目里是 `snap-…`。`changed_files()`
  遇到 `snap-` 基线改为快照清单与当前文件清单比对（新增 / 修改 / 删除都算）；不再被引用的
  快照随 `save()` 自动清理，`.snapshots/` 不算本轮改动也不算散落文件。旧布局项目（`spec.md`
  等摊在项目根、没有 `.trustee/` 层目录）保持旧口径、不建快照。
- **git 专属检查降级**：暂存区检查（`check_commit_scope` / `staged_files`）、已推送历史祖先
  检查（`git_history_rewrite`）在没有 git 仓时直接跳过，不再打印「暂存区为空」这类误导提示；
  `review-input.md` 的入度、定义探测、同名实现、调用点计数在非 git 项目改为本地遍历（正则 /
  difflib），历史返工一行明确写「无版本历史，不判」，`test_changes` 用文本差分统计增删。
- **`verify_evidence.py`**：`--at` 除 commit 外接受 `snap-…`，直接读
  `.trustee/.snapshots/<snap-…>/` 的文本副本铺快照（单仓与多仓 `--at 仓=<snap-id>` 都支持）。
- **`check_evidence.py`**：非 git 但走 `.trustee/` 分层布局的项目，缺 `changed.txt` 与 git 仓
  同样拒（快照基线本该生成清单，说明 IMPLEMENT 出口没跑过）；只有旧布局才走
  「`- 改动清单：不可用（<为什么>）`」的声明路径。
- **文档同步**：README 增两张 Mermaid 图（五层工件 + 阶段与门禁），加「不绑定 git」说明并更新
  目录树 `.snapshots/` 行；`SKILL.md` 的「git 红线」改为「版本管理红线」；
  `references/control/loop-controller.md`（版本管理红线、多仓代码仓、按仓基线标识）、
  `L1/spec.md`、`L4/verify.md`、`L2/design.md`、`control/state-machine.md`、
  `crosscut/{document-architecture,execution-flows}.md`、`L0/command-contract.md`、
  `AS-IS/codebase-reality.md`、`assets/L4/evidence.template.md` 去掉「必须有 `.git`」的措辞；
  `scripts/paths.py` 的 `changed.txt` 描述与 IMPLEMENT 状态级文案同步，重生成
  `DOC-MAP.md` / `ARTIFACT-MAP.md`。
- **文档按读者分三套：人 / AI / 机器**：
  - 人：README 作为对外门面按「为什么值得用 → 一张图看全貌 → 五层工件 → 一条需求怎么走完 → 快速开始 → 运行中补充与外部能力 → 什么时候会来找你 → 产物与目录 → 三类读者三套文档 → 验证 → 常见问题 → 资料地图 → 仓库结构」重排（最终版见本版末「README 对外门面重构」条）：居中头部 + 可点击徽章 + 锚点导航；Mermaid 图（主循环、总览、五层工件、阶段与门禁）；GitHub alert 提示块；折叠的完整门禁表与 `.trustee/README.md` 示意节选；「什么样算适合 / 不适合」对照表与 FAQ；`.trustee/README.md` 仍是唯一随状态重写的人页。
  - AI：`SKILL.md` 顶部加「速查」表（要做什么 → 看哪节 → 唯一权威）；`references/control/one-shot.md` 加流程示意图；`references/crosscut/document-architecture.md` 新增「这套 skill 自己的文档也按三套分」并补记 `.snapshots/`。
  - 机器：`references/DOC-MAP.md` / `ARTIFACT-MAP.md` 头部标注读者与生成方式（表块仍由 `paths.py` 生成、自检逐行比对），明确「不是给人从头读的散文」。
- **安装路径修复**：`evidence-changed-missing` 自检改为在临时目录自己 `git init`，
  不再要求测试目录本身被 git 托管——安装器 staging 故意排除 `.git`，真实安装时该用例
  曾因此失败；`vcs-agnostic` 自检的 heredoc 补 `from __future__ import annotations`，
  Python 3.9 下 `str | None` 注解不再在函数定义时求值报 `TypeError`。CI 的安装步骤由
  `--dry-run` 改为真实安装到临时目录，并断言目标不含 `.git`。
- **新用例 `vcs-agnostic`**：在没有 `git init` 的普通目录上从 kickoff 走到 DONE，钉住
  `survey_base` / `implement_base` 为同一个 `snap-…`、`changed.txt` 由快照比对得出、`--at <snap>`
  能回到基线源码、无 git 专属警告、review-input 仍生成且明确标注「无版本历史」。
- **兑现「语言无关」：非 Python 工程端到端（`e2e-node`）**：用零依赖 Node.js 工程
  （`node --test`）从 kickoff 真走到 DONE，再 clone 到锁定 commit 重跑 15 项产物裁决、
  测试命令语义重放与负向变异。顺带修出两处只会在非 Python 工程暴露的问题，并给 selftest 加依赖工具 SKIP 语义：
  - `replay_gate.parse_jest` 原先不认 spec 报告里带小数的毫秒时长（`(4.999125ms)` 并把
    `✖ name` 与 `✖ failing tests:` 汇总标题误收进 case 名），现在按符号与边界解析，同时
    支持 TAP 默认输出。
  - `loopctl._has_test` 对非 Python 源码只按 Python 点分模块名判测试覆盖，`src/intervals.js`
    这种单段模块名被标成「测试缺口」并卡住 `check_review`；现在非 `.py` 文件按文件名/主干名
    在测试文件中的带边界字面引用判定（`review-input-noise` 增加 JS 正反例钉住）。
  - selftest 用例支持 `requires` 声明依赖工具：缺工具时标 SKIP 而非 FAIL（安装目标可能没装
    Node），CI 用 `--strict-tools` 把 SKIP 当失败禁止静默跳过；`gates.yml` 的 selftest
    与 e2e job 安装 Node 20 并运行 `e2e-node`。
- **大仓端到端（`large-repo-e2e`）**：生成 1500 个填充文件的非 git 仓库（无索引的最坏路径：
  每轮出口都要走全量遍历、快照哈希与搜索回译），从 kickoff 真走到 DONE，钉住时间预算、
  `changed.txt` 只含 3 个真实改动、快照能回放基线源码、review-input 不列填充文件、status
  无散落文件；`repos-gate` 的超时从默认 30s 放宽到 120s，避免并行矩阵下偶发超时。
- **门禁预检 `gate <STATE> pass --dry-run`**：跑与正式 `gate` 相同的一套裁决（产物校验、
  状态级裁决、来源戳、`--run-checks` 照跑），但不写 `state.json`、不计 `attempts` / `deny`、
  不落 `changed.txt` / `review-input.md`；通过 exit 0，会被拦 exit 1 并逐条列原因。`next`
  的输出与 `loop-controller.md` / `SKILL.md` 同步说明。修到预检通过再正式记，连败预算留给
  真试过还不过的情形。
- **阶段方法拆「操作卡 + 完整版」**：新增 `references/L1/spec-card.md`、
  `references/AS-IS/survey-card.md`、`references/L2/design-card.md`、
  `references/L4/verify-card.md` 四篇操作卡（产出骨架、必填字段、判据、常见被拒→修法、按需
  再读指针）；完整版 `L1/spec.md`、`AS-IS/codebase-reality.md`、`L2/design.md`、`L4/verify.md`
  降为按需读（顶部加指引）。`paths.GUIDE_OF` 同步：各阶段 `must` 只留 `methodology.md` +
  操作卡（CHARTER 留 `agents-contract.md`，`one-shot.md` 移到 maybe），每阶段必读从
  18–56 KB 降到约 15–18 KB；`change-dimensions.md` 也改为按需。`DOC-MAP.md` 重生成，
  references 文档数 29 → 33。
- **README 定位补充**：首屏加 `[!WARNING]`「重型 skill，无轻量/降级模式」；适用/不适用表
  改为「直接交给 agent 就好」并加「先估难度再决定」；FAQ「每个小改动都要走五层吗」改成
  明确说明没有降级路径、先预估工作难度、简单需求直接交给 agent；补充 `--dry-run` 预检用法；
  三类读者表注明「每阶段一页操作卡必读，完整方法按需」。
- **新用例 `gate-dry-run`**：钉住预检通过 exit 0 且 `state.json` 一字节不变、预检失败 exit 1
  且 `attempts`/`deny` 不增、IMPLEMENT 出口预检不落 `changed.txt` / `review-input.md`、
  预检通过后去掉 `--dry-run` 正式记 pass 能成功并落盘。
- **自检并行**：`selftest.py` 按用例并发（`--jobs N`，默认 `min(8, CPU)`；一个用例内部 check
  仍按序跑，会写的用例各自隔离在临时目录），子进程强制 `PYTHONDONTWRITEBYTECODE=1`；
  `--verbose` 重放失败时带与首跑相同的环境与超时。本机 10 核 8 并发下全量 153s → 55s。
- **非 git 大仓性能**：`loopctl.py` 给 `vcs_manifest` 加逐文件 `(size, mtime_ns)` sha256
  缓存与整份清单缓存（文件变了只重算它）、给非 git 搜索/定义探测加文本缓存、固定串 `grep -l`
  改子串匹配、快照复制只在目录首次出现时 `mkdir`。3000 文件非 git 项目实测：重复
  `changed_files` 约 1.7s → 0.09s，二次 `snapshot_ensure` 约 7s → 0.09s，3000 文件全量读取
  后二次 `_grep_l_args` 0.17s。
- **新用例 `judgment-mutations`**：从两份合规基线（`spec-ok.md` + 证据夹具）出发做 13 处
  定点变异——规格 7 处（删链路分片 / 删 E2E / 删 AC / AC 改模糊 / 删 RS-02 / 改坏 RS-01 编号 /
  删设计约束表），证据 6 处（删失败样例 / 删改动边界 / 删必要检查 / 全改未勾选 / 清空结果列 /
  删残余风险）；基线必须先放行，每处变异必须被拒且报出对的原因。
- **文档命令即测试（`check_doc_commands.py`）**：解析 README / SKILL / `references/**/*.md`
  围栏块与行内反引号里的每条示例命令，核对脚本存在、子命令存在、`--flag` 属于当前子命令
  （区分「属于别的子命令」与「完全未知」）。Python 脚本用真实 `argparse` 探针 dump 子命令与
  选项（子进程 patch `parse_args` 捕获 parser，不要求脚本支持 `--help` 语义），shell 脚本按
  `case` 分支正则提取选项；实测覆盖 121 条真实文档命令、19 个脚本（后续方法文档补充后现为 134 条）。`paths.SCRIPT_LAYER`
  登记并重生成 `DOC-MAP.md`；脚本总数 23 → 24（含 `install.sh`）。新用例 `doc-command-guard`
  四向回归：干净副本放行、README 未知参数被拦、references 未知子命令被拦、SKILL 跨子命令
  参数错位被拦。
- **既有失败（known-red）工程的门禁语义**：旧门禁把「基线本来就有失败」的合法工程卡死——
  `runtests.py` 对 test-log 非零退出不保留日志、`loopctl.provenance_problems` 一律拒 `exit≠0`、
  `gate --run-checks` 对 test-log 非零直接 DENY。如今：
  - `runtests.py` / `loopctl.py`：test-log 非零退出照样保留日志、写来源戳并登记，打 WARN 交给
    `replay_gate` 裁决；来源戳只拦「`exit≠0` 但日志里解析不到任何失败用例」的假日志（命令没跑对）。
  - `replay_gate.py`：区分基线既有失败与新增失败；基线 FAIL 当前仍 FAIL 不算回归但逐条列出
    且不算全绿；`--require-green` 只否决「不在基线既有失败中的失败」；既有失败消失（被删/改名/
    未执行）或标 SKIP 一律否决（跳过不算修复，修好只能是 FAIL→PASS）。
  - `verify_evidence.py`：新增 `parse_test_failures`，把基线/当前结果里声称的 `N failed` 与
    日志失败数回译核对——日志有失败却写 0 failed 或漏写失败数判失实（`3 passed, 1 failed`
    合规，`3 passed, 0 failed` 被拦）。
  - 新用例 `replay-known-fail`（4 条：无回归放行但登记既有失败、新增失败否决、删除既有失败
    否决、跳过既有失败否决）与 `e2e-known-fail`（带 1 条存量红的 Python 工程从 kickoff 真走到
    DONE，再 clone 做四次反证：基线数字说谎 / 弄坏基线通过用例 / 本轮新增失败 / 删掉既有失败
    让日志变绿）。
- **自检调度优化**：`selftest.py` 并发提交顺序按每条用例声明的最大 `timeout` 降序（长任务先跑，
  缩短拖尾），结果按原用例顺序还原，输出表不乱。
- **方法论吸收外部实践**（不照搬工具，只取判据）：`references/crosscut/methodology.md`
  「与门禁的关系」补四条——完整性校验≠人工审批（门禁只判齐不齐、对不对得上，取舍与不可逆
  决策归人）；门禁不能把合法流程卡死（互相等待只会逼出绕过，判据要写清「修好之后是什么样」）；
  存量债务与本轮缺陷分开（不算本轮回归，也不能删/跳过藏成全绿，修好只能是 FAIL→PASS）；
  豁免/降级必须留痕带理由、不得静默跳过（误报同样有害，且更会训练人绕过门禁）。
  `L4/verify.md`、`L4/verify-card.md`、`control/loop-controller.md` 的 `--require-green` /
  来源戳失败表同步为新语义。
- **帮助守卫缺口（`cli.py` 的 `guard_help`）**：扫描发现 28 个脚本共用的 `--help` 守卫只有
  1 个用例碰过，且 `paths.py` 是唯一漏调的：`paths.py --help` 会打印整张索引表而不是用法。
  给它补 `guard_help(__doc__, usage=…)`；新用例 `help-guard` 正向跑全部 14 个相关脚本的
  `--help` / `-h`（exit 0、输出含用法、空目录不落文件），反向用静态扫描 + 变异副本证明漏调
  会被抓住（`check_evidence.py` 变非零、`paths.py` 只剩索引表）。
- **外部能力补充闭环（用户补充 → 识别记录 → 对应时机调用）**：不做大仓文件快照拷贝成本优化
  （超大仓靠 codegraph / 符号索引等上下文能力）。入口提示用户可补充其他 skill / MCP / codegraph：
  `kickoff.py` 成功输出、`SKILL.md`、`references/control/one-shot.md` 各加一句可选提示（不变成
  必答项）。「运行中追加的话」新增第 5 类「外部能力补充」：登记进 `sources.md` 的 `SRC-xx`
  （标「用户补充」），改完跑 `check_sources.py`；长期约定另走 `rule --scope tools`，不当需求变更
  或约束。`next` 读取 `sources.md` 的「可用外部能力」表，在每阶段点名可用项（不可用项不列）
  并提醒取用后写 `U-xx`、用不上写理由、输入不是证据；SURVEY 操作卡与工具纪律写明大仓优先用
  codegraph / LSP 缩小范围，快照只做基线对账；`agents-contract.md`、`sources.template.md`、
  `loop-controller.md`、`paths.py` 的 sources 说明同步。新用例 `sources-hint` 钉住可用 / 不可用 /
  未登记三种状态下 `next` 的行为。
- **随机补充的捕获与归位（`loopctl.py source`）**：用户的补充是逐句、随机来的（一开始也不知道有什么工具）：
  任何一句先识别归类再当场落盘，不靠对话记忆。
  - 新子命令 `source "原话" --name X [--type skill|mcp|tool|cli] [--provides ...] [--boundary ...] [--availability 可用|不可用] [--id SRC-xx]`：
    增量登记 `sources.md` 的 `SRC-xx`（自动编号、标「用户补充」+ 原话留痕；新增缺省 `tool`、`--provides` 取原话、
    边界默认只读；写盘前过 `check_sources`，不合法不写）；`--id` 在原项补细节 / 改可用性，不新增编号、不回退状态；
    原「无可用外部能力」占位行会被清单替换，两者不会并存；`state.json` history 记 `source` 事件。
  - 「运行中追加的话」改为「运行中补充的话（先识别归类，再当场归位）」：按「改变了什么」判定
    需求→`amend` / 约束→`constrain` / 项目规范→`rule` / 外部能力或信息源→`source` / 执行建议→`advice` /
    术语·取舍·边界依据→`charter.md` 对应节；一句跨多类拆开分别落位、拿不准用选择题问、不静默丢弃。
  - `next` 每次打印归位入口（需求→amend｜约束→constrain｜规范→rule｜外部能力/信息源→source｜建议→advice｜
    术语·取舍·边界→charter.md）；`kickoff.py`、`SKILL.md`、`one-shot.md`、`agents_hook.py` 注入文本、
    `agents-contract.md`、`sources.template.md`、`loop-controller.md`、`methodology.md` 反模式同步。
  - 新用例 `source-capture`：未建 `sources.md` 直接登记、缺省字段、`--id` 增量更新、标不可用后 `next` 不点名、
    占位行替换、未知编号拒绝且不动文件、`next` 含归位提醒。
- **文档整体梳理**：`SKILL.md` 重排为十节（定位与速查 → 核心原则 → 何时使用与入口 →
  一句话启动 → 状态机与门禁 → 运行中补充的话 → 自动收敛与异常升级 → 持久化 loop →
  产物与边界 → 文档与脚本导航；165 → 150 行），合并碎片小节与重复说明，修正「29 篇」等
  过期数字和旧节名引用（`one-shot.md`、`methodology.md`）。`README.md` 去重（重型 skill
  提示、适不适合表与 FAQ 各留一处权威表述），IMPLEMENT 口径改为「build 通过、test 相对
  基线无新增失败」，五层表补齐 `backcheck.md`，改正命令契约与目录说明。统一
  `loop-controller.md`、`state-machine.md`、`L3/implement.md`、`AS-IS/codebase-reality.md`、
  `control/autonomous-loop.md`、`crosscut/execution-flows.md`、`crosscut/granularity-ladder.md`、
  `L4/verify-card.md` 的已知失败与零回归口径；`scripts/paths.py` 的需求清单说明按实际
  `30 条` 问句更正（原写 22 条）。用例总数 156 个用例集 / 528 条检查；版本号
  2.0.0 → 2.1.0（README 徽章、SKILL frontmatter、`install.sh` 同步）。
- **缺陷修复/排查方法（新文档 `references/L3/debug-fix.md`）**：新功能之外的常见任务不再只有
  「照 AC 写失败测试」一种起手式。先按根因分层分流（L3 缺陷 / SPEC 漏需求 / DESIGN 漏验收 /
  SURVEY 现状误判 / L0 矛盾升级 / 非代码缺陷）；修复链为复现 → 最小化 → 假设与证伪定位根因
  （区分根因与症状）→ 先写复现失败测试（红）→ 最小修复 → 全量零回归 → 同类扫描 → 证据与回写；
  并给出重构（特征测试钉现状）、依赖升级（兼容矩阵与工程/锁文件单列）、性能优化（同条件基线数字）、
  数据迁移（旧数据/幂等/回滚）各自的起手式与完成口径。`L3/implement.md` 加任务类型分叉；
  `L4/rework-routing.md` 缺陷行、`crosscut/methodology.md` 反模式（把「现象没了」当修好了）、
  `paths.py` 的 `GUIDE_OF["IMPLEMENT"]["maybe"]`、`SKILL.md` 文档导航同步（references 文档 33 → 34 篇）。
- **界面与交互验收操作法（`L4/verify.md` / `L4/verify-card.md`）**：把「留可复核产物」的判据补成可执行步骤——
  验收记录按 AC × 状态矩阵逐行列出（操作步骤 / 预期引 AC / 可复核产物 / 结论）；单端、多端、全链路按交付面取全；
  数据、账号、构建号与环境写清；产物路径写进 `evidence.md` 证据列（注明不要自造 `.trustee/` 子目录，会被判散落文件）；
  跨进程/重启/权限切换必须覆盖；界面验收由独立上下文的 Verifier 执行。**OCR 回读渲染文本只列为可选辅助**
  （辅助发现文案错字/截断/未渲染，看不到几何/动效/读屏且有误识，不单独作门禁、不替代验收与独立审查；
  要用按 `loopctl.py source` 登记外部能力）——本 skill 覆盖单端/多端/全链路全情况，OCR 不是核心。
  `assets/L4/evidence.template.md` 同步证据路径示例。
- **审查输入指纹（`check_review.py` / `review.template.md`）**：`review.md` 的「审查输入」须写一行
  `- 输入指纹：<review-input.md 的 sha256 前 16 位>`，`check_review` 核对；缺指纹或指纹与本轮重算后的
  `review-input.md` 不一致即拒（返工重算输入后旧审查不能替新实现背书，必须重审）。
  `judgment-mutations` 扩到 `check_convergence` / `check_backcheck`（共 24 处定点变异），
  新增用例 `review-input-fingerprint`。
- **方法论收口：验收判据与验证方式分离**：维度、门禁与检查脚本只说「证据必须观察到什么、要留什么可复核结果」，
  验证方式、工具、产物形态、命名与目录由项目决定。
  - UI 验收：`change-dimensions.md` 证据列改判据式（D-VISUAL / D-INTERACTION 要求能观察到渲染/交互结果，方式随项目）；
    `verify.md` / `verify-card.md` 改为「界面与交互验收：从判据到操作法」（观察对象、状态覆盖、可复核产物、辅助回读可选）；
    `spec` / `traceability` / `gwt` / `evidence` / `backcheck` 模板与 `state-machine` / `crosscut` / README 同步。
  - L2：`design-card.md` / `design.md` 写明 `gate IMPLEMENT` 对账只读两张符号表「文件」列，`改动边界` / `测试分层`
    在 `enter DONE` 暂存区范围检查才参与；测试分层与属性测试改为按项目选用。
  - L3：`implement.md` 的 TDD 改为「先红后绿的默认工作方式」（项目可用复现脚本 / CI / 界面证据达到同一目的，
    不能省的是证明验证先失败且失败原因对得上），工具箱标明按项目 / 框架选用；`debug-fix.md` 复现方式随项目。
  - AS-IS：`survey-card.md` / `codebase-reality.md` / `reality-audit.template.md` 去掉「LSP find-references 与 grep 两种都要」，
    改为使用项目可用且合适的检索方式 + 可复核命中清单。
  - 脚本同口径：`check_units.py` 视觉 / 交互证据词表扩展（渲染 / 样式 / DOM / 对比度 / UI 自动化 / 端到端等），
    `declared_symbols` 读「形态」列；`check_spec.py` 维度必含词表放宽、E2E 文案改「写明怎么验」、
    修复 `不可用` 被 `可用` 弱断言误判；`check_reality.py` 检索方式词表放宽、全量测试命令不按长度卡
    （`npm test` / `pytest` 合法，仍拒「跑测试」与占位符）；`verify_evidence.py` 命中数回译只对可回译命令
    （`rg` / `grep` / `find-references`），其他检索方式不猜口径；`loopctl.py` 的 `review-input` 不再把证据产物
    （png / 录屏 / pdf 等）当源码，表现层 html / css 不判单元测试缺口并给说明，文件型 / 产物符号不按调用方计数，
    `check_design_scope` 同步排除产物。
  - 自测：`gate-noise` 补「不可用」/ `npm test` / `跑测试` / 占位符断言；`review-input-noise` 补 png / html / css
    与文件型符号断言。
- **pass^k 口径收口（去掉悬空硬要求）**：`AS-IS/harness-discipline.md`、`control/state-machine.md`、
  `L4/verify.md`、`L3/implement.md` 原先要求独立审查/三视角理解重复采样并在 `convergence.md` 记录，
  但模板与 `check_convergence.py` 没有对应字段。统一改为：pass^k（k=3 起）是高风险/争议/疑似 flaky
  结论的可选强化，普通轮次单次即可；做了的写进 `evidence.md` 证据行或 `convergence.md` 判定备注，
  不新增门禁字段。

- **SURVEY 语义升级（位置事实 → 行为语义）**：`reality-audit.md` 每条 `C-xx` 新增必填字段——
  `现状语义`（带 `→` 的行为链：触发 → 入口/调用方 → 可观察行为与副作用 + 失败分支）、
  `行为证据`（测试名 / 运行日志 / 探针 / commit 等可回溯来源）、`意图判定`（`有意` / `遗留` / `不确定` / `缺失`，
  其中 `有意` 须带可追溯依据、`不确定` 须写 `待确认：…`）；`调整` 项另必填 `活跃性`
  （`活跃` / `开关（条件）` / `疑似死代码（理由）`），模板另提示涉及存量数据时写 `数据现实`。
  `check_reality.py` 校验这些字段（只判「写了且可核」，语义正确性交给独立审查与回译证据）；
  `AS-IS/survey-card.md` 与 `AS-IS/codebase-reality.md` 增加三条操作法——从旅程倒推执行路径、
  限时的意图考古（commit / PR / ADR / issue / 测试断言；无版本管理如实写「意图不可考」）、
  读码假设 + 动态验证（证据强度：运行结果/测试断言 > 历史引证 > 命名/注释 > 纯推断）、
  以及语义结论回写（`charter.md` ADR / 通用边界 / `constraints.md` / 待确认）。
  模板 `assets/AS-IS/reality-audit.template.md` 与 golden 样例、全部过 SURVEY 门禁的 reality-audit 夹具同步；
  新用例 `reality-semantics`（正向放行 + 9 组负向变异：删语义/无箭头/删证据/只写已阅读源码/
  有意无依据/依据不可追溯/不确定无待确认/调整缺活跃性/开关不写条件 全部被拦）。
- **L0 多来源输入与规范条款抽取**：`L0/agents-contract.md` 新增「输入可能不止一份：来源清单与冲突裁决」
  （`charter.md` 的 `## 来源清单` 登记 `IN-xx` 来源/版本/权威序；`raw.md` 仍是唯一原文锚；
  OCR / 转录只作派生副本须注明原件与逐字复核句；冲突逐条写 `## 冲突裁决` 的 `CF-xx`，
  按权威序能判的直接裁并留依据、影响方向或不可逆的升级为选择题）；`kickoff.py` 生成 `charter.md` 时即留出两节。
  `L1/spec.md` 新增「每句还欠一遍规范成分（normative extraction）」：情态、量词与范围、触发与例外、
  定义与引用、主体与角色五类；`check_l0.py` 新增提示性检查 `fidelity_drift`——原文的情态/量词
  （必须/不得/应当/可以/所有/至少/仅…）在 RS 摘要中找不到显性承接时打 `[WARN]`（exit 0，不阻断，
  不得为消警告改原文或硬塞词），数字/否定词漂移继续硬拦；新用例 `l0-norm-warn` 钉住
  WARN 不阻断、数字漂移仍失败、显性承接无警告三种边界。
- **L1 转译保真与澄清访谈**：`L1/spec.md` / `L1/spec-card.md` 新增「转译保真四条」——
  主体/角色、触发条件与例外、量词与范围、情态与否定强度，落笔后逐条回原文核对；
  新增「需求没想清时：澄清访谈」——先给可改草案（标 `assumed`、不回写 `raw.md`）、
  Example Mapping（规则 / 具体例子 / 问题把「友好、流畅」翻成可观察场景）、一次最多 3–4 个选择题、
  回答立即归位（`amend` / `constrain` / `charter.md`）；`hunting` 表补「转译失真」。
  `crosscut/methodology.md` 反模式补三条（把位置盘点当现状勘察、转译时改掉限定词、多来源不登记权威序），
  `meta/methodology-map.md` 的 CHARTER / SPEC / SURVEY 对标与借鉴列同步。
- **README 对外门面重构**：保留全部发布检查锚点（版本/自检/脚本/模板/文档计数），重排为
  「为什么值得用 → 一张图看全貌 → 五层工件 → 一条需求怎么走完 → 快速开始 → 运行中补充与外部能力 →
  什么时候会来找你 → 产物与目录 → 三类读者三套文档 → 验证 → 常见问题 → 资料怎么找 → 仓库结构」，
  新增第三张 Mermaid 总览图与「能力面 × 关键落点」总表，补齐零散补充归位表与外部能力清单说明。

### 升级要做什么

- 什么都不用改：git 仓里的行为与 2.0.0 完全一致（基线仍是 commit sha、改动清单仍走
  `git diff`）。非 git 项目会自动生成 `.trustee/.snapshots/`，若你把它纳入版本库请自行决定是否
  忽略（默认不进任何清单）。
- 文档里的「git 红线」小节改名为「版本管理红线」；`loopctl.py rule "…" --scope git` 的写法不变。
- 外部脚本若读取 `state.json` 的 `survey_base` / `implement_base`，注意非 git 项目里它们是
  `snap-…` 字符串而不是 40 位 sha，按字符串处理即可。
- AI 侧若之前直接读 `L1/spec.md` / `L4/verify.md` / `L2/design.md` / `AS-IS/codebase-reality.md`
  开工，改为先读同层的 `*-card.md` 操作卡，完整版按需查；旧路径都还在，不需要改脚本。
- 审查产物 `review.md` 的「审查输入」新增必填 `- 输入指纹：<review-input.md 的 sha256 前 16 位>`
  （`check_review` 报缺时会给出当前值）；旧审查补一行指纹或按新输入重审。
- 验证方式不再写死：界面/交互验收不限定走查、截图命名或证据目录，按项目实际验证方式留可复核产物即可；
  `implement` 的「先红后绿」默认闭环允许等价复现方式；`check_units` / `check_spec` 的词表只是可观察内容的近似，
  不是必须凑的关键词清单。
- 旧的 `gate` 调用不用改：`--dry-run` 是可选参数，不带时行为与原来一致。
- 自检里 `e2e-node` 需要 Node ≥ 18.15；没装 Node 的机器跑 `selftest.py` 会把这条标 SKIP 并继续，
  不阻断使用与安装；CI 或维护机加 `--strict-tools` 让 SKIP 算失败，防止覆盖静默消失。
- 行为口径变化（不升级就无感）：测试命令非零退出不再一律拒绝，只要日志里有可解析的失败用例
  就保留为证据，由 `replay_gate` 相对基线裁决；`--require-green` 现在表示「现有通过项零回归
  且不新增失败」，不要求顺手修完存量失败；证据里的结果数必须与日志一致（有失败就写
  `N passed, M failed`，写 `0 failed` 或漏写 `M failed` 会被 `verify_evidence.py` 判失实）。
- 旧的 `reality-audit.md` 若要在 2.1.0 下过 SURVEY 门禁，每条 `C-xx` 需补
  `现状语义`、`行为证据`、`意图判定`，`调整` 项补 `活跃性`（字段格式见
  `assets/AS-IS/reality-audit.template.md`）；`check_l0.py` 新增的 `[WARN]` 不阻断旧流程。

### 验证

- `selftest.py --strict-tools` → **528 checks / 156 个用例集 / 0 unexpected**（新增
  `vcs-agnostic`、`gate-dry-run`、`judgment-mutations`、`e2e-node`、`large-repo-e2e`、
  `doc-command-guard`、`replay-known-fail`、`e2e-known-fail`、`help-guard`、`sources-hint`、
  `source-capture`、`reality-semantics`、`l0-norm-warn`、`review-input-fingerprint`）
- `check_release.py --root .` → exit 0
- `check_doc_commands.py --root .` → **134 条**文档命令全部对得上（覆盖 19 个脚本；含
  `L3/debug-fix.md`、走查段 `loopctl.py source`、重写后的 README 与新增方法示例）
- 反向验证：`vcs-agnostic` 去掉快照或把 `--at` 换成当前源码时 `verify_evidence` 的核对立刻
  转为「勘察失实」拒；非 git 项目全程无「暂存区 / git add」输出；`judgment-mutations` 的
  13 处变异全部被拦且命中预期原因；`e2e-node` 把 `mergeIntervals` 的相接边界改错时
  `runtests` / `replay_gate` 立刻判红；缺 Node 时自检标 SKIP、`--strict-tools` 判失败；
  `large-repo-e2e` 在 1500 个填充文件的非 git 项目上全流程约 17s（预算 60s），
  `changed.txt` 只含 3 个真实改动；`doc-command-guard` 对 `--artifcat` / `gte` / 跨子命令
  `--artifact` 的合成错误全部命中；`e2e-known-fail` 的 4 个反证（谎报 `3 passed, 0 failed`、
  弄坏基线通过用例、新增失败、删掉既有失败用例）全部被拦；`help-guard` 对漏调 `guard_help`
  的变异副本同时报出静态缺失与 `--help` 行为退化；`sources-hint` 对可用 / 不可用 / 未登记
  三种状态下 `next` 是否点名外部能力分别断言；`review-input-fingerprint` 钉住合规审查放行、
  缺指纹被拒、旧指纹（输入重算前）被拒三条路；`gate-noise` 与 `review-input-noise` 补齐去写死后的
  弱断言 / 短命令 / 证据产物 / 表现层文件边界断言。

## [2.0.0] — 2026-12-18

以方法论驱动 AI 自主完成整件事：把方法论从「散在各层方法文档里的立场」提成开工前必读的总纲，
再把 README 与 SKILL 的阅读顺序改成方法论先行。随后用两份真实文档（一份 issue 文档、一份 1.8.0 旧流程
用得上的需求文档）在 rich 上按新流程从 CHARTER 走到 DONE，实跑暴露的符号探针与检查器误报一并修掉；
这一轮复核还暴露了「自审冒充独立审查」与「措辞迎合检查器」两处流程问题，已如实整改并补上检查器用例与
独立审查/独立原文回看（三轮审查发现的问题全部修复后复验通过）。

### 为什么改

- 1.x 把大量实跑个案反推成了固定判据：为过检凑可观测动词、删步骤凑 3–7 步、按维度词表堆关键词。
  结果是门禁看起来很重要，方法论却被挤到后面——换一个项目形态，AI 先猜门禁要什么，而不是先答
  「这件事应该得到什么、为什么、怎么判断做对了」。
- 1.x 的 `SKILL.md` 先讲入口与一句话启动，方法论立场（原则、约束优先于脚本）排在文档中段。
  AI 加载后首先读到的是操作步骤，不是判断依据；在新会话里重新对齐方法论的成本因此落在每轮执行上。
- 2.0 的目标是无人值守交付：AI 自己探查现状、定默认值继续跑、失败说真话；人只在不可逆取舍、
  意图冲突、连败超限与越授权红线四类情况下被叫醒。文档结构必须先服务这个目标。
- 1.x 的需求模型是「一个仓库的一端」：交付边界（端）/ 链路步骤 / 他端去向，全都建立在
  「一人负责一端」的假设上。一人负责整条需求链路时这个形状不再成立——跨片契约与端到端结果
  整块消失，而各片 AC 分开看全绿，正是「AI 说做完了」的链路版本。
- skill 原先只认仓库内的证据，不认用户已经装好的其他 skill / MCP：能取到的可靠外部信息仍被从零重学，
  取到了什么、落在哪、采信没有也都不留痕。

### 改了什么

**需求是一条链：链路分片 SL / 契约边 CT / 端到端验收 E2E**

- `spec.template.md` 用三张表替换旧「交付边界（端）/ 链路步骤」：**链路分片（SL）**（ID / 链片 / 端·仓库 / 交付物 / 本轮状态 / 依据·代价，状态四选一：本轮改动 / 本轮沿用 / 另一轮 / 不做）、**契约边（CT）**（生产片 / 消费片 / 交互形态 / 契约源 / 兼容·版本 / 验证方式；没有就写 `- 无契约边：{理由}`）、**端到端验收（E2E）**（用户可观察结果 / 涉及片·边 / 验证方式 / 覆盖 J）。每条 RS 加 `- 链片：SL-xx`，只能挂到「本轮改动」片。单端是只有一个 SL 的退化情形，不再另设模式。
- `check_spec.py`：`chain_model` + `check_chain` 校验链路三表——链片表缺节 / 缺列 / 占位 / 状态非法 / 没有本轮改动片 / 改动片没有 RS / RS 挂非改动片 / 悬空归属都拒；契约边表缺列、生产片=消费片、两侧片不在链片表、任一列空、契约源文件不存在都拒；E2E 缺表 / 空表 / 引用不存在的片边 / 未覆盖 J 都拒，且每个用户旅程 J 必须被至少一条 E2E 覆盖。
- `check_l0.py`：条款去向删掉 `他端`（写「他端:」直接拒并提示应承接成 RQ、由 spec 的链路分片标状态）。
- `check_units.py`：每条被本轮改动触及的 CT 两侧都要有 AC（每条 AC 写 `- 契约边：CT-xx` + `- 验证侧：生产侧` 或 `- 验证侧：消费侧` 单值；两侧都要验就写两条 AC、各带一份证据，不接受「双侧」）；验证侧与 RS 所在链片**解耦**（AC 写的是自己验契约边的哪一侧）；本轮交付面内的 E2E 至少一条 AC（`- 端到端：E2E-xx`）；设计单元的 parent RS 必须挂在本轮改动链片上；被触及的 CT、在范围内的 E2E 取自 `check_spec.chain_model` 的派生集合，下游与上游同一份推导。
- `check_evidence.py`：必需小节新增「契约边验证」「端到端验收」，按 spec 的 CT / E2E 表逐条对账——被触及的 CT 按侧给结果（`| 契约边 | 生产侧结果 | 消费侧结果 | 证据 | 结论 |`），两侧结果与结论都必须合法、证据非空、**结论不能盖过 FAIL/BLOCKED 的一侧**、任一侧 BLOCKED 必须在「残余风险」里点名登记，表头缺列或旧单结果格式直接拒；本轮 E2E 必须有结果；依赖「另一轮 / 不做」链片的 E2E 不得写 PASS / PARTIAL 且必须在「残余风险」里登记。`BLOCKED` 语义改为 `BLOCKED: 依赖 <SL-xx|CT-xx> 未就绪（说明）`：目标须在 SL / CT 表内、不得是本轮「改动/沿用」片或两侧都在本轮交付面内的契约边、须逐条登记进残余风险、整包不能只有 `BLOCKED`。
- 派生集合收进一处：`check_spec.chain_model` 直接输出 `changed_slices` / `touched_cts` / `in_scope_e2es`（外加「本轮改动」片的交付仓 `repos`），`check_units` 与 `check_evidence` 共用，不再各算一遍「被触及的边」「范围内的 E2E」。
- `kickoff.py` / `intake.template.md`：移除「本仓库是哪一端」问询与 `--surface`，也不再设「链路范围」与 `--chain-scope`——本轮改哪些端/仓由 SPEC 的链路分片「端/仓库」+「本轮状态」标出，条件表不重复记一份。
- 模板与夹具：`spec.template.md` / `gwt.template.md` / `evidence.template.md` / `traceability.template.md` / `requirements-checklist.template.md`（22 → 26 条，新增 4 条链路侧；本轮方法审计再补 4 条质量属性/风险条目，共 30）；新增 `spec-chain`、`spec-chain-contracts`、`kickoff-chain`、`l0-no-other-end` 用例，重写 `evidence-blocked` 与 `e2e-real`、`golden` 等夹具，删除 `end-name-consistency`（端名一致性已由 RS / CT 归属检查代替）。

**多端多仓：`.trustee` 属于需求工作区根，端仓是它下面的子目录**

- 布局约定：`.trustee/` 跟着**需求**走，不跟任何端仓走；单端单仓退化为需求根 == 代码仓库根（SL 的「端/仓库」写 `.`），多端多仓时需求根是工作区目录、各端仓（`server/`、`app/`…）是它下面的子目录、各自 `.git`。文档里的路径一律以需求根为基准（多仓带仓前缀，如 `server/src/a.py`）。
- `scripts/paths.py` 新增端仓助手：`norm_repo` / `parse_repo_cell`（`服务端 @ server/`、路径本身、`.`、概念端名四种写法）/ `repo_dir` / `repo_key` / `repo_artifact_name`（`build.txt` → `build.server.txt`）/ `repo_target` / `repo_problem`（路径存在且是 git 仓）/ `delivery_repos`（从 SL 表「本轮改动」片的端仓去重排序，不另存清单）。`check_spec.py` 的链路分片校验接入：路径必须真实存在、`.` 不能与子目录混写。
- **命令契约按端仓分节**：`commands.md` 里 `## 仓库：server/` 每仓一节，节内仍是五槽位；命令以该端仓目录为 cwd 执行（`runtests.py --repo <仓>`、`toolchain-probe.py` 逐仓实测），PROJECT 级读完 `<仓>/AGENTS.md`，**不跨仓回落**；偏离表多仓第一列为 `仓库`；单仓不写节标题，同一套解析器。`runtests.py` 的 `.meta.json` 多记 `repo`。
- **`loopctl.py` 全流程多仓**：`gate --repo`（可重复）与 `--test-log`（可重复、可写 `<仓>=<路径>`，归属依次认显式写、来源戳 `repo`、按位对应）；`--run-checks` 逐仓跑并逐仓落日志；每个交付仓都要有当前日志（缺一个拒并点名「还缺端仓: …」）；`baseline_log` / `current_log` / `provenance` / `survey_base` / `implement_base` 按仓记、`status` 逐仓打印来源；replay 按仓分别裁决、失败原因带 `[仓]` 前缀；SURVEY/VERIFY 的 `verify_evidence` 用 `--at <仓>=<sha>` 逐仓钉快照；IMPLEMENT/VERIFY 的 `changed.txt` 带仓前缀；`review-input.md` 的文件分组、`git grep` 命中、定义式探测、历史热点、测试改动、入度统计逐仓执行；workorders 文件列按需求根相对对账，写成端仓内相对路径时仅当该路径在恰好一个端仓存在才归到该仓前缀（两仓同名不猜、照实报不一致）。
- **证据包多仓**：`check_evidence.py` 的「必要检查」按端仓各写一行（`build@server` / `build@app`，多仓不写 `@` 的行不落任何仓），`build` 来源戳按仓（`build.server.txt.meta.json`）、断言失败信息带（端仓 x）；改动边界与 `changed.txt` 按仓前缀对账；证据里点名的日志按仓定位。契约边验证表改为**按侧给结果**（`| 契约边 | 生产侧结果 | 消费侧结果 | 证据 | 结论 |`），两侧都核、结论不许盖过 FAIL/BLOCKED、BLOCKED 侧须在残余风险登记。
- **审查证据多仓**：`check_review.py` 的 `OK(tool: …)` 佐证按 `delivery_repos` 逐仓读 `build.<仓>.txt` / `current_tests.<仓>.txt` 及其来源戳里的 cmd（此前只读单仓文件名，多仓时 `OK(tool:)` 会被静默判成「日志里没有」）；`review.md` 里 `OK(code: <文件:行>)` 的路径同样按需求根基准写（如 `server/src/…`）。
- 多仓多链路用例补齐：`review-repos`、`repos-partial`（多仓里只改一个仓）、`repos-testlog-map`（`--test-log` 归属：标签 / 来源戳 / 按位）、`chain-multi`（多链片的 CT 两侧与 E2E 覆盖正反例）、`contract-divergence-repos`（按仓登记偏离/未登记拦截）、`repos-e2e`（双仓 `server`+`app` 从 kickoff 到 DONE，克隆重跑 15 项产物裁决 + 逐仓测试重放 + 负向变异）。
- **勘察与事实回译多仓**：`verify_evidence.py` 的 `--at` 支持逐仓 `仓库=<rev>`，各铺一份快照叠成需求根视图（任一仓取不到整份退回当前源码并说明基准），`--test-log` 可重复、按各仓通过数之和核对基线声称数；`check_reality.py` 的基线日志支持 `baseline_tests.server.txt（3 个 case）、baseline_tests.app.txt（2 个 case）` 多条解析（每条存在、可解析、条数对得上）。
- 文档与模板同步：新增 `references/crosscut/document-architecture.md` 的「需求工作区根与端仓」一节；`L1/spec.md`、`L2/design.md`、`L4/verify.md`、`L0/command-contract.md`、`AS-IS/codebase-reality.md`、`control/{loop-controller,state-machine}.md` 补多仓口径；`commands.template.md` 增「多端 / 多仓需求」分节示例与偏离表仓库列；`workorders.template.md` 写明文件列口径；`check_release.py` 新增 `loop-controller.md` 门禁表 ↔ `paths.GATE_OF` / `STATE_GATE_EXTRA` 对拍（并补记 VERIFY 的 `verify_evidence.py`）。新增用例 `spec-repos`、`contract-repos`、`repos-gate`（多仓全流程：SURVEY 逐仓 `--run-checks` 与全仓日志门槛、state 按仓、IMPLEMENT 跨仓 `changed.txt`/`review-input`、设计声明归一、多仓证据包、缺端仓拒、按仓回归点名）、`gwt-chain-sides`（验证侧解耦与单值、被触及 CT 两侧、未触及 CT、E2E AC）、`evidence-chain-sides`（按侧表正反例、结论不许盖过 FAIL、BLOCKED 需残余风险、旧表头缺列、缺 CT 行）、`verify-at-repos`（多仓 `--at` 快照叠加、快照缺失退回说明、多日志求和）。

**外部能力接入：sources.md 把其他 skill / MCP 变成可追溯的输入**

- 新增产物 `sources.md`（`.trustee/crosscut/CHARTER/sources.md`，模板 `assets/L0/sources.template.md`）：可用外部能力（`SRC-xx`：类型 skill / mcp / tool / cli、名称、能提供什么、可用性、取用边界；没有就写「- 无可用外部能力（已核对当前会话的 skill / MCP 列表）」）、取用记录（`U-xx`：来源 / 取到的信息 / 落点 / 采用或拒绝 / 理由）、冲突与裁决（没有冲突也要写一行）。
- 新增 `scripts/L0/check_sources.py`：登记项合法且编号唯一、类型与可用性在词表内、取用来源必须已登记、「采用」必须有真实存在的落点文件且文件里引用对应 `SRC-xx`、各产物引用的 `SRC-xx` 必须已登记；`gate CHARTER pass` 缺 `sources.md` 直接拒，存在则跑 `check_sources.py`。外部能力是**输入不是证据**：`evidence.md` 仍只认可复现的执行结果。
- `paths.py` 登记 `sources.md`（L0 / 横切 / machine / 模板 / CHARTER 门禁 `check_sources.py`），`loopctl.py` 把它接进 `ARTIFACT_CHECKS` 与 CHARTER 状态级检查；`references/L0/agents-contract.md`、`references/control/loop-controller.md`、`SKILL.md`、`README.md` 同步；新增 `sources-check` 用例（正例、无能力、缺节、类型非法、来源未登记、落点不存在、落点无引用、产物引用了未登记来源）。

- 新增 `references/crosscut/methodology.md`：面向 AI 的方法论总纲——受托人的两个义务、三条工作立场
  （方法论而非结论反推、每步可推导可核验、无人干预闭环）、从意图到证据的推导链、自主决策与四类升级
  边界、完成与失败判据、与门禁的关系、反模式清单。
- `SKILL.md` 把「不可动摇的原则」整节前置到开头（含「约束优先于脚本」），并在 `## 加载哪些文档`
  的导航表首行指向方法论总纲；`README.md` 将「方法论驱动，无人值守交付」提到定位章节，删掉重复的
  原则段；`scripts/paths.py` 把 `crosscut/methodology.md` 加入全部六个阶段的 `GUIDE_OF.must`，
  `DOC-MAP.md` / `ARTIFACT-MAP.md` 随之重生成。
- rich 实跑暴露 `review-input` 的符号探针把非源码文件算成调用点：`Status.__init__` 退到归属名 `Status`
  后命中 `pyproject.toml` 的 `Development Status :: 5` 分类器，把 3 处构造调用报成「申报少 2 处」。
  现在探针过滤文档、配置与数据文件（`.toml` / `.yaml` / `.json` / `.ini` 等），`review-input-noise`
  补一份含分类器的 `pyproject.toml` 夹具钉住「配置不算源码」。
- 用 rich issue #1797（`Status` 支持 `transient=False`）作为需求原文按新流程走通：CHARTER → SPEC →
  SURVEY → DESIGN → IMPLEMENT → VERIFY → DONE 全部走完并通过门禁（门禁提示后修正产物，未改期望、未跳过），`Status` 与 `Console.status` 均新增
  `transient: bool = True` 并传给 `Live`，同步文档；基线 956 passed / 25 skipped，交付 966 passed /
  25 skipped，受保护行为 981 项无回归；`rollup_coverage` 覆盖率 100%、兑现率 100%，`review` 与
  `backcheck` 均完成。
- 用 1.8.0 旧流程曾用过的需求文档 `docs/requirements/markdown-task-lists.md`（rich 的 GFM 任务列表支持）
  在干净 rich 副本上按 2.0 新流程完整走通 CHARTER → SPEC → SURVEY → DESIGN → IMPLEMENT → VERIFY → DONE，
  验证新方法承接旧文档不卡：`ListItem` 识别并渲染 `☐` / `☑`、新增 `task_lists` 开关与
  `markdown.task.checked` / `unchecked` 样式、补 `docs/source/markdown.rst` 与 6 条新用例；
  基线 956 passed / 25 skipped，交付 962 passed / 25 skipped，受保护行为 981 项无回归。
- 实跑暴露两处检查器误报并修复（均为门禁近似失效，非产物缺项）：
  - `check_spec.py` 的未勾选门禁检查原来全文找 `- [ ]`，规格正文讲 GFM 任务列表语法时被误判为
    未勾选门禁项；改为只扫描「## 门禁」小节，并新增 `spec-task-syntax` 用例钉住正文放行、门禁拦截。
  - `check_reality.py` / `verify_evidence.py` 的 `文件:行号` 正则不认 `.rst`（以及部分文档/脚本后缀），
    文档类现状定位被 check_reality 判成缺定位、被 verify_evidence 跳过核对；补上 `.rst` 等后缀，
    新增 `reality-rst-location` 用例钉住 `.rst` 定位放行与缺失文件拦截。
- 复核发现并纠正两类流程失真（rich-legacy 实跑记录如实重做）：
  - **自审冒充独立审查**：原 `review.md` / `backcheck.md` 在实现同一上下文写成却自称独立审查者与独立回看者，
    `evidence.md` 头部也写了「独立 Verifier（新上下文，未参与实现）」。现已改为如实标注：evidence 为
    「与实现同一上下文整理的自证证据包（非独立）」，审查与原文回看被迁出旧文件后，分别由两个全新上下文的
    独立角色重做并写完最终版本（旧版仅归档留作审计，不再作为放行依据）。
  - **措辞迎合检查器**：`check_evidence.py` 用 `\S{6,}` 判 build/lint「未配置」理由，把带空格的中文理由
    （如「仓库未接入 lint 工具」）误判成没给理由；当时产物为过检去掉了理由里的空格，属于反向改写产物。
    修复检查器：新增 `has_reason()` 按去掉空白后的实质字符数 ≥6 且排除占位词判定；恢复产物中的自然措辞；
    新增 `evidence-reason-spaces` 自检用例（带空格理由放行、占位「不适用：无」拦截）。
- 独立审查与原文回看共三轮，发现全部修复并补充测试与契约：
  - 第一轮：硬换行被标记切片吞掉（P1）→ 保留硬换行；转义/行内代码与样式包裹的 `[x]` 被误识别（P2）→ 改为
    解析前按行内源文本识别；断言偏弱、以及访问 `Renderables._renderables` 私有属性（P2）→ 加强断言并去掉私有访问。
  - 第二轮：文档定义 `[x]: url` 引用时列表项被解析成链接（P1）→ 识别前移到行内解析前并新增引用定义用例；
    `render_bullet`/`render_number` 样式选择重复（P2）→ 提取共用 `_task()`。独立回看推翻两条 assumed 枝干：
    BR-15（`Theme({}, inherit=False)` 实则输出无样式而非内置默认）、BR-17（文档测试只匹配关键词、未校验
    `Markdown` 签名）→ 修正 RS-05/RS-06、BR-15 口径并补签名核对与未注册样式断言；新增 BR-19 记录链接引用边界。
  - 第三轮：空标记项与有序项续行前导空白泄露（P1）→ 切片后剥离续行前导空白并补用例；终审独立审查
    APPROVED（P0=0 / P1=0 / P2=2）：P2-1 混合空格/制表符分隔残留多余空白，作为非阻塞建议登记残余风险留待后续；
    P2-2 日志停在旧 HEAD，按最终提交 `df8f6df` 重新生成 build/current_tests/changed/review-input 并重跑门禁。
  - 同步文档与契约：`spec.md`（BR-15/BR-18/BR-19、RS-01~RS-06 边界与失败样例）、`gwt.md`（17 条 AC + REG-01，
    共 18 条验收契约）、`traceability.md`（EV-01~EV-18）、`workorders.md`（DS-01 识别前移到 `_extract_task_markers`
    与 `extract_task_marker`）、`docs/source/markdown.rst` 与 `tests/test_markdown.py`（16 项测试，+8 个测试函数）。
- `loopctl.py` 修复两处快照/基线时点缺陷（rich-legacy 实跑复现）：
  - `gate SURVEY pass` 后 `survey_base` 原取当前 HEAD，且 SURVEY 复核未带 `--at`，代码提交后复核会把勘察事实
    误判成失实；现 `survey_base` 取基线测试日志来源戳的 `git_head`，SURVEY 的 `verify_evidence.py` 加 `--at survey_base`。
  - `enter IMPLEMENT` 的 `implement_base` 原取当前 HEAD，返工/重跑后会把实现期间已提交的改动漏出 `changed.txt`；
    现取 `survey_base` 回退 `git_head()`，确保本轮所有实现与修复提交都进入改动清单。
- 一致性/冗余清理：`README.md` 与 `SKILL.md` 明确 `toolchain-probe.py --write` 只在契约不存在时建待填模板、
  不代替实测；`intake.template.md` 与 `SKILL.md` 的旧表述「三个问题 + 三个默认值 / 三个问题」改为
  「缺的必答项（最多四个问题）」；`state-machine.md` 与 `execution-flows.md` 的旧角色名 Diff Auditor /
  Gatekeeper 改为确定性对账与闸门脚本（`changed.txt` + `check_evidence.py`、`loopctl gate` / `replay_gate.py`）；
  `loop-controller.md` 补 SURVEY `survey_base`、IMPLEMENT `implement_base` 与 VERIFY `--run-checks`
  （build / test-log / lint 及来源戳）说明；`verify.md` 同步理由判定口径与 `implement_base` 口径；
  `agents-contract.md` 精简命令契约重复段，`commands.template.md` 补充 `--write` 边界。

**方法论逐层梳理：风险优先、质量属性场景与测试强度**

逐层核对 L0–L4 / AS-IS / crosscut / control / meta 的方法论，补上知名方法论的落点与原先隐藏在反面里的反模式限制（只补方法层与模板提示，不新增门禁维度——脚本是近似检查，方法论优先）：

- 总纲 `crosscut/methodology.md`：新增「先处理最不确定、最不可逆的部分（风险优先）」——风险排序（不确定性×影响面×不可逆性）、最薄端到端切片先走通（walking skeleton / tracer bullet）、调研时间盒（spike 结论落点、探针不是交付证据）、设计定稿前与交付前各做一次 pre-mortem、风险须有验证或残余风险登记；反模式追加重试到过/长期 quarantine 掩盖 flaky、质量属性简化成一个数字、只测主路径与最终态、按实现顺手程度排期、图/ADR/术语表当一次性材料、覆盖率或绿灯等同验证强度、先写抽象或为假想需求扩张。
- L0 CHARTER：`charter.md` 明确三节**长期沉淀区**（append-only，带日期与来源）——`## 术语表`（定义+来源，DDD ubiquitous language）、`## 架构决策（ADR）`（`ADR-xx`：背景/约束→备选→决定→代价→何时复看，Nygard ADR）、`## 通用边界清单`（边界/失效模式→触发条件→来源），`kickoff.py` 生成空节占位；此前多处文档说沉淀到这里却无实际落点，现补齐并统一所有引用（含 `L4/understanding-fidelity.md`、`execution-flows.md`、`autonomous-loop.md`、`metrics.md`、`rework-routing.md`、`SKILL.md`）。
- L1 SPEC：四条不做补充（图只能由表派生、不新增并行文件）；情态动词分级（RFC 2119）；用户故事自检（INVEST）；枚举遗漏的风险扫描表（SFDIPOT + 安全/可观测性，启发式非门禁，命中须落 RS/BR/非目标）；`X-NFR` 改写为可验证的**质量属性场景**（ATAM 六要素：来源/刺激/工件/环境/响应/响应度量，ISO/IEC 25010 类别自查；响应度量三形态：带条件的阈值数字、标准符合项、可观察比值/事件数；安全/隐私/无障碍靠可执行场景+负向用例）；`requirements-checklist.template.md` 26 → 30 条（新增 4 条质量属性/风险人工判断条目）。
- AS-IS：勘察补环境指纹（语言/运行时/工具版本/锁文件）、非功能基线（有 `X-NFR` 时必填：当前值/测量命令/负载与规模）、已知 flaky 清单（不能当受保护基线、不靠重试）；第 2 步拆分「跨进程与运行时耦合」五类（配置与开关、跨进程契约与序列化、任务与调度、权限与安全边界、可观测性与运维资产）补齐符号搜索漏掉的一半；改存量前先写特征测试（Feathers characterization tests）钉现状。
- L2 DESIGN：状态流转与并发语义、异常与恢复、测试分层含契约测试/变异/断言强度（Pact 思想）、ADR 五段式选型取舍、按风险触发的设计补充（安全用 STRIDE/ASVS、可观测性、兼容迁移、FMEA-lite、架构适应度函数）；切片按风险不按顺手（walking skeleton / tracer bullet、限时 spike），风险触发项做 pre-mortem；`workorders.template.md` 同步（并发/幂等语义、测试分层扩展、ADR 格式、风险触发补充）。
- L3 IMPLEMENT 与 L4 VERIFY：新增测试设计工具箱（等价类/边界值、判定表/组合覆盖、状态迁移、属性测试、契约测试、滥用用例、故障注入、变异测试、兼容矩阵）；测试确定性（hermetic、不靠重试、flaky 有出口登记、pass^k）；改存量代码先钉住现状（特征测试为 `REG-xx` 证据来源）；证据包补四项环境事实与发布就绪（回滚/迁移回退、兼容窗口、开关灰度止损、黄金信号与告警阈值、runbook）；`P3` 处理明确（能写出触发条件与代价写 `P2` 并注复看条件）；审查与证据模板补「按风险加查」六项（安全 STRIDE/OWASP ASVS、界面 WCAG 2.2 AA、迁移兼容、运行时发布、并发幂等、核心逻辑变异/断言强度，命中写进对应维度、未命中写理由）；返工归桶补 5 Whys / blameless 根因与从返工到长期记忆（澄清→术语表、拍板→ADR、边界→通用边界清单）。
- `meta/methodology-map.md` 逐层对照补齐对标来源与借鉴（29148、INCOSE、INVEST、ATAM、RFC 2119、EARS、SFDIPOT、Feathers、STRIDE、FMEA、C4、arc42、适应度函数、SRE、ISTQB、Pact、属性测试、OWASP ASVS、WCAG 2.2 AA、ODC、5 Whys 等）。

**精简：SKILL 回到入口，细节各归其位**

- `SKILL.md` 从 324 行压缩到 152 行：只保留「两个义务 / 十条原则 / 何时用 / 命中与一句话启动 / 运行中追加 / 只写一个家 / 状态机骨架 / 收敛与升级 / 定位索引」；删掉与 `references/` 重复的完整门禁表、各层职责表、目录说明、资产/模板逐条清单与三轴论述，改为指向唯一权威（`loop-controller.md`「与门禁脚本的绑定」、`DOC-MAP.md`、`ARTIFACT-MAP.md`、各层方法文档）。`check_release` 的计数锚点与 loopctl 子命令清单保留。
- 返工归桶表从 `SKILL.md` 移入 `references/L4/rework-routing.md`「判定表」并与原有口诀表合并为一张（11 类），`SKILL.md`/`execution-flows.md`/`autonomous-loop.md`/`metrics.md` 的引用同步；失败预算与「三档 git 红线」移入 `references/control/loop-controller.md`，各文档改指该处；修复 `loop-controller.md` 中重复的 IMPLEMENT 门禁行。
- `references/control/one-shot.md` 精简为 55 行的首次上手指引（不再重复 SKILL 的步骤与四类升级表）；`autonomous-loop.md` 去掉与总纲重复的升级表；`README.md` 去重方法论三条立场；遗留的「CHARTER/L1 模板/Gotchas」旧沉淀措辞统一到 `charter.md` 三节与 `loopctl.py rule`。
- CI 首次实跑（Linux，无 `PYTHONDONTWRITEBYTECODE`）暴露夹具跨环境不一致：多仓用例的样例仓没有 `.gitignore`，测试生成的 `__pycache__/*.pyc` 被改动清单算成本轮改动、进而判成「设计没声明」→ 两个样例仓补 `.gitignore`（`__pycache__/`、`*.pyc`）；`repos-testlog-map` 用例的 `str | None` 标注在 Python 3.9 运行时求值失败改为 `Optional[str]`（项目声明支持 ≥3.9）；CI 的 selftest 加 `--verbose`，失败时打印用例原始诊断。

### 升级要做什么

- `spec.md` 新增三张表并取代旧的「交付边界 / 链路步骤」：**链路分片（SL）**、**契约边（CT）**、**端到端验收（E2E）**；每条 RS 加 `- 链片：SL-xx`（只能挂「本轮改动」片）。单端项目写一行 `SL-01` + 一行 `- 无契约边：{理由}` + 一条覆盖 `J-01` 的 `E2E-01`；多端项目把整条链的片列全，未改的片标 `本轮沿用 / 另一轮 / 不做` 并写依据。
- 条款账本 `traceability.md` 的 `他端: <端名>` 去向被删除：别端条款同样承接成 `RQ-xx`（或 `本轮不做 / 另一轮`），哪片本轮改由 SL 表的状态列标出；写成「他端」G1 会拒。
- `gwt.md`：被本轮改动触及的每条契约边两侧都要有 AC——每条 AC 写 `- 契约边：CT-xx` + `- 验证侧：生产侧` 或 `- 验证侧：消费侧`（单值，不接受「双侧」；两侧都要验就写两条 AC、各自有可复现证据），验证侧与 RS 所在链片无关；本轮交付面内的每条 E2E 至少一条 AC（`- 端到端：E2E-xx`）；`evidence.md` 必须补「契约边验证」（按侧表头 `| 契约边 | 生产侧结果 | 消费侧结果 | 证据 | 结论 |`）「端到端验收」两节；`BLOCKED` 写法改为 `BLOCKED: 依赖 <SL-xx|CT-xx> 未就绪（说明）`。
- CHARTER 新增必填产物 `.trustee/crosscut/CHARTER/sources.md`（模板 `assets/L0/sources.template.md`）：清点当前会话可用的 skill / MCP / 工具与取用记录；没有可用能力也要写一行「- 无可用外部能力…」，否则 `gate CHARTER pass` 不通过。
- `charter.md` 新增三个长期沉淀小节（`kickoff.py` 生成空节占位，旧项目可手工补在「约束登记」之后）：`## 术语表`、`## 架构决策（ADR）`、`## 通用边界清单`；格式与追加纪律见 `references/L0/agents-contract.md`「CHARTER 的长期沉淀区」，没有就保留「暂无」。
- `kickoff.py` 的 `--surface` 与 `--chain-scope` 均移除：不再问「本仓库是哪一端」，条件表不再有「链路范围」字段——本轮改哪些端/仓由 SPEC 链路分片的「端/仓库」与「本轮状态」标出。
- 多端多仓是可选布局，单端单仓项目不用动：SL 表「端/仓库」写 `.`（或概念端名）即可，命令契约不分节、日志沿用 `build.txt` / `baseline_tests.txt` / `current_tests.txt`。要拆成多仓时：把 `.trustee/` 放在需求工作区根、各端仓放在下面子目录（各自 `.git`），SL 的端仓库写 `端名 @ 仓路径`；`commands.md` 按 `## 仓库：<仓>` 分节；`gate` 可带 `--repo` / 多份 `--test-log`，`--run-checks` 逐仓跑并生成 `baseline_tests.<仓>.txt` / `current_tests.<仓>.txt` / `build.<仓>.txt`；`evidence.md` 的「必要检查」按端仓各写一行 `build@<仓>`，契约边验证用按侧表头；`workorders.md` 文件列与 `evidence.md` 改动边界都写需求根相对路径（带仓前缀）。
- 无目录布局与状态文件变更；`.trustee/` 产物沿用现有结构。
- 团队若自定义过 `SKILL.md` 的加载顺序，把 `references/crosscut/methodology.md` 补进各阶段必读，
  并确认每次开工先读它再读本阶段方法。
- 2.0 不再靠数字阈值当判据：既有项目里的字段与结构不必迁移，但门禁拒绝时应先判产物是否真的满足
  约束，再决定补产物、记 `advice` 还是修检查器，不得为通过检查反向改写产物。

### 验证

- `selftest.py` → **509 checks / 142 个用例集 / 0 unexpected**（新增 `spec-chain`、`spec-chain-contracts`、`spec-repos`、`contract-repos`、`kickoff-chain`、`l0-no-other-end`、`sources-check`、`repos-gate`、`gwt-chain-sides`、`evidence-chain-sides`、`verify-at-repos`、`review-repos`、`repos-partial`、`repos-testlog-map`、`chain-multi`、`contract-divergence-repos`、`repos-e2e`，删除 `end-name-consistency`）
- `check_release.py --root .` → exit 0
- rich 验证目录 `/tmp/trustee-validate/rich-2.0`（分支 `trustee/status-transient`，需求原文
  `docs/requirements/status-transient.md`）：新流程七阶段全绿，交付提交 `d07e876a`；
  `replay_gate --require-green` 981 项受保护行为无回归；新增 10 条用例逐条对应 AC；
  `evidence` / `review` / `convergence` / `backcheck` 与逐项门禁脚本均 exit 0。
- 旧文档验证目录 `/tmp/trustee-validate/rich-legacy`（分支 `trustee/markdown-task-lists-v2`，基线 `3a109cc`，
  需求原文 `docs/requirements/markdown-task-lists.md`）：2.0 新流程七阶段全绿，最终交付提交 `df8f6df`
  （实现提交 `b6bc05e2`，经三轮独立审查/回看修复后收口）；全量 pytest 964 passed / 25 skipped，
  `replay_gate --require-green` 981 项受保护行为无回归；17 条 AC + REG-01 共 18 条契约均有 auto 证据，
  `rollup_coverage` 覆盖率与兑现率 100%；最终独立审查 APPROVED（P0=0/P1=0/P2=2，P2-2 已重生成日志、P2-1 记入残余风险），
  独立回看全部 RQ 成立且无未承接项；`evidence` / `review` / `convergence` / `backcheck` 与逐项门禁脚本均 exit 0。

## [1.8.0] — 2026-12-16

两处结构性缺口：需求横跨多个交付端时，AI 认不出「本仓库做哪一端」，也答不出「这一端在链路上负责哪几步」；CR 只看当次 diff，看不出「这段改动在需求里是哪一条、在整仓里排第几」。另有三处在 VERIFY 最后一公里失效：收敛判定只认自己填的 yes/no，依赖未就绪时没有任何出口，改动对账在非 git 仓库里悄悄降级成一行警告。同时撤掉升级路径：布局迁移脚本与其三个用例一并删除。删完之后实测三代老项目，发现状态的读取位与写入位是同一个常量——v1/v2 项目连 `status` 都起不来。

### 为什么改

- 需求文档的默认叙述视角是「业务」，不是「哪一端」：客户端、服务端、后台的要求写在同一段里。只按这份叙述写 AC，本端会把别端的条款也写成自己的验收——**每条 AC 单看都成立，错在实现的是别人的活**；而本端真正该做的那部分没人认领，漏掉的那条根本没进 AC，覆盖统计因此永远是 0 缺口。
- 条款账本原来只有 `另一轮: <切片名>` 表示「不归我做」，而它是**时间**切片：下一轮我还会做。别端的条款写成它，等于承诺一件不会发生的事；写成 `本轮不做`，又抹掉了「它还得有人做」。
- 识别得出「几个端」不等于识别得出「本端做什么」。一句「后端给全量数据 → 本端调接口 → 本端经 jsbridge 写设备 → 结果回传后端标记」走过三个执行主体，而两端的活根本不是同一件事：一端是编排（调接口、兜部分成功、回传），另一端是实现 bridge。端选错，整篇 AC 都按别端的视角写；端选对但没铺链路，动手时还是要猜 bridge 的方法名、入参、回调时序与失败语义——整条链路建在一个假设上，而每条 AC 单看都成立。
- 端信号词表原来只有客户端 / 服务端 / 管理端 / 开放接口四类，`web`、`H5`、`前端`、`设备`、`jsbridge` 一个都不认。真实需求里最该被问到的第一次（本端是 web 还是客户端），恰恰因此没有发生——原文只命中「后端」一端就被判成单端。
- 收敛判定是整条链路里唯一没人核对内容的地方。`convergence.md` 的 Loop 轮次表一直有五列可数的格子（新增 GWT / 改设计 / 新发现 P0P1 / 消解分叉 / 新增 auto 证据），`check_convergence.py` 一个都不读，只读最后那个填写人自己写的 `有信息增量`。于是「五项全 0 + 写 yes」一路放行——空转被记成收敛；而「连续 2 轮 no」这条判据再也触发不了，因为它要等的两个 `no` 不会有人写。它防的那个自洽空转，恰好可以绕过它自己。同一个脚本还只读「一致」列：三个视角抄成同一句话、一致写 yes，也放行；而三视角的规矩本来就是「三个互不可见的上下文各自生成」。
- 依赖未就绪时整条链路没有出口。bridge 还没发版 → 本轮拿不到 `auto` 证据 → 只能写 `self`，而 `self` 被明令禁止 → 必然被拒 → 重试 → 再被拒，直到连败升级。一件「如实登记」的事被门禁推成了空转，而空转最后通常以「随便写个 PASS」收场——门禁反而把人推向它要防的行为。拒绝本身是对的（依赖没到位不该验收），但没有一句话告诉 AI 这种情况该写什么。
- 「承诺拒、实际只警告」有两处：阶段表写着「改动边界与 `changed.txt` 双向对账（改了没申报 → 拒）」，可不在 git 仓库时 `write_changed_list` 只 `[WARN]` 不写清单，`check_diff_coverage` 读不到清单又只 `[WARN] return`。代价是「夹带」这条最贵的判据在非 git 项目里**整体不存在**，而这个前提没有任何文档写过。
- CR 的输入一直是「实现者递过来的三样」：需求、diff、自述。它能判「这段代码自己写对没有」，判不了「它是不是这件事该有的样子」，也看不见「两个 PR 各自绿、合起来错」——那个错不在任何一个 diff 里，在 diff 与 diff 之间。

### 改了什么

**需求侧：交付边界与条款归位**
- `intake.template.md` 新增「交付端」段；`kickoff.py` 读需求原文，**出现两个以上端信号时停下问人**，不问就只能猜。单端项目一句都不多问。信号词表补上 `Web 端`（web / H5 / 前端 / 网页 / 浏览器）与客户端侧的 `设备` / `Native` / `宿主` / `WebView` / `JSBridge`；英文词按词边界比，`app` 不会命中 `happen` 这类无关词。
- 重跑提示会把 `--surface "<检测到的第一个端>"` 一起列出来，端名带空格也能直接抄。
- **端名只有一个出处**：`check_spec.py` 新增 `check_end_names`——intake 的「交付端」（kickoff 问人的答案）必须与 spec 端表里「本仓库 = 是」的那一端对上；条款账本里的 `他端: <端名>` 必须出现在端表且不是本端。原先 kickoff 问完人，答案写进 intake 就再没人读：端表里写反了也一路放行，那次问人等于白问；账本里也可以写一个端表里根本不存在的端，这条就挂在了一个不存在的端上，覆盖统计还显示 0 缺口。
- 条款账本去向由四选一改为五选一，新增 `他端: <端名>`；`check_l0.py` 强制：必须带端名，且依据里要有契约（接口 / 字段 / 事件 / 时序 / 错误码 …）。
- `spec.template.md` 新增「交付边界」小节（端 / 本仓库 / 本轮 / 依赖契约），单端写一行 `- 单端：{原因}` 豁免；`check_spec.py` 新增 `check_surfaces`：整节缺失拒、别端不写依赖契约拒、没有任何一端是本仓库也拒。
- 「交付边界」下新增「链路步骤」表（步 / 动作 / 实现方 / 本端角色 / 契约出处），只在端表出现他端时必填：本端实现哪几步、哪几步只是调用别端的能力、每处跨端调用的契约写在哪。三条判据：**有他端却没有这张表**拒；**契约出处指到不存在的文件**拒——不判「文档在 Confluence 第 3 节」这种没有解析落点的写法，但写了路径就要求文件在，因为编一个不存在的契约文档在这张表里和真契约长得一模一样；**整张表只有调用、没有一步是本端「实现」**拒——那说明这一趟在本仓库只剩转发，是该问人的形态。

**CR：审查输入补两类视角**（`review-input.md`，脚本现算，不经实现者之手）
- **业务坐标**：文件 → 设计单元（workorders 落点）→ 验收契约（gwt 的 parent）→ 需求 → 旅程（spec 的覆盖）。没有归属的文件标 ⚠：夹带，或设计阶段漏了那片。
- **全局现状**：改动文件的入度（按文件名主干 `git grep`，口径粗糙只看数量级）+ `HEAD..主干` 上动过同一批文件的提交。范围按 `HEAD..主干` 而不是 `base..主干`——按 base 算，本轮自己的提交也会被列成「别人同期改的」，这一节对每次运行恒真。
- `review.md` 的「外部输入」小节要逐条处置这两节里标 ⚠ 的行（复用原有机制，跳过即拒）。

**维护面：撤掉升级路径**

- 删 `scripts/control/migrate_layout.py`（213 行、三代搬迁器）与它的三个用例 `migrate-v1` / `migrate-v2` / `migrate-skip`。全仓对它的代码引用只有一处，反例 0 个——这条升级通道从没被证明能走通，坏在哪个项目上没人会先知道。不维护它，就得删掉，而不是留一份没人验证的脚本当安慰。
- 旧代布局（v3 阶段目录 / v2 层号目录 / v1 项目根与 `.ai-workflow/`）的**读取回退不动**：那不是升级路径，是 `paths.resolve()` 的底座——摘掉它，443 条检查里立刻 93 条失败。写入一律落 v4。
- **状态文件的读与写拆成两个入口**：`paths.state_file()` 只管写入位，新增 `paths.state_read_file()` 走同一套回退（v4 优先，旧代 `.ai-workflow/state.json` 可读）。原来只有一个 `STATE_FILE` 兼两用：只认写入位时 v1/v2 项目直接报「未找到 .trustee/state.json」，老项目连自己在哪一段都看不到；报错还教人跑 `init`，那会新建一份空状态、把已裁决的门禁记录清掉。只认读取位同样不行——写入跟着读到哪写到哪，旧代项目永远升不到 v4。现在老项目第一次写入就在 `.trustee/state.json` 建出基线，旧文件留在原地不再被读。
- 连带清理：`DOC-MAP` 的脚本登记行（由 `paths.py` 重新生成）、`ARTIFACT-MAP` 的搬迁说明、`loop-controller.md` 与 `SKILL.md`/`README.md` 的五处说法、脚本总数 23 → 22；`paths.py` 里只被它调用的 `layout_report()` 与三个标着「已废弃」「保留给老调用方」的垫片（`stage_dir()` / `reader_for()` / `unregistered_docs()`）一并删掉——不再维护向下兼容，就没有理由留着兼容层。

**VERIFY：把最后三公里的判据补上分母**

- `check_convergence.py`：`有信息增量` 必须与五项计数对账——全 0 写 `yes`、合计 > 0 写 `no`、计数写成「有/无」，都拒；三视角三列归一化后逐字相同也拒（那是「一个人写了三遍」，不是三人都想到了）；「一致」只认 yes/no（写「基本一致」等于没有判据）；「收敛签字」三行没勾也拒。这个脚本原先全仓只有一个 exit 0 的用例，从没被证明会红。
- `check_evidence.py` 新增 `BLOCKED` 结果：写 `BLOCKED: 依赖 <端> 的 <契约> 未就绪`，四条同时成立才认——端名必须出在 spec 端表里且不是本端（本端自己没就绪叫没做完，叫 `FAIL`）、契约要写清是哪一份、该条必须逐条登记进「残余风险」、整包不能只有 `BLOCKED`。`rollup_coverage.py` 把它记 0 分，并在报告里另起一行「未验证：依赖未就绪」，与 `FAIL`（验了没过）分开——处置方向不同。
- `check_evidence.py` 的改动对账不再沉默：清单不存在时，项目在 git 仓库里就拒（git 在，清单就该在，说明 IMPLEMENT 出口没跑过）；不在 git 里则要求在「改动边界」写一句 `- 改动清单：不可用（<为什么>）`，让「这门判据本轮不存在」成为一个必须被人看见的事实。与 build 的「未配置：理由」同一个口径。

**测试有效性与零用例契约**

- `review-input.md` 新增「测试改动」一节：本轮新增 / 修改 / 删除的测试文件、增删行数、删掉含断言的行与测试定义、新增的 skip / only 标记。测试文件本来不进「改动规模」与符号表，删断言、加 skip 在日志里仍是全绿，`replay_gate` 只看得见基线用例还在不在。`review.md` 的通用质量维度因此为八维，补「测试有效性」（断言是否对着 AC、有没有 mock 掩盖 / 写死结果 / 删弱断言 / 新测试是否只走正确路径）——L3 那句「这些是 Verifier 要重点抓的作弊模式」第一次有了对应分母。
- `toolchain-probe.py` 把「`test` 跑通但解析出 0 个用例」判为 `DEGRADED` 并拒绝放行 CHARTER：基线为空时 `replay_gate` 找不到可保护的行为，原先放到 IMPLEMENT/VERIFY 才以「格式不认」拒死；口径与「没有可执行基线先修构建」一致。
- `review-input.md` 的两处噪音按真实项目实跑修掉：「测试缺口」里包入口 `__main__.py` / `__init__.py` 折叠成单段包名后认不出包 import 覆盖，改按包名 import 认；「声明符号的实际出现」里 `Class.__init__` 这类点号 + dunder 退到 `__init__` 会数成全仓的类、恒报「申报少 N 处」，改为退到归属类名，并只数源码（不把 workorders 等文档里出现的符号算成调用方）；同类噪音再补一处：非构造 dunder（`__rich_console__` 等协议钩子）按归属类名数到的是所有提到类名的文件，rich 实测申报 1 被数成 7，现改为标 `—` 不判。
- 上述零用例判据补一处误杀：真实项目常见 `test: pytest -q`（只打汇总、解析不出逐 case 行）+ `test-log: pytest -v`；基线来自 `test-log`，这时 `test` 按可用处理，只有两个槽位都拿不出用例才判 `DEGRADED`（calcure 实测撞到）。
- `replay_gate.py` 的 pytest 逐 case 解析漏掉带空格的 parametrize id：正则 `\S+::[^\s]+` 对 `tests/test_b.py::test_split_text[hello world-1-x] PASSED [ 66%]` 整行不匹配，rich 基线 956 条 PASSED 里有 65 条被静默漏掉——基线越完整漏得越多，replay_gate 还会把被删的用例当成「基线里本来就没有」；改按行尾锚定状态词，并认回带 `(原因)` 的 SKIPPED 行（rich 基线 916 → 981），补 `gate-formats` 的含空格夹具。
- 提交范围的「暂存区 ⊆ 设计申报」在多设计单元（workorders 有多个 DS）时误拦：`workorders_scope_files` 用 `re.search` 只取第一处「改动边界」一节，DS-02 的改动边界与各 DS「测试分层」里写明的测试文件都被判成「没申报」——照模板写反而被拒；改为扫描全部「改动边界」「测试分层」节，`neg-commit-scope` 补多片申报放行断言。
- `verify_evidence.py` 的基线核对把 `SKIPPED` 算进测试数，与 `check_reality`「基线日志：N 个 case」只数 PASS 的口径不一致：rich 956 passed + 25 skipped 被判「基线结果声称 956 passed，实际 981 tests — 基线数字失实」，一份诚实的勘察文档被自己的校验器否决；现在只数 PASS，`verify-evidence-scope` 补一放行一拦截两个用例。
- L2 `workorders.template.md` 补回方法里要求的「测试分层」「技术选型与取舍」两节；`design.md` 的「跟随既有模式」补边界：跟接口约定与组织方式，不跟现状审计已标为风险或被约束禁止的缺陷模式。
- `kickoff.py` 把 `--accept` 的验收口径写进 `charter.md` 的「验收口径」小节（原先只落在 intake.md 与人轨视图里），逐条编号 `ACC-xx`；`check_spec.py` 要求 SPEC 有一节「验收口径承接」逐条指向承接它的 RS（一条不漏、至少指向一条已定义的 RS），与 `C-xx → CON-xx` 同性质——只验出现与引用，不判口径写得好不好。

**方法论优先：约束不是靶子**

- 前几版把实跑里踩到的个例写成了固定判据：`spec.md` 里「状态必须含可观测动词 / 不能含感受词」「主路径 3–7 步」、`change-dimensions.md` 里「必须出现迁移/存量/兼容关键词」、`requirements-checklist` 里「脚本绿了就不用再想」——AI 按这些结论反推去凑词、删步骤、改数字过门禁，换个项目形态就失效。这一版把这类表述改回**方法论约束**：先说清要满足的性质（期望状态必须外部可观察、主路径能走完一次旅程、D-DATA 必须回答迁移与查询范围），再说明脚本词表与阈值只是当前实现的近似检查（`check_spec.py` / `check_review.py` 的常量与 `MUST_TRIGGERS` 校准值）。`SKILL.md` 新增「约束优先于脚本」：门禁拒绝时先判断是产物不满足约束还是检查器近似失效，不得为过检查反向改写产物；不得为凑一致改文档数字。
- 同时修掉两处文档里的错误结论：`loop-controller.md` 的 IMPLEMENT 行原写「测试/文档/工程文件不参与对账」，实际它们不进源码对账、但暂存区核对要求在「改动边界」或「测试分层」里申报；`verify.md` 的 400 行 / 6 类 N/A / `README` 的经验阈值改标为经验参考而非门禁判据。
- CI 拦住一处「本地全绿、新克隆漏测」：`neg-accept-gap` 的手写 `charter.md` 夹具被 `.gitignore` 的 `selftest/cases/*/charter.md`（为 kickoff 生成物设的）连带忽略，未进仓库；新克隆上 `check_spec.py` 找不到 charter 便按「旧 charter 没有验收口径」兼容分支放行，负向用例「期望 exit 1 实得 0」。加显式例外并把夹具入库。
### 升级要做什么

- 老项目的 `spec.md` 没有「交付边界」，G1 会拒一次。只涉及一个端就补一行：`- 单端：{为什么只有一个端}`；横跨多端则补表，并在条款账本里把别端的条款改成 `他端: <端名>`。
- 横跨多端的项目还要补一张「链路步骤」表：先铺这条链路上每一步由谁实现，再给每处本端只调用的步写明契约出处。补不出来的那几行就是联调会炸的地方——补表的过程比表本身有用。
- 条款账本里原来写成 `另一轮: <切片名>` 的别端条款，要改成 `他端`——否则它会一直挂在「下轮做」的清单里，而实际上永远不会有人做。
- `convergence.md` 的 Loop 轮次表要五项都填数字，且与「有信息增量」一致：以前全 0 写 yes 也能过，现在不行。三视角三列要真的是三句话；签字三行要真勾上。
- 有依赖他端、这轮等不到证据的条目，别写 `self`（必然被拒），写 `BLOCKED: 依赖 <端> 的 <契约> 未就绪` 并登记进残余风险——它不计入通过，但能让这一轮交得出去。
- 项目不在 git 工作区时，在 `evidence.md` 的「改动边界」补一句 `- 改动清单：不可用（<为什么>）`，否则 G3 会拒一次。
- 已有的 `review.md` 若按旧模板写，下一轮 G3 会因缺「测试有效性」维度被拒一次：按本轮情况补一行，例如 `| 测试有效性 | N/A：本轮未改测试文件 | <本次 diff 不含测试的原因> |`。
- 1.8 之前生成的 `charter.md` 没有「验收口径」小节（旧 kickoff 没把 `--accept` 写进去），G1 的「验收口径承接」对这类老 charter 不启用；重跑 kickoff 或手补 `## 验收口径` 与 `- ACC-01：<口径>` 后，`spec.md` 要补一节「验收口径承接」逐条指向承接它的 RS。
- `traceability.md` 的原文锚点按**项目根**写（`docs/requirements/x.md`）。上一版 `root_of` 把 `.trustee` 当成项目根，照它写成 `../docs/...` 的项目，升级后 SPEC 门禁会报「原文锚点文件不存在」——把前缀 `../` 去掉即可。
- `gwt.md` 里点名的证据文件必须在交付时真的在（例如 `docs/evidence/pty-snapshot.txt`）；老项目若把快照另存在 `.trustee/L4/VERIFY/` 之类的位置，G3 会拒一次：把它交付到契约写的位置并写进 `evidence.md` 的改动边界，或返工 DESIGN 改契约路径。
- 还停在旧布局的项目没有搬迁工具了，但**不需要先搬**：旧代工件与 `.ai-workflow/state.json` 都继续可读，新写入一律落 v4，所以能不动就跑——同一工件会在新旧两处各留一份，读取取新的那份。想收干净，就按 `.trustee/<层>/<阶段>/` 把还在用的工件重写一遍。
- 其余不动：`state.json` 格式没变，`--at`、`--surface` 这类参数都是新增的，旧命令原样可用。

### 验证

- `python3 scripts/dev/selftest.py` → 456 checks / 127 个用例集 / 0 unexpected（新增 `spec-surfaces`、`l0-other-end`、`review-input-views`、`kickoff-surfaces`、`spec-surface-steps`、`end-name-consistency`、`convergence-self-proof`、`evidence-blocked`、`evidence-changed-missing`、`state-legacy-read`、`e2e-real`、`release-guard`、`contract-zero-tests`、`neg-accept-gap`、`contract-quiet-test-log`、`review-input-noise`；删除 `migrate-v1`、`migrate-v2`、`migrate-skip`）
- `python3 scripts/meta/check_release.py --root .` → exit 0

## [1.7.0] — 2026-12-11

需求侧补上 QA 写 testcase 时的第一件事：这一趟从哪几种合法起点出发，各自差在哪一步。

### 为什么改

- 一条 testcase 拆成三段：前置状态 / 步骤 / 预期。后两段都有承接——步骤在主路径表，预期在 AC；只有「前置」两块都不管：主路径按定义只写一条，枝干清单只接异常与边界。
- 于是「未开始 / 进行中 / 已结束」点同一个按钮，三种都是正常状态、结果各不相同，规格里只有一条。实现按一条做完，验收一测就异——这不是做得不细，是需求里没有这一格。
- 这类差异是产品决策（进行中的请求再提交一次，该幂等还是该拒），AI 编不对，只能显式写下来给人看。
- 只写在 SPEC 里也等于没写：L3 按主路径一条验完，那份状态表就没人读了。

### 改了什么

**需求侧**
- `spec.md` 的每个 J 增加「起始状态（S）」：ID / 起始状态 / 与主路径的差异 / 差在第几步 / 承接，2–4 行。它是 J 的子结构，不新增工件文件。
- `check_spec.py` 新增 `check_start_states`：有表，或显式写「单一起点：{原因}」；第一行标基准；差异必须可观测且不含感受词；步骤号必须落在主路径范围内；**两行差异与步骤完全相同即拒**——列了状态却没找到区别。整趟没有用户步骤时与主路径表一并豁免。
- `check_spec.py` 的 `flow_table` 改为四个列名一起认（阶段 / 动作 / 状态 / 去向）：同一个 J 里多了起始状态表，只认两列会把两张表搞混。
- 需求质量清单 21 条 → 22 条。

**验收侧**
- `gwt.md` 的 AC 可以写 `- 起始状态：S-02`；`check_units.py` 做双向核对：引用的 S 必须在 spec 里存在，spec 里每个非基准的 S 至少被一条 AC 引用。复用 CON↔RS 那一套双向一致，不新增概念。

**方法**
- `references/L1/spec.md` 增加「起始状态」与「与枝干清单的分工」两节：S 改的是「从哪来」，BR 改的是「路上遇到什么」；一个状态只影响一步就走 BR，改变入口、终点或好几步才单列成 S。
- 不做重叠硬判：按状态名做语义匹配，误报会比真问题多。

### 升级要做什么

- 老项目的 spec 没有起始状态表，G1 会拒：按提示为每个 J 补一张，只有一种起点就写一行「- 起始状态（S）：单一起点：{为什么只有一种}」。这是本轮唯一必须动手改的旧工件。
- 老项目的 gwt 不用动：没有 S 表时不做双向核对——「没得比」不等于「不一致」。

### 实战修正：一次真实工程跑完后的 12 处

**为什么改**

- 此前所有判据都只在 fixure 上验过，而夹具都摆在用例根目录、都很规整：于是「根往上数三层」「空集恒真」「按文件名找测试」这类错误，在自测里永远测不出来。
- 拿一个真实 Python 工程从 CHARTER 走到 DONE：**代码一次没被拦，15 次拦截全在文档口径上**。其中 3 次有价值，其余是判据对写法过敏——「超出可用宽度」被要求补可观测结果、feature 命名的测试被判「三个源码文件都没有测试」。
- 误报比漏报更贵：它训练人绕过门禁，而一个总被绕过的门禁等于没有。

**改了什么 · 阻断（不绕过就跑不完）**

- `check_l0.py` 的根改为「在 `.trustee` 之前截断」，不再用 `parent×3`：从 `.trustee/L1/SPEC/` 往上数三层算到的是 `.trustee`，`docs/...` 锚点一律报不存在，人只能把锚点改写成 `../docs/...` 才过。
- 技能自己的家目录（`.workbuddy/ .claude/ .codex/ .cursor/ .agents/`）从改动清单与提交范围里排除：装进项目会带进 588 个文件，IMPLEMENT 出口随即 DENY「改了 217 个设计没声明的源码文件」——一条由安装行为触发的拒绝。
- 阶段清单开始写落点：`{path:evidence.md}` 由 `paths.display` 现算。证据包在实现期写、落点在 VERIFY 目录，靠猜的代价是被拒一次再复制三份。
- `runtests.py --out` 的相对路径按项目根展开（原先按 cwd）；裸名仍走统一解析，三处口径合一。
- SPEC / DESIGN 清单补上 traceability 逐层补行：原先到 VERIFY 才被 `rollup_coverage` 要，一测就是 0/12。

**改了什么 · 误报（会训练人绕过门禁）**

- 触发面认类名标签：「空：描述缺失」算覆盖（模板示例写的就是类名），但「空白字符」不算。
- 「可用」只在句尾算弱断言：「超出可用宽度」不再被要求补可观测结果。
- 符号表文件列剥掉 `:行号`：不再同时报「改了没声明」和「声明了没动」两条假结论。
- 测试缺口按 import 名认：feature 命名的测试（`test_x_y.py` 覆盖 `mod.py`）不再全量误报。
- 点号符号（`Class.method`）退到末段成员名再数一次，`口径` 列写明数的是哪个词：原先字面量 grep 恒为 0，这一栏对方法和构造函数没有判别力，却照样占一格「实际 0」。

**改了什么 · 机制缺口**

- 暂存区为空不再假装查过：有改动时报「此刻没有可核对象」，不拦但也不假绿。
- 事实回译绑快照：`verify_evidence.py --at <rev>`，SURVEY 门禁通过时记 `survey_base`，VERIFY 复核时自动按那一刻核对。原先拿交付时的代码重数，「命中 0 处」必然变成几十处，诚实的勘察被判失实。
- `gwt.md` 证据列里的路径必须落地（只查带目录的日志/二进制后缀）：写了 `docs/evidence/x.txt` 却另存别处，等于没交。

**升级要做什么**

- 旧工件不用改。`--at` 由 `gate` 自动传，手工单跑时才需显式给。
- 旧 `state.json` 没有 `survey_base`：VERIFY 退回旧行为（按当前源码核对），重跑一次 SURVEY 门禁即补上。

### 第二轮：状态机、路径归属与「环境触发的红」

**为什么改**

- 上一轮的修正都是「拿真工程跑出来的」，但只跑了一趟。第二趟换三处看：状态机本身、脚本从工件反推项目根的口径、以及自检矩阵在别人机器上跑不跑得动。
- 三类问题混在一起最容易误判：**设计缺陷**（谁守哪条不变式写错了）、**路径归属**（同一件事有两处实现，一处对一处错）、**环境触发**（宿主/Agent 配置让夹具红，产品逻辑没错）。第三类的危害不是误报本身，是人开始习惯「自检有几条红的，正常」。

**改了什么 · 设计缺陷**

- `rework <目标>` 作废该层及其后**每一层**的放行（与 `veto` 共用一个 `invalidate_from()`）。原先只 pop 目标层：IMPLEMENT 记过 pass 之后 rework 到 DESIGN，改完重新过设计门禁、`enter IMPLEMENT`——IMPLEMENT 的旧 pass 还在，而它冻结的证据文件在重新实现之前没变，`gate_stale()` 判不出失效，`enter VERIFY` 直接放行。**「回上游改一轮」曾能绕过它本该重跑的那道门禁，且不需要任何伪造。**
- 封印口径跨版本兼容：可裁决字段集增长（本版加了 `survey_base`）后，旧口径的 `seal` 认一次并打 `[NOTE]`，下次写入自动重封。原先按「当前全集」取摘要，1.6.0 写下的中途状态一升级就被判「在 loopctl 之外被改过」，唯一出路是 `reset`——门禁记录与历史一起丢。
- 未标 `X-NFR` / `X-INTERFACE` 而正文命中关键词，降为提示（`warn`），不再拦放行。判据判的是「文字里有没有这几个字」，不是「这条需求是不是质量属性」：「事件先在内存事件对象里合并」「加密文件夹」「支持并发下载」都是功能需求。**标了 `X-NFR` 就必须量化**那一条仍然硬拦——那是自己认领的义务。

**改了什么 · 路径归属**

- `paths.root_of()` 收编「工件路径 → 项目根」的唯一实现，`check_l0` 改为调用它。
- `check_units` 找 spec 与 `check_reality` 找基线日志都按**工件所属项目根**解析（`paths.root_of`），不再按 cwd：站在 `.trustee/L3/DESIGN/` 里跑时，原先解析到的 spec 不存在，于是「找不到就跳过」把整道 S↔AC 双向核对静默关掉。
- `check_review` 的日志核对改走 `paths.resolve()`：日志在 v4 里**不与 `review.md` 同目录**（`build.txt` 属 L4，`current_tests.txt` 属 AS-IS），原先按同目录找，永远读不到测试日志；读不到时它的约定是「不判」——两道合起来让 `OK(tool: …)` 这句声明没人核对。同目录只作旧布局兜底。

**改了什么 · 环境触发**

- 自检矩阵把 `GIT_CONFIG_GLOBAL` / `GIT_CONFIG_NOSYSTEM` 钉成隔离值：用例里的 `git init` / `git commit` 只受用例自己控制。一份「提交必须带 `Co-authored-by` trailer」的全局钩子能让 7 个用例同时变红，而它们测的门禁逻辑一条都没错。
- 自检矩阵支持 `cwd`：真实工程里命令是从 `.trustee/L1/SPEC/` 这类目录敲出来的，「换个目录就找不到根」必须能测。

**升级要做什么**

- 旧工件不用改。
- 中途升级的人：`status` 会出现一行 `[NOTE] 封印按 1.6.0 的口径核对通过`，照常推进即可，下一次写入自动重封，**不要 `reset`**。
- 若之前为了过门禁把「内存/加密/并发」这类功能措辞改写过：现在不改也能过，提示仍在输出里。

### 第三轮：文档审计——同一件事只留一处

**为什么改**

- 文档之间的漂移已经发生了：`loopctl.py` 的子命令表漏了 `view` / `archive`，而正文三处在用它们；`.trustee/` 根下的东西一处写「四种」一处写「五种」；CHARTER 门禁在入口、README、控制器三处写成三种口径（「五槽位真跑一遍」/「实测 test 槽位」/「实测 test 槽位」）。
- 更贵的一类是**承诺超过脚本能力**：文档说「`check_convergence.py` 检查回写四要素」，脚本只判原因与影响面两项；说「两个指标可自动统计」，脚本只逐处报残留、不折算比率。读文档的人会以为自己已经具备了不存在的保护。
- 还有一处是**术语自己违例**：命名原则禁止「位置词 / 相对时间词」，正文里却留着「上一版」「第五版」「你设想的」——读者无法知道指哪一版，第二人称则让方法论读起来像聊天记录。

**改了什么 · 事实与口径**

- `loopctl.py` 的完整子命令补齐 `view` 与 `archive`（17 个），正文引用不再指向一张不全的表。
- CHARTER 门禁三处统一为「`check_l0_anchor` + 五槽位各实测一遍，`test` 跑不通即拒，无契约 `exit 2` 警告放行」。
- `.trustee/` 根下统一为五项（`state.json` / `README.md` / `feedback.md` / 层目录 / `archive/`），`paths.py` 的注释一并改。
- 回写四要素的第四项统一为「关系标记」（原有一处写成「时间」，两处写成「关系标记」）。
- `spec.md` 的方法正文补上 `[NEEDS CONFIRMATION]`：`check_spec.py` 两种标记都拦，模板也写了，只有方法文档没提。
- `control/state-machine.md` 的批准闸门不再写死 `.trustee/AS-IS/SURVEY/…` 路径，改为由 `gate` 从 state 取（旧布局项目读它当年的位置）。

**改了什么 · 去掉不存在的保护**

- `check_convergence.py` 的定位改为「判原因与影响面」，模板与三份文档同步说明另两项由评审看。
- `crosscut/granularity-ladder.md` 的「占位符残留率 / 越界符号率」标注为人工口径，脚本只逐处拦残留。
- `L4/understanding-fidelity.md` 的收敛判据标出哪一组由哪个脚本判：`check_convergence` 只读 `convergence.md`，判不了代码侧与回看项。

**改了什么 · 旧前缀与不存在的状态**

- `W-` / `G-` / `U/E` 等旧前缀全部改为 `DS-` / `AC-` / `RS·AC·EV`（三份文档 + `convergence.template.md` + `check_convergence.py` 的失败提示）。
- 「把 traceability 条目状态改为『待重验』」改为**版本 +1**（`RS-01@2`）：状态词表里没有「待重验」这个词，写了也没人认；版本号会让旧链接与旧证据被判 `predated` / `outdated`，自动退出计分池。

**改了什么 · 去重**

同一件事写两处，就迟早一处对一处错。五处收敛到唯一出处：

- `crosscut/layer-model.md` 的完成度公式与 ID 前缀表 → `layered-traceability.md` / `naming-system.md`（该文只留「为什么分层」的论证）。
- `naming-system.md` 的边界裁决 5 条与横切标签表 → `L1/change-dimensions.md`（该文只钉名字）。
- `L4/understanding-fidelity.md` 的三角色「看什么/禁止看什么」表 → `L4/verify.md` 的角色隔离。
- `control/one-shot.md` 的三条入口表与降级咒语 → `SKILL.md`。
- `L4/rework-routing.md` 的沉淀去处表 → `control/autonomous-loop.md` 的规则沉淀飞轮。

**改了什么 · 表述**

- 清掉第二人称与相对时间词（「你设想的」「上一版」「第五版」「这套 skill」），统一为客观陈述与「本 skill」。
- `L1/change-dimensions.md` 的标题补齐第五维（原文只列视觉/交互/领域/数据）。
- `references/ARTIFACT-MAP.md` 的列名「门禁」改为「阶段门禁」，并说明它是该阶段全部裁决脚本的并集、不是这一份产物的裁决者（生成器 `paths.py` 同步改，否则下次重新生成会回退）。
- `meta/e2e-validation-findings.md` 的「v1.10 删除平台层」改为实际版本 1.3.0，并在文件头声明「文内数字都是当时值，当前值见 README / CHANGELOG」。

**升级要做什么**

- 什么都不用动。本轮只改文档与两处提示语，不改工件格式、不改状态文件、不改命令。

### 验证

- `python3 scripts/dev/selftest.py` → 423 checks / 113 个用例集 / 0 unexpected（新增 `neg-start-state`、`l0-stage-layout`、`gate-noise`、`verify-at-snapshot`、`checklist-paths`、`evidence-path-declared`、`spec-nfr-hint`、`review-log-location`、`rework-downstream-gates`、`state-upgrade-seal`、`units-spec-root`）。
- 同一套用例在「全局 git 钩子要求 Co-authored-by」的环境下复跑：同样 423 checks / 0 unexpected。
- `python3 scripts/meta/check_release.py --root .` → exit 0。

## [1.6.0] — 2026-12-09

设计期看得见"被改坏的那一层"，审查手里多一份不是实现者给的材料，模板与门禁的承诺两边都兑现。

### 为什么改

- 符号表只申报新增，改签名、改职责、改语义落在申报之外；设计声明与实际 diff 也没有对过账。
- 审查的输入全出自实现者：需求、diff、自述同源，防得住"没写"，防不住"看漏"。
- P0/P1 靠感觉定：「影响体验」和「会丢数据」在文本上长得一样，分级也就无法被反驳。
- 模板首行写着「占位符未填时门禁会失败」，实际整份照抄能通过——每一节都在、每个字段都有值，值是 `{...}`。
- 探针词由发布者自己挑，"命中"在任何文案下都成立。
- L2 说清了"新增哪些符号、放哪个文件、谁调用"，没说**这个文件内部怎么组织**，更没说**并发、缓存、状态归谁**。于是两层为了同一个目标各加了一把手（队列 / 缓存 / 状态位），单看谁都不算错，合起来是竞态；门禁全程没问过这件事。
- lint 槽位一直可空：函数多长、圈复杂度、命名规则这类人眼一眼能看出、机器本来能判的东西，没有任何一道门禁去判。
- 跨层重复的另一半没人管：新增的那一份在 diff 里，已有的那一份在 diff 外。只看 diff 的审查结构上看不见「别处已经有了」，于是同一个实现被写第二遍，或同一份状态被两层各持一份。
- build 只看退出码：一次运行里 33 条告警、`Sendable` 出现 21 次，agent 连报数次 build pass。Swift 6 的并发告警在下一个语言模式里就是 error，exit 0 不等于编得干净。
- 片内结构逐片表态，而「同一件事只能有一个持有者」是跨片的性质：两个 DS 各写「队列由我唯一持有」，逐片看都合法，合起来就是两个队列；审查只拿 diff，也读不出「两个类都在管队列」。
- 提交阶段没有检查：`changed.txt` 的对账只算源码，于是 `.trustee/` 产物、旧 `runs/`、`.gitignore`、非需求文件都是靠人五次纠正才没进历史。
- `amend` 只保证原文与追溯链更新：需求改了六次、change-log 也有，仓库里的文档还是旧的，最后靠人说「我们得更新一下文档」。
- git 没有红线：一次运行里四次 force push、用 amend 改掉已推送的提交，用户才说「不要 push，只创建 commit」。
- 同一套流程有四处等价描述（入口六步、五流程、状态机、命令表），失败预算在六处复述。每次执行抓到的片段不同，顺序和完备性就跟着变——不是执行者不守规矩，是规矩没有唯一版本。
- 每个阶段「做完」的判据散在方法文档里，只有 L1 有逐项清单。跨会话的 AI 只读 `next` 的输出，写进文档的清单它不会去翻。
- 用户当次追加的约束只有一行 append-only 文字：SPEC 抄不抄、审查看不看，都没有判据。`constrain` 之后门禁照样全绿，等于这条意见在 G1 起就消失了。
- 人沉淀的规矩只渲染进 `.trustee/README.md` 的视图，AI 在阶段推进时不读那一页。
- 暂存区检查挂在 IMPLEMENT 出口，而那时暂存区往往还是空的；AI 先过门禁、事后再 `git add`，这道检查永远看不到那一步。
- 索引与实现脱开：工件数量写成 18（实际 22），表 A 把 IMPLEMENT 的门禁写成只有 `replay_gate`，`review.template.md` 只列四项外部输入（实际六项）。
- 「队列 / Store / Service」曾被当作片内结构的示例。那是某一个场景，不该成为判据的锚点。

### 改了什么

**设计期**
- workorders 增加「既有符号（本片改动）」表：符号 / 动作（枚举）/ 文件 / 调用方数 / 为什么改。
- 增加「设计意见（落不到行的）」表：必须钉到具体符号、处置只有「已改」或「不改：理由」、有 owner，每片 ≤3 条（超出只警告）。
- `gate IMPLEMENT pass` 拿 workorders 声明的文件与本轮 `git diff` 现算的源码改动对账：改了没声明直接 DENY，声明了没动给警告。测试、文档、工程文件不参与——那些本来就不在设计声明里，算进来会把误报变成绕过。
- workorders 每个设计单元增加「片内结构」四行：**归属与触达**（状态 / 缓存 / 并发原语 / 连接由哪个类型唯一持有，另一层通过什么调它）、**不在这一层做**、**函数与错误**（规模、错误在哪层转译、回调还是抛出）、**依赖方向**。`check_units.py` 缺任一行即拒；写「按需 / 视情况 / 合理」这类话也拒——那与没写等价。四行是与领域无关的设计判据；项目自己的架构约束（本项目只允许某层持有队列之类）走 `loopctl.py constrain` 记进 `constraints.md`，不占用这一节。

**验证**
- `gate VERIFY pass --run-checks` 把 lint 一并真跑，落 `lint.txt` + 来源戳。lint 退出码非 0 不拦截（存量告警是常态），拦的是**相对基线的新增**。
- `gate SURVEY pass` 自动跑一次 lint 建基线 `lint-baseline.txt`；没有它，「新增 0 条」就没有分母。VERIFY 时才第一次配 lint 的项目，把本次结果补作基线并给警告。
- `check_evidence.py` 的 lint 只认三种结论：`PASS`（来源戳 exit 0）、`不新增：N 条`（与基线逐行比，新增必须为 0）、`未配置：理由`（契约配了却写未配置会被拒；项目里有 `.swiftlint.yml` / `.eslintrc*` / `ruff.toml` 这类配置也拒）。

**审查**
- `gate IMPLEMENT pass` 生成 `review-input.md`：改动规模（源码增删行数，200 / 400 分档）、改动文件的测试缺口、历史返工热点、设计申报的调用方数与实际出现次数之差、**已有同名实现**（新增符号与声明为「唯一持有」的符号，在全仓定义式上是否另有出处）。
- `check_review.py`：同目录存在 `review-input.md` 时，`review.md` 必须有「外部输入」小节并逐项处置，跳过任一项即拒。
- `review-input.md` 增加「已有同名实现」一节：本轮新增的符号、以及「片内结构」里声明为「唯一持有」的符号，在全仓按**定义式**（`class` / `struct` / `func` / `def` / `type` …）查出处；只认定义不认引用，命中列为 ⚠ 项，审查逐条处置。声明为「唯一」的符号，全仓定义超过一处即报第二份持有者。跨层重复的形状是「新增的那一份在 diff 里，已有的那一份在 diff 外」——只看 diff 的审查结构上看不见它。
- 每条 P0/P1 增加 `- 级别依据：…`：P0 要指到不可逆的那一步（数据丢失或损坏、越权、凭据泄露、崩溃、资损），P1 要指到 RS/AC 编号或一个阈值。指不到的降一级，缺这一行直接拒。
- 增加「缺陷类型覆盖」表：八类（ODC）逐类表态，缺类、结论留空、N/A 不给理由都拒；8 类里 6 类以上判 N/A 只提醒。

**命中**
- 探针词改由 `hints/cases.jsonl` 的真实说法驱动，且必须是从这句话里摘出来的词（有序子序列），不能从 description 里抄。
- 判定从「并集里凑够 3 个词」改成「每一条说法都能在 description 里找到落点」——并集是发布者唯一能自己凑的数字。

**一致性**
- `check_units.py` 判占位符：workorders / gwt 骨架原样提交直接拒（代码块与行内代码先剥掉，避免把示例花括号判成没填）；`workorders.template.md` 补上第二个设计单元缺的「既有符号」与「设计意见」两节。
- 规模上限统一为「超 200 行只警告」：模板、`references/L2/design.md`、README 三处原来仍写硬限。
- 入口文档的数量与清单对齐实际：需求清单 21 条、模板 12 个、脚本 23 个（含 `install.sh`）；IMPLEMENT 门禁补上 `replay_gate.py`。工件数量不再手抄——`ARTIFACT-MAP.md` 是唯一出处。
- 门禁绑定表补上实际在执行的状态级裁决：CHARTER 的 `check_l0_anchor`、SPEC 的 `check_l0`、SURVEY 的 `verify_evidence`。
- 升级四类统一为「意图冲突 / 不可逆取舍 / 连败超限 / 越红线」（原来同一件事有「业务取舍」「不可逆取舍」两种写法）；`description` 的「每层 7 项必答」改为 L1–L4 每层。
- 工件索引的读者由「只有两种」改为三类（`machine` / `ai` / `human`），与实际表里的行一致。
- `references/` 正文不再用版本号作时间锚（「1.3.0 起」这类），沿革属于本文件；实证档案里的批次号保留，那是实验坐标不是方法沿革。
- 入口文档去重：`SKILL.md` 里的 `.trustee/` 目录树、状态机判据细节、变更维度表、文档导航表都收成指针——这些在 `references/` 与 `README.md` 已有权威版本，同一张表存两处时改一处就漂一处。每处移走的地方留一行指到哪里，`SKILL.md` 只留执行协议本身。

### 构建告警、跨片归属、提交范围、需求传播、git 红线

- **build 判「新增告警」而不是退出码**：`gate VERIFY pass --run-checks` 仍真跑 build，`build.txt.meta.json` 里多记一项告警条数；`check_evidence` 拿它与 `build-baseline.txt` 逐行比，**新增必须 0**。没有基线时退一步，只要求本轮改动文件上的告警为 0。`gate SURVEY pass` 顺手建基线，编不过只 WARN 不拦。
- **跨片归属冲突**：`check_units.py` 把各 DS「归属与触达」里声明为唯一持有的 owner，按关注点（并发控制 / 状态与缓存 / 事务 / 呈现 / 重试）归族比对，同一族出现两个持有者直接拒。
- **审查输入加「结构原语分散」**：本轮改动的文件里，并发 / 事务 / 呈现 / 缓存与可变状态这几类原语分布在 2 个以上文件时，列为 ⚠ 项交给审查处置。文本匹配，不做语义判定——命中不等于越界，但要有一个人看过。
- **提交范围进 IMPLEMENT 出口**：暂存区里出现 `.trustee/` 产物、被 `.gitignore` 命中却仍被 `add` 的文件、设计未申报的文件，一律拒。判据统一成一句：暂存内容 ⊆ 本轮申报。
- **`amend` 生成 `impact.md`**：列出已有工件并留一列处置；`check_backcheck` 在 VERIFY 逐项追「已更新」或「无需同步：理由」。
- **git 红线成机制**：`gate` 每次 pass 核「上游是否仍是 HEAD 的祖先」，rebase / amend 已推送提交 / force push 当场 DENY；要越过只能由用户明确同意后写 `rule "<原因>" --scope git`。`SKILL.md` 同时给出三档写法（可自行做 / 要问 / 红线）。

### 流程收敛与用户约束可裁决

**流程的单一权威**
- `loopctl.py` 新增 `STAGE_CHECKLIST`：每个阶段「做完」的判据逐条列出，`next` 每次打印。清单只在代码里有一份，各层方法文档只写理由。
- `next` 同时复述已沉淀的规矩——只渲染进视图等于没写。
- 失败预算的六处复述改为指针，数字只在 `SKILL.md` 的持久化表里写一次；四类升级的枚举同理。
- `control/state-machine.md` 文首写明它是状态与顺序的唯一语义权威，其余文档不重复抄步骤。
- `control/one-shot.md` 删掉与入口文档重复的六步脚本块，只留两条跑过才知道的坑。

**用户约束进门禁**
- `constrain` 发稳定编号 `C-xx`，台账增加 ID 列；旧格式（没有编号）仍可读，只是不受新判据管。
- `check_spec.py` 要求每条 `C-xx` 在 CON 表里有承接（来源列写编号）。不转写就拒——CON 表内部一致是不够的，它本来可以一条都不写。
- `review-input.md` 增加「本轮约束」一节，列出台账里的每条 `C-xx`；`review.md` 的外部输入逐条交代实现有没有让开。复用同一个 ⚠ 处置机制，不新增概念。
- 审查输入补上 `constraints.md`：不看它，用户追加的约束就在审查链路上彻底消失。

**暂存区**
- 从「IMPLEMENT 出口」改为**每次 `gate pass` 与 `enter DONE`** 都核。检查发生在门禁时刻，不是提交时刻；提交前最后一次门禁是拦截点。

**边界**
- 写明审查对象是本轮的项目改动，不含 trustee 自身：五层工件不套用在 skill 自己的文档与脚本上，改 skill 的判据是 `selftest.py` 与 `check_release.py`。

**索引对齐**
- 工件数量不再手抄进 `SKILL.md`，以 `ARTIFACT-MAP.md` 为准。
- 表 A 的 IMPLEMENT 门禁补上设计申报对账、暂存区、git 红线、`review-input.md` 生成；这几项由 `paths.py` 的 `STATE_GATE_EXTRA` 提供，索引重新生成，不再靠人记。
- `review.template.md` 的外部输入改为六项 + 本轮约束，与脚本现算的 `review-input.md` 一致。
- 片内结构、跨片冲突、审查原语的示例全部改为中性表述，不再锚在某个场景上。

### 升级要做什么

- 存量 workorders 每个设计单元补一行：`- 无既有符号改动：<这一片只新增什么>`。不补过不了 DESIGN 出口。
- 存量 workorders 每个设计单元补「片内结构」四行；有并发或状态的项目，"归属与触达"里要写清由哪个类型唯一持有。
- 有 lint 的项目把命令写进 `commands.md` 的 lint 槽位（`gate SURVEY` 会自动建基线）；没有就写「未配置：理由」。
- 审查阶段若 `.trustee/L4/VERIFY/review-input.md` 存在，`review.md` 需补「外部输入」小节。
- 存量 `review.md`：每条 P0/P1 补 `- 级别依据：…`，并补一张「缺陷类型覆盖」表（八类齐全）。
- 有 build 槽位的项目：`gate SURVEY pass` 会顺手建 `build-baseline.txt`；第一次就已有告警的，基线就是那些告警的数量，判的是此后新增。
- 用过 `amend` 的项目：跑一次 `amend` 会重写 `impact.md`；VERIFY 前把每份工件的处置写完。
- 老项目的 `constraints.md` 是三列（无编号）格式：继续可读，`check_spec` 不会追它；要享受新判据就把新约束用 `constrain` 登记，它会从 `C-01` 起发号。
- 以前沉淀的 `rules` 不动，但 `next` 现在会每次复述，跑一次就能看到它们是否还成立。
- 暂存区检查提前到每个门禁时刻：以前先 `git add` 再记门禁的流程，现在会在那一步被拦，撤出再继续即可。
- 模板换了小节（`review.template.md` 的外部输入、`spec.template.md` 的 CON 来源列）：从模板复制的新工件不受影响，已写好的旧工件不会因缺这些小节被拒，除非同目录有 `review-input.md`。

### 验证

- `python3 scripts/dev/selftest.py` → 402 checks / 102 个用例集 / 0 unexpected
- `python3 scripts/meta/check_release.py --root .` → exit 0

## [1.5.0] — 2026-12-07

把「工程能不能编译」和「diff 有没有非业务问题」两件事，从默认会漏，变成不写就过不了。

### 为什么改

1. **验证只跑了测试，没确保项目能 build。** `build` 一直只是 `evidence.md` 里的一行字。
   单测全绿、工程其实编译不过是最典型的现场——测试跑的是产物，build 跑的是能不能产出产物。
2. **每一轮的 diff 没人查代码质量。** 审查逐条对着需求看，看完就 APPROVED；需求里没写的
   竞态、监听器不注销、`except: pass`、循环里发请求，没有任何一条 RS 替它们报错。
3. **覆盖度与准确度都缺一个不由作者提供的分母。** 门禁只判「写了没有」：改动边界是作者
   自己列的表，质量维度是一个词 `OK`。前者证明不了"改的就这些"，后者分不清"跑过"和"只读过"。

### 改了什么

**build 走同一条来源戳链**
- `loopctl.py gate <阶段> pass --run-checks`：真跑 `build` 与 `test`，各自写日志与
  `.meta.json`（命令 / exit / HEAD / sha）。build 没配就跳过并提示，build 失败直接 DENY。
  `--run-tests` 保留为子集（只跑测试），旧写法不会突然报错。
- `check_evidence.py` 的「必要检查」从「有内容即可」改成逐槽位判：build 写 PASS 就必须有
  同目录的 `build.txt` 且来源戳 exit 0、sha 对得上；写「未配置」必须给理由；而项目里若有
  `Package.swift` / `*.xcodeproj` / `go.mod` / `Makefile` 之类的构建描述文件，声明未配置
  会被直接拒——**能探测到的事实不能靠一句声明抹掉**。
- `build.txt` 登记为 VERIFY 的工件（与 `current_tests.txt` 同类），落 `.trustee/L4/VERIFY/`。

**审查增加七个非业务维度**

- `review.md` 多一节「通用质量维度」：并发与时序 / 资源生命周期 / 错误处理 / 数据与状态边界 /
  安全 / 性能 / 可维护性，逐项表态。结论只认 `OK(tool: …)` / `OK(code: …)` / `见 Pn-m` /
  `N/A：理由`——**跑过和只读过不是一回事**，混成一个 `OK` 就分不清哪一维真的被验过。
- `check_review.py` 逐维度判：缺维度、结论不成形、引用不存在的发现、`code` 没给 `文件:行`、
  以及**标了 `tool` 的命令或测试名在本轮 build / test 日志里找不到**（没跑过的检查写成跑过，
  比不写更糟）全部拒。七个全 OK 且零发现时，至少一条得是 `tool`。
- `gate VERIFY` 走完打一行「跑过 N 个维度 / 只读过 M 个」。全读码的审查不再隐形。

**改动清单与「改动边界」对账（覆盖度的分母）**

- `gate IMPLEMENT pass` 在出口用 `git diff --name-only <enter IMPLEMENT 时的 HEAD>` 加未跟踪
  文件现算 `changed.txt`，带来源戳（命令 / base / sha），落 `.trustee/L4/VERIFY/`。
- `check_evidence.py` 逐文件双向比对：**改了没申报**是夹带，**申报了没改**是谎报，两者都拒。
  「改动边界」是作者写的，只能证明"他说改了这些"；分母一旦由被审者提供，覆盖度恒等于 100%。
- 不在 git 仓库里就不生成清单，只报一行 `[WARN]`——不把「必须是 git 仓库」变成用这个 skill
  的前提，代价是那一段覆盖率仍只能靠自述。

**日志来源按「实际参与裁决的那一份」校验**

- `gate` 记 pass 时，不管有没有 `--test-log`，都校验 `replay_gate` 真正读到的那份日志：
  有 `--test-log` 就用它；没有就用 `state.current_log` 登记的那份，并要求内容仍是登记时的
  字节。连 sidecar 一起伪造也拦得住——比对的是登记时记下的 sha。
- 新用例 `neg-log-swap`：合法记一次 pass → 换成基线副本并伪造 `log_sha` → 不带 `--test-log`
  再记一次，必须 DENY。

**`check_release.py` 全树只走一次**

- 此前对同一棵树跑 57 次 `rglob("*.md")`，且「引用的文档名是否存在」那条写在每个被扫文档的
  循环里——每个文件都重扫一遍全树。SSD 上 0.78s 感觉不到；FUSE / 共享盘上一次遍历数秒，
  累计到分钟级，`selftest` 的 30s 超时必然命中：**本地全绿、云沙箱永远 1 unexpected，
  而裁决者自己挂掉比没有裁决者更贵**。改成一趟 `os.walk` 建索引，0.35s。

**文档改成实话**：README / SKILL.md 关于 `kickoff.py` 缺项的表述，从「一个文件都不写」改成
实际行为——`--from` 会留一份空骨架，补齐参数重跑即覆盖（判定依据是「一个字都没填过」）；
给 `intake.md` 路径时仍然一个文件都不写。

**设计必要性：每个设计单元补一张「新增符号」表**

- `workorders.md` 的每个 DS 多一节：符号 / 形态 / 文件 / 可见性 / **调用方数** / **不做的话谁会疼**。
- `check_units.py` 逐格判：表要存在（没有新增就写「无新增符号：<复用了哪个类型、为什么够用>」）、
  六列不许缺、调用方数必须是数字、「谁会疼」不许写**扩展性 / 复用 / 解耦 / 统一 / 以后 /
  将来 / 可能 / 方便 / 预留 / 架构 / 分层**——这些说的是「以后也许有用」，不是「现在谁在疼」。
- `gate DESIGN pass` 走完时打一行汇总：**「新增对外符号 N 个，其中只有 1 个调用方的 M 个」**。
  这是否掉一层最后一个便宜的时刻——再往后删它，要动测试、文档、证据。

**工程文件与生成物单列**

- `evidence.md` 的「改动边界」从几个 bullet 改成**逐片表**：切片 / 源码 / 工程与锁文件 /
  生成物 / **本片自检**。一行一片，做完一片填一片。
- `check_evidence.py` 判：工程文件（`*.pbxproj` / `*.xcodeproj` / `Podfile.lock` /
  `package-lock.json` / `yarn.lock` / `go.sum` / `Cargo.lock` …）与生成物（`Generated/` /
  `Pods/` / `node_modules` / `dist` / `*.g.dart` / `*.pb.swift` …）写进源码列直接拒；
  这两列列了文件就必须用括号写一句「为什么它必须进这次提交」；「本片自检」必须提到 build。
- 「本片自检」顺带把质量表态前移：不再等最后一次性写 review，哪一片没编译，表里那一行当场是空的。

**上限类判据降为警告**

- `check_spec.py`：规格字数、枝干条数、候选需求数、主路径步数**超上限**改成 `[WARN]`，不影响
  exit；**下限仍硬拦**（缺小节、缺字段、流程不足 3 步）——那说明没写完，不是写多了。
- `check_units.py`：设计单元「规模 > 200 行」同样降为警告。
- 没动 `BLOCKED` 机制本身：它防的是无限自愈。该挪走的是**触发它的判据**。

**CLI 摩擦**

- `--root` 可放在**任意位置**（此前 `loopctl.py` 独独不收它，而 `check_*.py` / `kickoff.py` 都收）。
- 参数敲错时打出当前状态 + **现在能用的三条命令**，而不是一句 `unrecognized arguments`。
  `BLOCKED` 下给出的是 `status` / `answer` / `escalate`。

### 升级要做什么

- `evidence.md` 的「必要检查」段要改：build 行要么给 `build.txt` 来源戳，要么写
  `未配置：<理由>`。原来是 `- [x] build：PASS（命令）` 的，加 `--run-checks` 跑一次即可。
- `review.md` 补「通用质量维度」表，七行逐项表态，结论写成 `OK(tool: <命令或测试名>)` 或
  `OK(code: 文件:行)`——旧的裸 `OK` 会被拒。模板已改，`assets/L4/review.template.md` 有每一格
  该看什么。
- CI 脚本里写着 `--run-tests` 的可以继续用，但建议换 `--run-checks`——否则 CI 绿而 build 没跑过
  的洞还在。
- 存量项目的 `review.md` / `evidence.md` 重跑会红，这是预期：那两处本来就没写过。
- 以前用 `--test-log` 记过 IMPLEMENT / VERIFY 的项目，**不要手改那份日志**：它已与登记时的
  内容绑定。要重新放行就带 `--test-log` 重记一次，或直接 `--run-checks` 跑一遍。
- 存量 `workorders.md`：每个 DS 补「新增符号」表；没有新增符号写一行
  `- 无新增符号：<复用了哪个类型、为什么够用>` 即可。不补会红。
- 存量 `evidence.md`：「改动边界」要改成逐片表（`assets/L4/evidence.template.md` 有整段可抄）。
  旧写法（`- 会改的模块：…` / `- [x] diff 与 … 一致`）不再认——它说不出是哪一片动了工程文件。
- **源码列要覆盖到所有改动文件，测试文件也算**，路径用反引号包住：这张表会和 `changed.txt`
  双向对账，漏一个就是「夹带」。老项目在 git 仓库里重记一次 IMPLEMENT 门禁即生成清单；
  不在 git 仓库里的项目不生成清单，只看到一行 `[WARN]`，这一项退回自述。
- 规格写超 2000 字的项目**不再被拦**，只会看到一行 `[WARN]`。想拆 feature 仍然该拆，只是
  这件事从「门禁拦你」回到「你自己判断」。

### 验证

- `selftest` **363 checks / 85 用例集 / 0 unexpected**；`check_release` exit 0。
- 新增 8 个用例集（77 → 85）：`checks-build-fail`（走完六道门禁到 IMPLEMENT，build 配成必然失败、test
  配成必然通过，断言 `--run-checks` 在第一步就 DENY）、`neg-evidence-build`（写 PASS 无来源戳 /
  未配置无理由 / 有构建描述文件却说未配置，三条各拦一条）、`neg-review-quality`（缺维度表 /
  全 OK 无路径 / 维度指向不存在的发现）、`neg-log-swap`（换副本 + 伪造 sidecar 仍被登记 sha 拦住）、
  `neg-symbols`（缺表 / 理由写「以后扩展」 / 调用方数写「多个」各拦一条，一个调用方但有具体
  疼处则放行）、`neg-boundary`（工程文件混进源码列 / 锁文件无理由 / 本片自检只写 test）、
  `cli-args`（`--root` 任意位置 + 报错时给三条命令）、`neg-evidence-diff`（改动清单里 2 个文件
  没申报 / 报了 1 个没改，两个方向各拒一条；对得上则放行）。
- `neg-review-quality` 从 3 条扩到 5 条：裸 `OK` 不标证据类型、标了 `tool` 但日志里没有那条
  测试，各拒一条。
- `neg-flow` 的「流程过长」与 `neg-journey` 的「候选过多」从断言拦截改成断言**报 `[WARN]` 但放行**。
- 反向验证过：改 `build.txt` 一个字节，sha 立刻对不上；把 `build` 从 PASS 改成 FAIL 但
  sidecar 仍是 exit 0，会被判「结论不成形」。

## [1.4.0] — 2026-12-06

把「完成度」的分母从 AI 自己写的表，换成原文的句子和用户这一趟的每一步。

### 为什么改

真跑一个 iOS 图片选择器（`.trustee/` 30 个文件，交付 4 次才收敛）暴露了同一件事的四个切面：
所有门禁的分母都来自 `spec.md` 自己——**AI 切漏一句原文，那句话就不在分母里，覆盖缺口恒等于 0**。
首版只兑现了原文 3 条字面要求，7 条真实需求全是人交付后补的，门禁一路全绿。

顺着这条线又量出三处结构性缺口：补出来的条件分支与幻觉同形，没人能说清是推导还是想象；
「部分授权时展示修改 cell」只做成了「展示」，从没想过它被点了要干什么；
20 份工件里 11 份没有任何读者，agent 还自己发明了 `.trustee/_previous_run_v2/`。

### 改了什么

**需求保真：四道锚，从「事后看」左移到「落笔前」**

- **原文条款账本**（`traceability.md`）：`check_l0.py` 自己把 `raw.md` 切成句子，每句必须有一个
  去向（`RQ-xx` / `本轮不做` / `另一轮: 切片` / `非需求`，后三种要写依据）。分母从此在原文侧。
- **枝干清单 BR**：来源四值各有必填锚点；判别按「来源 × 可逆性」，不按「AI 有多确信」。
- **交互闭环表**：`D-INTERACTION` / `D-UI` 的 RS 必须一行一个控件填满五列（触发 / 成功反馈 /
  取消离场 / 失败），空格即拒——「点了没反应」「点一下就提交」全落在这几列里。
- **回看（`backcheck.md`）**：VERIFY 的第四份必交产物，材料只有 `raw.md` 与能跑的交付物，**不看 spec**。
- **审查对着原文**：`review.md` 必须列 `raw.md`，并新增「需求侧发现：spec 没写的需求 N 条」。

**用户旅程 J：字面之下的那一层**

- `spec.md` 新增「用户旅程（J）」：每个功能切片四段——起点（取消后回到哪）/ 中段 / 终点
  （哪一刻算完成）/ 中断（中途走了留下什么）。目标写成 `the system shall …` 会被拦（那是 AC 的复述）。
- **影响面三行**必填：本次实现 / 改动位置（`文件:行` 或 `函数()`）/ 关联功能（每项一句结论）。
- **候选需求必须处置**：`→ RS-03`（做）/ `→ 不做：代价` / `→ 待确认：要人定什么`。沉默被拦。
- **元素生命周期**：全篇任何一处提到控件，必须有去向或「不可交互：原因」。

**主路径 F：四段之外，还要能数**

四段是散文，散文没有「步」这个单位，既数不出来也拦不住。J 下面多一张表，一行一步：
`阶段 / 用户动作 / 期望可观测状态 / 去向`，配九条判据——步数 3–7、阶段只认 起/中/终/断、
状态须含可观测动词且不许是感受、去向须是 RS/BR、终点须与「成功判据」有共同词（拦僵尸流程）。

**产物与目录**

- **布局 v4**：`.trustee/<层>/<阶段>/<工件>`，读取按 v4 → v3 → v2 → v1 回退。同一个阶段出现在
  多个层，产物不同——`VERIFY` 在 L4 产证据、在 L0 记欠账、在 AS-IS 留日志。
- **`.trustee/README.md` 就是目录说明书**：一张表逐行写清每份工件谁读、哪层、哪个阶段产、
  现在有没有、一句话在讲什么。没产出的也占一行。
- **归档有固定位**：`loopctl.py archive <路径>` 收进 `.trustee/archive/<label>/`。

**命令契约分两级**

`PROJECT` 在 `AGENTS.md`（跨会话，项目自己维护，本 skill 只读不写）与 `RUN` 在
`.trustee/crosscut/CHARTER/commands.md`（本次开发的取值）。读取逐槽位合并，`RUN` 优先；
`RUN` 覆盖了 `PROJECT` 的槽位必须在「与 PROJECT 的偏离」表登记，否则探针 exit 1、CHARTER 不放行。

**一致性体检**

26 篇文档、12 份模板、34 个脚本逐篇对账。反复出现的缺陷只有一个形状：同一个事实写在好几处、
值各不相同、没有裁决者。统一了变更维度（脚本认五个、文档只写四个，按文档写必被门禁拒）、
失败预算（三种说法）、ID 家族（旧前缀 `U-` / `E-` / `T-` 残留）、归桶表（三份副本）。

### 升级要做什么

- **`spec.md`**：每个功能切片补「用户旅程」四段 + 影响面三行 + 候选需求账本，再加「主路径」
  3–7 步表。纯非交互的需求写「无用户操作：{原因}」即可；覆盖里有交互或视觉维度需求的，
  这条豁免会被拒。**不做向下兼容**——两套门禁跑不同标准比统一被拦更难排查。
- **`traceability.md`**：补「原文条款」账本。
- **`spec.md` 的枝干清单**：补 BR 表（来源 / 锚点 / 可逆性 必填）。
- **`evidence.md`**：补「改动边界」小节（旧写法「边界与红线」不再认）。
- **`review.md`**：补「审查输入里的原文」与「需求侧发现」一节（0 条也要写理由）。
- **`backcheck.md`**：补「旅程回放」一节。
- **全篇提到控件却没有去处的**：补一行交互闭环，或一句「不可交互：原因」。
- **`escalate`**：不带 `--reversible` / `--one-way` 直接 exit 1，没有默认路径。
- **`rule --write` 不再写项目根 `AGENTS.md`**：参数仍可传（不报错），规矩只落 `state.json`
  与 `.trustee/README.md`。要跨轮保留的规范自己写进 `AGENTS.md`——我们不代笔。
- **旧产物目录**（`.trustee/DESIGN/`、`.trustee/SPEC/` 等）：仍能读，要整齐就跑一次
  `python3 scripts/control/migrate_layout.py --root <项目>`；不跑也能继续工作。
- **上一轮产物**：用 `loopctl.py archive` 收进固定位。`_previous_run_v2/` 这类目录仍会被
  `status` 报为 stray（不参与门禁），但不再有「放哪都行」的模糊地带。
- **两处改名**：`references/L0/contract.md` → `agents-contract.md`、
  `assets/L2/workorder.template.md` → `workorders.template.md`。项目侧按旧路径的引用要跟着改。
- 被删的 `human-cards.md` / `convergence-spec.md` / `diff-audit.md` 不再被读取，可自行删除。
- `migrate_layout.py` 现在**返回 3** 表示 `.ai-workflow/` 里还有搬不走的文件（逐条列出）。
  以前这种情况返回 0，「搬迁成功」与「目录删不掉」同时成立。

### 验证

`selftest` **319 checks / 77 用例集 / 0 unexpected**；`check_release` exit 0；`compileall` 通过。
真项目回放：在已 DONE 的 iOS 图片选择器上跑最新门禁，报出 4 处真实缺口（缺旅程、缺条款账本、
缺需求侧发现、缺旅程回放），补齐后归零；布局迁移搬 19 项，`stray` 归零、`chain` 54 条完好。

## [1.3.0] — 2026-12-04

删掉整个平台适配层，并把三处「看起来在跑」的假门禁改成真裁决。

### 为什么改

拿上一版回放一个真实项目（给人表加 `groupIds` 并按它收紧查询范围），当年七条痛点恢复了五条，
剩下两条最痛的：**人不知道看什么**、**追加对话进不来**。顺着量下去抓到一批同类断点，
共同点不是「文件不存在」，而是**声称的机制与实际存在的东西不一致**——
`state.json` 说只有 `loopctl` 能改，手写一份即可 `enter DONE`；测试日志是 AI 交来的文本，
复制基线成当前即放行；`check_evidence` 的判据是 `"test" in evidence`。

平台适配层是另一种不一致：**识别对了 ≠ 命令能跑**。参数、scheme、设备名仍要人给，
多一层「已识别」的假安全感反而让人以为不必再问；加一个平台要改四处，成本转移给下一个人，
于是长期只有最初那个平台被测过。

### 改了什么

- **状态封印**：`history` 每条带 `prev` 哈希成链，可裁决字段另做摘要存 `seal`，手改即拒。
  `status` 是唯一不验链的命令（它要能说清坏在哪），`reset` 是唯一出口。
  防的是顺手改，不防「读源码后重算」——后者需要密钥，会让 CI 与迁移一起变复杂。
- **测试日志带来源戳**：`runtests.py` 自己执行、自己捕获输出，旁边写 `<日志>.meta.json`
  （cmd / exit / HEAD / 时间 / sha256）。记 pass 时日志必须有有效 sidecar。
  确已在 CI 跑过的用 `--trust-log --note "来源"` 显式降级，`status` 长期显示「未经验证」。
- **`gate --run-tests`**：一条命令跑测试 + 写日志 + 盖戳。
- **删除平台适配层**：7 个适配包 + `detect_platform.py` + 七个探测组全部删除。
  `toolchain-probe.py` 重写（566 → 330 行），只读 `AGENTS.md` 五槽位并逐条真跑，
  没有契约时 exit 2 并打出带三个必答问题的空模板。命令的正确来源只有项目自己。
- **`check_evidence.py` 重写**：按 `## ` 小节判、按表格列判；占位符不算内容；「结果」只接受
  PASS/PARTIAL/FAIL；点名的日志文件必须真实存在。只有「失败样例」强制实质内容——
  在那里也强制等于逼 AI 编造风险。
- **失败预算真的会触发**：以前只有 `gate fail` 才累加，而 `next` 指挥的是 `gate pass`，
  三次上限永不触发。新增 `record_deny()`：测试没过、日志无来源、裁决脚本不过各记一次。
- **`TRIAGE` 删除**：它不产工件、不设门禁，唯一出口是 `rework`，却要占 4 处特判。
  判定表留在 `references/L4/rework-routing.md`——表要留，「归因需要单独一个状态」这个假设不留。
- **人轨入口从快照改成视图**：`.trustee/README.md` 在 `init` / `gate` / `enter` / `answer` /
  `rework` / `amend` 之后重写，内容全部现算（阶段、门禁结论、失败计数、下一步命令、
  真实存在的工件）。以前它停在第一天。
- **提示与真源同源**：`--artifact` 改为可重复，`gate_hint()` 从 `GATE_REQUIRED_ARTIFACTS`
  生成完整命令。以前 DESIGN/VERIFY 由两份产物担保而提示只带第一份，无人值守时是固定返工。

### 升级要做什么

- **命令契约必须写进 `AGENTS.md`**：适配层没了，以前靠自动识别拿到的命令不再有。
  五槽位（build / test / test-log / lint / coverage）+ 三个必答问题，`toolchain-probe.py --write`
  会落一份待填模板。
- **测试日志**：以前 AI 交一份文本就算，现在必须有 `.meta.json` 来源戳，否则记 pass 被拒。
  已在 CI 跑过的用 `--trust-log`。
- **`evidence.md`**：以前全文出现一次关键词就算齐，现在按小节与表格列判，旧的会被拒。
- **`gate X pass`**：`next` 现在指挥 `gate pass --run-tests`，只记 pass 不再累加失败次数。
- **`TRIAGE` 阶段消失**：直接 `rework --reason`，判定表在 `references/L4/rework-routing.md`。
- 存量项目的 `.trustee/README.md` 会在下次任何写操作后自动更新为现算版本。

### 验证

`selftest` 234 checks / 53 用例集 / 0 unexpected；`check_release` exit 0。反向验证：把状态封印去掉，
手改 `state.json` 的用例立刻放行；把 `check_evidence` 改回关键词判据，空证据包立刻变绿。

## [1.2.0] — 2026-12-04

产物收进 `.trustee/` 单根、目录改按阶段命名，并修掉三个会替用户做决定的默认值。

### 为什么改

一次运行的产物散在三处（`.trustee/`、`.ai-workflow/`、项目根的 `intake.md`），
而 `.ai-workflow/` 的引用比 `.trustee/` 更广（14 个文件 vs 9 个），`paths.py` 只管后者。
诊断出的根因不是「目录不够细」，而是**同一个文件有两个合法的家**：`kickoff.py` 直接覆写
`loopctl.STATE_FILE`，绕过了 `paths.py` 的登记。

另外三处替用户做决定的地方：往别人项目的 `.gitignore` 里加一行、`--help` 被当成输入文件
去裁决（`check_granularity.py --help` 返回「层位错配」）、卸载只验「有没有 SKILL.md」
所以 `--target` 指错即可整目录 `rm -rf`。

### 改了什么

- **产物单根**：全部输出只落 `.trustee/`（含 `state.json` 与 `intake.md`），项目根零散落。
  `paths.py` 成为唯一权威，`loopctl.py` 新增 `set_root()`。
- **布局 v3 + 三代回退**：目录改按阶段命名，与状态机同名；读取按 v3 → v2 → v1 回退。
  `migrate_layout.py` 重写为三代搬迁器，目标已存在一律跳过。
- **层号降级为工件属性**：`STAGE_OF` / `LAYER_OF` / `GATE_OF` 三张表 + `ARTIFACT-MAP.md`。
  层与阶段是多对多（DESIGN 一个阶段产 L2+L3），硬凑成一套必丢信息。
- **`.gitignore` 交还给项目**：只提示「产物都在 `.trustee/`，进不进版本库由你决定」。
- **去平台固化**：模板与阶段文档的示例值改占位格式 + 多平台并列；Swift 文件名、构建参数、
  Xcode 路径、设备型号移入实证档案。数字与教训本身平台无关，留在正文。
- **`--help` 统一短路**：`scripts/cli.py` 让 10 个手写 argv 的脚本 exit 0 + 用法。
- **卸载验身份**：校验 `_user_meta.json` 的 name，降级验 `SKILL.md` frontmatter。
- **三难度 E2E 跑出 19 个问题**：单文件 Python / src 布局 Python / Node ESM 三个工程
  从 kickoff 走到 DONE，核心结论是 **L0→L1 是唯一没有机器裁决者的交接**，据此补了裁决者。

### 升级要做什么

- **旧产物搬家**：`.ai-workflow/` 与项目根的 `intake.md` 用 `migrate_layout.py --root <项目>`
  搬进 `.trustee/`。不搬也能读（v1 回退），但 `paths.py` 只管新位置。
- **目录改名**：`.trustee/L0/`、`L1/`、`L2/`、`L3/` 这类层号目录改为阶段名（`CHARTER/`、
  `SPEC/`、`DESIGN/`…）。旧位置仍可读。
- **`.gitignore`**：不再自动追加。已追加过的自己决定留不留。
- **`--help`**：10 个脚本不再把 `--help` 当输入。

### 验证

`selftest` 154 checks / 0 unexpected；`check_release` exit 0。端到端在仓库外新建项目跑通，
项目根只剩 `docs/ src/ tests/`。反向验证：把 `install.sh` 版本改回上一版 → `check_release`
exit 1 并指名两处；构造含 `SKILL.md` 但 name 非 trustee 的目录 → 卸载拒绝且目录仍在。

## [1.1.0] — 2026-12-02

让入口真的被命中，并让门禁不再接受「AI 的一句话」当许可证。

### 为什么改

上一版的安装器替用户选了一个客户端（默认写 `~/.claude`），装到没人扫描的目录等于没装。
更麻烦的是入口本身：`description` 是方法论自述，语义检索命不中；命中之后也不自报阶段，
人分不清「在跑协议」和「在普通聊天」——比跑错更糟，因为人会以为有门禁兜底。

状态机那边，`gate pass` 只证明「某一刻某次运行通过过」：文件改几个字，旧绿灯继续为新版本背书。

### 改了什么

- **安装器不再有默认客户端**：只说 `./install.sh` 时探测本机实际装了的客户端，
  零个或多个都停下来要你点名。
- **`description` 重写成用户会说的话**：开头直接是「用户要把一整件事交给 AI 做完时用它接管」，
  方法论压缩到中段。`check_release.py` 加门禁：必须含技能名，且命中 ≥3 个口语场景词——
  把只在发布时才会出错的属性变成门禁，否则下次改文案又会写回论文式自述。
- **`scripts/agents_hook.py` + `install.sh --with-agents`**：把入口写进项目 `AGENTS.md`，
  绕开语义检索。幂等（重复注入替换而非叠加）、可撤销（标记块包裹）、可校验（块内记绝对路径）。
  项目只维护 `CLAUDE.md` 时自动改写它。
- **`gate pass` 必须绑定产物**：SPEC / SURVEY / DESIGN / VERIFY 记 pass 时必须带
  `--artifact <产物>`，文件必须存在，脚本记录 SHA-256 前 16 位。
- **放行失效检测（STALE）**：放行后产物被修改，`status` / `next` 标失效，`enter` 拒绝推进。
- **`kickoff.py --from <需求原文>`**：最短入口，条件表由脚本生成，缺项时直接告诉你要加哪个参数。
- **`TRIAGE` 明确为归因层**：不设门禁，`next` 只提示定向回退，不再输出会被自己拒绝的 `enter`。
- **用例隔离**：会写文件的用例先复制到临时目录再跑。此前第二次运行会把上一次的产物当成本次结果。

### 升级要做什么

- **`gate X pass` 不带 `--artifact` 会被拒**。
- **`next` 打印的命令现在带 `--artifact`**，直接复制即可。
- **想做常驻入口**：`./install.sh --with-agents --agents-dir <你的项目>`。
- **`escalate` 之后要 `answer`**：以前会死锁（先置 `BLOCKED` 再记原状态）。

### 验证

`selftest` 78 checks / 0 unexpected；`check_release` exit 0。反向验证：把 `--artifact` 改成
接受不存在的文件，`loopctl-flow` 立刻放行并报错；`--with-agents` 指向源码目录被守卫拒绝。

## [1.0.0] — 2026-12-02

首个公开版本。给 AI 编码代理用的开发方法论 skill：规定需求如何逐层下沉、每层凭什么算完成、
谁来裁决。判断只有两条——**AI 说「做完了」是陈述，不是证据**；**AI 现场要自己发明的东西越多，
幻觉越多**。

五层工件：L0 原文条款 `CL` + 干系人需求 `RQ` → L1 规格 `RS` → L2 设计 `DS` → L3 验收 `AC` →
L4 证据 `EV`。SURVEY 的代码现状是第二只读锚。状态外置在 `state.json`，门禁 pass 才准推进。

### 验证

`selftest` 20 checks / 0 unexpected；`check_release` exit 0；`install.sh` 在 macOS 实跑，
重复安装、指向非技能目录 + `--force`、指定不存在的解释器三种情况均 exit 1 且未改动原目录。

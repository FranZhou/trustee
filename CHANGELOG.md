# CHANGELOG — trustee

记录动机 → 改动 → 验证证据。版本号遵循语义化版本，格式参照 Keep a Changelog。

## [1.13.0] — 2026-12-04

### 动机

1.12.0 定下了「来源 × 可逆性」的判别，但 `escalate` 只有一种出口：进 `BLOCKED` 等人。
于是纸面上的规则和实际行为对不上——**最该继续跑的那一格（无锚但可回滚）依然会把人卡住**。
人不在就死等，这与「无人值守」直接冲突；而一旦 AI 学会用「为了不打断你」绕过它，规则就废了。

### 改动

- **`escalate` 必须表态**：`--reversible` 或 `--one-way`，没有默认路径。可逆的当不可逆问，人会被打断到
  不再看；不可逆的当可逆自己定，就没人批准过——两种错法代价不对称，所以不给省事的那条路。
- **可逆项走「默认值 + 否决窗口」**：登记后**不进 BLOCKED**，按默认值继续跑，`state.pendings` 记
  `{id, question, default, state, deadline, status}`。默认 24 小时，`--window 30m|4h|3d|0` 可调，
  `0` 表示只留痕、不等人。
- **超时自动采纳**：不做后台任务，任何子命令进来时结算（进程退出、换会话、隔天继续都不会留下死等）。
- **`veto <ID> --choose <字母>`**：推翻默认值，回到提出它的那一层，**该层及之后的门禁全部作废**——
  默认值已被下游用过，旧绿灯不能再为新版本背书。选项带 `action=rework` 时再退一层。
- **`confirm <ID>`**：提前确认，关掉窗口，不改状态。
- **`enter DONE` 是窗口的终点**：还没到期的可逆项在这里一并结算并逐条打印——短跑十几分钟就跑完，
  永远走不到 24 小时，不在这里结算就会带着「待否决」出门。
- `.trustee/README.md` 新增「在等你否决的默认值」一节：ID、问题、当前默认、截止时间、推翻命令。
  「什么时候会打断你」改成两类：不可逆的停下等人，可逆的只记一笔。
- **README 重写**：310 → 176 行。去掉重复段（`replay_gate` 认格式那段落了两遍）、
  删掉指向同行的十条原则与横向对比段（原则的唯一权威在 `SKILL.md`，此处只摘要四条），
  修正过期事实（`.trustee/` 目录树缺 `backcheck.md`、脚本数过期），
  把「skill 得先被加载」压成一段附注而不是独立长章；`.trustee/` 树只留目录名，
  各阶段文件交给门禁表说明，同一份清单不再写两遍；「命令从哪来」改为正面陈述实测流程。
- **修 `check_backcheck` 的分母重复**：`in_l0 = "L0" in line` 会把 `## 链接 L0→L1`、
  `## L0→L1 解释契约` 也当成 L0 段，同一条 RQ 被收四遍，报错也重复四遍——
  读的人看不出到底有几处真问题。改为「以 L0 开头且不是跨层链接」，并按序去重。

### 工件读者归档

20 份工件里有 11 份没有任何读者：脚本不读、人也不看，AI 每轮照写。最极端的两份是
`convergence-spec.md`（连模板都没有）与 `diff-audit.md`（三个文档说要交，没有一行代码读它）。
真正的问题不是"文档太多"，而是**读者从来没被声明过**——于是"这份该不该写"只能靠猜。

- **`paths.py` 增 `READER_OF`**（`machine` / `ai`），渲染进 `ARTIFACT-MAP.md` 的
  「读者」列。两种取值各绑一条可验证的兑现路径，`check_release.py` 逐条核对：
  `machine` 必须真有校验脚本读它（登记表、迁移器、启动器不算——kickoff 写出 `charter.md`，
  而 `charter.md` 从来没人回读）；`ai` 必须出现在 `loopctl.STAGE_READS`，否则 `next` 不点名，
  下一轮 AI 照样读不到。
- **删 `convergence-spec.md`**：三视角比对本来就在 `convergence.md` 里，两份文件描述同一件事，
  其中一份永不打开。SPEC 阶段的产出与门禁同步收窄。
- **删 `diff-audit.md`**：结论并入 `evidence.md` 的「改动边界」小节，`check_evidence.py`
  把它列为必需项且要求实质内容——说不出"改了哪些文件"的交付，等于没做范围自检。
  IMPLEMENT 从此不产独立工件，`.trustee/IMPLEMENT/` 也不会再被建出空目录。
- **`next` 增一行「先读」**：每阶段落笔前该读哪几份（原文、契约、约束），由 `STAGE_READS`
  给出、只列真实存在的文件。跨会话时 AI 唯一会读的输出就是 `next`——写在流程文档里
  它不会去翻，这正是 `charter.md` 此前事实上没人读的原因。

### 审查与视图收口

读者归档之后还剩两处名不副实：一份**没人刷新**的人轨文件，和一条**没有校验器**的审查产物。

- **删 `human-cards.md`**：三张卡（H1 意图 / H2 方案 / H3 收敛）逐格对得上
  `.trustee/README.md`——「我读到了什么」列出目标、验收口径、范围边界、不做清单，
  `pendings` 表接管分叉点，改动边界在 `evidence.md`，收敛判定在 `convergence.md`。
  而那份文件宣称「AI 自动刷新」，实际没有任何脚本写过它：跑通到 `enter DONE` 的夹具里
  它一次都没被生成过。它所在文档的第一条纪律就是「人轨是视图，不独立维护」——删掉它
  才是执行那条纪律。人轨从此只有 `render_view()` 现算的一页，`READER_OF` 也收成两类。
- **`review.md` 从「写着」变成「必须写对」**：新增 `check_review.py`，五条——每条发现
  必须带 `[P0-n]` 编号与 `文件:行`；P0/P1 必须在「处置」表里逐条交代（已改 / 关掉 + 依据）；
  `APPROVED` 与 P0 不能同时成立；`NEEDS CHANGES` 不能零发现；模板占位符残留直接拒。
  它进 `GATE_REQUIRED_ARTIFACTS["VERIFY"]`，是 VERIFY 的第四份必需产物。
- **`review.md` 模板重写**：删掉「逐条验收对照」表（与 `evidence.md` 的逐条验收是同一张表，
  后者有校验器）、删掉「建议」栏；加「审查输入」——必须写明看了什么、**没看什么**。
  「三个全新上下文」那类不可核验的形容词换成了可核对的输入清单。
- **砍掉三路盲审（A 一致性 / B 回溯 / C 遗漏）**：B 的「正确实现了错误规格」由 `backcheck.md`
  直接对着 `raw.md` 逐字核对（比对着 GWT 更接近源头）；C 的「孤儿需求」由回看的「未承接」栏
  与 `rollup_coverage.py` 的覆盖缺口承担；A 由 `evidence.md` 逐条验收 + `review.md` 共同承担。
  三路全量阅读的成本是每轮三次，收益与这两份有校验器的产物重叠。
- **删金丝雀召回率**：它要注入已知缺陷再统计检出率，但注入者、审查者、统计者是同一个上下文——
  召回率可以随手写 3/3，而 `check_convergence.py` 只能验「是不是整数、比例够不够」。
  这不是元验证，是元自证，还多花一轮全量阅读。`check_convergence.py` 相应从五项判据减到三项，
  `--min-recall` 参数一并删除。
- **`convergence.md` 不再记录审查结论**：三类审查表与金丝雀表移出，收敛签字里改为引用
  `review.md` 的裁决。一份产物一个职责，比同一件事在四份文件里各写一遍可靠。

### 一致性收尾

改完功能再通读一遍，找的是"文档之间、文档与代码之间对不上"的地方——它们不影响运行，
但会让读者按错误的心智模型操作：

- **模板数**：删掉 `human-cards.template.md` 后 README 两处仍写 13，实为 12。
  `check_release.py` 现在从 `assets/*.template.md` 数，两处写法都校（数量类断言一律读目录，不读人写的字）。
- **读者只剩两类**：SKILL 的布局节还写着 `machine` / `ai` / `human`，`human` 已归零。
- **VERIFY 必需产物**：机制表仍写 `evidence + convergence`，实际是四份（加 review、backcheck）。
- **CHARTER 产出**：SKILL 写成「AGENTS.md + 命令契约」，漏了真正必交的 `charter.md` / `raw.md`。
- **机制计数**：表格 9 行，正文写「八个机制」。
- **裁决器清单**：漏 `check_review` / `check_backcheck` / `runtests`。
- **流程名**：`execution-flows.md` 标题与行文仍写「② AI review」，与正文的「独立 review」不一致。
- **不存在的命令**：`execution-flows.md` 教人跑 `loopctl.py save`——没有这个子命令，视图是在每次状态落盘时重写的。
- **删掉的概念**：`verify.md` / `codebase-reality.md` 仍说人工走查形态「由适配包定义」，适配包 1.10 已整个删除。
- **旧工件名**：`state-machine.md` 与归桶表里的 `tasks` / `design` 改为 `workorders.md`；DONE 的归档清单按现有七份产物重写。
- **死链**：三篇文档仍让人「见 `triage.md` 的沉淀步骤」，而这份文件早已并入 SKILL 的归桶表。
  `check_release.py` 新增 8c：裸文档名（不带 `references/` 前缀）必须存在——第 8 条只匹配带前缀的路径，
  这类死链它一直看不见。`.trustee/` 产物名与 Spec Kit 对照名显式豁免，豁免都带理由；`neg-doc-broken-link` 同步补上这类死链。
- **`feedback.md` 有了回收点**：`advice` 写入后此前没人读，现在 `enter DONE` 打印累计条数——交付是唯一会看结论的时刻。
  夹具同时钉住：`loopctl-enter-done` 先记一条 advice，DONE 时必须报出「1 条执行建议」。

### 破坏性

`escalate` 不带 `--reversible` / `--one-way` 现在直接 exit 1。这是故意的：旧用法默认「停下等人」，
正是本版要改掉的那个默认。

已有项目的 `evidence.md` 若没有「改动边界」（或旧写法「边界与红线」）小节，VERIFY 门禁会拒。
补一节写清声明范围、实际改动文件、越界与夹带即可，不需要重做证据。

已有项目的 `convergence.md` 若只写旧字段（金丝雀、三类审查）也能过——脚本不再读它们，
不要求删；但新写的请按模板，审查结论放 `review.md`。

`human-cards.md` 被删，存量项目里的这份文件保持原样、不再被读取，可以自行删除。
原先走三路盲审的项目，VERIFY 现在需要一份 `review.md`：从任一视角的结论整理成
「审查输入 + 发现 + 处置 + 裁决」，发现带 `文件:行` 即可，不需要补齐三路。

### 验证

`selftest` 279 checks / 60 用例集 / 0 unexpected；`check_release` exit 0。

新增 `neg-review`（合规 review 放行；P0 无处置被拦；意见落不到行被拦）。

新增 `loopctl-veto-window`（不表态被拒 / 可逆不阻塞 / `next` 继续推进 / 窗口 0 自动采纳 /
veto 清空下游门禁 / 不可逆仍进 BLOCKED）。

新增 `loopctl-enter-done`：**第一份跑到 `enter DONE` 的完整夹具**。此前全仓没有任何用例
能走完六道门禁，交付那一刻的行为全靠人手验证。它从 `init` 一路走到 DONE，顺带钉住
「VERIFY 少交一份产物不得放行」「门禁没过不得推进」「DONE 之后不得再记门禁」，
并在最后断言可逆项落成 `status: adopted`、`state.json` 封印链完好。
写它的过程中撞出上面那条分母重复——正是「缺一份端到端夹具」的代价。

## [1.12.0] — 2026-12-04

### 动机

1.11.0 让流程在最后回到了原文，但它只解决「已经拆出来的漏做」。另一半漏需求发生在更早：
原文给的是意图，条件分支（空值、边界、重复、并发、超时、越权、失败）几乎全靠分析补，
而**补出来的枝干与幻觉在文本上完全同形**。三种漏法互不重叠：

1. 枝干没长全 —— 只写主路径，分母里根本没有那些格子，UT 全绿也达标不了；
2. 枝干有，但没来源 —— AI 填了默认值，事后没人能说清它是推导还是想象；
3. 一轮 loop 跑出来的新事实进不了需求；或者进去的其实是「读完自己写的代码，觉得还该做点什么」。

共同点是：现有门禁全在事后看文档，而幻觉与真实发现事后无法分辨。**判别只能前置到落笔。**

### 改动

- **`spec.md` 新增第三个必填区块「枝干清单（BR）」**：`ID / 适用 RS / 对象 / 触发 / 期望行为 / 来源 / 锚点 / 可逆性 / 状态`。枝干从此有稳定 ID，才能被 backcheck 引用、被标记收敛、被推翻后不复活。
- **来源四值与必填锚点**：`derived` 要逐字原文片段；`observed` 要 `C-xx`（reality-audit 的变更项）；`assumed` 要「默认值 + 反向代价」；`escalated` 要写清问了什么。
- **来源 × 可逆性决定处置**，不再按「AI 有多确信」：有锚直接做；无锚可回滚由 AI 定默认值继续跑；只有**无锚 × 不可逆**（迁移、对外契约、删除、计费、法务口径）才升级人工。`one-way` 的枝干不得标 `assumed`。
- **触发类覆盖下限**：每条 RS 至少 2 类不同触发，且按维度机械指定必答面（D-DATA→空+越权，D-DOMAIN/D-INTERFACE→失败，D-INTERACTION/D-VISUAL→空）。完整性从「AI 想得全」变成「填空必须填」。
- **空断言拦截**：只有「返回成功 / 正常返回 / 不报错」而没有状态码、字段值、条数、日志的验收标准会被拦下——它无法区分对错，UT 全绿也只能证明跑过测试。
- **`amend --source stated|observed`**：`observed` 必须带 `--evidence` 可复现指针，否则拒绝落盘。change-log 因此能分开「跑出来的事实」与「转述的需求」。
- **`check_backcheck.py` 增加「假设核对」**：`spec` 里 `状态=assumed` 的枝干，交付前必须逐条给出「确认 / 推翻」与依据。默认值允许先往下走，但不许就这样交付。
- **`observed` 锚点只允许 `C-xx`，禁止文件路径**：路径是 L2 的东西，写进 L1 会被 `check_granularity.py` 判层位错配。这样「现状继承」既锚得住，又不把方案泄漏到需求层。
- **破坏性**：升级到本版后，既有项目的 G1 会因缺少「枝干清单」被拦。按 `spec.template.md`
  补一张表即可——这正是它要提醒的事：那些枝干本来就在你脑子里，只是没写下来。
- 修 `check_spec` / `check_evidence` 的需求 ID 正则：`BR-01` 曾被误当成 `R-01`，凭空多出五条「无证据」的需求。

### 两个刻意的取舍

- **不用 AI 自评置信度**。它对「这条边界是否必要」基本没有校准价值，且永远给出 0.9；可核查的是锚点与可逆性。
- **不做「实体 × 操作」全矩阵**。默认值式填空会被随手写成 N/A，反而制造虚假完备感；改成「维度决定必答面」，判据机械、无法绕过。枝干清单不计入 2000 字上限（结构化条目不是散文），膨胀风险由 30 行上限单独兜住。

### 验证

`selftest` 241 checks / 57 用例集 / 0 unexpected；`check_release` exit 0。
新增 `neg-branch-source`：一份规格同时踩五种（derived 无原句、one-way 自己猜、assumed 无反向代价、D-DATA 漏越权、验收只写「正常返回」），门禁逐条拦下。
golden 与六个流程夹具补上枝干表；`backcheck-ok` / `neg-backcheck` 增加假设收敛的正反例。

## [1.11.0] — 2026-12-04

### 动机

全流程十二个检查里，**没有一个是看需求原文的**：`check_spec` 对的是 spec 自己的格式，
`check_evidence` 对的是 spec 里的 AC，`rollup_coverage` 的分母来自 spec，review B 比的
是 GWT 与 L0 的**转述**。它们共同的前提是「spec 已经把原文说全了」。

而漏需求恰恰发生在这一步。原文里一句话从没被拆成 RQ，后面所有门禁都不会为它报错——
不是因为检查太松，是因为它根本不在分母里。`groupIds` 那次就是这样：迁移做了、DTO 加了、
测试全绿，读侧过滤从没被写进任何一条验收，于是没有任何一道门禁有理由拦住它。

`rollup_coverage` 的完成度因此只是一条**有证据支撑的下界**：它保证「已经拆出来的都做了」，
保证不了「该拆的都拆了」。后者需要一个外部锚点，而这个锚点在流程里本来就有——`raw.md`。

### 改动

- **新增 `VERIFY/backcheck.md`，作为 VERIFY 的第三份必交产物**（与 `evidence.md`、
  `convergence.md` 并列）。不加新状态：回看是对 VERIFY 的一次补充，不是第七个阶段——
  每加一个状态，`next`/`status`/README 视图/迁移表都要多一处特判，而它并不推进流程。
- **`check_backcheck.py` 判四件事**，都只判「有没有真的回去看」：
  1. RQ 集合与追溯矩阵的 L0 表一致 —— 少一条就是漏看，多一条是凭空造需求；
  2. 「原文锚点」必须**逐字**出现在 `raw.md`（空白/反引号归一后 ≥6 字）—— 这是
     「读过原文」唯一的机器证据，凭印象转述的句子会在这里露出来；
  3. 「成立」与「有缺口」互斥；「部分/不成立」必须写回写去向，且回写要指到
     `RS-xx@N` / `RQ-xx` / change-log 的具体条目 —— 发现问题不落地，进度条照样绿；
  4. 「验证方式」必须给出可查指针（真实存在的文件或命令），「已实现/符合需求」不算 ——
     那只是把结论换个说法再说一遍。
- **不判结论对不对**。脚本判不了「这个判断诚不诚实」，只保证它没法空手过关；
  诚不诚实靠人看 H3 卡上的异常点。这一条写进了 `verify.md`，避免下一个人以为门禁能代替判断。
- **模板 `assets/backcheck.template.md`**：开头就写「回看时不要打开 spec.md」，
  并说明四栏各自的用途。和 B 类 review 的分工也写在模板里：B 类看 GWT 是否偏离 L0
  （文档对文档，防理解漂移），回看看交付物是否兑现原文（产物对原文，防整条需求没被拆出来）。

### 验证

```
selftest.py        236 checks / 55 用例集 / 0 unexpected（新增 2 个用例集）
check_release.py   exit 0
```

- `backcheck-ok`：三条 RQ 里一条「部分」、一条「不成立」，都写了缺口与回写去向 ——
  门禁不能因为不是全绿就误报，否则会训练 AI 把缺口写成「无」。
- `neg-backcheck`：一份同时踩五处的反例 —— 漏看一条 RQ、多造一条、锚点凭印象转述、
  「成立」却记了缺口、缺「回看结论」小节。五条报错逐条对得上。
- 联调：`gate_hint('VERIFY')` 现在一次给全三份 `--artifact`；`paths.display` 把
  `backcheck.md` / `traceability.md` / `raw.md` 解析到 `.trustee/` 下对应阶段目录，
  与 v2 旧布局的读取回退一致。

## [1.10.0] — 2026-12-04

> 合并说明：本版是此前工作树里连续五轮迭代的收口。它们从未发布（远端停在 1.9.0），
> 逐轮涨版本号只让「哪一版是稳定的」变得没有答案，故按主题合并为一版重写。
> 下面每一节都保留当时的动机与实证，不保留补丁编号。

### 动机

拿 1.8.0 的实战反馈回放：一个真实项目要给人表加 `groupIds` 并按它收紧查询范围。
当年七条痛点，这一轮恢复了五条，剩下两条正是最痛的——**人不知道看什么**、**追加对话进不来**。

顺着这条线量下去，又抓到一批同类断点。它们的共同点不是「文件不存在」，而是
**声称的机制与实际存在的东西不一致**，而 `check_release` 只查路径存在性：

```
state.json 是普通 JSON                  → SKILL.md 说「只有 loopctl 能改」，手写一份即可 enter DONE
测试日志是 AI 交来的文本                → loopctl 从不执行测试，复制基线成当前即放行
check_evidence 用 "test" in evidence    → latest 里就含 test，空证据包也能 gate VERIFY pass
gate pass 被拦不给 --run-tests 计数      → 连败上限永不触发，「三次强制升级」在实践中是死的
next 里手写「另一份也要记一次」          → 与 gate_hint 各存一份，改一处必漏一处
agents_hook 注入的锚点                  → 指向已改名的小节，指空了三个版本
ARTIFACT-MAP 自称「由 paths.py 生成」    → paths.py 只 print，从不写文件
```

### 改动

**一、批准权不再建立在两份可写明文上**

- **状态封印**：`history` 每条带 `prev` 哈希成链，可裁决字段（state/attempts/gates/
  baseline_log/current_log/l0/escalation/rules/deny/charter）另做摘要存 `seal`。`load()` 每次校验，
  手改即拒。`status` 是唯一不验链的命令——它要能说清"坏在哪"；`reset` 是唯一出口并把"链已坏"
  记进事件。**边界写清楚**：它防顺手改，不防"读源码后重算"——后者需要密钥，会让 CI 与迁移一起变复杂。
- **测试日志的来源戳**：新增 `runtests.py`，命令取自 `AGENTS.md` 的 `test-log` 槽位，
  输出自己捕获，旁边写 `<日志>.meta.json`（cmd / exit / HEAD / 时间 / 日志 sha256）。
  SURVEY / IMPLEMENT / VERIFY 记 pass 时日志必须有有效 sidecar（sha 对得上、那次 exit 0），
  否则拒绝。确已在 CI 跑过的，`--trust-log --note "来源"` 显式降级，`status` 长期显示
  「日志来源: 未经验证」——降级可以，静默不行。
- **`gate --run-tests`**：一条命令跑测试 + 写日志 + 盖戳，推荐路径从"交一份自述"改成"让它自己跑"。

**二、删除平台适配层**

7 个适配包（32KB）+ `detect_platform.py` 识别表 + `toolchain-probe.py` 七个探测组。三层代价：
①用户没提平台时会被套上一组默认命令，而那些命令来自别人的机器——错了不报错，只在 VERIFY
变成"怎么跑都不对"；②加一个平台要改四处，成本转移给下一个人，于是长期只有最初那个平台实测过；
③**识别对了 ≠ 命令能跑**，参数、scheme、设备名仍要人给，多一层"已识别"的假安全感反而让人以为
不必再问。

`toolchain-probe.py` 重写（566 → 330 行）：只读 `AGENTS.md` 五槽位并逐条真跑，没有契约时 exit 2
并打出带三个必答问题的空模板。命令的正确来源只有项目自己：用户说的，或 AI 现场试出来的。
附带 `runtests.py` 在 `test-log` 槽位缺失时退回 `test` 槽位——多数框架默认输出本就含逐条用例行。

**三、两道假门禁变真裁决；`TRIAGE` 删除**

- **`check_evidence.py` 曾是假门禁**。它用 `"test" in evidence.lower()` 判断「必要检查段存在」，
  `latest` 里就含 test；`build`/`边界`/`残余风险` 全文出现过一次就算齐。实测一份只有一行关键词的
  文档 exit 0——`gate VERIFY pass` 显示为绿，证据包里一个字都没有，比没有门禁更糟：`status` 说放行过了。
  同时 `verify.md` 承诺它会「检查测试日志是否被引用」，代码里从未实现。
  重写为按 `## ` 小节判、按表格列判：必需小节必须存在；占位符（`无`/`-`/`待补`/`{…}`）不算内容；
  证据行的「结果」只接受 PASS/PARTIAL/FAIL（与 `rollup_coverage.py` 词表对齐）；「证据」列空即拒；
  **点名的日志文件必须真实存在**。只有「失败样例」强制实质内容——「残余风险：无」是合法结论，
  在那里也强制实质等于逼 AI 编造风险。
- **「固定七步」是旧说法**：README、SKILL 与 `paths.STAGES` 已统一为六阶段。
- **`TRIAGE` 删除**：它不产工件、不设门禁、唯一出口是 `rework`，却要占 4 处特判。
  它想保证的事（"先归因再回退"）`rework --reason` 本来就能保证。判定表移到
  `stages/VERIFY/rework-routing.md`——表要留，"归因需要单独一个状态"这个假设不留。

**四、提示与真源同源**

- `--artifact` 改为可重复，`gate_hint()` 从 `GATE_REQUIRED_ARTIFACTS` 生成完整命令。
  此前 DESIGN/VERIFY 由两份产物共同担保，而提示只带第一份：
  `next → gate DESIGN pass --artifact workorders.md → [OK] → enter IMPLEMENT → [DENY] 还缺 gwt.md`。
  四步里两步是系统自己制造的；无人值守时这是每次经过 DESIGN/VERIFY 的固定返工，还会被读成"门禁不稳定"。
- 删掉 `next` 里手写的「另一份也要记一次」与硬编码的 `--test-log current_tests.txt`（与 `gate_hint`
  直接矛盾），以及内容与 `GATE_REQUIRED_ARTIFACTS` 重复的 `ARTIFACT_HINT`。
- `gate` 放行但本阶段仍缺产物时打 `[PENDING]` 并给补齐命令——不再在"门禁通过"后面接一句会被拒的 `enter`。

**五、人轨入口从快照改成视图**

`loopctl.render_view()` + `save()` 挂钩：`init` / `gate` / `enter` / `answer` / `rework` / `amend`
之后都会重写 `.trustee/README.md`。它在 kickoff 之后从来没有更新过，一直停在第一天。现在内容全部现算：
阶段、门禁结论、两种失败计数、未裁决产物、下一步命令（走 `gate_hint`）、「我读到了什么」取自
`state["charter"]`，工件清单只列**这个项目真实存在的**文件。kickoff 的 `build_report()` 随之删除——
同一张表有两个作者，改一处必漏一处。

视图的「下一步」分三态：门禁已过 → `enter X`；产物还没写 → 「先写 xx.md，然后 gate」；
写了没裁决 → 「补齐未裁决的产物」。此前一律写 `gate X pass`，门禁已过时这句纯属误导。

**六、失败预算真的会触发**

`next` 指挥的是 `gate pass --run-tests`，而只有 `gate fail` 才 `attempts += 1`。于是真实行为是：
改一点 → 被拦 → 再改 → 再被拦，**永远走不到 `gate fail`，三次上限永不触发**。全仓也没有一条用例
端到端跑过升级路径，所以没人发现。

- 新增 `record_deny()`：测试没过、日志无来源、裁决脚本不过三类拦截各记一次，计入 `state["deny"]`，
  `SEALED_FIELDS` 一并加入。阈值 `MAX_DENY = 5`，不沿用 3：改代码 → 测试 → 再改是 TDD 的正常节奏；
  5 次还没过基本可以断定在打转。第 2 次起打 `[STALL]` 并给 `rework` 命令——那是无人值守唯一
  能自己用上的纠偏提示。到 5 次走与 `gate fail` 相同的 `BLOCKED` 路径，升级信息压成单行。
- 用法错误（少 `--artifact`、阶段不支持 `--run-tests`）不计数：下一句就能改对，不该消耗预算。
- `gate pass` 成功 / `enter` / `rework` / `answer` / `reset` 都清零。预算是「连续」不是累计，
  跨修复累计会让长任务在第 6 次正常迭代时莫名转人工。SKILL.md 五处「跨返工累计不重置」同步改成
  「记同层连续未通过，pass 即清零」。
- `_escalation()` 从 `cmd_gate` 抽出，fail 与 deny 两条路径共用一份选项定义。
- `status` 增列 `denied: n/5`：不显示的话，快到升级点时界面看起来一切正常。

**七、护栏补上「证明没有」的能力**

- **锚点检查**：任何 `X.md「小节」` 引用必须能在 X.md 里找到同名标题（允许前缀匹配）。
  上线即抓出 `agents_hook.py` 指向不存在的「输入意图路由」。
- **生成物一致性**：`ARTIFACT-MAP.md` 的表块（`<!-- table:begin/end -->`）必须与
  `paths.index_table()` 逐行一致，并补上真正的生成器 `paths.py --write-artifact-map`。
- **`file_contains` / `file_not_contains`**：只看 stdout 的用例发现不了"写出来的文件已经不对"。
- **`not_contains`**：上一轮的漏洞正是只断言了 `gwt.md` 出现过，于是输出里多一行错命令也全绿。
  `loopctl-multi-artifact` 现在同时钉住「不给重复命令」「不给 `--test-log`」。

**八、D-DATA 从「出现关键词」改成「必须表态查询范围」**

旧口径是 AC 里出现 读/查询/读取/过滤 之一即放行，于是「查询接口返回 `groupIds`」这种措辞原样通过——
那正是当年漏掉过滤逻辑时的写法。现在要求写到查询范围一级，不受影响也要明写「不影响查询范围」；
沉默不再算回答。

**九、意图分流加了红线**

任何改变交付物范围的话，没跑 `amend` 就继续写代码 = 这个需求在系统里从未存在
（`change-log.md` 没有它、SPEC 没重跑、VERIFY 不为它备证），而所有门禁照样全绿。
同一句也进了 `agents_hook` 注入块——那是唯一跨会话常驻的钩子。

**十、SKILL.md 按「行为约束 vs 论证」重写**

29,972 → 19,591 字符（−35%）。里面混着两类东西：给人评估 skill 用的论证（为什么叫受托人、
与 SDD 的差别、三页"目的"）和给模型的行为约束。前者每次会话都付费、却从不改变行为；
更糟的是还留着已删掉的「工具适配层」——**过期的行为指引比没有更危险**：模型会照做。
判断标准只有一问：这句是给模型的约束，还是给人看的论证？前者留，后者去 README。

### 验证

```
selftest.py        234 checks / 53 用例集 / 0 unexpected
check_release.py   exit 0
py_compile         全通过（20 个脚本）
SKILL.md           29,972 → 19,591 字符
```

- 新增用例：`loopctl-multi-artifact`(13)、`loopctl-deny-budget`(11)、`loopctl-escalation`(10)、
  `human-view`(5)、`neg-l1-field-only`(1)、`neg-state-tamper`、`neg-fabricated-log`、`layout-v3-log`、
  `neg-hollow-evidence`、`contract-ok` / `contract-missing` / `contract-broken`、
  `gate-formats` 补 xctest / swift-testing / cargo / junit / jest / tap 各一对 base/reg。
- 反向验证（先红后绿，不是调期望）：`neg-state-tamper` 手改 state.json 后 `enter` exit 1 并指名
  "被改过"；`neg-fabricated-log` 无 sidecar 的日志 exit 1，`--trust-log` 无 `--note` 也被拒；
  `neg-hollow-evidence` 旧版 exit 0、新版 exit 1 并逐条指出缺哪四节；`loopctl-deny-budget` 五次拦截
  → 升级 → 恢复，钉住计数、STALL 时机与升级文案单行化；`loopctl-escalation` 走 fail 三次 → BLOCKED
  → 选择题 → `answer` 沉淀规则 → 回本层且预算归零，这条路径此前零覆盖。
- 端到端实测（仓库外新项目）：产物仅 `.trustee/` 下 CHARTER 三件 + README + state.json，项目根零散落；
  kickoff → gate → amend 全通；`runtests.py` 在真实 unittest 工程 exit 0、解析 2 个用例、写出 sidecar，
  篡改日志后 sha 不符被拒。
- 布局搬迁：v2 层号项目（`L0/L1/L2/L3` + `.ai-workflow/`）→ v3 六项全部正确，`L2`/`L3` 并入 `DESIGN/`，
  `state.json` 收进 `.trustee/`。
- `--help` 语义：10 个手写 argv 的脚本全部 exit 0 + 用法，无一返回门禁裁决。
- 锚点检查上线即命中一处真实失效引用（`agents_hook.py`），修完才归零。

## [1.9.0] — 2026-12-04

### 动机

方法论层不动，本轮全在处理**表达层**的四类债：① 一次运行的产物散在三处（`.trustee/`、
`.ai-workflow/`、项目根的 `intake.md`），其中 `.ai-workflow/` 的引用比 `.trustee/` 更广
（14 个文件 vs 9 个），而 `paths.py` 只管后者；② 目录同时用层号与阶段名两套命名，
`L3/` 一直没有归属；③ 非平台文档里到处是 iOS/Swift 痕迹，模板尤其严重——用户一复制
`reality-audit.template.md` 就被引向 Swift 写法；④ 三个可复现的真 bug。

诊断阶段确认了根因：`kickoff.py` 用 `loopctl.STATE_FILE = ...` 直接覆写模块常量，
而 `paths.py` 的 `STAGE_OF` 登记了 `intake.md` 却在写入时被绕过——**同一个文件有两个
合法的家**，这就是"乱"的成因，不是目录不够细。

### 改动

- **产物单根**：全部输出只落 `.trustee/`（含 `state.json` 与 `intake.md`），项目根零散落。
  `paths.py` 成为唯一权威；`loopctl.py` 新增 `set_root()` 取代外部裸改常量。
- **布局 v3 + 双代回退**：目录改按**阶段**命名，与 `loopctl` 状态名逐字一致；读取按
  v3 阶段目录 → v2 层号目录 → v1 项目根回退（v2 已随 SKILL.md 发布过，不能假装不存在）。
  `migrate_layout.py` 重写为三代搬迁器，目标已存在一律跳过不覆盖。
- **层号降级为工件属性**：`paths.py` 拆出 `STAGE_OF` / `LAYER_OF` / `GATE_OF` 三张表，
  新增 `references/ARTIFACT-MAP.md`（由 `python3 scripts/paths.py` 生成，与代码同源）
  承载「阶段 × 层 × 门禁」。理由：DESIGN 一个阶段产 L2+L3，CHARTER 横切，SURVEY 是
  与 L0 并列的第二只读锚，TRIAGE 不产工件——层与阶段多对多，硬凑成一套必丢信息。
- **`.gitignore` 交还给项目**：启动器不写用户的 `.gitignore`，只提示「产物都在
  `.trustee/`，进不进版本库由你决定」。理由：把 spec / traceability 当团队资产的项目要提交，
  只想留本地的项目要忽略——两种都合理，而往别人项目的契约文件里加一行属于未被声明的
  副作用。曾实现过"幂等追加 + `--no-gitignore` 撤销"，评审后按此删除。
- **去平台固化**：模板与阶段文档的示例值改为占位格式 + 多平台并列（字段名、R1–R6 层名、
  表格结构一律不动，以免门禁解析失败）；`harness-discipline.md` 的 iOS 载体细节与本机能
  力矩阵移入 `e2e-validation-findings.md` 新增的「载体轮实证档案」，并标明它与 v1.8.0
  三工程轮是**两次不同实证**；正文只留换平台仍成立的结论加指针。尺度上有区分：
  `128 passed 实为 3`、`11 台可用设备`、`head 截断致误判` 这些数字与教训本身平台无关，
  留在正文；搬走的是 Swift 文件名、构建参数、Xcode 路径、设备型号与本机快照矩阵。
- **三个真 bug**：① `install.sh` 版本停在 1.7.0 而 CI 全绿——根因是 `check_release.py`
  对 install.sh 只校验 `SKILL_NAME` 未校验 `VERSION`，且注释写着"其余两处"（实为三处），
  现已补校验并纠正该注释；② 手写 argv 的门禁脚本把 `--help` 当输入文件去裁决
  （`check_granularity.py --help` 返回 exit 1 的"层位错配"、`toolchain-probe.py --help`
  真跑探针并把仓库识别成 android），新增 `scripts/cli.py` 统一短路，usage 取自脚本自身
  docstring；③ 卸载只验"有没有 SKILL.md"，`--target` 指错即可整目录 `rm -rf`，
  现改为校验 `_user_meta.json` 的 name，降级验 SKILL.md frontmatter 的 name。
- **向后兼容**：裸工件名（`kickoff.py intake.md`，SKILL.md/README 与存量项目都在这么写）
  交给 `paths.resolve()` 解析；旧布局项目读取不失联。仓库 `.gitignore` 给
  `!selftest/**/.trustee/` 开口，根治"用例夹具靠已追踪侥幸存活"。

### 验证证据

- `python3 scripts/selftest.py` → **154 checks, 0 unexpected**；`check_release.py` → exit 0；
  `install.sh --dry-run` 正常；20 个脚本 `py_compile` 通过，`sh -n install.sh` 通过。
- 端到端（仓库外新项目）：产物仅 `.trustee/CHARTER/{charter,raw,intake}.md` +
  `.trustee/README.md` + `.trustee/state.json`，项目根只剩 `docs/ src/ tests/`；
  `gate CHARTER` → `next` 正常推进；旧写法 `kickoff.py intake.md --dry-run` 仍可用。
- 布局搬迁实测：v2 层号项目（`L0/L1/L2/L3` + `.ai-workflow/`）→ v3 六项全部正确，
  `L2`/`L3` 并入 `DESIGN/`，`state.json` 收进 `.trustee/`。
- 反向验证（不靠"改期望变绿"）：故意把 `install.sh` 改回 1.7.0 → `check_release` exit 1
  并指名两处版本；恢复 → exit 0。构造含 SKILL.md 但 name 非 trustee 的目录（带与不带
  元数据两种）→ 卸载均拒绝且目录仍存在；真实安装的 trustee 卸载正常。
- `--help` 语义：10 个手写 argv 的脚本全部改为 exit 0 + 用法，无一返回门禁裁决。
- 回归过程中的真实破坏面：换布局首轮 **75 项偏差** → 定位到单一根因（`STATE_FILE` 定义
  早于 `import paths`）→ 修正后 1 项 → 该残留实为向后兼容缺陷而非用例错误，按兼容修法则全绿。

## [1.8.0] — 2026-12-02

### 动机

1.7.0 的绿灯来自一套自测夹具。用三个难度工程（单文件 Python / src 布局 Python /
Node ESM）从 kickoff 走到 DONE，再用一个 PDF 笔试题与一个 iOS Clean Architecture
项目复核，收集到 19 个问题。核心结论：**上一版只证明了「gate 会跑一次校验器」，
没证明「每道门禁都有裁决者」；L0→L1 是唯一没有机器裁决者的交接。**

### 改动

- **门禁补齐裁决者**：CHARTER 实测工具链探针；SURVEY 跑 `verify_evidence` 事实回译；
  IMPLEMENT/VERIFY 跑 `replay_gate --require-green`；VERIFY 再跑 `rollup_coverage`。
  DESIGN/VERIFY 的双产物必须逐份裁决，`enter` 逐份核对；`gate_hint` 取代过时提示。
- **探针真跑**：smoke test 实跑 test 槽位；`[BLOCKED]` 必 exit 1；空项目 exit 2；
  优先 `node_modules/.bin`；ESM 自动加 flag；无 pytest 回退 unittest（第 9 种解析器）。
- **平台与维度**：源码后缀兜底识别单文件工程；Java/Android 分离；新增 `D-INTERFACE`
  让 CLI/API 不再被 UI 维度词表绑架。
- **裁决口径**：删除硬编码 55%；区分「跑挂了」与「被删除/改名/未执行」；
  基线 N 口径写死为「可执行且已通过」；断言被改松列为已知盲点；
  `verify_evidence` 的 grep 口径与文档命令逐行一致。
- **人机接口**：选项带 action；`answer` 同吃字母与序号；rework 真回退；
  `next/status` 不再打印原始 dict。
- **L0→L1 保真闸门**：`kickoff` 写入 L0 原文 sha256；`check_l0.py` 在 SPEC 门禁裁决
  原文锚点、覆盖率、解释契约与数字/否定词漂移；`loopctl.py amend` 把对话中追加的需求
  写进 L0 变更记录并回到 SPEC；`check_spec` 对 D-DATA 强制查询/读取路径，
  未决项用 `[NEEDS CONFIRMATION]` 阻断升级；`check_reality` 对新增字段强制查询路径勘察。
- **文档布局与减负**：工件移入 `.trustee/L0`、`L1`、`SURVEY`、`L2`、`L3`、`L4`；
  `scripts/paths.py` 统一解析、旧根目录文件继续可用；`loopctl.py rule --write`
  把项目命令约束（如「用 Xcodebuild MCP，不用 xcodebuild CLI」）沉淀到 AGENTS.md；
  阶段参考见 `references/harness-survey.md`，只借机制不引平台。
- **启动与输入路由**：提供 `/trustee` slash、`按 trustee 跑` 自然语言、`kickoff --from`
  三种入口；skill 包自身保持标准结构，项目产物才进 `.trustee/`。追加输入按语义分成
  需求变化 / 约束变化 / 项目规范 / 执行建议，分别进 `amend` / `constrain` / `rule` /
  `advice`，禁止关键词硬匹配；拿不准就问人。
- **references 分组**：阶段专属文档移入 `references/stages/<阶段>/`（CHARTER / SURVEY / L1 / L2 / L4 / TRIAGE），跨阶段文档留根目录；SKILL 清单写明分组规则，避免同一份文档复制多份。
- **发布自检**：`check_release.py` 核对版本、徽章与自测计数；本轮抓到多次手写计数错误。

### 验证证据

- `selftest.py` → **154 checks, 0 unexpected**（1.7.0 为 89）；新增声明式用例、消融验证、
  追加需求/规则沉淀与 D-DATA 负向夹具。
- `check_release.py --root .` → exit 0；版本保持 1.8.0（本 worktree 只算一次改动）。
- 三个难度工程重跑：easy 12 / mid 14 / hard 15 passed，均 CHARTER→DONE。
- PDF 笔试题项目（animal-snapshot）：10 条 unittest 全绿，CLI 样例逐字一致。
- iOS Clean Architecture 图片选择器：8 条测试全绿，`xcodebuild` 构建成功；
  用 trustee 从 kickoff 走到 DONE，四层覆盖 100%。
- 完整问题清单见 `references/e2e-validation-findings.md`；harness 调研见
  `references/harness-survey.md`。

## [1.7.0] — 2026-12-02

### 动机：拿真工程跑一遍，门禁还是自证的

1.6.0 之后做了一次真实能力验收：装到本机客户端，建一个有真实测试的 Python 小工程，
从 `kickoff` 一路走到 `DONE`。过程中挖出三个问题，第一个又推翻了核心命题。

**`gate pass` 仍然只验"文件存在 + 指纹"，不跑裁决脚本。** 于是这份东西被顺利放行：

```
$ printf '垃圾内容，什么都不是\n' > spec.md
$ loopctl.py gate SPEC pass --artifact spec.md
[OK] SPEC 门禁通过
$ check_spec.py spec.md          # exit 1，四个必填项全缺
```

1.5.0 把"一句话记 pass"补上了指纹，但只证明了"这个文件版本被登记过"，
没证明"它通过过任何检查"。更糟的是**自己的回归套件在编码这个洞**：
`loopctl-flow` 用例里的 `spec.md` 只有三行占位文本，却被当作 SPEC 放行样本，
78 条绿灯齐亮。这属于"测试在保护 bug"。

第二个：Python 探针只查 PATH 上的裸 `pytest`。而 Python 项目最常见的布局是把依赖
装在 `.venv` 里——于是最常见的布局上探针报 `test 槽位不可用`，VERIFY 退回问人，
正好是本 skill 承诺不做的事。

第三个：隔离测试会把上一次失败留在用例目录里的 `.ai-workflow` 一起复制进去，
导致"干净机器通过、脏机器失败"。

### Fixed

- **`gate pass` 自己跑裁决脚本**：登记 6 类产物 → 校验器（`spec.md → check_spec + check_granularity`、
  `reality-audit.md → check_reality`、`workorders.md`/`gwt.md → check_units + check_granularity`、
  `evidence.md → check_evidence`、`convergence.md → check_convergence`）。
  任一 exit≠0 即拒绝，并把失败项原样打出；依赖的伴随文件缺失也拒绝；**未登记校验器的产物名一律拒绝**。
- **探针识别项目内解释器**：按 `.venv` → `venv` → `env` → `uv.lock` → `poetry.lock` → `pdm.lock` → 系统解释器
  的顺序探测，来源写进 `source`（如 `adapter:python/项目内虚拟环境`），"未安装 pytest"的提示会说明探测到了哪个解释器。
- **`selftest` 隔离排除 `.ai-workflow`**：否则脏目录的残留状态会被当成被测对象的初始条件。

### Changed

- `next` 对文档类产物不再让人先跑一遍校验器再"报告通过"——直接说 `gate` 会自己跑。
  两处指令互相矛盾时，AI 会挑省事的那条。
- `loopctl-flow` / `loopctl-stale` 两份夹具换成了**真能过自己门禁**的文档；
  此前用三行占位文本，等于用垃圾样本证明门禁有效。
- 新增 `neg-gate-garbage` 用例（4 checks）：拿通不过 `check_spec` 的 spec.md 记 pass 必须被拒。

### Evidence

- 真实工程端到端：`kickoff --from` → CHARTER → SPEC → SURVEY → DESIGN → IMPLEMENT → VERIFY → DONE 全通
- 金丝雀召回 3/3：在代码副本注入「相接判据 `<=` 改 `<`」「删掉排序」「被包含段覆盖外层终点」，
  分别被 `test_merge_touching` / `test_merge_unsorted_input` / `test_merge_nested` 抓到
- 对抗扫描：空文件 / 纯空白 / 只有标题 / 纯散文 喂 7 道门禁，全部拦截（无一静默放行）
- `selftest` 89 checks 0 unexpected，连跑两次一致；`check_release` exit 0

## [1.6.0] — 2026-12-02

### 动机：默认安装位置替用户选了一个客户端

`install.sh` 里写着 `TARGET="${HOME}/.workbuddy/skills/trustee"`。这行把某个客户端的产品目录当成了通用默认值，而本 skill 的 SKILL.md 是 Anthropic Agent Skills 格式，Claude Code / Codex / WorkBuddy 都认——它不该属于其中任何一个。

更麻烦的是这类错误**看不出来**：文件都装齐了、自检也过了，只是没有客户端扫描那个目录。用户下次开新会话，skill 不会被加载，而"没被加载"本身不报错，只是悄悄退化成一次普通编码任务。

这条和 1.5.0 修掉的 `gate pass` 自证是同一类问题：**声明存在，机制缺失**。

### Changed

- **不再有客户端默认目录**。只说 `./install.sh` 时探测本机实际装了的客户端（`~/.claude` / `~/.codex` / `~/.workbuddy`）：
  唯一命中自动采用并打印原因；**零个或多个都停下来要你点名**，不给"猜一个"的路径。
  猜错的代价恰好是最难发现的那种，所以宁可在第一步多问一句。
- `--claude` / `--codex` / `--workbuddy` 三个显式选项；`--project` 改为作用域修饰符，需与客户端选项组合（此前它硬编码 `.workbuddy/`）。
- 卸载同样探测：只认"真的装着 SKILL.md"的那份，多处都装着则要求指定。
- 新增 `--where`：只打印解析出的技能根，不落盘。文档里的 `export TRUSTEE="$(./install.sh --where)"` 因此不用手抄一个会过期的字面量。
- 文档里的降级咒语从 `读 ~/.workbuddy/skills/trustee/SKILL.md` 改成 `读 <技能根>/SKILL.md` 并列出三种实际取值；
  `references/one-shot.md` 的 `TRUSTEE="${TRUSTEE:-$HOME/.workbuddy/...}"` 改为 `:?` 报错——宁可停住，也不静默落到一个可能没人扫描的目录。

### 验证

- 五种分支逐一实测：只有 `.claude` → 自动采用；两个都存在 → exit 1 且列出两条命令；一个都没有 → exit 1 并给三个选项；`--project` 缺客户端 → exit 1；`--target` → 跳过探测
- 卸载：两个客户端目录、只有一份装着 → 自动选中；重复卸载 → 明确报"没找到"并列探测过的路径
- 真实安装到临时目录：`78 checks, 0 unexpected`，153 个文件，exit 0
- `sh -n install.sh` 通过

## [1.5.0] — 2026-12-02

### 动机：状态机把「AI 的一句话」当成了许可证

一次对抗式自检（不是跑绿就收工，而是给每个门禁喂坏输入）暴露出四个真问题，全部集中在 `loopctl.py`。

**最严重的一个直接推翻了本 skill 的核心命题。** 文档里写「门禁只认脚本结果，不认自然语言（AI 自述"通过了"不改变状态）」，但 `loopctl.py gate SPEC pass` 从不检查 `spec.md` 是否存在、更不检查它是否通过 `check_spec.py`。也就是说：**AI 说"过了"就过了**。实测里，一份内容为「垃圾内容，什么都不是」的 spec.md 顺利拿到了 SPEC 放行。这等于在整套体系的中枢上开了一个自证后门——外面十四道门禁再严，只要这里能被一句话推开，全套就是装饰。

第二严重的是死锁：`escalate` 把状态改成 `BLOCKED` 之后才去读"原来在哪一层"，于是记下的是 `BLOCKED` 自己。人答完选择题，`answer` 把它还原成 `BLOCKED`——**回答没有让 loop 前进一步**，只能 `reset` 重来，历史全废。用一次就废掉的升级机制，等于没有升级机制。

另两个是出口错乱：`TRIAGE` 既不能 `enter` 也不能 `gate`，唯一出口是 `rework`，但 `next` 先让跑一个不存在的门禁，记 pass 后又让 `enter DONE`——而 `enter DONE` 必然被拒。指令与规则互相矛盾，AI 会在这里反复试。

### Added

- **`gate pass` 必须绑定产物**：SPEC / SURVEY / DESIGN / VERIFY 记 `pass` 时必须带 `--artifact <产物>`，文件必须存在，脚本记录 SHA-256 前 16 位。
- **放行失效检测（STALE）**：放行后产物被修改，`status` / `next` 明确标失效，`enter` 拒绝推进。这让「版本失效」从天真的口号变成机制——否则 `gate pass` 只证明"某一刻某次运行通过过"，改几个字就能让旧绿灯继续为新版本背书。
- **`agents_hook.py` 的 CLAUDE.md 兜底**：项目只维护 `CLAUDE.md` 时自动改写它。写进没人读的 `AGENTS.md` 会造成「注入了」与「命中不了」同时成立，这是最难查的一类失败。
- **三组回归用例**：`loopctl-flow`（21 条，覆盖全状态链与三个拦截点）、`loopctl-stale`（8 条，放行后改文档）、`agents-hook-claude`（4 条）。

### Changed

- **`TRIAGE` 明确为归因层**：不设门禁（`gate TRIAGE` 直接拒绝并给 `rework` 用法），`next` 只提示定向回退，不再输出会被自己拒绝的 `enter` 指令。
- **GATE_CMD 输出带 `--artifact`**：`next` 打印的"通过后"命令已经能直接复制执行，不再需要人补参数。
- **文档与模板同步**：README / SKILL / loop-controller / spec / evidence 模板里所有 `gate X pass` 示例补上 `--artifact`——示例写错，抄的人一定会错。

### Fixed

- **`escalate` → `answer` 死锁**：先记原状态再置 `BLOCKED`。
- **`--artifact` 接受不存在的文件**：改为拒绝。为不存在的产物放行是最隐蔽的伪造。
- **`references/contract.md` 与 `platform-adapter.md` 仍写「当前唯一已实现 ios」**：实际已有 7 个适配包，文档落后于代码。
- **README 三处计数过期**：checks 39 → 78、脚本 15 → 16、用例集 18 → 23。
- **`check_spec.py` 两个从未被引用的常量**（`DIMENSIONS` / `DIMENSION_ORDER`）删除。

### 验证

- `selftest.py` **45 → 78 checks，0 unexpected**；连续两次运行结果一致、用例目录无残留。
- 对抗性测试：五个文档门禁对空文件 / 空白 / 只有标题 / 纯散文四种输入全部拦截（无一静默放行）；`verify_evidence` 能抓出幻觉定位、命中数虚报、行号越界三类虚报。
- 手动复现四个缺陷→修复后逐一复测：一句话记 pass 被拒、不存在产物被拒、改文档后 `enter` 被拒、`answer` 回到 DESIGN、`TRIAGE` 只吐 `rework`。
- `check_release` exit 0；16 个脚本 3.8 语法通过；`sh -n install.sh` 通过。

## [1.4.0] — 2026-12-02

### 动机：入口假设了它已经生效

用户一句话点破：「启动这里感觉还是有问题，因为这个不一定能命中我这个 skill」。

确实如此，而且这是个结构性缺陷——之前整套「一句话启动」都建立在「skill 已被加载」之上，但从没设计加载本身。

加载不是命令，是检索：客户端把每个 skill 的 `name` + `description` 摆给模型，由模型判断这次任务要不要用它。而当时的 description 是 446 字的方法论论证——「五层工件」「门禁裁决」「发明量就是幻觉量」——**没有一句是用户会说出口的话**。用户说「按 docs/req.md 把续费功能做完」，撞不上这些词。

更糟的是没命中时**不会报错**：它悄悄变成一次普通编码任务，照样改代码，只是没有门禁、没有证据、没有交账。这和「门禁永远返回 0」是同一类失败——它看起来在工作。区别只是发生在加载之前，所以连日志都没有。

### Added

- **`scripts/agents_hook.py`**：把入口写进项目 `AGENTS.md`，绕开语义检索。三条约束都是必须的：幂等（重复注入替换而非叠加，否则跑三次就三段入口，人开始无视它）、可撤销（标记块包裹，只删自己写的部分）、可校验（块内记技能根绝对路径，技能被移动或卸载后 `check` 明确报错，而不是留一段指向空处的指引）。
- **`install.sh --with-agents [--agents-dir DIR]`**：装完顺手注入常驻入口；`--uninstall --with-agents` 一并撤销，原文件其余内容不动。
- **`check_release.py` 命中门禁**：description 必须含技能名，且命中 ≥3 个口语场景词。**这是防退化**——把一个只在发布时才可能出错的属性变成门禁，否则下次改文案又会写回纯论文式自述，而这个问题在运行时完全看不出来。
- **`selftest/cases/neg-desc-no-entry`**：只写方法论自述的 description 必须被拦，且「缺技能名」「缺场景词」两个问题要一次报全（分两次报会让人多跑一轮）。
- **`selftest/cases/agents-hook`**：注入 → 校验 → 重复注入（替换）→ 移除 → 校验失败，五步锁住幂等与可撤销。
- **SKILL.md「怎么被命中」**：三条入口路径按可靠性排序、加载即自报、不假装命中、降级咒语的写法。

### Changed

- **description 重写**：从「方法论自述」改成「用户会说的话」。开头直接是「用户要把一整件事交给 AI 做完时用它接管：按需求文档实现一个完整功能、一次交付别来回返工、要能证明真的做完了」，方法论压缩到中段，末尾留触发说法。420 字符，留出 80 字余量给以后加词。
- **「加载即自报」写进协议**：进入协议第一句必须说明当前阶段。不说这句，人无法区分「在跑协议」和「在普通聊天」——比跑错更麻烦，因为人会以为有门禁兜底。
- **README 首屏**：安装命令带 `--agents-dir`，并新增「一句话有个前提」一节，把三条路和降级咒语摆明。

### Fixed

- **`install.sh` 全角括号吞变量名**：`"…源码目录（$SRC_DIR），…"` 里全角 `）` 被部分 shell 当成标识符的一部分，报 `SRC_DIR: unbound variable`。改为 `${SRC_DIR}` 定界。
- **`--with-agents` 的目标目录默认值是个陷阱**：安装通常在克隆目录里跑，`$(pwd)` 是克隆目录而非用户项目，注入等于往没人读的地方写指引。加了源码目录守卫：目标等于 `SRC_DIR` 时直接拒绝并给出正确用法。

### 验证

- `selftest.py` **39 → 45 checks，0 unexpected**（负例 1 条 + 入口行为 5 条）。
- 端到端：`install.sh --target /tmp/tt/trustee --with-agents --agents-dir /tmp/tt/proj` → 注入成功且 `check` 通过；`--uninstall --with-agents` → 块被移除，`AGENTS.md` 原有规则完整保留。
- 守卫：在源码目录跑 `--with-agents` 被明确拒绝。
- `check_release` exit 0；`neg-desc-no-entry` 被拦且两个问题同时报出。
- 16 个脚本 `ast.parse(feature_version=(3,8))` 全通过；`sh -n install.sh` 通过。

## [1.3.0] — 2026-12-02

### 动机：入口指向一个不存在的路径

用户读 README 时问了两句：「README 的入口也不对」「一句话启动这里是不是没有优化」。两句都指到同一处：**文档描述的路径与安装后的实际布局不一致**。

安装后技能在 `~/.workbuddy/skills/trustee/`（`--project` 则在 `<项目>/.workbuddy/skills/trustee/`），项目根是另一个目录。但 README 写的是 `python3 scripts/kickoff.py`（假设 cwd 是仓库克隆目录），手动启动又写 `.trustee/scripts/loopctl.py`（安装脚本从不创建这个目录）。两种写法都不成立——新人第一步就会 `No such file or directory`。

同一处还有第二层损耗：所谓「一句话」实际要走「先手抄 62 行 intake 模板 → 再跑脚本」。标题写成 `## 需求` 而不是 `## 需求原文`，脚本就报「你还缺 4 个必答项」——**把格式错误伪装成内容缺失**，让人对着已经说过的需求重答一遍。

### Added

- **`references/adapters/java.md`**：第七个适配包。覆盖 Gradle / Maven 双构建、JUnit XML 作 test-log、jacoco/checkstyle 槽位、以及 Java 特有的隐性耦合（AOP 自调用、注解与反射字符串契约、编译期常量内联、Flyway 版本、依赖仲裁、repackage 改类名）。**命令未在本机实测**，包内已显式标注。
- **`detect_platform.py` 支持 `unless` 断言**：Android 改以 `AndroidManifest.xml`（含 `app/src/main/` 嵌套）为准，纯 Java Gradle 工程不再被误判成 Android。
- **`kickoff.py --from <需求原文>`**：最短入口。条件表由脚本生成，支持 `--goal / --not-do / --accept / --scope / --constraint / --current / --redline`；缺项时直接告诉你要加哪个参数，已存在的 `intake.md` 不静默覆盖。
- **条件表标题别名与格式误诊拦截**：`需求原文|原文|需求文档…` 等八组别名；一个段落都没认出来时明确报「这是格式问题」，不再谎称缺必答项。
- **自检用例隔离（`"isolate": true`）**：会写文件的用例先复制到临时目录再跑。此前第二次运行会把上一次的产物当成本次结果，`kickoff-from` 因此暴露了这个长期存在的假绿。
- **`selftest/cases/platform-java/` 与 `platform-java-android/`**：锁住「Java 识别为 java」与「Android 优先于 Java」，防止适配包套错。

### Changed

- **README 重写**：首屏改成「30 秒上手」三步；所有命令改用 `$TRUSTEE` 指技能根；新增「每个阶段产什么、用哪个模板、谁裁决」对照表；验证段换成真实输出（39 checks）。
- **脚本输出真实路径**：`loopctl.py` 与 `kickoff.py` 打印的门禁命令不再写 `python3 scripts/x.py`，而是解析出的绝对路径——两者本来就是两回事。
- **模板去掉人签字**：`spec` / `evidence` 的「G1/G2/G3 人签字」改为「门禁 pass + H1/H2/H3 卡片无人异议」，与原则 5（人只在异常时介入）一致；`SKILL.md` 补上门禁代号定义，模板里的 G1/G2/G3 不再是悬空术语。
- **`spec.template.md` 旧前缀 `R-` → `RS-`**：新模板一律输出新前缀，与 `naming-system.md` 的兼容策略对齐。
- **`workorder.template.md` 增加「实施顺序（会话切片）」**：吸收原 `tasks.template` 的并行分组，明确「一次会话只做一个单元」。

### Removed

- **`assets/design.template.md`**：与 `workorder.template.md` 的改动边界/接口契约/状态流转完全重复，且无人引用。两份文档写同一件事，必然对不上。
- **`assets/tasks.template.md`**：`T-` 在 `naming-system.md` 里本就是 `DS-` 的旧别名；字段又与 `gwt.md` / `workorder.md` 重复。删除后模板 14 → 12。

### 验证

- `selftest.py` **31 → 39 checks，0 unexpected**；连续运行两次结果一致，用例目录无残留。
- `detect_platform` 五个构造工程：纯 Gradle → java、Maven → java、根 Manifest → android、嵌套 Manifest → android、pom + Manifest → android。
- `kickoff.py --from`：只给原文 → exit 1 且只报三项并给参数提示；四要素齐备 → exit 0 并生成三件产物；重复运行 → exit 2 拒绝覆盖。
- `check_release` exit 0；15 个脚本 `ast.parse(feature_version=(3,8))` 全通过。

## [1.2.0] — 2026-12-02

### 动机：验收被 iOS 实证样本绑死了

用户两句质疑，把一处结构性缺陷问了出来：**"验收还需要用户提示用什么命令吗？验收不也在 loop 里吗？"** 和 **"验收方式为什么说用 swift？这不符合设计初衷和服务对象。"**

设计意图里验收是 loop 第③步、由 AI review 通过后自动触发，不需要人喊；服务对象是任意项目的开发者，不是 iOS 团队。但实现层有三处把**实证载体当成了默认平台**：

1. `replay_gate.py` 只解析 XCTest 与 Swift Testing 两种格式。换到 Python/Go/Web 项目，它报"未解析到任何 test case"并 exit 2 —— **批准权闸门从"裁决者"退化成"永久路障"**，整个 loop 卡死在 VERIFY。
2. `toolchain-probe.py` 整个就是 iOS 探针（swift/xcodebuild/simctl/muter/swiftlint）。其他项目跑出来几乎全是 `UNAVAILABLE`，AI 拿不到可执行命令，只能回过头问人"你们测试怎么跑"——这才是"验收要用户提示"的真正来源。
3. `verify.md` / `evidence.template.md` / `AGENTS.template.md` 把 iOS 专项（模拟器走查、Xcode preview、xcodebuild 示例）写进了平台无关文档与默认模板。

还有一处更糟的**假承诺**：`detect_platform.py` 注册了 6 个平台，但 `references/adapters/` 只有 `ios.md`——其余 5 个路径指向不存在的文件。检测输出了一个打开就是 404 的路径，比"不支持"更危险，因为它看起来可用。

### Added

- **`references/command-contract.md`**：验收命令的唯一来源规范。定义五个槽位（build / test / **test-log** / lint / coverage），固定取值顺序（项目 `AGENTS.md` → 适配包 → 探针实测 → 才升级），并明确：**测试命令是代码库事实，不是人的意图**，所以它不属于"必答四项"，也不该在 VERIFY 阶段问人。`test-log` 是唯一不可缺省的槽位——没有逐 case 日志，回归裁决就没有输入。
- **四个新适配包**：`python.md` / `web-js.md` / `go.md` / `rust.md`（外加 `android.md`，共 6 个）。每个含八项契约：识别信号、探测陷阱、五槽位命令、证据强度映射、隐性耦合清单、AI 能力边界、SURVEY 映射、测试策略。**除 iOS 外均显式标注"命令未在本机实测，首次使用须用探针校准"**——未实测的命令不能伪装成实测过。
- **`selftest/cases/gate-formats/`**：五条用例覆盖 pytest / go / 自定义正则 / 通过路径 / 无法解析路径。
- **`selftest/cases/neg-no-baseline/`** 与 **`neg-baseline-mismatch/`**：基线日志缺失必须拦截；声称 12 个 case 但日志只有 3 个必须拦截。

### Changed

- **`replay_gate.py` 平台无关化**：改为解析器注册表，支持 `xctest` / `swift-testing` / `pytest` / `go` / `cargo` / `junit` / `jest` / `tap` 八种，`--format` 指定、`--pattern` 自定义正则兜底。（该版本的历史记录按当时事实保留；1.8.0 起新增第九种 `unittest` 解析器。）
  - 认不出格式 → 明确 exit 2 并列出可用格式，**绝不静默放行**（放行等于把 55% 回归放进来）。
  - 两份日志 case 名**零交集** → 也 exit 2：此时"全部消失"是格式不匹配的假象，不是回归。
  - 基线 PASS、当前被 **skip** → 否决：跳过等于不再验证。
- **`toolchain-probe.py` 重写**：从"能力矩阵"改为"命令契约"。按平台分组探测，直接输出五槽位的可复制命令，状态分 AVAILABLE / DEGRADED / UNAVAILABLE；DEGRADED 必须带上必需参数（漏一个 flag 就会让之后每次都失败，却看起来像环境问题）。节点不存在时明确报"无探测组"，不猜。
- **`detect_platform.py` 诚实化**：只报告**真实存在**的适配包，缺包时输出 `status=MISSING` 并给新增指引，且 exit 1；新增 `--json` 供其他脚本复用（`toolchain-probe` 直接 import 它的 `detect_platforms`，避免两处各写一套检测逻辑）。
- **SURVEY 门禁强制基线日志**：`reality-audit.md` 新增「基线日志：文件名（N 个 case）」字段；`check_reality.py` 校验文件存在、能被解析出逐 case 行、且 **case 数与声称数字一致**。只写"128 passed"这种汇总行不再放行——汇总只能证明总数，证明不了"原本通过的那条还在"。项目确实无测试时须写 `无（理由）`，把回归证明降级为 manual 并登记缺口。
- **`verify_evidence.py` 的基线解析与 `replay_gate` 统一**：优先逐 case 计数，退化为汇总行。两处各写一套解析器会出现"基线核对说 128、闸门说 0"的自相矛盾。
- **文档去 iOS 化**：`verify.md` 的 iOS 专项移入 `adapters/ios.md`；`codebase-reality.md` 的隐式耦合表改为平台无关的八类（iOS 八项保留在适配包）；`contract.md` 的 Swift 示例改为通用表述；`evidence.template.md` / `AGENTS.template.md` / `reality-audit.template.md` / `traceability.template.md` 的 xcodebuild、swift test 示例改为占位命令。`AGENTS.template.md` 的命令段改为由探针输出直接粘贴，并加了"验收命令不在需上报之列"的授权条目。

### 验证

- `selftest.py` **24 → 31 checks，0 unexpected**（新增 gate-formats 5 条 + 两个基线负例；24 为 1.1.0 合并后的基线）。
- `replay_gate` 八格式逐一实测：xctest / swift-testing / pytest / go / cargo / junit / jest / tap 的回归均被准确定位到 case 名；跳过、零交集、无法解析三条路径各自 exit 1/2。
- `toolchain-probe` 在构造的 python / node / go / rust / 空目录五种项目上输出正确的槽位与状态（本机缺 go/rust/pytest 时如实报 UNAVAILABLE，不臆造）。
- `detect_platform` 五个平台全部 `status=ready`；空目录 exit 1 并给新增指引。
- `check_release` exit 0；14 个脚本 `ast.parse(feature_version=(3,8))` 全通过。

## [1.1.0] — 2026-12-02

### 动机：能力已经齐了，但没人知道从哪开始

1.0.0 已经有状态机、14 个门禁、自检矩阵。但第一次用它的人面对的是 300 行 SKILL.md 和一条不知道从哪填的流水线：**要先准备什么、写完怎么算过了、卡住了怎么办**，全靠自己摸索。

这不是能力缺口，是**入口缺口**。原形态下每个人（包括 AI 自己）每次启动都要重新猜一遍流程，猜错的代价在 DESIGN 阶段才显现。所以 1.1.0 只做一件事：**让入口只有一个，且这个入口能自证**。

### Added

- **`scripts/kickoff.py`**：一句话启动。解析条件表 → 判定必答项 → 齐备则生成 `charter.md` + `.ai-workflow/state.json` + `kickoff-report.md`。
  - **缺项时 exit 1 且不写任何文件**，只输出"缺什么 / 为什么必答 / 其余项的默认值"。启动时把该问的问完，因为中途打断的代价是启动时的十倍。
  - `kickoff-report.md` 第一节是「我读到了什么」（十秒能发现理解错没错），第三节是「什么时候打断你」（只有四类）。
- **`assets/intake.template.md`**：八字段条件表。**这张表默认由 AI 填，不由人填**——否则"一句话"就退化成"先填一张表"，只是把麻烦挪了个位置。
- **`references/one-shot.md`**：入口协议。一句话的四个成分、AI 的固定七步、必答项为什么只有四个、换会话怎么用 `status` 接上、**三种跑不动的情况**（需求没想清 / 无可执行基线 / 跨团队契约变更）。
- **`selftest/cases/kickoff/`**：四条用例——缺项必须拒（且不落盘）、齐备必须生成、生成后 `loopctl` 必须能读、重复运行必须 SKIP。总用例数 20 → **24**。

### 设计取舍：为什么必答项只有四个

必答项恰好等于**代码库里读不出来的东西**：需求原文（意图）、目标（边界）、不做清单（范围）、验收口径（判据）。其余四项全部有保守默认值，因为 SURVEY 勘察能推出来。

这就是"一句话"能成立的原因——**不是把门禁调松，而是把人该答的题压缩到代码说不出来的那四件**。人答四题，AI 干剩下的。反过来说，如果哪天为了"更自动"把必答项砍到三个，那砍掉的那一项就会变成 AI 自己发明的东西，而发明量就是幻觉量。

### 修复

- `kickoff.py` 会把 `- {约束}` 这种占位符条目当成真实约束，生成 `CON-01「{约束}」`——看起来像人话、实际什么都没说，且会让 SPEC 阶段的双向校验失效。改为过滤占位符条目；`-` 前缀不再污染表格单元格。
- 约束文本含 `|` 会破坏 CON 表格列数，导致整行被解析器丢弃（与 1.0.0 修过的 `rollup` 静默丢行同一类问题）。已转义。
- `SKILL.md` 对 `check_release.py` 的描述过期（还写着"旧名零残留"，实际早已改为名字跨文件一致）。文档与脚本漂移本身就是这个仓库要防的失败模式。

### 验证

- `python3 scripts/selftest.py` → **24 checks, 0 unexpected**
- `python3 scripts/check_release.py` → exit 0
- `kickoff.py` 双向实测：缺 3 项时 exit 1 且目录内文件数不变；齐备时生成三件套，`loopctl.py status` 显示 `CHARTER / 0 次失败`

## [1.0.0] — 2026-12-02

首个公开版本。

### 它是什么

一套给 AI 编码代理用的开发方法论 skill。**把整件事托付给 AI 的前提，是它能交账**——受托人只有两个义务：把事办成、向你交账。本仓库只做这两件事。

- **办成**：五层工件（干系人需求 RQ → 需求规格 RS → 实施设计 DS → 验收契约 AC → 实现证据 EV）逐层消灭一类不确定性。AI 拿到"人能做决策"的粒度时会自己发明接口签名、边界条件、失败行为、测试断言——**发明量就是幻觉量**，所以地基必须打到它不必发明的深度。
- **交账**：AI 说"做完了"是一句陈述，不是证据。门禁不验"你有没有做完"，只验"你的说法能不能被机器回译、重放、反证"。

### 关键设计

- **五层工件 + 双向追溯**：每层是上一层的解释与补充；下层必须挂 parent ID 并标 `[解释]` / `[补充]` / `[新增]`，新增必须先回写上层。下行保证不遗漏，上行从证据逐层反推完成度。四类不确定性（意图 / 结构 / 判据 / 实现）**顺序不可交换**。
- **SURVEY 现状勘察**：代码现状是第二只读锚（事实锚），L0 是意图锚（只读）。带 `文件:行号` 与可复现的搜索命令盘点，把差距分为复用 / 新增 / 调整，导出 `REG-xx` 回归不变式。**没有现状勘察不许写设计单元**，否则"改动边界"是猜的。
- **状态外置的 loop**：`scripts/loopctl.py` + `.ai-workflow/state.json`。门禁 pass 才准推进，同层三次失败强制升级，换会话不丢进度——loop 一旦依赖对话上下文，新会话就等于重来。
- **证据不信自述**：`verify_evidence.py` 把文档声称的事实（"复用 X.swift:42"、"调用方 3 处"、"基线 128 passed"）回译到真实代码库与测试日志逐条核对；`replay_gate.py` 分离提案权与批准权；`toolchain-probe.py` 实测本机能力而非臆测。
- **门禁自身可被验证**：`scripts/selftest.py` + `selftest/cases/`，正向用例必须放行、负向用例必须拦截。**一个永远返回 0 的门禁比没有门禁更危险——它让人更放心，实际什么都没查。**

### 包含

- `SKILL.md`（入口，frontmatter 含 `name` / `description`）+ 16 篇 `references/` + 16 个 `assets/` 模板 + 14 个脚本（纯标准库，零第三方依赖）
- `install.sh`：探测解释器（`python3.13` → … → `python`，≥ 3.8）→ 复制到临时目录 → **在临时目录跑 selftest** → 通过后才原子替换目标。自检不过就放弃安装，已有安装一个字节都不动；目标非空且不含 `SKILL.md` 时**即使加 `--force` 也拒绝**（带 `rm -rf` 的脚本不该有"猜一下也行"的余地）。支持 `--project` / `--claude` / `--target` / `--python` / `--with-tools` / `--uninstall` / `--dry-run`，并生成 `_user_meta.json` 安装元数据。
- `.github/workflows/gates.yml`：Python 3.9（ubuntu-22.04）与 3.13 双版本跑全部门禁 + 安装脚本 dry-run。

### 兼容性

- Python ≥ 3.8。全部脚本带 `from __future__ import annotations`，注解不在运行时求值。
- 平台无关；iOS/Swift 的构建命令与隐性耦合另有适配包（`references/adapters/ios.md`）。

### 验证

- `python3 scripts/selftest.py` → **20 checks, 0 unexpected**
- `python3 scripts/check_release.py` → exit 0
- `./install.sh` 在 macOS 实跑：92 个文件落盘，安装过程内的自检通过；重复安装、指向非技能目录 + `--force`、指定不存在的解释器三种情况均 exit 1 且未改动原目录；`--uninstall` 正常，对非技能目录拒绝删除
- 全部脚本 `ast.parse(feature_version=(3, 8))` 通过
- CI：`ubuntu-22.04` 上 Python 3.9、`ubuntu-latest` 上 Python 3.13，两个矩阵项均绿

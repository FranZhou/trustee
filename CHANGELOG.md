# CHANGELOG — trustee

记录动机 → 改动 → 验证证据。版本号遵循语义化版本，格式参照 Keep a Changelog。

## [1.8.0] — 2026-12-02

### 动机：换三个难度、三种技术栈真跑，收集到 17 个问题

1.7.0 的绿灯来自一套自己写的夹具。这次换了简单（单文件 Python / `--wrap` 折行）、
中等（src 布局 Python / 折扣封顶，含一次三振与人工回写）、困难（Node ESM + Jest /
`order.created` v1→v2 金额改整数分）三个工程，各从 `kickoff` 走到 `DONE`，
把每一处卡点记成 F1~F17 再逐条修。结论比 1.7.0 更不体面：**上一版只证明了
"gate 会跑一次校验器"，没证明"每道门禁都有裁决者"**。

三类洞反复出现：

1. **声明存在，机制缺失**：`verify_evidence.py` / `rollup_coverage.py` /
   `replay_gate.py` 在文档里出现 53 次，`GATE_CMD` 里也写着，但没有任何代码路径调用；
   实证把 `normalize` 改坏、3 条基线用例回归时，`gate VERIFY pass` 仍打印 `[OK]`。
   CHARTER 与 IMPLEMENT 两道门禁压根没有裁决脚本。
2. **假绿**：探针把"名字存在"当"命令跑得通"（`npm exec jest` 标 AVAILABLE 实跑 0 用例）；
   打印 `[BLOCKED]` 却 `exit 0`；`55%` 是硬编码字面量；用例还在只是 FAIL 却报"消失"。
3. **人机接口错配**：选项有三套编号（`answer A` 直接崩、状态死锁在 BLOCKED），
   选"回退上层"仍回到卡住的那一层；CLI 项目被 UI 维度词表逼着写"加载/四态"。

### Fixed

- **门禁补齐裁决者**（F3/F9/F12）：`run_state_checks()` 让 CHARTER 实测工具链探针、
  IMPLEMENT/VERIFY 跑 `replay_gate.py --require-green`、VERIFY 再跑
  `rollup_coverage.py` 与 `verify_evidence.py`。SURVEY 记 pass 必须带 `--test-log`，
  把基线路径与指纹钉进 state；此后每一层回归裁决都从它取，不再问人。
  `enter` 逐份核对 `GATE_REQUIRED_ARTIFACTS`（DESIGN 要 workorders+gwt，
  VERIFY 要 evidence+convergence），只记一份不放行。
- **探针真跑**（F2/F15）：新增 smoke test 实跑 test 槽位并解析用例数；
  优先 `node_modules/.bin`，ESM 工程自动加 `NODE_OPTIONS=--experimental-vm-modules`；
  lint 只认项目内真装的工具，不再用会联网的 `npx`。`[BLOCKED]` 必 `exit 1`。
  空项目改为 `exit 2`（CHARTER 放行并警告，硬门槛留给 SURVEY 的基线日志）。
- **零依赖基线**（F1/F4）：`detect_platform` 增加源码后缀兜底信号（单 `.py` 不再被误诊成
  "需新增适配包"）；无 pytest 时回退 `python -m unittest discover -v`，
  `replay_gate` 新增 unittest 解析器。
- **维度体系**（F6/F8）：新增 `D-INTERFACE`（退出码 / stderr / 状态码 / 响应 / 返回码 / 参数），
  与 `D-INTERACTION` 的界面态分界写进 `references/change-dimensions.md`。
  程序化接口可挂 auto 证据，不再被强迫伪造一条 review 走查。
- **人机接口**（F5/F11/F14）：选项统一为 `{"label","text","action"}`；`answer` 同吃字母与
  1-based 序号，越界给出可用选项；`action=rework` 真的回退到 `BACK_LAYER`，
  `handoff` 停在 BLOCKED。`next` / `status` 不再打印原始 dict。
  `kickoff --from` 缺项时生成的空骨架允许被第二次运行覆盖（文档承诺"一个文件都不写"）。
- **回归裁决口径**（F7/F16/F17）：删除硬编码 `55%`；区分"跑挂了"与"被删除/改名/未执行"；
  `--require-green` 把"旧的没坏"升级成"现在全绿"；基线 N 的口径写成
  "可执行且已通过"，`check_reality` 报错时同时给出框架 total 的差异。
  `replay_gate` 把"断言被改松"显式列为已知盲点（防的位置在 diff 审计，不在闸门）。
- **规格与基线冲突的合法出口**（F13）：`gwt.md` 的 REG 块可写
  `基线变更：<case> — 理由/决策人/依据`；`check_units` 拒绝无理由的豁免；
  `loopctl` 每次从验收契约读出清单传给 `replay_gate --allow-changed`，
  且拒绝登记基线里不存在的用例。放行时逐条打印已登记变更，绝不静默少算。
- **REG 单独成块**（F19）：`check_units` 的切块正则补 `REG`，否则 REG 段并进前一个 AC
  造成"误报 + 必填项漏检 + 多个 REG 只查一个"同时发生。
- **发布自检补数字**（整体审视）：`check_release.py` 现在核对
  SKILL 版本 = README 徽章版本 = CHANGELOG 最新条目、以及
  README 的 checks 徽章/示例输出 = `expect.json` 的 checks 总数。
  它在本轮里立刻抓到两次自己写错的计数（122→126→129→130），没有再靠人记得改。
- **事实回译的求值口径**（重跑时才暴露）：`verify_evidence.py` 原先自己换了一套算法再判文档造假——
  grep BRE 的 `a\|b` 没归一化成 `a|b`（第一个词永远匹配不到）、
  `src tests` 两个搜索目录只取了第一个、`--include=*.py` 被忽略（把 .md 一起数进去，
  实测把诚实的「4 处」报成「42 处」）。现在范围、后缀、交替写法都从文档里那条命令读出，
  引擎计数与 shell 命令逐行一致；`verify-evidence-scope` 用四种 examples 把口径锁住。
- **SURVEY 也跑事实回译**：`verify_evidence.py` 原本只在 VERIFY 执行，而 README / kickoff-report
  一直承诺 SURVEY 就核对。现状是「改动前只读锚」，等 DESIGN/IMPLEMENT 做完再核对，
  中间几层全建在没验过的现状上——现在钉在 SURVEY，用刚登记的 `--test-log` 做输入。

### 追加（同版本，2026-12-03）— L0→L1 保真闸门

整体审视后确认：L0→L1 是唯一没有机器裁决者的交接——`check_spec.py` 只验 RS 内部结构，
`cov(L0→L1)` 要到 VERIFY 才算且分母来自 AI 自己写的矩阵。补上四道裁决（不升版本）：

- **L0 只读锚指纹**：`kickoff.py` 把原文 `sha256` + 字节数写进 `state.json.l0`；
  `loopctl` 在 CHARTER / SPEC 校验，原文被偷改直接 `[DENY]` 并要求走变更记录。
- **`check_l0.py` 左移到 SPEC**：校验每条 RQ 的原文锚点（`路径#片段` / `路径:行号`）、
  L0→L1 覆盖、解释契约的 generator 提案 / evaluator 裁决 / 验证钩子，以及数字与否定词漂移。
  `gate SPEC pass` 自动执行，不再等到 VERIFY。
- **解释契约**：`traceability.md` 新增 `## L0→L1 解释契约`，每条 RQ 必须被独立裁决为
  agreed/approved——借鉴 Anthropic 长任务 harness 的 sprint contract（generator 提案、evaluator 审查）。
- **声明式用例 + 消融验证**：`check_l0.py --cases l0/*.jsonl` 用 promptfoo 形态的
  input/expected/assertions 锁住数字漂移、否定词反转与孤儿承接；
  `l0-ablation` 一次移除一个检查，证明三项检查都是 load-bearing。
- **业内 harness 调研**：`references/harness-survey.md` 记录 promptfoo / Braintrust /
  Temporal / LangGraph / OpenFastTrace / Anthropic harness 与取舍理由；
  只借机制与用例格式，不引入 SaaS 或外部运行时。

### 验证证据

- F1~F19 的完整问题清单、归桶与逐条修法见 `references/e2e-validation-findings.md`（本轮新增）。
- `python3 scripts/selftest.py` → **141 checks, 0 unexpected**（1.7.0 为 89）。
  新增 13 个夹具：`toolchain-python-fallback`、`neg-toolchain-blocked`、
  `neg-replay-red`、`neg-replay-deleted`、`neg-reg-no-strength`、
  `loopctl-baseline-change`、`verify-evidence-scope`、`l0-fidelity`、`neg-l0-anchor`、
  `neg-l0-contract`、`neg-l0-coverage`、`neg-l0-fingerprint`、`l0-ablation`；
  `loopctl-flow` 从 20 条扩到 33 条，覆盖
  SURVEY 基线登记、DESIGN 双产物、IMPLEMENT 回归裁决、TRIAGE 出口、
  选择题字母/序号/越界与 rework 行为。
- 新增真实需求（ThoughtWorks 笔试题 PDF，动物坐标快照）落在
  `~/Desktop/workspaces/animal-snapshot`：10 条 unittest 全绿，CLI 样例输出逐字一致；
  用其走 CHARTER→SPEC 时，新门禁先抓到锚点片段与原文不一致（修产物、不松门禁），
  再把 `docs/req.md` 追加一行偷改后立刻 `[DENY]` 并给出两个指纹。
- 三个难度工程修复后重跑：easy 12 passed、mid 14 passed、
  hard 15 passed（1 skipped / 1 todo），**三者均从 CHARTER 一路重新走到 DONE**，
  旧产物一个字没为凑绿而删改；全部使用 1.8.0 的新门禁语义（含 SURVEY 事实回译、
  DESIGN 双产物、IMPLEMENT/VERIFY 的 `--require-green` 与完成度反推）。
- 重跑**真的抓出了上一版漏掉的东西**，这正是 F12 的证词：
  - `mid`：`rollup_coverage.py` 报 `cov(L1→L2)=66.7%`——RS-03「历史订单金额不受影响」
    没有任何设计单元承接。旧版从不执行完成度反推，所以这个缺口一直是隐形的。
    已补 `RS-03 → DS-01（补充，REG-01 承接）` 追溯链接，复核回到 100%。
  - `mid` / `hard`：`reality-audit.md` 的勘察命中数与当前代码不符。查明是
    「改动前快照 vs 实现后代码」的回放时点差（真实 loop 里 SURVEY 在 IMPLEMENT 之前，
    不会相遇），按 append-only 纪律做了一次显式重勘察并记录原始值；
    同时修掉了上面那条求值口径 bug。**没有改门禁、没有改期望。**
- 端到端过程中真实抓到并修掉两个回归：`enter TRIAGE` 在无 VERIFY 门禁时空指针崩溃、
  以及 `enter` 对 TRIAGE 误查 evidence/convergence 齐全（把唯一的归因通道锁死）；
  空项目在 CHARTER 被误挡。三者都有对应用例锁住。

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

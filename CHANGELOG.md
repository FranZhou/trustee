# CHANGELOG — trustee

记录动机 → 改动 → 验证证据。版本号遵循语义化版本，格式参照 Keep a Changelog。

## [1.10.3] — 2026-12-04

### 动机

拿 1.8.0 那次实战反馈（真实项目：给用户表加 `groupIds` 并按它收紧查询范围）
逐条复核。当年七条痛点里恢复了五条，剩下两条正是最痛的：**用户不知道看什么**、
**追加对话进不来**。复核过程中又量到四个同类断点——它们的共同点不是"文件不存在"，
而是**声称的机制与实际存在的东西不一致**，而 `check_release` 只查路径存在性：

```
agents_hook.py 注入每个项目 AGENTS.md 的那句 → 指向 SKILL.md「输入意图路由」
                                              → 1.10.1 已把该节改名（指空了三个版本）
loopctl.py init                              → 不生成 .trustee/README.md
                                              （文档六处说"用户只需要看这一页"）
kickoff 生成的 README                        → 写着「累计 3 次失败升级」（1.10.2 已改）
ARTIFACT-MAP.md 开头                         → 自称"由 paths.py 生成"，而 paths.py 只打印
```

### 改动

- **人轨入口从快照改成视图**：`loopctl.render_view()` + `save()` 挂钩，`init` / `gate` /
  `enter` / `answer` / `rework` / `amend` 之后都会重写 `.trustee/README.md`。
  内容全部现算：阶段、门禁结论、两种失败计数、未裁决产物、下一步命令（走 `gate_hint`），
  「我读到了什么」从 `state["charter"]` 来，工件清单只列**这个项目真实存在的**文件。
  kickoff 的 `build_report()` 删掉——同一张表有两个作者，改一处必漏一处。
- **锚点护栏**：`check_release` 新增两条。①任何 `X.md「小节」` 引用必须能在 X.md 里
  找到同名标题（允许前缀匹配），这一条上线就抓出了 `agents_hook.py` 指着不存在的
  「输入意图路由」；②`ARTIFACT-MAP.md` 的表块必须与 `paths.index_table()` 逐行一致，
  并配套真正的生成器 `paths.py --write-artifact-map`（此前"生成"只是 print）。
- **D-DATA 从"出现关键词"改成"必须表态查询范围"**：旧口径是 AC 里出现
  读/查询/读取/过滤 之一即放行，于是「查询接口返回 `groupIds`」这种措辞原样通过——
  这正是当年漏掉过滤逻辑时的写法。现在要求写到查询范围一级，不受影响也要明写
  「不影响查询范围」；沉默不再算回答。
- **意图分流加了红线**：任何改变交付物范围的话，没跑 `amend` 就继续写代码 =
  这个需求在系统里从未存在（`change-log.md` 没有它、SPEC 没重跑、VERIFY 不为它
  备证），而所有门禁照样全绿。同一句也进了 `agents_hook` 注入块——那是唯一
  跨会话常驻的钩子。

### 验证

- `selftest` 234 checks / 53 用例集 / 0 unexpected。新增 `human-view`（5 条，钉住
  README 随状态变、过期规则不许回来）与 `neg-l1-field-only`（1 条，钉住 groupIds
  那类「字段通了就算做完」的 SPEC）。
- `selftest` 新增 `file_contains` / `file_not_contains` 断言：只看 stdout 的用例
  发现不了"写出来的文件已经不对"。
- `check_release` exit 0；锚点检查上线即命中一处真实失效引用。

## [1.10.2] — 2026-12-04

### 动机

SKILL.md 五处写着「同层连败 3 次强制升级，禁止无限自愈」。实测下来这条只对
`gate fail` 成立——而那正是 AI 最少用的一条命令：

```
$ gate IMPLEMENT pass --run-tests        # 测试没过
[DENY] 测试没通过（exit 2）
$ status → attempts: 1/3                 # 不动，再跑三次还是 1/3
```

`next` 指挥的就是这句 `gate pass`。于是真实行为是：改一点 → 被拦 → 再改 → 再被拦，
**永远走不到 `gate fail`，三次上限永远不触发**。承诺的硬停止条件在实践中是死的，
而且没人发现，因为全仓没有一条用例端到端跑过升级路径。

同一次排查还发现 1.10.1 只修了一半：`gate_hint` 已改成从
`GATE_REQUIRED_ARTIFACTS` 生成，但 `next` 里还留着一段手写提示

```
DESIGN 由两份产物共同担保，另一份也要记一次：gate DESIGN pass --artifact gwt.md
```

它会指挥 AI 多跑一次 gate，恰好抵消上一版修掉的东西。VERIFY 那行更硬编码了
`--test-log current_tests.txt`，与 `gate_hint` 给的 `--run-tests` 直接矛盾。

### 改动

**失败预算覆盖 pass 被拦下的路径**

- 新增 `record_deny()`：测试没过、日志无来源、裁决脚本不过这三类拦截各记一次，
  计入 `state["deny"]`；`SEALED_FIELDS` 一并加入，手改它同样会断链。
- 阈值 `MAX_DENY = 5`，不沿用 `MAX_ATTEMPTS = 3`：改代码 → 测试 → 再改是 TDD 的
  正常节奏，3 次远不够；5 次还没过基本可以断定在打转而不是在逼近答案。
- 第 2 次起打 `[STALL]` 并给 `rework` 命令——这是无人值守唯一能自己用上的纠偏提示。
- 到 5 次走与 `gate fail` 相同的 `BLOCKED` 路径。升级信息压成单行：裁决器的多行
  失败原因顺着 escalation 流进 status，会把「一句话说清要人定什么」撑成一段日志。
- 用法错误（少 `--artifact`、阶段不支持 `--run-tests`）不计数——那是调用方式错，
  下一句就能改对，不该消耗预算。
- `gate pass` 成功 / `enter` / `rework` / `answer` / `reset` 都清零：预算是「连续」
  不是累计，跨修复累计会让长任务在第 6 次正常迭代时莫名转人工。
- `_escalation()` 从 `cmd_gate` 抽出，fail 与 deny 两条路径共用同一份选项定义。
- `status` 增列 `denied: n/5`：不显示的话，快到升级点时界面看起来一切正常。

**提示语与真源同源**

- 删除 `next` 里「另一份也要记一次」两段，改为在产物多于一份时说明「上面这条
  命令一次裁决全部」；`--test-log current_tests.txt` 一并删除。
- `next` 与 `enter` 的 STALE 提示、SURVEY 缺日志提示、IMPLEMENT/VERIFY 缺当前日志
  提示，全部改走 `gate_hint()`。这些地方原先各抄一份命令，改一次真源要改五处。

**护栏补上「证明没有」的能力**

- `selftest` 新增 `not_contains` 断言。1.10.1 的漏洞正是只断言了 `gwt.md` 出现过，
  于是输出里多一行错命令也全绿。`loopctl-multi-artifact` 现在同时钉住
  「不给重复命令」「不给 `--test-log`」。
- 新增 `loopctl-deny-budget`（11 条）：五次拦截 → 升级 → 恢复，钉住计数、STALL
  时机与升级文案的单行化。
- 新增 `loopctl-escalation`（10 条）：fail 三次 → BLOCKED → 选择题 → `answer`
  沉淀规则 → 回到本层且预算归零。这条路径此前没有任何端到端覆盖。

### 验证

```
selftest.py        228 checks / 51 用例集 / 0 unexpected（+21，新增 2 个用例集）
check_release.py   exit 0
py_compile         全通过
```

## [1.10.1] — 2026-12-04

### 动机

这一轮只做一件事：**把「无人值守跑完」路上的空转与误导拿掉**。

**① 提示语会让 AI 必然白跑一次。** DESIGN 由 workorders + gwt 两份产物共同担保，
VERIFY 由 evidence + convergence 共同担保——`enter` 会逐份核对，缺一份就拒。但
`--artifact` 只收一份，`gate_hint` 也只拼第一份，于是：

```
next → gate DESIGN pass --artifact workorders.md   → [OK] 门禁通过
     → enter IMPLEMENT                            → [DENY] 还缺门禁记录: gwt.md
     → gate DESIGN pass --artifact gwt.md         → [OK]
     → enter IMPLEMENT                            → [OK]
```

四步里有两步是系统自己制造的。无人值守时这不是"多敲一次"，而是每次经过 DESIGN
与 VERIFY 都要走一遍的固定返工，还会让人误读成"门禁不稳定"。

**② `SKILL.md` 是每次会话的固定开销，里面混着两类东西。** 29,972 字符中，一篇是
给人评估 skill 用的论证（为什么叫受托人、与 SDD 的差别、三页"目的"），另一篇是
给模型的行为约束（什么时候加载哪篇、门禁命令、返工桶、十条原则）。前者每次会话都
付费、却从不改变行为；更糟的是里面还留着 1.10.0 已删掉的「工具适配层」——它按工具
能力分三档，让 VERIFY 在"仅对话的工具"上退化成人肉执行证据检查，与「本 skill 不认
平台、命令只问用户或现场试」直接冲突。**过期的行为指引比没有更危险**：模型会照做。

### 改动

- `loopctl.py`：`--artifact` 改为可重复（`action="append"`），一次把本阶段所有产物
  裁决完；`gate_hint` 从 `GATE_REQUIRED_ARTIFACTS` 生成完整命令，不再只取第一份；
  新增 `missing_artifacts()`，gate 放行但本阶段仍缺产物时打 `[PENDING]` 并给出补齐
  命令——不再在"门禁通过"后面接一句实际会被拒的「下一步: enter」。删掉与
  `GATE_REQUIRED_ARTIFACTS` 内容重复的 `ARTIFACT_HINT`，提示语与校验共用一份真源。
- `SKILL.md`：29,972 → 19,591 字符（−35%）。删除「工具适配层」整节（与 1.10.0 的
  平台层删除冲突）、「为什么叫 trustee」「目的」「怎么被命中 / 启动方式」三处重复
  叙述合并为一节；把 12 个裁决器的长参数说明换成「门禁失败时它自己会报，参数见
  `--help`」，只保留 4 个手敲脚本与 3 条会改行为的约束。
- 新增用例 `selftest/cases/loopctl-multi-artifact/`：钉住「提示一次给全 / 缺一份时
  明说 PENDING / 一份不缺时一条命令推进」。
- README：修掉指向已不存在小节「平台适配」的失效锚点，同步版本与自测规模。

### 证据

```
$ selftest.py                     207 checks, 0 unexpected（49 个用例集，+13）
$ check_release.py --root .       exit 0
$ SKILL.md                       29,972 → 19,591 字符
```

删掉的每一节都过了同一问：**这句是给模型的行为约束，还是给人看的论证？** 前者留，
后者去 README。`SKILL.md` 里现在没有一句"解释我们为什么这样设计"而不带动作的话。

## [1.10.0] — 2026-12-04

### 动机

平台适配层是**把别人的机器经验塞给用户**。它由三部分组成：7 个适配包（32KB）、
`detect_platform.py` 的识别表、`toolchain-probe.py` 里 7 个平台探测组。三层代价：

① 用户没提平台时会被套上一组默认命令，而那些命令来自别人的机器——错了不报错，
只会在 VERIFY 阶段变成"怎么跑都不对"；
② 加一个平台要改四处（新包 + 两处注册 + 解析器 + 用例），成本转移给下一个人，
于是长期只有最初那个平台是实测过的（`ios.md` 自己就标着"唯一本机实测"）；
③ **识别对了 ≠ 命令能跑**。平台只是大类，参数、scheme、设备名、环境变量仍然要人给。
多一层"已识别平台"的假安全感，反而让人以为不必再问。

而 skill 的核心目标是「无人值守跑完一件事」——它需要的是**确定能跑的命令**，
不是一份猜中的平台名。命令的正确来源只有项目自己：用户说的，或 AI 现场试出来的。

### 改动

- 删除 `references/adapters/`（7 个包）、`references/platform-adapter.md`、`scripts/detect_platform.py`。
- `toolchain-probe.py` 重写（566 → 330 行，去掉了全部 7 个平台探测组）：
  只读 `AGENTS.md` 的五槽位并**逐条真跑**。没有契约时退出码 2，`--emit-agents`
  打出带三个必答问题的空模板——这是"去问用户"的载体，不再是"抄命令"的载体。
- `runtests.py`：`test-log` 槽位缺失时退回 `test` 槽位取命令。多数框架的默认输出
  本来就含逐条用例行，逼用户额外维护一个导出槽位是把方便成本转嫁给他。
- `paths.GATE_OF["CHARTER"]` 只剩 `toolchain-probe.py`。
- `check_release.py` 删掉"适配包八项小节"校验（对象已不存在）。
- 文档：`command-contract.md` 重写（原标题"命令由探测得出，不由人告知"已反转）、
  `CHARTER/contract.md`、`AGENTS.template.md`、`SKILL.md`、`ARTIFACT-MAP.md`（由 `paths.py` 重新生成）、
  `e2e-validation-findings.md` 的 F1 标注为随平台层一并消失。
- 用例：删 `platform-java` / `platform-java-android`；`toolchain-python-fallback` → `contract-missing`、
  `neg-toolchain-blocked` → `contract-broken`，新增 `contract-ok`（含 `test-log` 退回 `test` 的验证）。

### 同一版里修的另外两件事

**① `check_evidence.py` 曾是假门禁。** 它用 `"test" in evidence.lower()` 判断「必要检查段存在」——
`latest` 里就含 test；`build`/`边界`/`残余风险` 只要全文出现过一次就算齐了。实测：

```
$ python3 check_evidence.py hollow.md spec.md
exit=0      # 文档里只有一行关键词，零证据
```

于是 `gate VERIFY pass` 显示为绿，证据包可以一个字都没有——这比没有门禁更糟：`status` 说
放行过了。同时 `verify.md` 承诺它会「检查测试日志是否被引用」，代码里从未实现（F12 又一例）。

重写为按 `## ` 小节判、按表格列判：必需小节（逐条验收证据 / 失败样例 / 必要检查 / 残余风险）
必须存在；占位符（`无`/`-`/`待补`/`{…}`）不算内容；证据行的「结果」只接受 PASS/PARTIAL/FAIL
（与 `rollup_coverage.py` 的词表对齐，原来只认 PASS/FAIL，同一条证据会在两道门禁上得到相反结论）；
「证据」列空即拒；**点名的日志文件必须真实存在**——落地了文档承诺却从未执行的那一条。
只有「失败样例」强制实质内容，「残余风险：无」是合法结论：若那里也强制实质，等于逼 AI 编造风险。

> 附带结论：上一版提议的「把 `check_evidence` 并入 `verify_evidence`」**不成立**。
> 两者读不同产物（`evidence.md`+`spec.md` vs `reality-audit.md`+代码库），没有功能重叠；
> 合并只会造出一个靠参数猜模式的脚本。真正的问题是它不是弱门禁，是假门禁。

**② `TRIAGE` 删除。** 它不产工件、不设门禁、唯一出口是 `rework`——一个从不产出、从不裁决的
状态要占 4 处特判（`enter` 允许集合、产物齐全豁免、`gate` 拒绝分支、`next` 单独分支），
而它想保证的事（"先归因再回退"）`rework --reason` 本来就能保证。现在门禁 fail 之后
`next` 直接指到 `rework <目标> --reason '<归桶结论>'`，归因写在 reason 里，`history` 可查。
`stages/TRIAGE/triage.md`（归桶判定表）移到 `stages/VERIFY/rework-routing.md`——表要留，
"归因需要单独一个状态"这个假设不留。

附带：`paths.STAGES` 从 7 项降到 6 项、`GATE_OF` 少了空项、`index_table()` 里「不产工件的阶段」
那条分支成为死代码一并删除；`MAIN_FLOW` 早已无引用，删除。

### 验证证据

- `selftest.py` → **194 checks / 48 用例集 / 0 unexpected**；`check_release.py` → exit 0。
- 反向验证：`contract-broken` 在契约写了但 `./gradlew test` 跑不通时 exit 1 并打印 `[BLOCKED]`；
  `contract-missing` 无 `AGENTS.md` 时 exit 2 并列出三个必答问题，而非猜一个平台。
- `check_release.py` 在删文件后立刻报出 5 处文档死链（`scripts/detect_platform.py` ×3、
  `references/platform-adapter.md` ×2），逐条修完才归零——路径门禁这次是真起了作用。
- 反向验证（先红后绿）：`neg-hollow-evidence` 里那份"只有一行关键词"的文档，旧版 exit 0、
  新版 exit 1 并逐条指出缺哪四个小节；端到端在 `VERIFY` 用它记 `pass` →
  `[DENY] VERIFY 不能放行：产物未通过裁决脚本`，列出缺的四节。
  `loopctl-flow` 中 `enter TRIAGE` 现在报「未知状态」，`enter DONE` 在 VERIFY 未过时被拒且
  `next` 指到 `rework`。

## [1.9.1] — 2026-12-04

### 动机

1.9.0 清完了表达层，但**可信度层有一处结构性问题没被处理**：整条批准权链建立在两个可写的明文上。

① `state.json` 是普通 JSON。SKILL.md 写着"只有 `loopctl.py` 能改"，可 `enter` 只读
`gates[x].result` 与产物 sha，两者都能直接写进去。实测：空目录里手写一份 state.json、
放两件内容为"什么都没验"的产物 → `enter DONE` 成功，`status` 显示 `gate: pass`，无任何异常。
② 测试日志是 AI 交给 gate 的文本文件。`loopctl.py` 全文只有两处 `subprocess.run`
（跑门禁脚本、跑工具链探针），**从不执行测试**；`replay_gate` 只比两份文件。把基线复制成
当前，闸门放行——`gate-formats` 里 `pytest_base vs pytest_base` 那条用例本身就是证据。

结论：1.9.0 的门禁能防"AI 偷懒"，防不住"AI 撒谎"。本版只补这一层，方法论与布局不动。

### 改动

- **状态封印**：`history` 每条带 `prev` 哈希成链，可裁决字段（state/attempts/gates/
  baseline_log/current_log/l0/escalation/rules）另做摘要存 `seal`。`load()` 每次校验，
  手改即拒；`status` 用不验链的方式读，是唯一还能说清"坏在哪"的命令；`reset` 是唯一出口
  并把"链已坏"记进事件。**边界写清楚**：它防顺手改，不防"读源码后重算"——后者需要密钥，
  会让 CI 与迁移一起变复杂。
- **测试日志的来源戳**：新增 `runtests.py`，命令取自 `AGENTS.md` 的 `test-log` 槽位，
  输出自己捕获，旁边写 `<日志>.meta.json`（cmd / exit / HEAD / 时间 / 日志 sha256）。
  `SURVEY`/`IMPLEMENT`/`VERIFY` 记 pass 时日志必须有有效 sidecar（sha 对得上、那次 exit 0），
  否则拒绝。确已在 CI 跑过的，`--trust-log --note "来源"` 显式降级，`status` 长期显示
  「日志来源: 未经验证」——降级可以，静默不行。
- **`gate --run-tests`**：一条命令跑测试 + 写日志 + 盖戳，推荐路径从"交一份自述"改成
  "让它自己跑"。`gate_hint` 同步改写，不再教人给 `--test-log`。
- **`replay_gate` 解析器补齐夹具**：xctest / swift-testing / cargo / junit / jest / tap
  各一对 base/reg。此前九个解析器只测了三个，而 `xctest` 是唯一实证载体的日志格式。
- **`migrate_layout` 修 L4 + 三代用例**：1.9.0 的搬迁器把 `.trustee/L4/` 整目录跳过
  （`LEGACY_DIR_OF["L4"] = None` 被当成"不用搬"），文档说搬了、文件还在原地。现在目标按
  工件自身阶段算，L4 正确分流到 IMPLEMENT / VERIFY；补 v1、v2、skip 三个用例。
- **`check_spec` 落地 2000 字上限**：四份文档写着"规格 ≤ 2000 字"，脚本里一行都没有——
  本 skill 自己定义的 F12。口径为非空白字符，剥掉代码块与引用块，避免逼人删格式。
- **文档漂移修正**：「固定七步」与「固定六步」并存 → 统一为六步；`loopctl` 子命令清单
  漏 `escalate`/`reset`（`check_release` 现在直接从 argparse 读子命令并比对 SKILL.md）；
  持久化 loop 的示例命令从 `scripts/loopctl.py` 改为 `"$TRUSTEE/scripts/loopctl.py"`
  （与"scripts 指技能根"的约定自相矛盾）；适配包改为"八项编号小节 + ios 另有两节"，
  并由 `check_release` 校验缺项。

- **产物接口三处错位**（1.9.0 布局改完之后留下的）：① `current_tests.txt` 仍登记在 `SURVEY`，
  于是同一个阶段目录里躺着基线（过去）与当前（改后）两份互斥的日志；② `gate --run-tests`
  默认把日志写到项目根，与"产物只落 `.trustee/`"直接矛盾；③ `gate --test-log <裸文件名>`
  只在 cwd 找，布局正确的 v3 项目会被判成"基线不存在"，`check_reality` 同样——人会因此
  再补一份重复日志，把问题掩盖掉。三处统一改走 `paths.py` 解析，`ensure_layout()` 不再建
  TRIAGE 空目录，并补 `layout-v3-log` 用例钉住。

### 验证证据

- `selftest.py` → **194 checks, 0 unexpected**（1.9.0 为 155）；`check_release.py` → exit 0。
- 反向验证（先红后绿，不是调期望）：`migrate-v2` 在修 L4 前失败（"L4 残留"），修后通过；
  `neg-state-tamper` 手改 state.json 后 `enter` exit 1 并指名"被改过"；`neg-fabricated-log`
  无 sidecar 的日志 exit 1，`--trust-log` 无 `--note` 也被拒；`layout-v3-log` 在修路径解析前
  `check_reality` 报"基线日志不存在"，修后通过。
- 端到端实测：`runtests.py` 在真实 unittest 工程上 exit 0、解析 2 个用例、写出 sidecar；
  篡改日志后 `log_sha` 不符被拒；无 `AGENTS.md` 契约时 exit 2 并给补齐指引（不猜命令）。
- 新增用例均为负向或迁移类，未为通过而放宽任何既有门禁。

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

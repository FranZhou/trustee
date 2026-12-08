# CHANGELOG — trustee

给**从上一版升上来的人**看：这一版为什么改、你要动什么、怎么确认改对了。

设计理由与判据全文不在本文件——`README.md` 讲它是什么、怎么用，`SKILL.md` 讲执行协议，
`references/` 是规格正文。这里只写变化与代价。版本号随合并提交递增：一次合并涨一个 minor。

## [1.6.0] — 2026-12-08

设计期看得见"被改坏的那一层"，审查手里多一份不是实现者给的材料，命中不再靠发布者自选词表。

### 为什么改

- 1.5.0 的符号表只看新增，改坏既有结构的那部分从来不在分母里；设计声明也没和实际 diff 对过账。
- 审查结论分了「跑过 / 只读过」，挡得住没写，挡不住看漏——因为需求、diff、自述全出自同一个人。
- 口语场景词表由发布者当场挑，于是"命中"永远是 3/3。

### 改了什么

**设计期**
- workorders 增加「既有符号（本片改动）」表：符号 / 动作（枚举）/ 文件 / 调用方数 / 为什么改。
- 增加「设计意见（落不到行的）」表：必须钉到具体符号、处置只有「已改」或「不改：理由」、有 owner，每片 ≤3 条（超出只警告）。
- `gate IMPLEMENT pass` 拿 workorders 声明的文件与本轮 `git diff` 现算的源码改动对账：改了没声明直接 DENY，声明了没动给警告。测试、文档、工程文件不参与——那些本来就不在设计声明里，算进来会把误报变成绕过。

**审查**
- `gate IMPLEMENT pass` 生成 `review-input.md`：改动文件的测试缺口、历史返工热点、设计申报的调用方数与实际出现次数之差。
- `check_review.py`：同目录存在 `review-input.md` 时，`review.md` 必须有「外部输入」小节并逐项处置，跳过任一项即拒。

**命中**
- 口语场景词表改由 `hints/cases.jsonl` 的真实说法驱动；标 miss 的琐碎说法一个词都不许进 description。

### 升级要做什么

- 存量 workorders 每个设计单元补一行：`- 无既有符号改动：<这一片只新增什么>`。不补过不了 DESIGN 出口。
- 审查阶段若 `.trustee/L4/VERIFY/review-input.md` 存在，`review.md` 需补「外部输入」小节。

### 验证

- `python3 scripts/dev/selftest.py` → 375 checks / 88 个用例集 / 0 unexpected
- `python3 scripts/meta/check_release.py --root .` → exit 0

## [1.5.0] — 2026-12-07

把「工程能不能编译」和「diff 有没有非业务问题」两件事，从默认会漏，变成不写就过不了。

### 为什么改

两条来自真实使用，两条来自复核：

1. **验证只跑了测试，没确保项目能 build。** `build` 一直只是 `evidence.md` 里的一行字。
   单测全绿、工程其实编译不过是最典型的现场——测试跑的是产物，build 跑的是能不能产出产物。
2. **每一轮的 diff 没人查代码质量。** 审查逐条对着需求看，看完就 APPROVED；需求里没写的
   竞态、监听器不注销、`except: pass`、循环里发请求，没有任何一条 RS 替它们报错。
3. **覆盖度与准确度都缺一个不由作者提供的分母。** 门禁只判「写了没有」：改动边界是作者
   自己列的表，质量维度是一个词 `OK`。前者证明不了"改的就这些"，后者分不清"跑过"和"只读过"。
4. **外部评审与一次真实运行的实测各报了一批问题。** 逐条核到代码，成立的部分并入上面三条；
   其余（金丝雀召回、放宽 P2 行号）没有采纳，理由记在 commit message 里。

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

# VERIFY 操作卡（必读）

> 这是 VERIFY 阶段的**操作卡**：照它写出能过 VERIFY 门禁（G3）的 `evidence.md`、`review.md`、
> `convergence.md`、`backcheck.md`。角色隔离的理由、分级判据、反例与完整版见按需文档
> `references/VERIFY/verify.md`；返工归桶见 `references/VERIFY/rework-routing.md`。
> 两种模式同一规则：本阶段由各角色按角色卡执行——Reviewer 见 `references/roles/reviewer.md`、
> Verifier 见 `references/roles/verifier.md`、回看者见 `references/roles/backchecker.md`（角色卡是角色职责的唯一权威；`single` 下同一 agent 依次按卡自查）。

## 产出四件套（缺一不可，`gate VERIFY pass` 一次核完）

| 文件 | 谁写 | 谁裁决 |
|---|---|---|
| `evidence.md`（`assets/VERIFY/evidence.template.md`） | Verifier | `check_evidence.py` + `rollup_coverage.py` + `verify_evidence.py` + `replay_gate.py` |
| `review.md`（`assets/VERIFY/review.template.md`） | 独立审查者（全新上下文） | `check_review.py` |
| `convergence.md`（`assets/VERIFY/convergence.template.md`） | 主 Agent（loop 持有者） | `check_convergence.py` |
| `backcheck.md`（`assets/VERIFY/backcheck.template.md`） | 回看者（只看 `raw.md`，**不看 `spec.md`**） | `check_backcheck.py` |

命令：`loopctl.py gate VERIFY pass --run-checks`（按槽位表一次裁决 VERIFY 全部待过槽位）（`--run-checks` 真跑 build / test-log / lint 并写来源戳）。

> **动笔前先落日志，预检不会替你跑**：`gate VERIFY pass --dry-run` 在四份产物齐之前会直接退出，`--run-checks` 也不会执行。Verifier 写 `evidence.md` 前先自己拿一份带来源戳的当前日志（IMPLEMENT 门禁若已用 `--run-checks` / `--test-log` 登记过，可直接引用）：
> `python3 scripts/dev/runtests.py --root . --slot test-log --out .trustee/VERIFY/current_tests.txt`。
> 四份产物写完、正式记门禁之前，单跑校验器逐份预检：`python3 scripts/VERIFY/check_evidence.py <evidence.md> <spec.md> [changed.txt]`（第三个参数是 IMPLEMENT 出口落盘的改动清单，带上它才会做「改动边界 ↔ 改动清单」双向对账）。
> `--dry-run` 预检通过再去掉它正式记——预检不计连败。

> 每份需声明独立性的产物（evidence / review / convergence / backcheck，以及 SURVEY 的 survey-ledger）**头部必须写一行 `- 独立性：`**（`convergence.md` 由未参与实现的 loop 持有者维护，`single` 下照实写降级），二选一：
> `独立 — 载体：<subagent/会话/模型标识>`（启动时用户选 `multi` 模式：每个角色由独立 subagent 身份承担，互相交叉比对）
> 或 `降级 — 原因：<为什么只能同上下文>`（用户指定 `single` 单 agent 模式时写 `降级 — 原因：单 agent 模式`）。
> `multi` 下降级不阻断流程，但校验器打提醒，`status` / `view` / `next` 标「独立性未保证」；
> 脚本只核声明格式，不判真假。矩阵见 `references/control/state-machine.md`「独立性声明（两级）」。
> 交付（`gate VERIFY pass` 收口进 DONE）之后另有**可选的独立交付验收**（不阻塞交付），见 `references/VERIFY/acceptance-card.md`。

## evidence.md

- **头部**：关联规格、验证者、`- 独立性：` 声明、验证环境、确定性（seed/时钟/时区/替身/已知 flaky）、基线日志、当前日志、生成时间。
- **`## 逐条验收证据`**：`| 需求 ID | Acceptance Criteria 摘要 | 证据 | 结果 | 可复现命令（槽位） |`——每条 RS 一行；结果 ∈ `PASS` / `PARTIAL` / `FAIL` / `BLOCKED`；证据非空非占位。
  `BLOCKED` 只认格式 `BLOCKED: 依赖 <SL-xx|CT-xx> 未就绪（<说明>）`，且：目标是 spec 的 SL/CT 且不在本轮交付面内、该 RS 逐条登记进「残余风险」、整包不能只有 BLOCKED。
- **`## Contract Edge 验证`**：表头固定 `| Contract Edge | 生产侧结果 | 消费侧结果 | 证据 | 结论 |`——被本轮改动触及的每条 CT 一行；两侧结果与结论都 ∈ 四值；**结论不能盖过未通过的一侧**（任一侧 FAIL/BLOCKED 时结论不得写 PASS/PARTIAL）；任一侧 BLOCKED 必须在「残余风险」点名该 CT；旧的总结果表头会被拒。
- **`## 端到端验收`**：`| 端到端 | 用户可观察结果 | 结果 | 证据 |`——本轮交付面内每条 E2E 都要有结果与非占位证据；依赖「另一轮 / 不做」链片而未闭合的 E2E 不得写 PASS/PARTIAL，并登记残余风险。
- **`## 改动边界`**：逐片表 `| 切片 | 源码 | 工程与锁文件 | 生成物 | 本片自检 |`——与 `changed.txt` **双向对账**（改了没申报 = 夹带；申报了没改 = 谎报，都拒）；工程文件与锁文件混进源码列会被拒，列了这两列必须括号写明「为什么它必须进这次提交」；「本片自检」必须提到 build；另写 `- 越界：…` / `- 夹带：…`。清单缺失且属旧布局项目时写 `- 改动清单：不可用（<为什么>）`。
- **`## 失败样例验证`**：负向样例与预期失败的结果。
- **`## 必要检查`**：按五槽位写 `- [x] build：PASS（…）` / `- [x] test-log：…` / `- [x] lint：…`；多仓写 `build@server：…`。规则（基线允许带既有失败：结果数照日志写成 `N passed, M failed`，不能写成全绿，也不能把失败项漏掉）：
  - 写 PASS ⇒ 同目录有对应日志文件且来源戳 exit 0、sha 对得上（build 还要求相对基线**新增告警 0**；lint 写「不新增：N 条」时相对 `lint-baseline.txt` **新增 0 条**）；
  - 写「未配置：<理由>」⇒ 理由去空白后实质字符 ≥6；存在 `Package.swift` / `*.xcodeproj` / `go.mod` 等构建描述文件时说未配置被拒。
- **`## 回归裁决`**：`replay_gate.py baseline_tests.txt current_tests.txt --require-green` 的结果（现有通过项零回归且无新增失败；基线既有失败仍在不算回归但须如实写出失败数，删/改名/skip 既有失败会被否决）。
- **`## 残余风险`**：所有 BLOCKED 涉及的 RS / CT 必须逐条点名。残余风险与 `review.md` 的 P2 是**交付后演进的候选**
  （`loopctl.py evolve --from <产物>:<锚点>`，口径见 `crosscut/methodology.md`「持续演进」）：写清现象、影响与复看条件/锚点，不只写「风险可控」。
- **`traceability.md` 的 `## L4 实现证据`**：由 Verifier 按 `evidence.md` 逐条回填 `| EV-xx | <AC-xx> | 结果 | 强度 | 说明 |`（每 AC/REG 一行、结果与强度逐字一致、不留空）。`rollup_coverage.py` 的完成度反推与「兑现缺口」全靠这张表；空着时会报 `证据=0、兑现缺口=全部 AC`。

## 界面与交互验收（D-VISUAL / D-INTERACTION / 全链路）

> 原名「人工走查」。人工走查只是其中一种方式；工具、驱动、产物形态、命名与存放位置由项目决定（写进 `AGENTS.md` 或设计约定），本 skill 只要求判据。

- **判据**：证据必须能被独立复核，且看得出验收项对应的状态；实现者自看未留证据记 `self`（权重 0）。形态随项目：人工走查的截图/录屏/日志、UI/端到端自动化测试报告、DOM/样式/可访问性断言输出、快照比对结果等均可。对输入、采集、提交、持久化类交互，界面状态变化（按钮切换、文案、动画）不等于底层副作用发生，证据要能证明真实副作用（落库 / 落盘、外部请求、采集产物、可查询的后端状态），不能只截界面状态。
- **覆盖**：按交付面取全——单端覆盖该端、多端逐端覆盖、全链路按 E2E 流程逐环覆盖（入口 → 操作 → 处理 → 返回/落库 → 重启后仍在）；状态至少考虑默认/空、加载、成功、错误/异常（按适用），只验 Happy Path 不算覆盖；跨重启/断网/权限切换要再验。建议用一张矩阵逐行给出步骤、预期（引 AC）、证据与结论。
- **留证**：`evidence.md` 对应 RS 的证据列写清产物路径或引用；不要自造 `.trustee/` 子目录（会被判散落文件）；产物进 git 时按改动边界登记。
- **辅助回读（如 OCR）只是可选辅助**：帮找错字/截断/未渲染，看不到几何/动效/读屏且有误识；项目要用按外部能力登记取用，不单独作门禁、不替代独立审查。完整操作法见 `references/VERIFY/verify.md`「界面与交互验收」。

## review.md（全新上下文，输入 = `raw.md` + `spec.md` + `gwt.md` + `constraints.md` + diff + `review-input.md`）

必需小节：`审查输入` / `需求侧发现` / `发现` / `通用质量维度` / `缺陷类型覆盖` / `外部输入` / `处置` / `裁决`。

- **审查输入**：必须含 `raw.md` 与 `review-input.md`，逐项处置 `review-input.md` 里标 ⚠ 的项；写明看了什么、没看什么（作者推理 / evidence 自评 / 上轮 review 结论）；写一行 `- 输入指纹：<review-input.md 的 sha256 前 16 位>`（缺了或过期时 `check_review` 会打印当前值）——返工后 `review-input.md` 重算，旧 review 的指纹对不上即被拒，必须重审。
- **发现**：每条发现落到 `文件:行`；`P0` / `P1` 必须写 `- 级别依据：…`（P0 另须写 `- 不可逆步骤：…` 指到不可逆那一步；P1 指到 RS/AC/BR 编号或一个阈值；指不到降 P2）。P3 不单列。
- **通用质量维度**（表 `| 维度 | 结论 | 依据 |`，八行逐项表态，不得缺行）：
  并发与时序 / 资源生命周期 / 错误处理 / 数据与状态边界 / 安全 / 性能 / 可维护性 / 测试有效性。
  结论四选一：`OK(tool: <命令或测试名>)`（必须出现在本轮 `build.txt` / `current_tests.txt` 里）/ `OK(code: 文件:行)` / `见 Pn-m`（必须指向存在的发现）/ `N/A：理由`（必须给理由）。八个维度全 OK 且零发现时，至少一条 `tool`。可维护性按方法论「软件工程判据」看：复用与删除、边界显式（无绕开直连）、改动局部化、失败面可观察。测试有效性同时看有没有改弱受保护契约（测试与期望、测试发现规则、验证命令、CI 配置、边界/lint 规则文件）。
- **缺陷类型覆盖**（表 `| 类型 | 本次核查点 | 结论 |`，八类逐行）：赋值与初始化 / 检查与条件 / 接口 / 时序与串行化 / 算法与数据结构 / 功能 / 构建·打包·合并 / 文档。每类结论三选一：`覆盖：<核查点>` / `N/A：<理由>` / `见 Pn-m`；6 类以上 N/A 只提醒。
- **需求侧发现**：回答「spec 少写了什么」；写 0 条也必须给理由。
- **交付前 pre-mortem**（`review.md` 的 `## 交付前 pre-mortem` 节）：问一次「如果这次交付失败了，最可能怎么失败？」——答案落到一条 P0/P1 发现，
  或写明哪条现有证据/契约能抓住它（抓不住就记进残余风险）。
- **处置**：每条发现（P0 / P1 / P2）逐条 `已改` / `不修：<理由>` / `关掉：<理由>`；P0/P1 只能已改或关掉；**裁决**：APPROVED / 不通过，与发现一致（有未处置 P0/P1 不得 APPROVED，P2 不抬裁决）。

## convergence.md

- 三视角的 `## 理解视角比对` 不在本文件：它在 SPEC 的 `perspective-merge.md`，由 `perspective_merge`（`check_convergence.py perspective-merge.md --part merge`）在 SPEC 门禁裁决。
- **回写记录 / Loop 轮次 / 收敛签字**：由主 Agent（loop 持有者）在记 `gate VERIFY` 之前填——它不是任何单个子代理角色的产物，别等子代理替它填；头部的 `- 独立性：` 按 loop 持有者上下文照实声明。
- **回写记录（append-only）**：`| 轮次 | 回写层 | 变更 ID | 原因 | 影响面（失效的 RS/AC/EV） | 有信息增量 |`。
- **Loop 轮次**：`| 轮次 | 新增GWT | 改设计 | 新发现P0P1 | 消解分叉 | 新增auto证据 | 有信息增量 |`——五个计数列缺一即拒；写 `yes`/`no` 必须与计数合计一致（全 0 写 yes、合计 >0 写 no 都拒）。
- **收敛签字**：三行签字都勾。

## backcheck.md（只看 `raw.md` + 能跑的交付物，本人**不打开 spec.md**）

> 「假设核对」要核 spec 里 `状态=assumed` 的枝干，而回看者又不许读 spec：由主 Agent 先把枝干清单（`BR-xx` + 原假设一句）抄给回看者当输入——给的是待核的假设，不是解释；回看者拿它去碰真实世界，不因此获得读 spec 的许可。

- 每条 `## RQ-01 — …` 一节，五栏必填：`- 原文锚点：`（`raw.md` 里逐字存在的片段，≥6 字）/ `- 现在成立吗：`（成立 | 部分 | 不成立）/ `- 验证方式：`（命令或真实文件:行）/ `- 缺口：`（无 | 具体行为）/ `- 回写：`（无 | `RS-xx@N` / `RQ-xx` / change-log 第 N 条）。有缺口就必须给回写落点。
- **`## 流程回放`**：一行对应一条 `TF-xx`（与 `spec.md`「Task Flow」同编号），起点/中段/终点/中断逐步给落点（文件:行、命令或证据路径）；断在某步就写断点，且「回看结论」的「新增需求」不能是「无」。
- **`## 假设核对`**：逐条 BR 假设给核对结论与依据。
- **`## 回看结论`**：`目标复核：`（`成立 / 部分成立 / 不成立 — <证据锚点>`，对照 charter 的 goal 回答「最初要的那个结果现在成立吗」；非「成立」必须再写 `处理：回写 <位置>` 或 `处理：升级 <问题>`）/ `新增需求：…` / `未承接：…`（原文里说了但没人承接的句子）。

## 三重闭合（任一失败不放行）

```
需求闭合：覆盖缺口=0 且 兑现缺口=0
行为闭合：review.md 无未处置的 P0/P1/P2 且 无 self 证据
现状闭合：check_reality 通过 且 check_survey 通过 且 verify_evidence 通过 且 回归缺口=0 且 每个 REG 有 auto/review 证据
          且 改动后全量测试结果与基线快照一致（无新增 FAIL；基线既有失败保持原样并如实登记）
批准闸门：replay_gate.py 退出码 0（受保护行为零回归且无新增失败；基线既有失败仍在不算回归，但不得写成全绿）—— 回写沉淀为长期规则的必要前提
```

证据强度：自动化测试 `auto`（1.0）、人工观察/走查 `manual`（0.8，须留可复核产物）、独立审查 `review`（0.7）、AI 自报 `self`（0）；达标线 0.7（见 `crosscut/layered-traceability.md`「证据强度」）。REG 只接受 `auto` / `review`。

## 常见被拒 → 修法

| 报错 / 缺口 | 修法 |
|---|---|
| 缺必需小节 / 小节为空或占位 | 按上面骨架补写；小标题按二级标题写 |
| `evidence` 某 RS 无证据 / 结果非法 | 给每条 RS 填非占位证据与四值结果；验不了按 BLOCKED 四条写 |
| 改动边界与 `changed.txt` 对不上 | 按 `changed.txt` 补/删边界行；越界与夹带如实写进对应行 |
| Contract Edge 结论盖过未通过一侧 | 任一侧 FAIL/BLOCKED 就改结论并登记残余风险 |
| 必要检查声明缺来源戳 | 用 `--run-checks` 真跑；或按槽位补 `--test-log` |
| 通用质量维度缺行 / N/A 无理由 / 全 OK 零发现却无 tool | 补齐八行；给 N/A 写清为什么；加一条真跑过的 `OK(tool: …)` |
| 缺陷类型缺类 / 结论留空 | 补齐八类并逐类表态 |
| 发现落不到行 / P0P1 无级别依据 | 每条补 `文件:行`；P0/P1 写可被反驳的依据，否则降 P2 |
| 改弱受保护契约（删 / 跳用例、放宽规则、改验证命令、缩发现范围） | 停下问人并留痕；改动边界与 `review.md` 逐项交代 |
| `review-input.md` 的 ⚠ 项未处置 | 「外部输入」逐项交代：为什么不是问题，或开一条发现 |
| 收敛轮次计数缺列 / 有信息增量与计数矛盾 | 五列填齐；全 0 写 no，>0 写 yes |
| 回看缺原文锚点 / 有缺口无回写 | 逐字抄 `raw.md` 片段（≥6 字）；缺口指向具体回写位置 |

## 按需再读（触发才读）

- `references/VERIFY/verify.md`：角色隔离的理由、严重度分级依据、证据强度、审查与回看的判据全文、flaky 纪律、连败触顶；
- `references/VERIFY/rework-routing.md`：发现问题后回哪个阶段 / 槽位；
- `references/VERIFY/understanding-fidelity.md`、`references/control/metrics.md`：理解保真与度量口径。

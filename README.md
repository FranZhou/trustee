# trustee

**把整件事交给 AI，前提是它能交账。**

![selftest](https://img.shields.io/badge/gates-493%20checks-brightgreen) ![deps](https://img.shields.io/badge/deps-python%20stdlib%20only-blue) ![platform](https://img.shields.io/badge/platform-any-lightgrey) ![version](https://img.shields.io/badge/version-2.0.0-blue)

`trustee` 是给 AI 编码代理用的**开发方法论 skill**：规定需求如何逐层下沉、每层凭什么算完成、谁来裁决。它不规定模型怎么写代码，只规定**把整件事交出去时，双方各欠对方什么**。

两个判断决定了全部设计：

1. **AI 说「做完了」是陈述，不是证据。** 只有能被机器回译、重放、反证的东西才算数。
2. **AI 现场要自己发明的东西越多，幻觉越多。** 五层工件不是为了分得细，而是每层交出去之前，下游需要自己拍板的事必须为零。

## 方法论驱动，无人值守交付

**一句话**：以方法论作为 AI 执行的依据，而不是让脚本规则充当目标，使 AI 在不依赖人工干预的情况下，把一整件事做准、做完，并给出可核验的证据。

1. **方法论指导，而不是结论反推。**
   先由方法论回答「这件事应该得到什么、为什么、怎么判断做对了」，AI 再据此推导并产出每一层工件。门禁、词表和阈值是证据与近似检查，不是目标函数；不得为了通过检查而凑关键词、删步骤、改数字或写占位符。

2. **精准：每一步都能被推导和核验。**
   从原话到需求、规格、设计、实现、验证，每一步都要有明确的输入、判断依据、可观察的判据与残余风险登记。关键决策要能说清「依据什么选的、为什么不选另一个、错了在哪里会暴露」；失败时给出真实失败面与下一步，而不是一份看起来完成的产物。

3. **无人干预下的完整闭环。**
   AI 自主完成探查现状、澄清歧义、设计方案、实现、运行验证、依据证据修正、处理分叉直到收敛并交付。只有真正越界的情况才升级给人：授权红线、不可逆操作、方法论无法消除且影响方向的需求歧义。其余由 AI 自行决策、留痕并承担结果，不把本可自行解决的问题退回给人。

衡量标准不是「检查全绿」，而是 AI 能否在无人值守的条件下，沿着方法论把一件事做成、做对、交出令人信服的证据。

**成功标准**：

- 从一句需求出发，AI 能在无人值守下走完从理解到交付的全过程；
- 过程可追溯、关键决策可解释、验证结果可复现；
- 不为了过检查扭曲产物；做不到时给出明确的停点与原因，能干净地说「做不了」；
- 人不再需要逐步纠偏，只在授权边界与方向性歧义上出现。

方法论全文（AI 每个阶段开工前必读）见 `references/crosscut/methodology.md`。更底层的十条不可动摇的原则收在 `SKILL.md`，这里只摘要四条：规格是唯一事实来源且可验证、写的人与验的人分离、完成度的分母来自原文句子与旅程，不由自己写、loop 不得用自己的输出当验证基准。门禁与模板里的数字、词表是这些约束的近似检查，不是目标函数。

## 安装

零第三方依赖，只要 Python ≥ 3.8。

```bash
git clone https://github.com/FranZhou/trustee.git && cd trustee
./install.sh --claude      # 也可 --codex / --workbuddy / --target DIR
export TRUSTEE="$(./install.sh --where)"
```

安装器只在本机**唯一命中**某个客户端时自动采用，零个或多个都停下来要你点名——装到没人扫描的目录等于没装。加 `--with-agents --agents-dir <你的项目>` 会往 `AGENTS.md` 写一段入口，命中率最高。

### 一句话启动

一句话包含四个成分：**原文路径 + 范围 + 验收口径 + 禁区**。

```
把 docs/requirements/renewal.md 按 trustee 跑完，只动 Billing 模块，
验收看 pytest -q，别碰发票流程。
```

展开成命令时只给原文与验收，条件表由脚本生成：

```bash
python3 "$TRUSTEE/scripts/control/kickoff.py" --from docs/requirements/renewal.md \
  --goal "付费用户在宽限期内续费后能拿回完整 30 天" \
  --not-do "不动发票流程" \
  --accept "pytest -q 全绿，且新到期日 = 原到期日 + 30 天"
# → .trustee/L0/CHARTER/{intake,raw}.md + .trustee/crosscut/CHARTER/charter.md + .trustee/state.json + .trustee/README.md
```

必答只有四项，恰好是代码库里读不出来的：**原文、目标、不做清单、验收口径**。范围边界、约束、已知现状、授权红线由 SURVEY 勘察补——能搜出来的不问人。缺项时 `kickoff.py` exit 1，不往下走：`--from` 会先落一份空条件表，补齐参数重跑即覆盖；`kickoff.py intake.md` 则一个文件都不写。

> 加载不是命令，是检索：没命中不会报错，只会悄悄退化成一次普通编码任务——没有门禁，也没有证据。显式说「按 trustee 跑」命中率最高；进入协议后 AI 第一句会自报当前阶段，没自报就是没命中。

## 它解决什么

三件事最容易失效，对应三个机制：需求在传递中衰减（五层工件，每层消灭一类不确定性）、写与验是同一角色（门禁是脚本而非自述）、返工混成一锅（归桶回流，连败到上限停下问人）。

```
L0 原文条款   CL   原文切成句，每句一个去向    ← 分母在这里（脚本切句，AI 只填去向）
L0 干系人需求 RQ   谁要什么、为什么          ← 只读锚（意图）
L1 需求规格   RS   解释需求 + 边界 + 枝干     ← 可验证，不写方案
L2 实施设计   DS   怎么拆、接口、改动边界      ← 不留"待定"
L3 验收契约   AC   怎么证明做对了 + 失败样例   ← 不写"功能正常"
L4 实现证据   EV   代码 + 测试 + 可复核记录    ← 不能改判据迁就实现
```

第二只读锚是代码现状（AS-IS）：SURVEY 勘察基线、影响半径、回归不变式 REG。

每根枝干落笔就要带**来源 + 可逆性**：有原文或现状锚点的直接做；两处都指不到但可回滚的，AI 定默认值继续跑；只有无锚且不可逆的（迁移、对外契约、删数据、计费）才停下问人。幻觉与真实发现在文本上完全同形，所以判别只能前置到落笔那一刻。

## 找不到人怎么办

判据不是「AI 有多不确定」，而是**改错了收不收得回来**。

| | 可回滚 | 不可回滚 |
|---|---|---|
| 处置 | AI 定默认值直接做，登记一次否决窗口 | `BLOCKED`，停下等人 |
| 典型 | 排序口径、空值归类、字段命名、错误码 | 数据迁移、对外契约、删数据、计费、法务口径 |
| 结果 | 超时自动采纳，交付时逐条列给你 | 不给答复就不动 |

```bash
python3 "$TRUSTEE/scripts/control/loopctl.py" escalate "空 groupIds 怎么归类" --reversible \
  --option "A|视为公共数据" --option "B|视为无权访问"
# → [PENDING] 不阻塞，按 A 继续；窗口内可用 veto Q-01 --choose B 推翻
```

`--reversible` / `--one-way` 必填，没有默认路径：可逆的当不可逆问，人会被打断到不再看；不可逆的当可逆自己定，就没人批准过。推翻默认值会回到提出它的那一层，并清掉该层及之后的门禁——默认值已被下游用过，旧绿灯不能为新版本背书。

会被打断的只有四类：**不可逆取舍、意图冲突、连败超限、越授权红线**。没有第五类。

## 阶段与门禁

模板在 `assets/`（13 个），填好的完整样例在 `selftest/cases/golden/`。

| 阶段 | 产出 | `gate <阶段> pass` 实际执行的裁决 |
|---|---|---|
| **CHARTER** | `charter.md` + `raw.md` + `commands.md`（命令契约）+ `sources.md`（外部能力清点与取用记录；没有可用能力也要显式写一行） | `check_l0_anchor`（原文指纹）+ `toolchain-probe.py`（五槽位各实测一遍；`test` 是硬门槛）+ `check_sources.py`（能力登记、取用落点、冲突裁决） |
| **SPEC** | `spec.md`（链路分片 SL（端/仓库列标端仓：单仓 `.`，多仓 `端 @ 仓路径`） + 契约边 CT + 端到端验收 E2E + 用户旅程 J + 主路径 F + 起始状态 S + 枝干清单 BR + 交互闭环表）+ `traceability.md`（含原文条款账本，别端条款同样承接成 RQ） | `check_l0_anchor`（原文指纹）+ `check_spec.py`（链路三表 + RS 归属 + 端到端覆盖）+ `check_granularity.py` + `check_l0.py`（条款覆盖 = 0） |
| **SURVEY** | `reality-audit.md`（基线 + C-xx + 影响半径 + REG） | `check_reality.py` + `verify_evidence.py`（要基线日志） |
| **DESIGN** | `workorders.md`（每个 DS 带一张**新增符号表**：调用方数 / 不做的话谁会疼）+ `gwt.md` | 两份各跑 `check_units.py` + `check_granularity.py`，缺一份 `enter` 即拒；走完时打一行「新增对外符号 N 个，其中只有 1 个调用方的 M 个」 |
| **IMPLEMENT** | 代码 + 测试（**逐片**记进 `evidence.md` 的改动边界表）+ 出口现算 `changed.txt`（`git` 改动清单） | 失败测试先行 + 每片 build/test 全绿 + 改动范围内 + `replay_gate.py` |
| **VERIFY** | `evidence.md`（改动边界=逐片表，**工程/锁文件与生成物单列**，与 `changed.txt` 双向对账；生不出清单须声明「不可用 + 为什么」）+ `review.md`（含需求侧发现；质量维度每条标 `OK(tool:)`/`OK(code:)`）+ `convergence.md` + `backcheck.md` | `check_evidence.py` + `check_review.py` + `check_convergence.py`（信息增量与五项计数对账）+ `check_backcheck.py`（拿原文回看交付物）+ `rollup_coverage.py` + `replay_gate.py` |

`gate pass` **自己执行**右列的脚本，任一 `exit≠0` 就拒绝登记——它不是「AI 说跑过了」的登记处。设计单元不单独建 `tasks.md`：任务切片就是设计单元本身（`DS-xx`，超 200 行只警告），`workorders.md` 末尾的「实施顺序」给出会话分组。

产物全在你的项目内，只有这一个目录（各阶段文件即上表「产出」列；IMPLEMENT 只写代码，不落工件）。本 skill 不改你的 `.gitignore`——`.trustee/` 进不进版本库由你决定：

```
.trustee/
  state.json     # 流程状态（只经 loopctl 改，手改会被封印校验发现）
  README.md      # 给人看：现在在哪、哪些决定在等你、目录里每份文件谁读、什么意思（随状态重写）
  feedback.md    # 执行建议：改 loop 本身，不改交付物（append-only，不进门禁）
  L0/CHARTER/    # 原文与变更账本        L0/VERIFY/     # 交付前回看原文
  L1/SPEC/       # 规格、追溯、需求清单
  AS-IS/SURVEY/  # 现状审计与基线日志    AS-IS/VERIFY/  # 当前测试日志
  L2/DESIGN/     # 实施设计              L3/DESIGN/     # 验收契约
  L4/VERIFY/     # 证据、审查、收敛
  crosscut/CHARTER/  # 章程、约束、命令契约
  archive/       # 上一轮整套产物
```

**目录是「层 / 阶段」两级**：层回答「出了问题回哪一层改」，阶段回答「谁产出的」。同一个阶段会出现在多个层，且产物不同——`VERIFY` 在 L4 产证据、在 L0 记欠账、在 AS-IS 留测试日志。

`README.md` 第四节就是**这个目录的说明书**：一张表，每行写清一份文件**谁读**（人 / 机器 / AI）、**哪一层**、**哪个阶段产出**、**现在有没有**、**一句话它到底在讲什么**——还没产出的工件也占一行（「现在」空着），免得后面每多一份文件都是一次意外。`status` 另行报出「不属于本轮的文件」，旧归档、临时备份混进来时你能看出哪些不算数。

**本轮产物只写 `.trustee/`，零例外。** `AGENTS.md` 是你自己的文件：本 skill 只在 `install.sh --with-agents` 被显式要求时写一段入口标记（`--uninstall` 可撤销），那是安装钩子，不是产物。

**但「只写一个家」不等于「只读一个家」**——命令契约有两种生命周期：`PROJECT` 级在 `AGENTS.md` 的命令契约段（跨会话、跨工具，项目自己维护，本 skill 只读不写），`RUN` 级在 `.trustee/crosscut/CHARTER/commands.md`（本次开发的取值）。读取逐槽位合并，`RUN` 优先。`RUN` 覆盖了 `PROJECT` 的槽位必须在「与 PROJECT 的偏离」表里登记，否则 CHARTER 不放行。

不想走一句话入口，也可以直接驱动状态机：

```bash
python3 "$TRUSTEE/scripts/control/loopctl.py" init membership-renewal   # 在项目根执行
python3 "$TRUSTEE/scripts/control/loopctl.py" next                      # 新会话第一句：我该做什么
python3 "$TRUSTEE/scripts/control/loopctl.py" gate SPEC pass --artifact spec.md
python3 "$TRUSTEE/scripts/control/loopctl.py" enter SURVEY              # 门禁过了才准推进
```

`next` 永远告诉你下一步该跑什么、落笔前该先读哪几份，或卡在哪。状态外置在 `state.json`，换会话不必复述历史。

### 命令从哪来

命令靠实测，不靠猜平台名——同一个语言在不同项目里，参数、scheme、设备名都可能不一样：

```bash
1. 问用户三件事：怎么构建 / 测试怎么跑 / 结果怎么看到逐条用例
2. 不答就读 package.json·pyproject.toml·go.mod·Cargo.toml·pom.xml·*.xcodeproj 试出来
3. 写进 .trustee/crosscut/CHARTER/commands.md 的五槽位（build / test / test-log / lint / coverage）
4. toolchain-probe.py --root . --write   # 契约不存在时建待填模板；填完再 --root . 实测一遍（--write 不代替实测）
```

`test-log` 可留空，退回 `test` 槽位。`replay_gate.py` 认九种日志格式，认不出时明确报错，不静默放行。

## 验证

门禁自己也要有回归测试，否则误报和漏报都不会被发现：

```bash
python3 "$TRUSTEE/scripts/dev/selftest.py"
python3 "$TRUSTEE/scripts/meta/check_release.py" --root "$TRUSTEE"   # 发布前：版本与数字跨文件一致
```

```
CASE              CHECK                        WANT  RESULT
golden            check_spec.py spec.md        0     PASS(放行)
gate-formats      replay_gate.py ...           1     PASS(拦截)
--------------------------------------------------------------
493 checks, 0 unexpected
```

正向必须放行、负向必须拦截，**误报与漏报都算失败**。会写文件的用例在临时副本里跑，重复执行结果一致。

## 资料怎么找

`references/` 的目录名就是**层号**：

```
L0/ L1/ L2/ L3/ L4/     单层方法：这一层的产物怎么写才对
AS-IS/                  代码现状——与 L0 并列的第二只读锚
crosscut/               跨层规则：管 L1–L3、判全链下沉，塞进任何单层都错
control/                跑流程：状态机、loop、度量，服务的是机器不是某一层
meta/                   维护方法：改本 skill 的人才读
```

后三桶不是"分层失败的残渣"：一篇 `crosscut/layer-model.md` 同时管 L1–L3，硬标层号才会出现"半张表分不出层"的假象。判据只有一条——**这篇文档教人写某一层的产物吗？**是就进那一层，不是就进三个桶之一。

层与阶段是两件事：**一个阶段产两层工件**（`DESIGN` 出 L2 的 `workorders.md` 与 L3 的 `gwt.md`），所以 `.trustee/` 按 `层/阶段/` 两级建目录（同一阶段跨层时产物不同），`references/` 按层建目录，两者的对应关系由表 A 一行一行给出来。

四种问法，四条路径：

| 我在想什么 | 打开 |
|---|---|
| 这个阶段读什么、写什么、抄哪份模板、落在哪 | `references/DOC-MAP.md` 表 A |
| 某个跨阶段规则什么时候该读 | `DOC-MAP.md` 表 B（按触发条件挑，不要通读） |
| **每个文档 / 脚本 / 模板属于哪一层** | `DOC-MAP.md` 表 C（一次登记一行，按层排） |
| 某份工件属于哪层、谁读、归哪个门禁 | `references/ARTIFACT-MAP.md` |

三张表同源于 `scripts/paths.py`，`check_release.py` 逐行比对，并核对目录里没有未登记的文件、没有躺错层的文件。所以「新写了一篇没人读得到」和「表里写 L1、文件躺在 crosscut」都会被抓住。

## 仓库结构

```
SKILL.md                  # 技能入口（何时用、原则、状态机、去哪找文档）
install.sh                # 安装程序（探测客户端与解释器 / 自检后原子替换）
references/               # 方法论正文，按层分目录
  DOC-MAP.md              # 三张表：阶段读什么 / 跨阶段读什么 / 每个文件属于哪层
  ARTIFACT-MAP.md         # 工件索引：读者 → 层 → 阶段 → 门禁
  L0/ L1/ L2/ L3/ L4/     # 单层方法，目录名 = 工件层号
  AS-IS/                  # 代码现状（第二只读锚）
  crosscut/ control/ meta/  # 跨层规则 / 跑流程 / 维护方法
assets/                   # 13 个可复制模板（按 L0–L4 / AS-IS 分目录）+ vale/ 词表规则
scripts/                  # 23 个脚本（含仓库根的 install.sh）：根只放 paths.py 与 cli.py
  L0/ L1/ L2/ L4/         # 每层门禁；L3 没有独立脚本，验收契约由 check_units 兼判
  AS-IS/ crosscut/        # 现状核验 / 层间粒度判定
  control/                # 启动器、状态机、AGENTS 注入
  dev/ meta/              # 自检与测试执行器 / skill 自身的发布自检
selftest/                 # 门禁自身的回归矩阵（136 个用例集 / 493 条检查）
```

## 贡献

改动走仓库自己的门禁：先改规格，再改脚本，最后跑 `selftest.py` 与 `check_release.py`。

四份文档分工不重叠：`README.md` 讲它是什么、怎么用；`SKILL.md` 讲执行协议与原则；
`references/` 是规格正文；`CHANGELOG.md` 只写给**从旧版本升上来的人**——为什么改、
要动什么、怎么确认改对了。设计推导属于 `references/`，写两处必然有一处不同步。

## License

MIT

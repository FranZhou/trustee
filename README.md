# trustee · 托付

**把整件事托付给 AI，前提是它能交账。**

![selftest](https://img.shields.io/badge/gates-241%20checks-brightgreen) ![deps](https://img.shields.io/badge/deps-python%20stdlib%20only-blue) ![platform](https://img.shields.io/badge/platform-any-lightgrey) ![version](https://img.shields.io/badge/version-1.12.0-blue)

`trustee` 是给 AI 编码代理用的**开发方法论 skill**：它规定"需求如何逐层下沉、每层凭什么算完成、谁来裁决"。

不教模型写代码，也不管你的文档长什么样；它规定的是**把整件事交出去时，双方各欠对方什么**。

---

## 30 秒上手

**第一步，装。** 零第三方依赖，只要 Python ≥ 3.8。

```bash
git clone https://github.com/FranZhou/trustee.git
cd trustee
# 选一个你实际在用的：--claude / --codex / --workbuddy
./install.sh --claude --with-agents --agents-dir /path/to/your-project
```

**技能装在哪，取决于你用哪个客户端**——这个目录不是我们能定的。装到没人扫描的地方等于没装，而且看不出来：文件齐了、自检也过了，只是没有客户端认识它。所以安装器不猜：只说 `./install.sh` 时，它探测本机实际装了的客户端，**唯一命中才自动采用，零个或多个都会停下来要你点名**。

```bash
./install.sh --claude       # ~/.claude/skills/trustee
./install.sh --codex        # ~/.codex/skills/trustee
./install.sh --workbuddy    # ~/.workbuddy/skills/trustee
./install.sh --target DIR   # 任何客户端，任何目录
```

装完把技能根记进 `TRUSTEE`，后面所有命令都用它（不必手抄，安装器会打印，也可以直接问它）：

```bash
export TRUSTEE="$(./install.sh --where)"   # 在克隆目录里执行
```

`--with-agents` 往你项目的 `AGENTS.md` 写一段入口，**建议加上**：它不依赖语义检索，是命中率最高的那条路（原因见下）。

**第二步，在你的项目里说一句话。**

```
把 docs/requirements/renewal.md 按 trustee 跑完，只动 Billing 模块，
验收看 pytest -q，别碰发票流程。
```

**启动方式**：`/trustee <需求>`（显式 slash）或「按 trustee 跑 ...」（自然语言）或 `kickoff.py --from ...`（脚本最短入口）。运行中追加的话先按语义分流：需求变化 → `amend`；约束变化 → `constrain`；项目规范 → `rule`；执行建议 → `advice`。不靠关键词硬匹配。

**第三步，看它回给你的第一节。** AI 会先跑启动器，然后把「我读到了什么」摊在你面前——扫十秒，理解错了当场纠正，比三天后返工便宜十倍。

```bash
# AI 实际执行的就是这一条（最短入口：只给原文，条件表由脚本生成）
python3 "$TRUSTEE/scripts/kickoff.py" --from docs/requirements/renewal.md \
  --goal "付费用户在宽限期内续费后能拿回完整 30 天" \
  --not-do "不动发票流程" \
  --accept "pytest -q 全绿，且新到期日 = 原到期日 + 30 天"
# → .trustee/CHARTER/{charter.md,raw.md} + .trustee/state.json + .trustee/README.md
```

> 上面这句是示例，`pytest -q` 换成你项目的 test 命令即可。命令不必人肉写——`toolchain-probe.py` 会从代码库里测出来（见「命令从哪来」）。
>
> 手工接管时也用它：`python3 "$TRUSTEE/scripts/loopctl.py" next` 永远告诉你下一步该做什么。

### 「一句话」有个前提：skill 得先被加载

加载不是命令，是检索——客户端把每个 skill 的 name 与 description 给模型看，由模型判断这次任务要不要用它。**没命中时它不会报错，只会悄悄变成一次普通编码任务**：照样改代码，但没有门禁、没有证据、没有交账。这比直接失败更危险，因为它看起来在工作。

三条路，任一条都能走通：

| 路 | 怎么做 | 可靠性 |
|---|---|---|
| 常驻契约 | 装的时候带 `--with-agents --agents-dir <你的项目>` | **最高**：`AGENTS.md` 每次会话都被读到，不靠检索 |
| 显式点名 | 说 `按 trustee 跑` / `交给 trustee` / `照 trustee 来` | 高：直接命中 name |
| 场景命中 | 说「按 docs/req.md 把这个功能做完，验收看 pytest」 | 中：description ≤ 500 字符，装不下所有说法 |

前两条都失效时，用这句**确定有效**的话——它给的是文件路径，不是概念名：

```
读 <技能根>/SKILL.md，按其中「一句话启动」执行：
需求文档 docs/req.md，只动 Billing，验收 pytest -q，别碰发票。
```

`<技能根>` 填实际路径（`./install.sh --where` 会告诉你）：Claude Code 是 `~/.claude/skills/trustee`，Codex 是 `~/.codex/skills/trustee`，WorkBuddy 是 `~/.workbuddy/skills/trustee`，`--target` 装的就是你给的那个目录。

反过来也要能识别：**AI 进入了协议，第一句会自报当前阶段**。如果它直接开始改代码、没提 trustee，就是没命中。

---

## 一句话启动

一句话包含四个成分：**原文路径 + 范围 + 验收口径 + 禁区**。缺哪个脚本问哪个，不自己编。

真正必答的只有四项，恰好是代码库里读不出来的东西：

| 必答项 | 代码里读得出来吗 | 不填的后果 |
|---|---|---|
| 需求原文 | ✗ 意图不在代码里 | 只剩转述，转述即改写，L0 锚点第一步就偏 |
| 目标 | ✗ | 目标决定"不做什么"；写不出目标，范围必然蔓延 |
| 不做清单 | ✗ | 不写等于范围无限 |
| 验收口径 | ✗ 判据是人的判断 | L3 退化成"功能正常"这种自我评价 |

其余四项（范围边界 / 约束 / 已知现状 / 授权红线）有保守默认值，由 SURVEY 勘察补——**能搜出来的不问人**。

两种跑法，代价不同：

| 输入 | 你要做的 | 结果 |
|---|---|---|
| 只给原文 `--from` | 补 `--goal` / `--not-do` / `--accept` 三个参数 | 一次跑通 |
| 只写 `intake.md` | 自己按模板填八段 | 标题写错会被判成"缺必答项"，不推荐 |

缺项时 **exit 1**：不生成 charter / state / 报告，只列"缺什么、为什么必答、其余项默认是什么"。齐备时才落盘。

报告第三节会写明它什么时候打断你——只有四类：**意图冲突、业务取舍、连败超限、越授权红线**。没有第五类；"我想跟你确认一下"不是升级理由。

协议全文、断点续跑、三种跑不动的情况：`references/one-shot.md`。

---

## 它解决什么

三个结构性问题，都不是"模型不够聪明"造成的：

| 问题 | 表现 | 根因 |
|---|---|---|
| **需求在传递中衰减** | 一句话需求 → spec → 代码，每一跳都在漏 | 没有一层为"下游不用再拍板"负责 |
| **写代码与验代码是同一角色** | AI 说"做完了"，一跑就错 | 自证式验证，没有外部锚点 |
| **返工混成一锅** | 同一类问题反复出现 | 打补丁而不归桶，错误没有沉淀 |

## 与 SDD（Spec Kit / Kiro）的差别

SDD 的 spec/plan 停在"人能做决策"的粒度。AI 拿到之后仍要自己发明接口签名、边界条件、失败行为、测试断言、回归边界——**发明量就是幻觉量**。

|  | SDD | trustee |
|---|---|---|
| 工件粒度 | spec / plan / tasks | 五层，逐层消解一类不确定性 |
| 状态 | 留在对话里，换会话即丢 | 外置到 `.trustee/state.json` |
| 门禁 | 人点确认 | 脚本裁决，pass 才准推进 |
| 完成判定 | 任务勾完 | 三重闭合：需求 + 行为 + 现状 |
| 证据可信度 | 自报 | 回译核对 + 变异存活 + 重放闸门 |

## 五层模型

```
L0 干系人需求 RQ   谁要什么、为什么          ← 只读锚（意图）
L1 需求规格   RS   解释需求 + 边界 + 约束     ← 可验证，不写方案
L2 实施设计   DS   怎么拆、接口、改动边界      ← 不留"待定"
L3 验收契约   AC   怎么证明做对了 + 失败样例   ← 不写"功能正常"
L4 实现证据   EV   代码 + 测试 + 可复核记录    ← 不能改判据迁就实现

另有第二只读锚：代码现状（AS-IS）。SURVEY 阶段勘察基线、影响半径、回归不变式 REG。
```

每层交出前必须能回答"下游还有几件事得自己拍板"，答案必须是**零**。

---

## 每个阶段产什么、用哪个模板、谁裁决

模板都在 `assets/`，共 13 个；填好的完整样例在 `selftest/cases/golden/`，可直接复制改造。

| 阶段 | 产出物 | 模板 | `gate <阶段> pass` 实际执行的裁决 |
|---|---|---|---|
| **CHARTER** | `AGENTS.md` + `charter.md` | `AGENTS.template.md`（charter 由 `kickoff.py` 生成） | `toolchain-probe.py`（实测 test 槽位，含 smoke test） |
| **SPEC** | `spec.md`（含枝干清单 BR）+ `traceability.md` + `convergence-spec.md` + H1 卡 | `spec` / `traceability` / `convergence` / `human-cards` | `check_spec.py`（含枝干来源与触发覆盖）+ `check_granularity.py` + `check_l0.py`（需 `--artifact spec.md`） |
| **SURVEY** | `reality-audit.md`（基线 + C-xx + 影响半径 + REG） | `reality-audit.template.md` | `check_reality.py` + `verify_evidence.py`（**必须** `--artifact` + `--test-log <基线日志>`） |
| **DESIGN** | `workorders.md` + `gwt.md` + `traceability.md` + H2 卡 | `workorder` / `gwt` / `traceability` / `human-cards` | 两份产物各跑 `check_units.py` + `check_granularity.py`，**缺一份 `enter` 即拒** |
| **IMPLEMENT** | 代码 + 测试 + `diff-audit.md` | 无固定模板（按 `references/stages/IMPLEMENT/implement.md`） | 失败测试先行 + build/test 全绿 + diff 在界内 + `replay_gate.py --require-green` |
| **VERIFY** | `evidence.md` + `review.md` + `convergence.md` + `backcheck.md` + H3 卡 | `evidence` / `review` / `convergence` / `backcheck` / `human-cards` | `check_evidence.py` + `check_convergence.py` + `check_backcheck.py`（拿原文回看交付物）+ `rollup_coverage.py` + `verify_evidence.py` + `replay_gate.py --require-green` |
| 横切 | `intake.md`（条件表） | `intake.template.md` | `kickoff.py`（缺必答项即拒绝） |
| 需求质量 | 30 条自检问句 | `requirements-checklist.template.md` | `check_granularity.py` |

`gate pass` 会**自己执行**上表右侧的脚本，任何一条 `exit≠0` 就拒绝登记——不是"AI 说它跑过了"的登记处。完整语义见 `references/loop-controller.md`。

设计单元不单独建 `tasks.md`：**任务切片就是设计单元本身**（`DS-xx`，≤200 行），`workorders.md` 末尾的「实施顺序」给出会话分组。多一层 ID 只会多一份对不上的账。

## 手动接管

不想用一句话入口时，直接驱动状态机。所有命令都在技能根下，与你的项目目录无关：

```bash
# 1. 初始化 loop 状态（在你的项目根执行）
python3 "$TRUSTEE/scripts/loopctl.py" init membership-renewal

# 2. 任何新会话的第一句：我该做什么
python3 "$TRUSTEE/scripts/loopctl.py" next

# 3. 按 next 的指引产出工件，跑门禁（门禁命令里已带真实脚本路径）
python3 "$TRUSTEE/scripts/check_spec.py" spec.md
python3 "$TRUSTEE/scripts/loopctl.py" gate SPEC pass --artifact spec.md

# 4. 门禁过了才推进
python3 "$TRUSTEE/scripts/loopctl.py" enter SURVEY
```

产物落盘在你的项目内，**只有这一个目录**：

```
.trustee/
  state.json              # 流程状态（只经 loopctl 改）
  README.md               # 给人看：现在在哪、读到了什么、何时打断你（随状态自动重写）
  CHARTER/                # intake.md（条件表）· raw.md（原文只读锚）· charter.md
                          # · change-log.md · constraints.md
  SPEC/                   # spec.md · traceability.md · requirements-checklist.md
  SURVEY/                 # reality-audit.md · baseline_tests.txt
  DESIGN/                 # workorders.md（L2 实施设计）· gwt.md（L3 验收契约）
  IMPLEMENT/              # diff-audit.md
  VERIFY/                 # evidence.md · review.md · convergence.md
```

项目根不会多出任何工件。**本 skill 不改你的 `.gitignore`**——`.trustee/` 进不进版本库
由你决定：要留在本地就自行加一行 `.trustee/`。旧布局（项目根平铺 / `.trustee/L0..L4/`）仍可读，
搬迁用 `python3 "$TRUSTEE/scripts/migrate_layout.py" --dry-run` 先看再执行。

## 验证

trustee 对自己的门禁也做回归测试——**一个永远放行的门禁，比没有门禁更危险**：

```bash
python3 "$TRUSTEE/scripts/selftest.py"
```

```
CASE                    CHECK                                    WANT  RESULT
gate-formats            replay_gate.py pytest_base.txt ...       1     PASS(拦截)
golden                  check_spec.py spec.md                    0     PASS(放行)
...
kickoff-from            kickoff.py --from req.md                 1     PASS(拦截)
contract-broken         toolchain-probe.py --root .               1     PASS(拦截)
neg-predated            rollup_coverage.py traceability.md       1     PASS(拦截)
------------------------------------------------------------------
241 checks, 0 unexpected
```

正向必须放行、负向必须拦截；**误报与漏报都算失败，不许"调低期望让它变绿"**。会写文件的用例（`kickoff*`）在临时副本里跑，所以重复执行结果一致。

发布前再跑一次身份自检（名字三处一致、README 章节齐全、版本号与自测计数徽章对齐）：

```bash
python3 "$TRUSTEE/scripts/check_release.py" --root "$TRUSTEE"
```

## 目录结构

```
SKILL.md                  # 技能入口（何时用、原则、状态机、脚本索引）
install.sh                # 安装程序（探测客户端与解释器 / 自检后原子替换）
references/               # 方法论正文，按需加载
  ARTIFACT-MAP.md         # 工件索引唯一权威：阶段 × 层 × 门禁（paths.py --write-artifact-map 生成）
  one-shot.md             # 一句话启动协议（先读这篇）
  naming-system.md        # 术语与职责的唯一权威
  command-contract.md     # 验收命令从哪来（五槽位）
  granularity-ladder.md   # 为什么分层、沉到多细、28 项必答
  loop-controller.md      # 状态外置与断点续跑
  harness-discipline.md   # 凭什么相信门禁的结论
  stages/                 # 6 个阶段目录：目录名 = loopctl 状态名 = .trustee/ 输出目录名
assets/                   # 13 个可复制模板 + Vale 中文规则集
scripts/                  # 22 个脚本：门禁 + 状态机 + 启动器 + 自检（纯标准库）
selftest/                 # 门禁自身的回归矩阵（57 个用例集 / 241 条检查）
```

目录命名只有一根轴：**阶段**。层号（L0–L4）不再出现在目录名里，它作为工件属性记在
`ARTIFACT-MAP.md`——因为 DESIGN 一个阶段产 L2+L3，CHARTER 横切，SURVEY 是与 L0 并列的
第二只读锚，层与阶段本来就装不进同一套目录名。


## 十条原则（摘要）

1. 规格是唯一事实来源，且必须可验证
2. 写的人与验的人分离
3. 返工归桶回流，不在对话里打补丁
4. 完成度可反推，分母用上层节点总数
5. 验证左移，人只在异常时做选择题
6. loop 不得用自己的输出当验证基准
7. 每层是上一层的解释与补充，新增必须回写
8. 完成必须三重闭合：需求 + 行为 + 现状
9. 文档声称的事实必须回译核对
10. 提案权与批准权分离

## 命令从哪来：问用户，或 AI 现场试

**这个 skill 不认任何平台。** 没有适配包、没有平台识别、没有默认命令表——1.10.0 起全部删除。
理由是三条：别人机器上的命令套到你这里错了不报错，只在 VERIFY 阶段变成"怎么跑都不对"；
每加一个平台要改四处，成本转移给下一个人；而**识别对了平台 ≠ 命令能跑**（参数、scheme、
设备名、环境变量仍要人给）。多一层"已识别平台"的假安全感，反而让人以为不必再问。

命令只有一个来源：这个项目自己怎么跑。

```
1. 问用户三件事：怎么构建 / 测试怎么跑（完整命令）/ 结果怎么看到逐条用例
2. 用户不答 → 自己读 package.json·pyproject.toml·go.mod·Cargo.toml·pom.xml·*.xcodeproj 试出来
3. 写进 AGENTS.md 的「命令契约」五槽位（build / test / test-log / lint / coverage）
4. toolchain-probe.py --root .   → 逐条真跑一遍，跑不通就改到能跑
```

`test-log` 可以留空，此时 `runtests.py` 自动退回 `test` 槽位取命令——多数框架的默认输出
本来就含逐条用例行，再逼人维护一个导出槽位是转嫁成本。

`replay_gate.py` 支持九种测试日志格式（xctest / swift-testing / pytest / go / cargo / junit / jest / unittest / tap）。
认不出格式时明确报错，**绝不静默放行**；反过来只认一种格式会把其他语言永久否决，闸门退化成路障。

`replay_gate.py` 支持九种测试日志格式（xctest / swift-testing / pytest / go / cargo / junit / jest / tap），Java 与 Android 走 JUnit XML。认不出格式时明确报错，**绝不静默放行**。

## 贡献

改动请遵守仓库自己的门禁：先改规格，再改脚本，最后跑 `selftest.py` 与 `check_release.py`。CHANGELOG 记录动机 → 改动 → 验证证据。

## License

MIT

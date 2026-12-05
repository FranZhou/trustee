# trustee

**把整件事交给 AI，前提是它能交账。**

![selftest](https://img.shields.io/badge/gates-288%20checks-brightgreen) ![deps](https://img.shields.io/badge/deps-python%20stdlib%20only-blue) ![platform](https://img.shields.io/badge/platform-any-lightgrey) ![version](https://img.shields.io/badge/version-1.11.0-blue)

`trustee` 是给 AI 编码代理用的**开发方法论 skill**：规定需求如何逐层下沉、每层凭什么算完成、谁来裁决。它不规定模型怎么写代码，只规定**把整件事交出去时，双方各欠对方什么**。

两个判断决定了全部设计：

1. **AI 说「做完了」是陈述，不是证据。** 只有能被机器回译、重放、反证的东西才算数。
2. **AI 现场要自己发明的东西越多，幻觉越多。** 五层工件不是为了分得细，而是每层交出去之前，下游需要自己拍板的事必须为零。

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
python3 "$TRUSTEE/scripts/kickoff.py" --from docs/requirements/renewal.md \
  --goal "付费用户在宽限期内续费后能拿回完整 30 天" \
  --not-do "不动发票流程" \
  --accept "pytest -q 全绿，且新到期日 = 原到期日 + 30 天"
# → .trustee/CHARTER/{charter.md,raw.md} + .trustee/state.json + .trustee/README.md
```

必答只有四项，恰好是代码库里读不出来的：**原文、目标、不做清单、验收口径**。范围边界、约束、已知现状、授权红线由 SURVEY 勘察补——能搜出来的不问人。缺项时 `kickoff.py` exit 1，一个文件都不写。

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
python3 "$TRUSTEE/scripts/loopctl.py" escalate "空 groupIds 怎么归类" --reversible \
  --option "A|视为公共数据" --option "B|视为无权访问"
# → [PENDING] 不阻塞，按 A 继续；窗口内可用 veto Q-01 --choose B 推翻
```

`--reversible` / `--one-way` 必填，没有默认路径：可逆的当不可逆问，人会被打断到不再看；不可逆的当可逆自己定，就没人批准过。推翻默认值会回到提出它的那一层，并清掉该层及之后的门禁——默认值已被下游用过，旧绿灯不能为新版本背书。

会被打断的只有四类：**不可逆取舍、意图冲突、连败超限、越授权红线**。没有第五类。

## 阶段与门禁

模板在 `assets/`（12 个），填好的完整样例在 `selftest/cases/golden/`。

| 阶段 | 产出 | `gate <阶段> pass` 实际执行的裁决 |
|---|---|---|
| **CHARTER** | `charter.md` + `raw.md` + `AGENTS.md` | `toolchain-probe.py`（实测 test 槽位，含 smoke test） |
| **SPEC** | `spec.md`（含枝干清单 BR + 交互闭环表）+ `traceability.md`（含原文条款账本） | `check_spec.py` + `check_granularity.py` + `check_l0.py`（条款覆盖 = 0） |
| **SURVEY** | `reality-audit.md`（基线 + C-xx + 影响半径 + REG） | `check_reality.py` + `verify_evidence.py`（要基线日志） |
| **DESIGN** | `workorders.md` + `gwt.md` | 两份各跑 `check_units.py` + `check_granularity.py`，缺一份 `enter` 即拒 |
| **IMPLEMENT** | 代码 + 测试（改动边界记进 `evidence.md`） | 失败测试先行 + build/test 全绿 + 改动范围内 + `replay_gate.py` |
| **VERIFY** | `evidence.md` + `review.md`（含需求侧发现）+ `convergence.md` + `backcheck.md` | `check_evidence.py` + `check_review.py` + `check_convergence.py` + `check_backcheck.py`（拿原文回看交付物）+ `rollup_coverage.py` + `replay_gate.py` |

`gate pass` **自己执行**右列的脚本，任一 `exit≠0` 就拒绝登记——它不是「AI 说跑过了」的登记处。设计单元不单独建 `tasks.md`：任务切片就是设计单元本身（`DS-xx`，≤200 行），`workorders.md` 末尾的「实施顺序」给出会话分组。

产物全在你的项目内，只有这一个目录（各阶段文件即上表「产出」列；IMPLEMENT 只写代码，不落工件）。本 skill 不改你的 `.gitignore`——`.trustee/` 进不进版本库由你决定：

```
.trustee/
  state.json     # 流程状态（只经 loopctl 改，手改会被封印校验发现）
  README.md      # 给人看：现在在哪、哪些决定在等你、每份工件谁读（随状态重写）
  CHARTER/ SPEC/ SURVEY/ DESIGN/ VERIFY/
```

视图里每份工件都带**读者**（人 / 机器 / AI）与**层**（L0–L4）。`status` 会另行报出「不属于本轮的文件」——旧归档、临时备份混进来时，你能看出哪些不算数。

不想走一句话入口，也可以直接驱动状态机：

```bash
python3 "$TRUSTEE/scripts/loopctl.py" init membership-renewal   # 在项目根执行
python3 "$TRUSTEE/scripts/loopctl.py" next                      # 新会话第一句：我该做什么
python3 "$TRUSTEE/scripts/loopctl.py" gate SPEC pass --artifact spec.md
python3 "$TRUSTEE/scripts/loopctl.py" enter SURVEY              # 门禁过了才准推进
```

`next` 永远告诉你下一步该跑什么、落笔前该先读哪几份，或卡在哪。状态外置在 `state.json`，换会话不必复述历史。

### 命令从哪来

命令靠实测，不靠猜平台名——同一个语言在不同项目里，参数、scheme、设备名都可能不一样：

```bash
1. 问用户三件事：怎么构建 / 测试怎么跑 / 结果怎么看到逐条用例
2. 不答就读 package.json·pyproject.toml·go.mod·Cargo.toml·pom.xml·*.xcodeproj 试出来
3. 写进 AGENTS.md 的「命令契约」五槽位（build / test / test-log / lint / coverage）
4. toolchain-probe.py --root .   # 逐条真跑一遍，跑不通就改到能跑
```

`test-log` 可留空，退回 `test` 槽位。`replay_gate.py` 认九种日志格式，认不出时明确报错，不静默放行。

## 验证

门禁自己也要有回归测试，否则误报和漏报都不会被发现：

```bash
python3 "$TRUSTEE/scripts/selftest.py"
python3 "$TRUSTEE/scripts/check_release.py" --root "$TRUSTEE"   # 发布前：版本与数字跨文件一致
```

```
CASE              CHECK                        WANT  RESULT
golden            check_spec.py spec.md        0     PASS(放行)
gate-formats      replay_gate.py ...           1     PASS(拦截)
--------------------------------------------------------------
288 checks, 0 unexpected
```

正向必须放行、负向必须拦截，**误报与漏报都算失败**。会写文件的用例在临时副本里跑，重复执行结果一致。

## 资料怎么找

目录只有一套分片规则：**按阶段**。`references/stages/<阶段>/` 与 `.trustee/<阶段>/` 逐字同名——读 `stages/SPEC/spec.md`、写 `.trustee/SPEC/spec.md`，用的是同一个词。

层不建目录，因为层是多对多：`spec.md` 是 L1、`traceability.md` 横跨 L0→L4，一篇 `layer-model.md` 同时管 L1–L3。按层分目录，同一篇方法文档要么被拆成副本，要么挑一层放、另一层的人永远找不到。**层降级成索引里的一列**，与工件侧"目录名只装阶段、层写进 `LAYER_OF`"是同一个决定。

三种问法，三条路径：

| 我在想什么 | 打开 |
|---|---|
| 这个阶段读什么、写什么、抄哪份模板、落在哪 | `references/DOC-MAP.md` 表 A |
| 跨阶段的规则：服务于什么、什么时候读 | `DOC-MAP.md` 表 B（按触发条件挑，不要通读） |
| 某份工件属于哪层、谁读、归哪个门禁 | `references/ARTIFACT-MAP.md` |

两张索引都由 `scripts/paths.py` 生成，`check_release.py` 逐行比对，并核对 `references/` 下没有未登记的文档。所以新写一篇不会被漏掉，也不会变成没人读得到的孤儿。

## 仓库结构

```
SKILL.md                  # 技能入口（何时用、原则、状态机、四条导航）
install.sh                # 安装程序（探测客户端与解释器 / 自检后原子替换）
references/               # 方法论正文，按需加载（one-shot.md 是第一次该读的那篇）
  DOC-MAP.md              # 资料索引：层 → 阶段 → 读什么 / 写什么（paths.py --write-doc-map 生成）
  ARTIFACT-MAP.md         # 工件索引：读者 → 层 → 阶段 → 门禁（paths.py --write-artifact-map 生成）
  naming-system.md        # 术语与职责的唯一权威
  stages/                 # 6 个阶段目录：目录名 = loopctl 状态名 = .trustee/ 输出目录名
assets/                   # 12 个可复制模板 + 术语规则集配置
scripts/                  # 23 个脚本（含 install.sh）：门禁 + 状态机 + 启动器 + 自检，纯标准库
selftest/                 # 门禁自身的回归矩阵（66 个用例集 / 288 条检查）
```

## 原则

十条不可动摇的原则在 `SKILL.md`，不在这里重复。摘要四条：规格是唯一事实来源且可验证、写的人与验的人分离、完成度用上层节点总数反推、loop 不得用自己的输出当验证基准。

## 贡献

改动走仓库自己的门禁：先改规格，再改脚本，最后跑 `selftest.py` 与 `check_release.py`。CHANGELOG 记录动机 → 改动 → 验证证据。

## License

MIT

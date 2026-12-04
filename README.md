# trustee · 托付

**把整件事托付给 AI，前提是它能交账。**

![selftest](https://img.shields.io/badge/gates-252%20checks-brightgreen) ![deps](https://img.shields.io/badge/deps-python%20stdlib%20only-blue) ![platform](https://img.shields.io/badge/platform-any-lightgrey) ![version](https://img.shields.io/badge/version-1.13.0-blue)

`trustee` 是给 AI 编码代理用的**开发方法论 skill**：规定需求如何逐层下沉、每层凭什么算完成、谁来裁决。
它不教模型写代码，也不管你的文档长什么样；它规定的是**把整件事交出去时，双方各欠对方什么**。

两条信条决定了全部设计：

1. **AI 说「做完了」是陈述，不是证据。** 只有能被机器回译、重放、反证的东西才算数。
2. **AI 现场要自己发明的东西越多，幻觉越多。** 所以五层工件不是「分得细」，而是每层交出前都能回答「下游还有几件事得自己拍板」，答案必须是零。

---

## 30 秒上手

零第三方依赖，只要 Python ≥ 3.8。

```bash
git clone https://github.com/FranZhou/trustee.git && cd trustee
./install.sh --claude      # 也可以 --codex / --workbuddy / --target DIR
export TRUSTEE="$(./install.sh --where)"   # 装到哪由客户端决定，不猜
```

安装器只在本机**唯一命中**某个客户端时自动采用，零个或多个都会停下来要你点名——装到没人扫描的目录等于没装，而且看不出来。`--with-agents --agents-dir <你的项目>` 会往项目 `AGENTS.md` 写一段入口，**建议加上**：它不依赖语义检索，是命中率最高的那条路。

### 一句话启动

一句话包含四个成分：**原文路径 + 范围 + 验收口径 + 禁区**。缺哪个脚本问哪个，不自己编。

```
把 docs/requirements/renewal.md 按 trustee 跑完，只动 Billing 模块，
验收看 pytest -q，别碰发票流程。
```

AI 实际执行的是这样一条命令（只给原文，条件表由脚本生成）：

```bash
python3 "$TRUSTEE/scripts/kickoff.py" --from docs/requirements/renewal.md \
  --goal "付费用户在宽限期内续费后能拿回完整 30 天" \
  --not-do "不动发票流程" \
  --accept "pytest -q 全绿，且新到期日 = 原到期日 + 30 天"
# → .trustee/CHARTER/{charter.md,raw.md} + .trustee/state.json + .trustee/README.md
```

必答的只有四项，恰好是代码库里读不出来的：**需求原文、目标、不做清单、验收口径**。其余四项（范围边界 / 约束 / 已知现状 / 授权红线）由 SURVEY 勘察补——能搜出来的不问人。缺项时 `kickoff.py` **exit 1 且一个文件都不写**：启动时把该问的问完，因为中途打断的代价是启动时的十倍。

> 「一句话」有前提：**skill 得先被加载**。加载不是命令，是检索；没命中时它不会报错，只会悄悄变成一次普通编码任务——照样改代码，但没有门禁、没有证据、没有交账。这比直接失败更危险，因为它看起来在工作。
>
> 显式说「按 trustee 跑」命中率最高；实在命不中，把文件路径给它：`读 <技能根>/SKILL.md，按其中「一句话启动」执行：<需求与验收>`。AI 进入协议后第一句会自报当前阶段——没自报就是没命中。

---

## 它解决什么

| 问题 | 表现 | 做法 |
|---|---|---|
| 需求在传递中衰减 | 一句话需求 → spec → 代码，每一跳都在漏 | 五层工件，每层消灭一类不确定性，下层不必再拍板 |
| 写代码与验代码是同一角色 | AI 说「做完了」，一跑就错 | 门禁是脚本，不是自述；结论必须能被回译、重放 |
| 返工混成一锅 | 同类问题反复出现 | 归桶回流，连败到上限停下问人 |

与 SDD（Spec Kit / Kiro）的差别不在文档数量，而在**发明量**：SDD 的 spec/plan 停在「人能做决策」的粒度，AI 拿到后仍要自己发明接口签名、边界条件、失败行为、测试断言——发明量就是幻觉量。

```
L0 干系人需求 RQ   谁要什么、为什么          ← 只读锚（意图）
L1 需求规格   RS   解释需求 + 边界 + 枝干     ← 可验证，不写方案
L2 实施设计   DS   怎么拆、接口、改动边界      ← 不留"待定"
L3 验收契约   AC   怎么证明做对了 + 失败样例   ← 不写"功能正常"
L4 实现证据   EV   代码 + 测试 + 可复核记录    ← 不能改判据迁就实现

第二只读锚：代码现状（AS-IS）。SURVEY 勘察基线、影响半径、回归不变式 REG。
```

---

## 找不到人怎么办：可逆的往下跑，不可逆的停下

「要不要问人」的判据不是「AI 有多不确定」，而是**改错了收不收得回来**。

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

`--reversible` / `--one-way` 必填，没有默认路径：可逆的当不可逆问，人会被打断到不再看；不可逆的当可逆自己定，就没人批准过。
推翻默认值会回到提出它的那一层、清掉该层及之后的门禁——默认值已被下游用过，旧绿灯不能再为新版本背书。

会被打断的只有四类：**不可逆取舍、意图冲突、连败超限、越授权红线**。没有第五类；「我想跟你确认一下」不是升级理由。

---

## 每个阶段产什么、谁裁决

模板在 `assets/`（13 个），填好的完整样例在 `selftest/cases/golden/`。

| 阶段 | 产出 | `gate <阶段> pass` 实际执行的裁决 |
|---|---|---|
| **CHARTER** | `charter.md` + `raw.md` + `AGENTS.md` | `toolchain-probe.py`（实测 test 槽位，含 smoke test） |
| **SPEC** | `spec.md`（含枝干清单 BR）+ `traceability.md` + `convergence-spec.md` + H1 卡 | `check_spec.py` + `check_granularity.py` + `check_l0.py` |
| **SURVEY** | `reality-audit.md`（基线 + C-xx + 影响半径 + REG） | `check_reality.py` + `verify_evidence.py`（要基线日志） |
| **DESIGN** | `workorders.md` + `gwt.md` | 两份各跑 `check_units.py` + `check_granularity.py`，缺一份 `enter` 即拒 |
| **IMPLEMENT** | 代码 + 测试 + `diff-audit.md` | 失败测试先行 + build/test 全绿 + diff 在界内 + `replay_gate.py` |
| **VERIFY** | `evidence.md` + `review.md` + `convergence.md` + `backcheck.md` + H3 卡 | `check_evidence.py` + `check_convergence.py` + `check_backcheck.py`（拿原文回看交付物）+ `rollup_coverage.py` + `replay_gate.py` |

`gate pass` **自己执行**右列的脚本，任一 `exit≠0` 就拒绝登记——它不是「AI 说跑过了」的登记处。

设计单元不单独建 `tasks.md`：**任务切片就是设计单元本身**（`DS-xx`，≤200 行），`workorders.md` 末尾的「实施顺序」给出会话分组。

产物全在你的项目内，只有这一个目录：

```
.trustee/
  state.json              # 流程状态（只经 loopctl 改，手改会被封印校验发现）
  README.md               # 给人看：现在在哪、读到了什么、哪些决定在等你（随状态重写）
  CHARTER/                # intake.md · raw.md · charter.md · change-log.md · constraints.md
  SPEC/                   # spec.md · traceability.md · requirements-checklist.md · convergence-spec.md
  SURVEY/                 # reality-audit.md · baseline_tests.txt
  DESIGN/                 # workorders.md · gwt.md
  IMPLEMENT/              # diff-audit.md
  VERIFY/                 # evidence.md · review.md · convergence.md · backcheck.md
```

本 skill 不改你的 `.gitignore`——`.trustee/` 进不进版本库由你决定。

## 手动接管

不想用一句话入口时，直接驱动状态机。所有命令都在技能根下，与你的项目目录无关：

```bash
python3 "$TRUSTEE/scripts/loopctl.py" init membership-renewal   # 在项目根执行
python3 "$TRUSTEE/scripts/loopctl.py" next                      # 新会话第一句：我该做什么
python3 "$TRUSTEE/scripts/loopctl.py" gate SPEC pass --artifact spec.md
python3 "$TRUSTEE/scripts/loopctl.py" enter SURVEY              # 门禁过了才准推进
```

`next` 永远告诉你下一步该跑什么，或卡在哪。状态外置在 `state.json`，换会话不需要复述历史。

---

## 验证

trustee 对自己的门禁也做回归测试——**一个永远放行的门禁，比没有门禁更危险**：

```bash
python3 "$TRUSTEE/scripts/selftest.py"
python3 "$TRUSTEE/scripts/check_release.py" --root "$TRUSTEE"   # 发布前：版本与数字跨文件一致
```

```
CASE                    CHECK                                    WANT  RESULT
gate-formats            replay_gate.py pytest_base.txt ...       1     PASS(拦截)
golden                  check_spec.py spec.md                    0     PASS(放行)
...
kickoff-from            kickoff.py --from req.md                 1     PASS(拦截)
contract-broken         toolchain-probe.py --root .               1     PASS(拦截)
------------------------------------------------------------------
252 checks, 0 unexpected
```

正向必须放行、负向必须拦截；**误报与漏报都算失败，不许「调低期望让它变绿」**。会写文件的用例在临时副本里跑，重复执行结果一致。

## 目录结构

```
SKILL.md                  # 技能入口（何时用、原则、状态机、脚本索引）
install.sh                # 安装程序（探测客户端与解释器 / 自检后原子替换）
references/               # 方法论正文，按需加载（one-shot.md 是第一次该读的那篇）
  ARTIFACT-MAP.md         # 工件索引唯一权威：阶段 × 层 × 门禁（paths.py --write-artifact-map 生成）
  naming-system.md        # 术语与职责的唯一权威
  stages/                 # 6 个阶段目录：目录名 = loopctl 状态名 = .trustee/ 输出目录名
assets/                   # 13 个可复制模板 + Vale 中文规则集
scripts/                  # 22 个脚本（含 install.sh）：门禁 + 状态机 + 启动器 + 自检，纯标准库
selftest/                 # 门禁自身的回归矩阵（58 个用例集 / 252 条检查）
```

目录命名只有一根轴：**阶段**。层号（L0–L4）不再出现在目录名里，它作为工件属性记在 `ARTIFACT-MAP.md`——因为 DESIGN 一个阶段产 L2+L3，SURVEY 是与 L0 并列的第二只读锚，层与阶段本来就装不进同一套目录名。

## 命令从哪来

**这个 skill 不认任何平台**：没有适配包、没有平台识别、没有默认命令表。理由是**识别对了平台 ≠ 命令能跑**（参数、scheme、设备名、环境变量仍要人给），多一层「已识别平台」的假安全感，反而让人以为不必再问。

```bash
1. 问用户三件事：怎么构建 / 测试怎么跑 / 结果怎么看到逐条用例
2. 不答就自己读 package.json·pyproject.toml·go.mod·Cargo.toml·pom.xml·*.xcodeproj 试出来
3. 写进 AGENTS.md 的「命令契约」五槽位（build / test / test-log / lint / coverage）
4. toolchain-probe.py --root .   # 逐条真跑一遍，跑不通就改到能跑
```

`test-log` 可留空，此时自动退回 `test` 槽位。`replay_gate.py` 认九种日志格式（xctest / swift-testing / pytest / go / cargo / junit / jest / unittest / tap），认不出时明确报错，**绝不静默放行**——只认一种格式会把其他语言永久否决，闸门退化成路障。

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

## 贡献

改动请遵守仓库自己的门禁：先改规格，再改脚本，最后跑 `selftest.py` 与 `check_release.py`。CHANGELOG 记录动机 → 改动 → 验证证据。

## License

MIT

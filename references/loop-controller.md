# Loop 控制器：让状态活过上下文，让 loop 不靠人复述

## 为什么 SDD 做不到"全交给 AI + 持续 loop"

Spec Kit / Kiro 这类 SDD 工具把流程拆得很清楚（constitution → spec → plan → tasks → implement），但有两个结构性限制：

1. **状态留在对话里。** 换会话、压缩上下文、隔天继续，AI 就不知道"上一轮卡在哪、试了几次、哪个门禁没过"，只能靠人复述。loop 一旦断线就不能续跑——这是"没法持续 loop"的机械原因，不是模型能力问题。
2. **门禁是人的节点。** 每个 phase 结束都要人点确认。人不在，流程就停。对 AI 来说，这不是"需要判断"，而是"需要许可"——两者应当分开。

本控制器把这两件事拆开：**状态外置成文件，许可外置成脚本结果**。人只在脚本判定为异常时被请出来做选择题。

## 三个外置

| 外置对象 | 载体 | 解决什么 |
|---|---|---|
| 流程状态 | `.ai-workflow/state.json` | 断点续跑：新会话跑 `next` 即恢复 |
| 门禁结论 | 脚本 exit code（`gate pass/fail`） | 许可不需要人：脚本过即放行 |
| 尝试预算 | `attempts[state]`，上限 3 | 防止无限自愈烧上下文；到顶强制升级 |

**关键纪律：状态只能由 `loopctl.py` 改，门禁结果只能来自脚本。** AI 可以写代码、写文档、跑脚本，但不能手改 `state.json` 把 `fail` 改成 `pass`——那等于自己给自己发许可证。

## 状态机

```
CHARTER → SPEC → SURVEY → DESIGN → IMPLEMENT → VERIFY → DONE
                                     ↑            │
                                     │            ├─ fail → TRIAGE
                                     └────────────┘        │
                                              rework ──────┤
                                                          ↓
                                      BLOCKED ← 同层连续失败 3 次
                                         │
                                    人工选择题 → answer → 回到原状态（预算清零）
```

- `TRIAGE` 是验证失败的**唯一出口**：先归因，再决定回退到哪一层，不许在 VERIFY 里直接改代码。
- `BLOCKED` 不是失败，是**交还控制权**：预算耗尽或越红线时进入，等人回答。
- `DONE` 只能从 VERIFY 门禁通过后进入；`enter DONE` 不能跳过任何一层。

## 命令

| 命令 | 作用 |
|---|---|
| `init <feature>` | 建状态文件，初始 CHARTER |
| `status [--json]` | 当前状态、尝试次数、门禁结果、待答问题、已沉淀规则 |
| `next` | **恢复入口**：输出下一步该跑什么，或卡在哪 |
| `enter <STATE>` | 推进；校验转移合法 + 当前层门禁已 pass |
| `gate <STATE> pass\|fail [--artifact] [--note]` | 记 pass 时**自己跑产物对应的裁决脚本**，exit≠0 即拒绝；fail 累计尝试，3 次进 BLOCKED |
| `escalate "问题" --option "A\|代价" --option "B\|代价"` | 登记选择题（不是开放题） |
| `answer <n> --rule "..."` | 记录人的选择，并把答案沉淀为规则 |
| `rework <SPEC\|SURVEY\|DESIGN\|IMPLEMENT> --reason` | 从 TRIAGE 定向回退，清空该层门禁 |
| `reset` | 重来（历史保留） |

## 一个新会话怎么续跑

```bash
python3 "$TRUSTEE/scripts/loopctl.py" status   # 我在哪、试了几次、卡在哪
python3 "$TRUSTEE/scripts/loopctl.py" next     # 下一步跑什么
python3 "$TRUSTEE/scripts/loopctl.py" gate DESIGN pass --artifact workorders.md
python3 "$TRUSTEE/scripts/loopctl.py" enter IMPLEMENT
```

`gate pass` 不是登记处：它会自己调用该产物对应的裁决脚本（`spec.md → check_spec + check_granularity`、
`workorders.md → check_units + check_granularity`、`evidence.md → check_evidence` 等），
任一 exit≠0 就拒绝放行并把失败原因打出来。没有登记校验器的产物名一律拒绝。
**「AI 说它跑过了」不再是可接受的输入**——否则整套门禁只是给人看的装饰。

这就是"持续 loop"的全部操作面。AI 不需要记住上一轮对话，只需要读状态文件。

## 与门禁脚本的绑定

| 状态 | 门禁 | 通过条件 |
|---|---|---|
| CHARTER | `toolchain-probe.py` | 命令契约落盘，五槽位齐备（test-log 不可缺省） |
| SPEC | `check_spec.py` | 0 问题 + 无 `[NEEDS CLARIFICATION]` |
| SURVEY | `check_reality.py` + `verify_evidence.py` | 格式 + 事实回译均通过 |
| DESIGN | `check_units.py` ×2 | 设计单元/验收契约均 0 问题，依赖无环 |
| IMPLEMENT | 构建 + 测试 + diff 审计 | 全绿且在改动边界内 |
| VERIFY | `check_evidence` + `rollup_coverage` + `check_convergence` + `replay_gate` | 三重闭合 + 零回归 |

`gate` 记录的是**脚本 exit code 的结论**，不是 AI 的判断。没有跑脚本就 `gate pass`，等于伪造许可证——TRIAGE 归桶里单列一类"伪造门禁"。

**仅靠这句声明拦不住伪造**，所以它被做成了机制：SPEC / SURVEY / DESIGN / VERIFY 记 `pass` 时必须带 `--artifact <产物>`，且该文件必须存在；脚本记录它的 SHA-256 前 16 位。

| 情况 | 行为 |
|---|---|
| 无 `--artifact` 记 pass | 拒绝，并给出该层应放的产物名 |
| `--artifact` 指向不存在的文件 | 拒绝——为不存在的产物放行是最隐蔽的伪造 |
| 放行后产物又被修改 | `status` / `next` 标 `STALE`，`enter` 拒绝推进，要求重跑门禁 |

第三条是关键：没有它，"门禁 pass"只证明"某一刻某次运行通过过"，而文档在那之后可以被随意修改，旧绿灯继续为新版本背书——这正是 OpenFastTrace 用 `predated` / `outdated` 想解决的问题，我们把同一原则下沉到了状态机层。

## 什么仍然必须人

自动化边界由"能否被脚本确定性判定"划：

- **可自动**：格式、覆盖、模糊词、依赖环、回归、完成度反推、证据强度
- **必须人**：L0 内部矛盾、业务取舍、不可逆的高风险决策（删数据/改协议）、预算耗尽的 BLOCKED、连续低金丝雀召回的机制失效

人的介入形式固定为选择题：`问题 + 已尝试 + 根因假设 + 2–3 选项及代价 + 推荐项`。回答必须带 `--rule`，否则同类问题会再问一次——这是人工成本单调下降的唯一机制。

## 反模式

| 反模式 | 后果 | 拦截 |
|---|---|---|
| 手改 `state.json` 跳过门禁 | 假收敛，证据链断裂 | 门禁记录含 `at`/`artifact`，审计可查 |
| 失败后直接 `rework` 到上一层，不归因 | 同类返工反复出现 | `rework` 必须带 `--reason`，进 TRIAGE 统计 |
| 无限重试同一假设 | 烧上下文、污染状态 | 3 次硬停进 BLOCKED |
| `answer` 不沉淀规则 | 人工成本不下降 | 输出显式警告，metrics 统计无规则回答占比 |
| 用 `reset` 掩盖失败 | 历史被稀释 | `reset` 保留 history，metrics 计入重置次数 |

## 度量（证明 loop 真的在收敛）

从 `state.json` 可直接算：

- **轮次**：每个 feature 的总 `enter` 次数
- **一次通过率**：`gate_pass` 中首次即通过的比例
- **升级率**：`blocked` 次数 / feature 数
- **规则沉淀率**：带 `--rule` 的 `answer` / 总 `answer`
- **返工分布**：`rework` 目标层分布（SPEC 多＝理解问题；DESIGN 多＝拆解问题；IMPLEMENT 多＝实现问题）

这五个数比"感觉顺畅了"可靠。规则沉淀率持续走低，说明升级机制在退化；返工集中在某一层，说明该层的门禁太松。

## 与 state-machine.md 的分工

- `state-machine.md`：**语义**——每个状态的进入/退出条件、角色、动作、失败路径（人读）
- 本文件 + `loopctl.py`：**持久化**——把同一套语义落成可恢复的文件与命令（机读）

两者冲突时以 `state-machine.md` 的语义为准，`loopctl.py` 负责实现；改语义必须同步改脚本，否则状态机会说谎。

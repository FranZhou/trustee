# E2E 验证问题清单 — 2026-12-02（v1.8.0）

验证方法：三个真实工程从 `kickoff` 走到 `DONE`，把每一处卡点当场记录，不靠自测绿判断能力。

| 难度 | 工程 | 技术栈 | 变更 |
|---|---|---|---|
| 简单 | `textkit` | 单文件 Python CLI，零第三方依赖 | 加 `--wrap` 折行 |
| 中等 | `pricing` | src 布局 Python，pytest | 折扣总额封顶 30%，含一次三振 + 人工回写 |
| 困难 | `order-events` | Node ESM + Jest | `order.created` v1/v2，金额改整数分 |

问题按「性质」归桶，而不是按发现顺序。**假绿**一类最危险：它让绿灯看起来在工作。

## A. 声明存在，机制缺失

| ID | 现象 | 修法 |
|---|---|---|
| F3 | `DOC_STATES` 不含 CHARTER / IMPLEMENT，两道 gate 不跑任何校验器。`gate IMPLEMENT pass` 等于登记 AI 的一句「我构建过、测试全绿」 | `run_state_checks()` 给每个状态绑定真实裁决 |
| F9 | 把 `normalize` 改坏、3 条基线用例回归，`replay_gate.py` 明判否决，但 `gate VERIFY pass --artifact evidence.md` 仍 `[OK]` 并可 `enter DONE` | IMPLEMENT / VERIFY 接入 `replay_gate --require-green` |
| F12 | `verify_evidence.py` / `rollup_coverage.py` / `replay_gate.py` 在文档里出现 53 次、`GATE_CMD` 里也写着，`ARTIFACT_CHECKS` 里一条都没挂 | 全部接进状态级门禁；SURVEY 也跑事实回译 |
| F13 | 规格说封顶 30%、基线说券 9999 免单，两条规则在极端输入上真的不相容；框架只有「基线必须仍 PASS」，没有「这条用例按新规则应当改变」的登记位 | `gwt.md` REG 块增加 `基线变更：<case> — 理由`，`loopctl` 每次读出传 `--allow-changed` |
| F10 | `enter` 只验最后一份产物：`gate DESIGN pass --artifact workorders.md` 就能进 IMPLEMENT，gwt.md 从没被裁决过 | `GATE_REQUIRED_ARTIFACTS` 逐份核对 |

## B. 假绿 / 自报数字

| ID | 现象 | 修法 |
|---|---|---|
| F2 | 探针打印 `[BLOCKED] test 槽位不可用` 却 `exit 0` | 退出码语义化：`1`=test 不可用，`2`=空项目（CHARTER 警告放行） |
| F15 | `npm exec jest --verbose` 标 AVAILABLE，实跑 `Cannot use import statement outside a module`、0 用例；`npx eslint` 项目根本没装 | smoke test 真跑 test 槽位；`local_bin` 优先 `node_modules/.bin`；ESM 自动加 flag；lint 只认项目内安装 |
| F16 | `（55% 类回归）` 是硬编码；用例还在只是 FAIL 却报「消失」；FAIL 与 skip 混为一谈 | 去硬编码，三分支文案：`跑挂了` / `被删除、改名或未执行` / `当前仍有 N 个失败用例` |
| F7 | 断言被改松，用例名不变、FAIL→PASS，日志看起来是「修复」 | 无法从日志发现 → 显式列为已知盲点，防的位置改到 diff 审计 + review 证据 |
| F17 | jest 打印 `8 total`，门禁只数 6；模板没说 skip/todo 算不算 | N 口径写死为「可执行且已通过」，`check_reality` 报错时给出 total 差异 |
| F19 | `check_units` 切块正则漏 `REG`，REG 段并进前一个 AC：该 AC 凭空继承维度字段（误报），REG 必填项从不校验（漏报），多个 REG 只查一个 | 正则补 `REG`；`tr_ids` / 验收指针正则同步 |

## C. 人机接口错配

| ID | 现象 | 修法 |
|---|---|---|
| F11 | 三套编号：文档 `A/B`、`status` `[1] A|`、`answer` 只吃 int。`answer A` → argparse 报错且状态死锁在 BLOCKED；`--recommend 0` 静默接受越界 | 字母 + 1-based 序号双读；`--recommend` 校验必须指向真实选项；越界列出可用项 |
| F14 | 选 `[2] 回退到上层` 后输出「回到 IMPLEMENT」——正是卡住的那一层，选项文字是装饰 | 选项带 `action`（stay / rework / handoff），`rework` 真回退到 `BACK_LAYER` |
| F5 | 文档承诺「缺项时一个文件都不写」，实际写了 `intake.md` 骨架，第二次运行被自己写的东西挡住 | `_is_unfilled_skeleton()` 允许空骨架被覆盖 |
| F6 / F8 | 维度词表是 UI 绑定的：CLI 项目被要求出现「加载/四态/导航」；`D-INTERACTION` 强制 review 走查证据，逼作者伪造证据强度 | 新增 `D-INTERFACE`（退出码 / stderr / 状态码 / 响应 / 返回码），走 auto 证据 |

## D. 平台 / 工具链

| ID | 现象 | 修法 |
|---|---|---|
| F1 | 单个 `.py` 文件被判「未识别出任何已支持的平台信号」，建议「新增适配包」——误诊 | `detect_platform` 加源码后缀兜底信号 |
| F4 | 无 pytest 时 test 槽位直接死路；即便有 unittest 日志也没有解析器 | 回退 `python -m unittest discover -v`；`replay_gate` 加 unittest 解析器（第 9 种） |

## E. 重跑时才暴露的新问题（不在初版清单里）

| 现象 | 性质 | 修法 |
|---|---|---|
| `enter TRIAGE` 在无 VERIFY 门禁时空指针崩溃；`enter` 对 TRIAGE 误查 evidence/convergence 齐全 | 新门禁语义引入的回归 | TRIAGE 豁免产物齐全检查，`(gate or {})` 防空 |
| `verify_evidence.py` 把诚实的「命中 4 处」报成「实际 1 / 42」 | 求值器自己换了一套口径再判文档造假：grep BRE `a\|b` 未归一化、`src tests` 只取第一个目录、`--include=*.py` 被忽略 | 从文档命令解析范围 / 后缀 / 交替写法，引擎计数与 shell 逐行一致 |
| `mid` 的 `cov(L1→L2)=66.7%`：RS-03 没有设计单元承接 | 旧版 `rollup_coverage` 从不执行造成的隐形追溯缺口 | 补 `RS-03 → DS-01（补充）` 链接，复核 100% |
| 三个工程的 reality-audit 勘察命中数与当前代码不符 | 回放时点差：SURVEY 快照 vs 实现后代码。真实 loop 里两者不会相遇 | append-only 重勘察记录，保留原始快照值；**未改门禁、未改期望** |

## 验证结果（修复后）

- `python3 scripts/selftest.py` → **130 checks, 0 unexpected**（1.7.0 为 89）。
- `python3 scripts/check_release.py --root .` → exit 0。
- 三个工程用新门禁从 CHARTER 重新走到 DONE：easy 12 passed、mid 14 passed、hard 15 passed（1 skipped / 1 todo）。
- 金丝雀缺陷注入：`canary-e` / `canary-m` 召回率仍 ≥ 2/3。

**回放方法的固有限制**：把一条已走完的链从 CHARTER 重放时，代码已是实现后状态，
而 `reality-audit.md` 是改动前的只读锚。SURVEY 的事实回译必然对不上，
本轮以显式重勘察处理并留痕，不是调低门禁。

# E2E 验证问题清单（两轮实证）

> **本文件收录两轮实证，载体与结论要分开看**：下面 A–E 是 v1.2.0 那一轮（Python / Node 三工程）；文末「附录 · 载体轮实证档案」是更早那一轮（v1.5 · iOS/Swift 载体），它是 `SURVEY/harness-discipline.md` 三条纪律的原始出处。两轮不可混读：结论可以跨平台复用，命令与版本只属于各自载体。
> 文中出现的 checks 数、版本号都是**当时**的数字，当前值见 `README.md` 与 `CHANGELOG.md`，不在此同步；文中「层 / 上层」是旧版称法，今天对应「阶段 / 上一阶段」（见 `crosscut/slots-vs-layers.md`）。

验证方法：三个真实工程从 `kickoff` 走到 `DONE`，把每一处卡点当场记录，不靠自测绿判断能力。

| 难度 | 工程 | 技术栈 | 变更 |
|---|---|---|---|
| 简单 | `textkit` | 单文件 Python CLI，零第三方依赖 | 加 `--wrap` 折行 |
| 中等 | `pricing` | src 布局 Python，pytest | 折扣总额封顶 30%，含一次连败触顶 + 人工回写 |
| 困难 | `order-events` | Node ESM + Jest | `order.created` v1/v2，金额改整数分 |

问题按「性质」归桶，而不是按发现顺序。**虚假通过**一类最危险：它让绿灯看起来在工作。

## A. 声明存在，机制缺失

| ID | 现象 | 修法 |
|---|---|---|
| F3 | `DOC_STATES` 不含 CHARTER / IMPLEMENT，两道 gate 不跑任何校验器。`gate IMPLEMENT pass` 等于登记 AI 的一句「我构建过、测试全绿」 | `run_state_checks()` 给每个状态绑定真实裁决 |
| F9 | 把 `normalize` 改坏、3 条基线用例回归，`replay_gate.py` 明判否决，但 `gate VERIFY pass --artifact evidence.md` 仍 `[OK]` 并可 `enter DONE` | IMPLEMENT / VERIFY 接入 `replay_gate --require-green` |
| F12 | `verify_evidence.py` / `rollup_coverage.py` / `replay_gate.py` 在文档里出现 53 次、`GATE_CMD` 里也写着，`ARTIFACT_CHECKS` 里一条都没挂 | 全部接进状态级门禁；SURVEY 也跑事实回译 |
| F13 | 规格说封顶 30%、基线说券 9999 免单，两条规则在极端输入上真的不相容；框架只有「基线必须仍 PASS」，没有「这条用例按新规则应当改变」的登记位 | `gwt.md` REG 块增加 `基线变更：<case> — 理由`，`loopctl` 每次读出传 `--allow-changed` |
| F10 | `enter` 只验最后一份产物：`gate DESIGN pass --artifact workorders.md` 就能进 IMPLEMENT，gwt.md 从没被裁决过 | `GATE_REQUIRED_ARTIFACTS` 逐份核对 |

## B. 虚假通过 / 自报数字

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
| F1 | 单个 `.py` 文件被判「未识别出任何已支持的平台信号」，建议「新增适配包」——误诊 | 先加入源码后缀作为后备判断；**1.3.0 整个平台层已删**，这个缺陷连同它的补丁一起消失 |
| F4 | 无 pytest 时 test 槽位直接死路；即便有 unittest 日志也没有解析器 | 回退 `python -m unittest discover -v`；`replay_gate` 加 unittest 解析器（第 9 种） |

## E. 重跑时才暴露的新问题（不在初版清单里）

| 现象 | 性质 | 修法 |
|---|---|---|
| `enter TRIAGE` 在无 VERIFY 门禁时空指针崩溃；`enter` 对 TRIAGE 误查 evidence/convergence 齐全 | 新门禁语义引入的回归 | 当年给 TRIAGE 加豁免、`(gate or {})` 防空；**1.3.0 起 TRIAGE 整个删除**，归因改由 `rework --reason` 承担，这两处特判随之消失 |
| `verify_evidence.py` 把诚实的「命中 4 处」报成「实际 1 / 42」 | 求值器自己换了一套口径再判文档造假：grep BRE `a\|b` 未归一化、`src tests` 只取第一个目录、`--include=*.py` 被忽略 | 从文档命令解析范围 / 后缀 / 交替写法，引擎计数与 shell 逐行一致 |
| `mid` 的 `cov(L1→L2)=66.7%`：RS-03 没有设计单元承接 | 旧版 `rollup_coverage` 从不执行造成的隐形追溯缺口 | 补 `RS-03 → DS-01（补充）` 链接，复核 100% |
| 三个工程的 reality-audit 勘察命中数与当前代码不符 | 回放时点差：SURVEY 快照 vs 实现后代码。真实 loop 里两者不会相遇 | append-only 重勘察记录，保留原始快照值；**未改门禁、未改期望** |

## 验证结果（修复后）

- `python3 scripts/dev/selftest.py` → **130 checks, 0 unexpected**（1.2.0 为 89）。
- `python3 scripts/meta/check_release.py --root .` → exit 0。
- 三个工程用新门禁从 CHARTER 重新走到 DONE：easy 12 passed、mid 14 passed、hard 15 passed（1 skipped / 1 todo）。
- 独立审查：三份 `review.md` 的发现均能落到 `文件:行`，P0/P1 全部有处置（`check_review.py` 通过）。

**回放方法的固有限制**：把一条已走完的链从 CHARTER 重放时，代码已是实现后状态，
而 `reality-audit.md` 是改动前的只读锚。SURVEY 的事实回译必然对不上，
本轮以显式重勘察处理并留痕，不是调低门禁。


---

## 附录 · 载体轮实证档案（v1.5 · iOS/Swift 载体）

本节是 `SURVEY/harness-discipline.md` 三条纪律与五条纪律的**原始出处**，从该文件搬来归档。
搬移动机不是这些细节不重要，恰恰相反：它们是那些结论唯一的证据来源，必须原样留存；
但它们只属于这一轮的那个载体，放在方法论正文里会让读者误以为这套流程是给 iOS 写的。

**载体**：一个 iOS / Swift 工程 · Xcode 27.2 + Swift 6.4.2 · 本机环境（含进程沙箱）。
**结论的适用范围**：三类缺陷的机制在任何平台都会重现，只是命令形态不同。

### 原始记录 · 缺陷 1：格式完美但事实造假的文档全部放行

构造的勘察文档声称：

| 声称 | 真实 |
|---|---|
| 复用 `IdempotencyGuard.swift:42` | 该文件根本不存在 |
| 调用方 1 处 | 实际 3 处 |
| 基线 128 passed | 实际 3 |
| 可见性 internal | 实际 public |

旧的 `check_reality.py` 对以上四项**全部放行（exit=0）**——它只校验字段格式。
`verify_evidence.py` 上线后抓出全部 5 项造假，诚实文档静默放行。

### 原始记录 · 缺陷 2：工具链隐性边界与一次自我误判

```
# ① 默认沙箱下失败，必须显式关沙箱
swift build                       → sandbox_apply: Operation not permitted
swift build --disable-sandbox     → OK

# ② 只有 CommandLineTools 时测试框架解析不了
swift test                        → unable to resolve module dependency: 'XCTest'
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --disable-sandbox → OK

# ③ 最讽刺的一条：探测命令被自己截断，结论整个判错
xcrun simctl list devices available | head -30
  → 输出里有一行 `-- Unavailable: iOS-27-0`，据此判定「模拟器不可用」——错。
    完整输出里有 11 台 iPhone / iPad 可用。head 截断 + 急于下结论，
    差点把「UI 走查不可得」写进契约，此后所有 UI 类 GWT 会被永久错误降级。

# ④ 勘察证据里写的搜索工具，本机根本没装
which rg                          → 不可用（grep 可用）
  → 之前写进 reality-audit 的每条 rg 命令，实际一条都没执行过。
```

### 原始记录 · 缺陷 3：回写缺批准权，闸门抓到的那次回归

故意破坏 `saveRenewalDate`（缓存写入方法）后：

```
replay_gate.py: testCacheRoundTrip — 基线 PASS → 当前 FAIL ⇒ 否决回写
恢复后：放行
```

这一次否决正是 55% 那个数字的具体形态：修好了触发失败的那条，破坏了原本正常的那条。

### 完整工具能力矩阵（本机实测，2026-12-02）

| 能力 | 命令 | 本机状态 | 证据强度 |
|---|---|---|---|
| Swift 版本 | `swift --version` | Swift 6.4.2 / Xcode 27.2 可用 | — |
| SPM 构建 | `swift build --disable-sandbox` | 必须加 `--disable-sandbox`，否则 sandbox_apply 失败 | auto |
| XCTest | `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift test --disable-sandbox` | 必须指向 Xcode，CLT 下 XCTest 无法解析 | auto |
| iOS 模拟器 | `xcrun simctl list devices available` | **可用 11 台**（iPhone 18 Pro / iPhone 17 / iPad Pro 等） | auto，UI 走查可做 |
| 符号引用 | LSP find-references / `grep -rn "\.renew("` | 可用，但只覆盖符号，覆盖不到字符串耦合 | auto（有限） |
| 字符串耦合 | `grep -rn "billing.didRenew" Sources/` | 可用，实证发现通知名跨 2 文件、UserDefaults key 跨 2 处 | auto |
| 隐式遵循者 | `grep -rn ": PaymentHandling\|extension.*PaymentHandling"` | 可用，实证发现第三个遵循位于 extension 里 | auto |
| `rg` 搜索工具 | `which rg` | **不可用** — 勘察证据里写 rg 命令实际跑不了 | 改用 grep |

这张表是**本机快照**，换机器或换 Xcode 版本必须重跑，不能照抄。它的价值不在具体行，
而在于证明了一件事：能力矩阵必须实测产出，因为连写这套流程的 AI 都会把它判错。

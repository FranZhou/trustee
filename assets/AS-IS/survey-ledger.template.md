# SURVEY LEDGER — {FEATURE_NAME}

> SURVEY 阶段第二份产物：**现状勘察的候选账本**，与 `reality-audit.md` 配对。
> `reality-audit.md` 回答「差距是什么」；本文件回答「**凭什么说找全了**」——
> 检索从落盘的真实输出里长出候选命中，每条候选都被处置，每个 `C-xx` 都能回到账本条目，
> 每个行为判断都有可执行锚点，并经过一轮新上下文的独立反证。
> 方法论定位、13 类耦合的完整清单见 `references/AS-IS/codebase-reality.md`，操作步骤见 `references/AS-IS/survey-card.md`。
>
> 本方法**不预设语言、框架或检索工具**：全文搜索、符号引用检索、结构/调用图查询、文件清单、
> 测试清单、历史提交检索、运行探针……用当前环境里真实可用的即可。
> 脚本只做**机械核对**：字段齐全、原始输出行数 = 命中数、处置 100%、锚点能在基线日志或磁盘上找到、
> 独立挑战字段齐全。语义是否正确由独立审查与回译证据裁决，不由词表判定。

## 检索记录

> 每个「代码库现在有没有 / 谁在用 / 怎么工作」的假设 = 一条 `Q-xx`。
> 八类符号耦合 + 五类跨进程耦合**逐类搜过**：每条 `Q` 标一个覆盖类别，13 类各至少一条。
> `原始输出` 是那次检索落盘的真实输出文件（相对项目根或本账本所在目录）；**一行一条命中**，
> 忽略空行与 `#` 开头的注释行，行数必须等于 `命中数`。命中 0 时文件仍须存在（可只含注释），
> 证明「搜过了、确实没有」——分母来自落盘输出，不来自复述的数字。
> `检索方式` 写真实可复现的操作/命令（用反引号），工具随环境选择，不要求特定工具。

| Q | 假设 | 检索方式 | 原始输出 | 命中数 | 覆盖类别 |
|---|---|---|---|---|---|
| Q-01 | 续费入口与状态机是否已有可用实现 | `grep -rn "renew" billing/` | `.trustee/AS-IS/SURVEY/evidence/q-01.txt` | 2 | 符号实现 |
| Q-02 | 是否有其它支付校验实现者/协议实现 | `find-references renew` | `.trustee/AS-IS/SURVEY/evidence/q-02.txt` | 0 | 契约实现 |
| Q-03 | 目标类型是否被扩展/混入改写行为 | `grep -rn "extension Subscription\|mixin" billing/` | `.trustee/AS-IS/SURVEY/evidence/q-03.txt` | 0 | 扩展/混入 |
| Q-04 | 状态变化经哪些绑定/观察者传播 | `grep -rn "expiresAt\|Published\|observer" billing/ ui/` | `.trustee/AS-IS/SURVEY/evidence/q-04.txt` | 3 | 状态传播 |
| Q-05 | 是否有事件名/回调/深链隐式通知耦合 | `grep -rn "Notification\|callback\|deepLink" billing/ app/` | `.trustee/AS-IS/SURVEY/evidence/q-05.txt` | 0 | 隐式通知 |
| Q-06 | 持久化 schema / 迁移 / 缓存键在哪里 | `grep -rn "expiry\|migration\|cacheKey" storage/ billing/` | `.trustee/AS-IS/SURVEY/evidence/q-06.txt` | 4 | 持久化 |
| Q-07 | 模块边界与对外可见性 | `grep -rn "public\|export\|include" Package.swift billing/` | `.trustee/AS-IS/SURVEY/evidence/q-07.txt` | 0 | 构建边界 |
| Q-08 | 哪些现有测试覆盖这条路径 | `grep -rn "renew\|callback\|expiry" tests/` | `.trustee/AS-IS/SURVEY/evidence/q-08.txt` | 2 | 现有测试 |
| Q-09 | 环境变量/开关/默认值是否影响该路径 | `grep -rn "RENEW\|flag\|config" billing/ config/` | `.trustee/AS-IS/SURVEY/evidence/q-09.txt` | 0 | 配置与开关 |
| Q-10 | 跨进程契约/序列化字段是否受影响 | `grep -rn "callback\|payload\|schemaVersion" api/ billing/` | `.trustee/AS-IS/SURVEY/evidence/q-10.txt` | 0 | 跨进程契约与序列化 |
| Q-11 | 是否有定时任务/队列消费者走同一路径 | `grep -rn "schedule\|queue\|worker" billing/ jobs/` | `.trustee/AS-IS/SURVEY/evidence/q-11.txt` | 0 | 任务与调度 |
| Q-12 | 权限/租户边界与密钥配置 | `grep -rn "auth\|tenant\|signature" billing/ api/` | `.trustee/AS-IS/SURVEY/evidence/q-12.txt` | 1 | 权限与安全边界 |
| Q-13 | 日志/指标/运维资产是否依赖该行为 | `grep -rn "renewal\|metric\|alert" ops/ billing/` | `.trustee/AS-IS/SURVEY/evidence/q-13.txt` | 0 | 可观测性与运维资产 |

## 候选命中

> 检索命中的每个候选（人或符号）都要登记为 `H-xx`，`来源` 指向产生它的 `Q-xx`。
> `处置` 三选一，**100% 非空**：`改`（由某个 `C-xx` 承接，落点写 `C-xx`）/
> `回归点`（落点写 `REG-xx` 或 `C-xx`）/ `无关`（落点写带锚点的理由，如 `test_x 已覆盖，语义不同`）。
> 位置写 `文件:行号` 或可核对符号；不允许「待定」「后续看」。
> **大仓口径**：`Q` 的落盘输出是全量分母（命中数 = 落盘非注释行数），但 `H` 只登记**进入判断的候选**——
> 不要求 H 条数 = 命中总数；同一范围里大量无关命中可合并成一条 `无关` 行（位置与依据写成可核对锚点）。

| H | 位置 | 来源 | 处置 | 依据/落点 |
|---|---|---|---|---|
| H-01 | `billing/renewal_service:42` `renew()` | Q-01 | 改 | C-01（复用支付校验段） |
| H-02 | `billing/subscription:88` `expiresAt` | Q-06 | 改 | C-02（新增延长方法，读取路径沿用） |
| H-03 | `billing/payment_delegate:30` `handleCallback()` | Q-12 | 改 | C-03（增加幂等键） |
| H-04 | `tests/billing/payment_tests:12` `test_payment_delegate_legacy` | Q-08 | 回归点 | C-03 / REG-01 |
| H-05 | `billing/vendor/**` 57 处（第三方镜像） | Q-01 | 无关 | 不在 C/REG 范围，见 `billing/vendor/README.md:1` |

## 行为证据

> 每个 `C-xx` 至少一条**可执行锚点**——现状行为不能只靠读码叙述：
> - 基线日志里**状态为 PASS 的用例名**（名字直接出现在锚点格即可），或
> - 落盘的**非空输出文件**（探针 stdout、测试摘录、覆盖报告等，写相对路径）。
>
> 脚本只核对锚点真实存在；`reality-audit.md` 的 `- 行为证据` 写叙述与时序，这里挂机器可核的锚点。

| C | 锚点 | 说明 |
|---|---|---|
| C-01 | test_renewal_basic | 基线日志中的用例，断言续费校验通过路径与失败分支 |
| C-02 | test_expiry_display | 基线日志中的用例，只断言展示、不含写入路径 |
| C-03 | test_payment_delegate_legacy | 基线日志中的用例，锁定老回调无幂等键的兼容行为 |
| C-03 | `.trustee/AS-IS/SURVEY/evidence/probe-c03.txt` | 探针输出：重复回调当前会二次写日志（改动前行为） |

## 独立挑战

> 由**新上下文的独立代理**执行（换会话 / 独立子代理，未参与上述勘察）：
> 抽查若干 Q 的原始输出与 H 的处置、换关键词或换检索方式重查、复跑一个行为探针；
> 发现缺口当场回写本账本或 `reality-audit.md`，并在下面写清回写落点。
> 只写「已复核无误」不算挑战——抽查条目必须指向真实 ID，挑战方式必须可核对。

- 挑战者：新上下文子代理（独立上下文，未参与主勘察）
- 独立性：独立 — 载体：新上下文子代理 #2（未参与主勘察）
- 挑战方式：抽查 Q-01 / Q-06 原始输出；换用 `grep -rn "extend\|prolong" billing/ tests/` 与 `find . -iname '*renew*'` 重查新增项的「不存在」断言；复跑探针 `python3 tools/probe_expiry.py`
- 抽查条目：Q-01、Q-06、H-01、H-03、C-02、REG-01
- 结论：抽查一致；重查未发现被遗漏的延长实现；探针输出与 C-03 的重复回调行为相符
- 新增项反证：C-02（换词 `grep -rniE "extend|prolong|renew|expire" <源码目录> <测试目录>` 与入口反查 `billing/` 写路径，命中仅只读展示，无延长实现 → 维持新增）；无新增项写 `无（本轮无新增项）`
- 缺口与回写：无 — 抽查 6 条与重查 2 条均未发现缺口

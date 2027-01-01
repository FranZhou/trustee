# REALITY AUDIT — {FEATURE_NAME}

> SURVEY 阶段产物。**只读盘点**：记录需求到来之前代码的实际状态，以及需求与现状之间的差距。
> 稳定 ID：`C-xx`，一旦分配不复用。**与 traceability.md 平行维护**——追溯矩阵管"需求怎么传下来"，本文件管"代码实际被怎么动"。
> 每条 C 必须挂 parent（`spec.md` / L1 的 RS-xx）。分类只能是 复用 / 新增 / 调整 三者之一；
> 「需求本身已在现状完整成立、零改动」的差异点先归 `复用`，并在 `## 需求现状盘查` 标 `已实现`（区别于需接入的 `可复用`）。
>
> **位置事实不够，还要行为语义**：`文件:行号` 只证明符号在哪，证明不了「现在实际怎么工作、为什么这么写、动它会不会改坏有意设计」。
> 因此每条 C 必须写清 触发 → 入口/调用方 → 可观察行为与副作用（`- 现状语义`），给出可回溯的 `- 行为证据`，
> 并对现状性质做 `- 意图判定`（`有意` / `遗留` / `不确定` / `缺失`）；`调整` 项还必须交代 `- 活跃性`。
> 涉及存量数据时补一行 `- 数据现实`（脱敏后可复现的统计，如空值率、重复、旧 schema 占比）。
> 每条 C 还必须写 `- 账本依据`：挂到 `survey-ledger.md` 里指向它的 `H-xx`（处置=改）或 `Q-xx`
> （纯新增的 0 命中搜索），由 `check_survey.py` 做双向对账——检索记录不能形同虚设。
>
> **本文示例取材于一个「订阅续费」需求，只为演示每个字段该填到什么形态。**
> 其中的路径、符号命名、搜索命令、构建清单一律按本项目替换——本方法不预设任何语言或平台。
> 命令必须来自 CHARTER 的命令契约或实测可用：示例里的 `rg` 在部分环境不可用，那就换 `grep -rn`，
> 写了跑不了的命令，等于给 `verify_evidence.py` 留下一条必然对不上的回译断言。
> 勘察证据写**实际用到的检索方式与命中摘要**即可（命令、LSP/IDE find-references、codegraph、MCP 等皆可），
> 不要求每种工具都写；示例只是演示写法。
> 判定由你写在字段里，脚本只核两件事：字段存在且非空，以及内容带**可核对锚点**
> （`文件:行号`、反引号命令/符号、稳定 ID、commit、测试名、计数/结果数字之一）。
> 「已阅读源码确认」这类没有落点的叙述不算证据；语义对不对由独立审查与 `verify_evidence.py` 回译裁决。

## 基线快照

> 改动前记录，事后才能证明"没改坏"。命令必须来自 CHARTER，不得现编。

- 分支 / commit：abc123def
- 全量测试命令：{从 AGENTS.md 的命令契约抄 test 槽位，例：`pytest -v` / `npm test` / `go test ./...` / `cargo test` / `make test`——以探针实测输出为准，不手工复制}
- 基线日志：baseline_tests.txt（128 个 case）
- 基线结果：128 passed, 0 failed
- 基线构建：PASS
- 勘察时间：2026-12-02

> 「基线日志」必须是**真实存在、逐 case 有状态行**的文件（走 `CHARTER/command-contract.md` 的 `test-log` 槽位导出），
> 它是 VERIFY 阶段 `replay_gate.py` 的唯一输入。只写"128 passed"这种汇总数字，
> 闸门无法逐 case 比对，回归裁决就无从执行——汇总数字只能证明总数，证明不了"原本通过的那条还在"。
>
> N 的口径是「可执行且已通过」的条数，**不是测试框架的 total**：
> jest 的 `8 total`（含 1 skipped、1 todo）要写 6；pytest 的 `5 passed, 2 skipped` 要写 5。
> 数字对不上时先看是不是拿 total 当 N 了，不要改文档去凑。
> 项目确实尚无测试时，写 `基线日志：无（{具体理由}）`，并把回归证明降级为 manual 登记在残余风险里。

## 勘察范围

> 先圈范围再搜（`check_reality.py` 核存在且带锚点）：大仓全仓扫描会让 13 类检索、H 处置与回译都失控。
> 按 `spec.md` 的 `SL` 表：`本轮改动` 片深挖；`本轮沿用` 片只查接口面；`另一轮` / `不做` 片不盘。

- 本轮改动片：SL-01（续费逻辑）→ `billing/`、`tests/billing/`；入口 `billing/renewal_service:42`
- 本轮沿用片（只查接口面）：SL-02 → 检查 `api/renewal:1` 的响应字段是否受本轮影响
- 排除项：`billing/vendor/**`（第三方镜像，无 C/REG 关联）；`legacy/**`（SL 标 `另一轮`）

## 现有能力地图

> **先盘地形，再对照需求。** 只拿 `spec.md`（L1）的用词去 grep，会漏掉「叫法不同但能力早就存在」的实现，
> 于是把已实现/可复用的部分误判成新增，编码时重复造轮子。
> 先列与本次需求相关的现有能力（入口、模块、组件、依赖提供的）、代码里的实际叫法/别名、
> 位置与现状语义，再逐条对照需求给判定。绿地项目写 `- 无现有能力：<检索依据 + 锚点>`。

| 能力 | 代码叫法/别名 | 位置 | 现状语义 | 判定 |
|---|---|---|---|---|
| 续费支付校验 | `checkout()` / payment validation | `billing/renewal_service:42` | 校验订阅状态与回调签名后进入结算，失败抛错不写状态 | 可复用 |
| 到期日展示 | `expiresAt` / expiry display | `billing/subscription:88` | 由支付状态推导后只读展示，无写入入口 | 已实现 |

判定口径：`已实现`（需求点现状已完整满足，零改动，只补验证）/ `可复用`（已有能力本轮接入使用）/
`需调整`（已有但行为要改）/ `无关`（排除，避免误改）。

## 需求现状盘查

> 需求里哪些已经实现、哪些可以继续用、哪些真要开发——每条 `RS-xx` 都要有结论，
> 不许留给下游在设计/编码时猜。结论取 `已实现` / `可复用` / `需开发`；一条需求混合多种情况就拆多行。
> `依据` 写 C-xx / 能力地图位置 / 检索锚点（`check_reality.py` 会核对每条 C 的 parent 与 spec 的每条 RS 都被覆盖）。

| 需求 | 需求点 | 结论 | 依据 |
|---|---|---|---|
| RS-01 | 续费校验 | 可复用 | C-01，复用 `billing/renewal_service:42` 的校验段 |
| RS-01 | 到期后顺延 30 天 | 需开发 | C-02，现状无写入/延长入口 |
| RS-02 | 存量到期时间升级后可读 | 需开发 | C-03，既有字段口径不同需调整并保回归 |

## C-01 — 续费状态机复用

- parent：RS-01
- 需求侧：RQ-01 会员续费主流程
- 现状侧：{文件:行号} {符号} — {现在能做什么、不能做什么}
  示例：`billing/renewal_service:42` `renew()` — 支持单次续期，不支持到期后延长
- 勘察证据：`grep -rn "renew" <源码目录>` 命中 2 处；LSP find-references `renew` 命中 4 处；阅读实现确认语义（命令与目录都取自已确认的契约，不现编）
- 变更分类：复用
- 判定依据：RenewalService 的支付调用与校验逻辑语义完全吻合，可直接复用；延长期限部分另立 C-02
- 现状语义：续费请求进入 `renew()` → 读取订阅状态并校验支付回调签名 → 通过后进入结算；校验失败抛错并终止（不写状态）
- 行为证据：基线测试 test_renewal_basic 断言校验通过路径；`billing/renewal_service:42` 的失败分支由现有用例覆盖
- 账本依据：H-01
- 意图判定：有意（依据：现有实现与 test_renewal_basic 锁定该语义，复用不得改口径）
- 复用位置：`billing/renewal_service:42`（支付校验段），语义吻合理由：同样校验订阅状态与支付回调签名
- 搜索记录：不适用（复用项）
- Blast Radius：不适用（复用项不改符号）
- 回归契约：不适用（复用项不改既有符号，既有测试 test_renewal_basic 覆盖）
- 回归验证：基线测试 test_renewal_basic 为 PASS

## C-02 — 有效期延长逻辑

- parent：RS-01
- 需求侧：RQ-01 到期后延长 30 天
- 现状侧：`billing/subscription:88` `expiresAt` 为只读计算属性，无延长方法
- 勘察证据：`grep -rnE "expiresAt|extend|renew" <计费目录>` 命中 7 处；LSP find-references `expiresAt` 命中 11 处，均只读，无写入点
- 变更分类：新增
- 判定依据：代码库不存在延期方法，且 `expiresAt` 无外部写入路径，确为新增能力（「不存在」必须靠搜索证明，不能靠没找到）
- 现状语义：到期时间只由支付状态推导 → 读取 `expiresAt` 只读属性 → 页面展示当前到期日；不存在任何写入/延长路径
- 行为证据：搜索 `grep -rniE "extend|renew|expire" <源码目录> <测试目录>` 无写入点；基线测试 test_expiry_display 只断言展示
- 账本依据：H-02、Q-01（0 命中）
- 意图判定：缺失（搜索记录已确认没有现成延长能力）
- 搜索记录：`grep -rniE "extend|renew|expire" <源码目录> <测试目录>` — 命中均为展示逻辑与上述只读属性，无同类实现；按文件名找 `find . -iname '*renew*'` 仅命中 renewal_service
- 查询路径：`grep -rniE "select|fetch|query|where|session\.|cursor\." <源码目录> <测试目录>` — 写明新增字段/模型会影响哪些查询与读取点；若有不确定项，写 `[NEEDS CONFIRMATION: 具体查询路径]` 并升级给人，禁止自行填空
- 复用位置：不适用（新增项）
- Blast Radius：不适用（新增项）
- 回归契约：不适用（新增不改既有行为）
- 回归验证：新测试 test_renewal_extends_30d（本设计单元测试）

## C-03 — 支付回调签名变更

- parent：RS-02
- 需求侧：RQ-02 幂等回调
- 现状侧：`billing/payment_delegate:30` `handleCallback(callback)` 当前无幂等键参数
- 勘察证据：LSP find-references `handleCallback` 命中 6 处；`grep -rn "PaymentDelegate" <源码目录> <测试目录>` 命中 9 处
- 变更分类：调整
- 判定依据：现有签名能收回调但无法判重，必须扩展参数；属既有行为改变
- 现状语义：支付网关回调 → `handleCallback(callback)` → 验签后直接写回调日志并触发业务处理；重复回调会再走一遍处理（无幂等键）
- 行为证据：基线测试 test_payment_delegate_legacy 覆盖老回调解析；`grep -rn "PaymentDelegate" <源码目录> <测试目录>` 命中 9 处调用点
- 账本依据：H-03、H-04
- 意图判定：有意（依据：现有实现与 test_payment_delegate_legacy 保留无幂等键的老回调兼容，见 ADR-0003）
- 活跃性：活跃 — 支付回调 Happy Path 必经该入口（R1 命中 6 处调用方）
- 搜索记录：不适用（调整项）
- 复用位置：不适用（调整项）
- 回归契约：REG-01（调用方兼容）/ REG-02（老回调日志可读）
- 回归验证：新增 test_callback_no_duplicate + 基线测试 test_payment_delegate_legacy

### Blast Radius（调整项必填，六层逐层写）

- R1 直接调用方：6 处（见勘察证据）— 依据：LSP find-references — 回归点：REG-01
- R2 协议/继承（interface · protocol · 基类 · ABC 实现者）：2 个实现类型 — 依据：`grep -rn "PaymentDelegate" <源码目录> <测试目录>` 命中 — 回归点：REG-01
- R3 状态/事件：无 — 依据：该类型无响应式订阅 / 回调转发 / 事件总线发布 — 回归点：不需
- R4 数据：回调日志表新增字段 — 依据：`storage/callback_log:15`（schema 定义处）— 回归点：REG-02
- R5 构建/接口：PaymentKit 模块对外可见（public / exported / 包外可 import）的协议 — 依据：构建清单（`Package.swift` / `pyproject.toml` / `package.json` / `go.mod` / `build.gradle`）中该模块被主构建目标引用 — 回归点：全量构建
- R6 测试：test_payment_delegate_legacy / test_callback_parse — 依据：`tests/billing/payment_tests` — 回归点：基线测试须仍 PASS

- 数据现实（涉及存量数据时）：回调日志表存量 1.2 万条（脱敏抽样统计），`idempotencyKey` 缺失率 100%；旧 schema 全为 v1，无 v2 数据

---

## Regression Invariant 清单

> REG-xx 同步写入 gwt.md（类型：Regression Invariant），此处只列索引与对应变更项。

| REG | 变更项 | 保护的老行为 | 证据钩子 | 证据强度要求 |
|---|---|---|---|---|
| REG-01 | C-03 | 老回调签名调用方仍能收到回调 | test_payment_delegate_legacy | auto |
| REG-02 | C-03 | 老回调日志数据可读 | test_legacy_callback_log | auto |

# REALITY AUDIT — {FEATURE_NAME}

> SURVEY 阶段产物。**只读盘点**：记录需求到来之前代码的实际状态，以及需求与现状之间的差距。
> 稳定 ID：`C-xx`，一旦分配不复用。**与 traceability.md 平行维护**——追溯矩阵管"需求怎么传下来"，本文件管"代码实际被怎么动"。
> 每条 C 必须挂 parent（L1 的 RS-xx）。分类只能是 复用 / 新增 / 调整 三者之一。

## 基线快照

> 改动前记录，事后才能证明"没改坏"。命令必须来自 CHARTER，不得现编。

- 分支 / commit：abc123def
- 全量测试命令：{从 AGENTS.md 的命令契约抄 test 槽位，如 `pytest -v` / `xcodebuild test -scheme App ...`}
- 基线日志：baseline_tests.txt（128 个 case）
- 基线结果：128 passed, 0 failed
- 基线构建：PASS
- 勘察时间：2026-12-02

> 「基线日志」必须是**真实存在、逐 case 有状态行**的文件（走 `command-contract.md` 的 `test-log` 槽位导出），
> 它是 VERIFY 阶段 `replay_gate.py` 的唯一输入。只写"128 passed"这种汇总数字，
> 闸门无法逐 case 比对，回归裁决就无从执行——汇总数字只能证明总数，证明不了"原本通过的那条还在"。
>
> N 的口径是「可执行且已通过」的条数，**不是测试框架的 total**：
> jest 的 `8 total`（含 1 skipped、1 todo）要写 6；pytest 的 `5 passed, 2 skipped` 要写 5。
> 数字对不上时先看是不是拿 total 当 N 了，不要改文档去凑。
> 项目确实尚无测试时，写 `基线日志：无（{具体理由}）`，并把回归证明降级为 manual 登记在残余风险里。

## C-01 — 续费状态机复用

- parent：RS-01
- 对应设计单元：DS-01
- 需求侧：RQ-01 会员续费主流程
- 现状侧：Sources/Billing/RenewalService.swift:42 `RenewalService.renew()` — 支持单次续期，不支持到期后延长
- 勘察证据：`rg "func renew" Sources/` 命中 2 处；LSP find-references `RenewalService.renew` 命中 4 处；阅读实现确认语义
- 变更分类：复用
- 判定依据：RenewalService 的支付调用与校验逻辑语义完全吻合，可直接复用；延长期限部分另立 C-02
- 复用位置：Sources/Billing/RenewalService.swift:42（支付校验段），语义吻合理由：同样校验订阅状态与支付回调签名
- 搜索记录：不适用（复用项）
- 影响半径：不适用（复用项不改符号）
- 回归契约：不适用（复用项不改既有符号，既有测试 test_renewal_basic 覆盖）
- 回归验证：基线测试 test_renewal_basic 为 PASS

## C-02 — 有效期延长逻辑

- parent：RS-01
- 对应设计单元：DS-01
- 需求侧：RQ-01 到期后延长 30 天
- 现状侧：Sources/Billing/Subscription.swift:88 `expiresAt` 为只读计算属性，无延长方法
- 勘察证据：`rg "expiresAt|extend|renew" Sources/Billing/` 命中 7 处；LSP find-references `expiresAt` 命中 11 处，均只读，无写入点
- 变更分类：新增
- 判定依据：代码库不存在延期方法，且 `expiresAt` 无外部写入路径，确为新增能力
- 搜索记录：`rg "extend|renew|expire" Sources/ Tests/` — 命中均为展示逻辑与上述只读属性，无同类实现；`find . -iname '*renew*'` 仅命中 RenewalService
- 查询路径：`rg "SELECT|fetch|query|where" Sources/ Tests/` — 写明新增字段/模型会影响哪些查询与读取点；若有不确定项，写 `[NEEDS CONFIRMATION: 具体查询路径]` 并升级给人，禁止自行填空
- 复用位置：不适用（新增项）
- 影响半径：不适用（新增项）
- 回归契约：不适用（新增不改既有行为）
- 回归验证：新测试 test_renewal_extends_30d（本设计单元测试）

## C-03 — 支付回调签名变更

- parent：RS-02
- 对应设计单元：DS-02
- 需求侧：RQ-02 幂等回调
- 现状侧：Sources/Billing/PaymentDelegate.swift:30 `didReceive(callback:)` 当前无幂等键参数
- 勘察证据：LSP find-references `didReceive(callback:)` 命中 6 处；`rg "PaymentDelegate" Sources/ Tests/` 命中 9 处
- 变更分类：调整
- 判定依据：现有签名能收回调但无法判重，必须扩展参数；属既有行为改变
- 搜索记录：不适用（调整项）
- 复用位置：不适用（调整项）
- 回归契约：REG-01（调用方兼容）/ REG-02（老回调日志可读）
- 回归验证：新增 test_callback_no_duplicate + 基线测试 test_payment_delegate_legacy

### 影响半径（调整项必填，六层逐层写）

- R1 直接调用方：6 处（见勘察证据）— 依据：LSP find-references — 回归点：REG-01
- R2 协议/继承：2 个 conforming types — 依据：`rg "PaymentDelegate" Sources/ Tests/` 命中 — 回归点：REG-01
- R3 状态/事件：无 — 依据：类中无 @Published/delegate 转发 — 回归点：不需
- R4 数据：回调日志表新增字段 — 依据：Sources/Storage/CallbackLog.swift:15 — 回归点：REG-02
- R5 构建/接口：PaymentKit module 的 public 协议 — 依据：Package.swift 中该 module 被主 target import — 回归点：全量构建
- R6 测试：test_payment_delegate_legacy / test_callback_parse — 依据：Tests/Billing/PaymentTests.swift — 回归点：基线测试须仍 PASS

---

## 回归不变式清单

> REG-xx 同步写入 gwt.md（类型：回归不变式），此处只列索引与对应变更项。

| REG | 变更项 | 保护的老行为 | 证据钩子 | 证据强度要求 |
|---|---|---|---|---|
| REG-01 | C-03 | 老回调签名调用方仍能收到回调 | test_payment_delegate_legacy | auto |
| REG-02 | C-03 | 老回调日志数据可读 | test_legacy_callback_log | auto |

## 改动后核对

- [ ] 全量测试命令与基线快照一致
- [ ] 全量测试结果：{__ passed, __ failed}，与基线对比无新增 FAIL
- [ ] 每个调整项的影响半径六层齐全，每层有依据
- [ ] 影响半径内所有"有"的点都有 REG 或既有测试引用
- [ ] 每个 REG 在 evidence.md 中有 auto/review 强度的证据
- [ ] `check_reality.py reality-audit.md gwt.md` 通过

# DESIGN 操作卡（必读）

> 这是 DESIGN 阶段的**操作卡**：照它写出能过 DESIGN 门禁（G2）的 `workorders.md` 与 `gwt.md`，
> 并在 `traceability.md` 补 `## L2 实施设计` / `## L3 验收契约` 两张摘要表。链接 L1→L2 / L2→L3 由
> `rollup_coverage.py` 从 `workorders.md` / `gwt.md` 的单元块头（`parent` / `关系` / `类型`）直接派生，
> **不另写链接表**。为什么这样要求与完整反例见按需文档
> `references/DESIGN/design.md`。**强制前置：已完成 SURVEY**（没有 `reality-audit.md` 不写设计）。
> 两种模式同一规则：本阶段由 Designer 按角色卡执行（`references/roles/designer.md`；`single` 下同一 agent 按卡自查）。

## 产出三件

| 文件 | 落点（模板） | 谁裁决 |
|---|---|---|
| `workorders.md`（L2 实施设计，并指向 `gwt.md` 的 L3 契约） | `.trustee/DESIGN/workorders.md`（`assets/DESIGN/workorders.template.md`） | `check_units.py workorders.md` + `check_granularity.py` |
| `gwt.md`（AC / REG 验收契约） | `.trustee/DESIGN/gwt.md`（`assets/DESIGN/gwt.template.md`） | `check_units.py gwt.md` + `check_reality.py reality-audit.md gwt.md`（调整项的 `- 回归契约：REG-xx` 与 REG 块双向对齐） |
| `traceability.md` 的 L2/L3 摘要表 | 同 SPEC 那份，补 `## L2 实施设计`（parent / 关系）与 `## L3 验收契约`（parent / 类型）；链接 L1→L2 / L2→L3 由块头派生，不手写链接表 | `check_units.py`（DS/AC 须在矩阵里）+ `rollup_coverage.py`（覆盖缺口归零） |

记门禁：`loopctl.py gate DESIGN pass`（按槽位表一次裁决 DESIGN 全部待过槽位）（两份必须一起记；拿不准先 `--dry-run`）。

## workorders.md —— 每个设计单元一块 `## DS-01 — {设计单元名}`

```
- parent：RS-01
- 关系：[解释] / [补充]            ← 二选一；[新增] 必须先回写 `spec.md`（SPEC）并注明来源
- 目标：{一句话可验证的结构性成果}
- 规模：{行数估算，≤200}     依赖：无 / DS-xx（必须在本文件内有定义且无环）
- 可并行：是 / 否
```

### 改动边界（必填）
`- 会改的模块：…` / `- 明确不能动的模块：…（+原因）`
路径以**需求工作区根**为基准（多仓带仓前缀 `server/src/a.py`）。`gate IMPLEMENT` 的对账口径是**两张符号表的「文件」列**与本轮现算的改动清单——改了没声明是设计漏判，声明了没改是设计无进展，所以计划改的文件要落到新增/既有符号表的「文件」列里；本节的「改动边界」是范围说明，`gate VERIFY pass` 的暂存区范围检查才把它和「测试分层」里的路径也算作已申报。

### 接口契约（必填）
`- 数据结构：…` / `- 模块依赖变化：…`

### 片内结构（四行缺一不可；空话「按需 / 视情况 / 合理」会被拒）
`- 归属与触达：…`（状态/缓存/并发原语/连接由哪个类型唯一持有，另一层通过什么调它）
`- 不在这一层做：…` / `- 函数与错误：…` / `- 依赖方向：…`

跨片看「同一件事是否只有一个持有者」：按关注点（并发控制 / 状态与缓存 / 事务 / 呈现 / 重试）
归族，同一族出现两个 owner 直接拒。

### 现状勘察（必填，来自 SURVEY）
```
- 基线快照：{commit + 全量测试基线结果，引用 reality-audit.md}
- 关联变更项：C-01 / C-02
- 变更分类：复用 / 新增 / 调整（多项分别列）
- 复用检查：{本片要接的能力在代码 / 依赖 / `## 现有能力地图` 里找过什么（别名 / 入口 / 既有组件，带 C-xx / Q-xx / 文件:行号 锚点），复用了什么；没有可复用的也要写检索依据}
- 复用点（若有）：{文件:行号，不重复实现}
- 调整项（若有）：{C-xx → Blast Radius 见 reality-audit.md；回归契约见 REG-xx}
```
缺「关联变更项：C-xx」会被拒（凭空设计）；缺 `- 复用检查：` 或其内容没有锚点也会被拒——
`reality-audit` 的 `## 需求现状盘查` 说「已实现 / 可复用」的需求点，这里要落到具体 DS（已实现项只设计验证，不重做）。

### 新增符号（对外形态）—— 表
`| 符号 | 形态 | 文件 | 可见性 | 调用方数 | 不做的代价 |`
- 调用方数必须是数字；「不做的代价」写具体场景并带可核对锚点（调用方符号 / RS-xx / `文件:行号`），无锚点的「以后要扩展 / 方便复用 / 解耦」会被拒；
- 没有新增写一行 `- 无新增符号：<理由>`。

### 既有符号（本片改动）—— 表
`| 符号 | 动作 | 文件 | 调用方数 | 为什么改 |`
- 动作限枚举：改签名 / 改职责 / 改命名 / 改语义 / 合并 / 拆分 / 移动 / 删除 / 降级；
- 「为什么改」带可核对锚点（`文件:行号` / 符号 / `DS-xx` / `RS-xx` / 缺陷编号），无锚点会被拒；
- 没有既有改动写 `- 无既有符号改动：<理由>`。

### 设计意见（落不到行的）
`| 意见 | 符号 | 处置 | owner |`，每片 ≤3 条（超只警告）；意见必须钉到具体符号（标识符名 = 类/函数/类型标识符，不能用「整体结构」这类说法），处置为 `已改` / `不改：<为什么现状成立>`。

- 变更项承接：每个 `C-xx` 至少被一个设计单元的 `- 关联变更项：C-xx` 引用（与 SURVEY 的 C 一一承接，DESIGN 门禁校验）。

### 其余必填小节
`### 状态流转`（状态机、迁移条件、并发/顺序语义；图只作派生）· `### 异常与恢复`（失败/超时/重试/回滚）·
`### 测试分层`（各层证明什么）· `### 技术选型与取舍`（背景/约束、选项与代价、决定、后果与复看条件；无选型写「沿用既有：…」）·
`### 风险触发的设计补充`（安全/隐私、可观测性、兼容与迁移、高风险失效、架构适应度函数——逐项写或「未命中：<理由>」）·
`### 验收契约指针`（只列 `AC-xx` ID，不写 GWT 内容，且必须真指向存在的 AC）·
`## 实施顺序（会话切片）`（Wave 按依赖与风险降序；一次会话一个单元；**不另建** `tasks.md`）。

## gwt.md —— 每条验收契约一块 `## AC-01a — {名}`（或 `## REG-01 — {名}`）

```
- parent：DS-01               ← 必须存在
- 对应需求：RS-01              ← 必须存在（`spec.md` / 追溯层 L1 的 RS-xx）
- 维度：D-DOMAIN
- 类型：Happy Path / 边界 / 异常 / Regression Invariant
- Contract Edge：CT-01   验证侧：生产侧（或消费侧）   ← 被本轮改动触及的 CT 两侧各要 AC
- 端到端：E2E-01                              ← 本轮交付面内每条 E2E 至少一条 AC
- 起始状态：S-02                              ← spec 里每个非基准 S 至少被一条 AC 引用
- Given … / When … / Then …
- 证据钩子：{测试函数名或手工走查方式}
```

- 每条 GWT 必须有 parent（DS-xx）、对应需求（RS-xx）、类型、Given-When-Then、证据钩子；
- 被本轮改动触及的每条 `CT-xx`：**生产侧、消费侧各至少一条 AC**（`- Contract Edge：CT-xx` + `- 验证侧：生产侧|消费侧`；一条 AC 只验一侧，两侧要验就写两条）；
- 本轮交付面内要闭合的每条 `E2E-xx` 至少一条 AC（`- 端到端：E2E-xx`）；
- `spec.md` Flow Views 声明「用」的每个 `UF-xx` / `SF-xx` 至少被一条 AC 引用：验它的 AC 写 `- User Flow：UF-xx` / `- Screen Flow：SF-xx`（可并列）；引用的 ID 必须在 `spec.md` Flow Views 里存在（`check_units.py` 双向核对）；
- `REG-xx` Regression Invariant：必须单独成块，且写 `- 变更项：C-xx`、`- 基线依据：…`、`- 证据强度要求：auto / review`（`self` 不计入）；
- **失败样例表**必填（防测试只认正确路径）；
- `traceability.md` 的 L1→L2、L2→L3 覆盖缺口必须归零（每个 RS 有 DS，每个 DS 有 AC）。

## 核心约束（写之前知道）

- 设计单元承载**结构**（模块/接口/状态/依赖/规模），GWT 承载**行为**（Given-When-Then）；GWT 里不写实现方案，DS 里不写验收细节。
- 切片按**风险**排序：先做能验证最大风险的最薄垂直切片（可跨层，仍以总量 ≤200 行为限）；单次变更目标 ≤200 行、>3 个文件就拆（只警告，但是该拆的信号）；一次会话只做一个设计单元。
- 不确定的技术假设先写**限时 spike**（要回答的问题、上限、结论落点写清；spike 产出是信息，不计交付证据）。
- 风险触发项（认证/授权、敏感数据、对外接口、存量迁移、并发/计费）定稿前先写一页**轻量 pre-mortem**
  （写进 `### 风险触发的设计补充`；最可能怎么失败？哪条验收能抓住？抓不住就补 BR/AC/REG）。
- 设计期不改代码（只读调研）；规格有歧义先回 SPEC，不自行决定。

## 常见被拒 → 修法

| 报错 / 缺口 | 修法 |
|---|---|
| 缺 parent / 关系标记 / 骨架占位未改 | 每个 DS 补 `- parent：RS-xx` 与 `[解释]/[补充]/[新增]`；替换全部占位符 |
| 片内结构缺行或写「按需/视情况/合理」 | 四行逐项写具体归属、排除职责、错误契约、依赖方向；值要带可核对锚点（调用方/类型名/`文件:行号`/ID） |
| 缺「现状勘察」/ 未引用 `C-xx` | 补一节并写 `- 关联变更项：C-xx` |
| 缺 `- 复用检查：` / 无锚点 / 只写「已确认无重复」 | 写清按别名/入口/能力地图找过什么（带 C-xx / Q-xx / 文件:行号）、复用了什么或为什么没有可复用实现 |
| 需求现状盘查标了「已实现」但 DS 仍大改特改 | 先核 `reality-audit.md` 的 C 分类；已实现项只设计验证，不重做 |
| 新增符号表缺调用方数 / 理由无锚点 | 填数字；「不做的代价」写具体调用点并带锚点 |
| 既有符号动作不在枚举 / 缺调用方数 / 「为什么改」无锚点 | 用枚举里的动作；填调用方数并写带锚点的理由 |
| 设计意见超过 3 条 / 未钉符号 | 砍到 ≤3 条并把意见钉到具体符号与 owner；落得到行的写进接口契约 |
| 验收契约指针指向不存在的 AC | 只列 `gwt.md` 里真实存在的 `AC-xx` |
| GWT 缺 parent / 对应需求 / GWT 三要素 / 证据钩子 | 逐项补齐 |
| 被触及 CT 缺生产侧或消费侧 AC | 每条 CT 两侧各写一条 AC（`验证侧` 写清哪一侧） |
| E2E 无 AC / `S-xx` 未被引用 | 补 `- 端到端：E2E-xx` / `- 起始状态：S-xx` |
| 声明用的 `UF-xx` / `SF-xx` 没有任何 AC 引用 / AC 引了不存在的 UF/SF | 在验它的 AC 写 `- User Flow：UF-xx` / `- Screen Flow：SF-xx`；ID 只写 `spec.md` Flow Views 里真实存在的 |
| 缺失败样例表 / REG 缺变更项 | 填失败样例表；REG 写 `- 变更项：C-xx` |
| `reality-audit` 引用了 REG-xx，但 `gwt.md` 无此 Regression Invariant（或挂到别的 C-xx） | 在 `gwt.md` 补 `## REG-xx` 块（`- 变更项：C-xx`、`- 类型：Regression Invariant`、`- 证据强度要求：auto/review`），或回 SURVEY 改 `- 回归契约：`；两处必须指向同一个 C-xx |
| 两段覆盖缺口 > 0 | 每个 RS 要有一个 DS 挂上 `parent：RS-xx`；每个 DS 要有一条 AC 挂上 `parent：DS-xx`（链接由这两个块头派生，不去填表） |

## 写得好是什么样（先看范本再动笔）

两段正例摘自填好并过全部门禁的 `selftest/cases/golden/.trustee/DESIGN/`（模板头也指向它，可整份看）。

**DS 怎么拆、边界怎么收**（`golden/.trustee/DESIGN/workorders.md` 的 DS-01，节选）：

```text
## DS-01 — 续费延长单元
- parent：RS-01
- 关系：[解释]
- 目标：复用既有支付校验，新增"顺延 30 天"写入方法，并对重复回调做幂等
- 规模：90
- 依赖：无
### 改动边界
- 会改的模块：Sources/BillingCore/Subscription.swift（新增延长方法）、CheckoutFlow.swift（调用点）
- 明确不能动的模块：LegacyAdapter.swift — 存量解码口径属 RS-02，另由 DS-02 处理
### 片内结构
- 归属与触达：RenewalStateMachine 唯一持有状态迁移与幂等键；SubscriptionService 只调 stateMachine.advance，不自建队列、不缓存状态
- 不在这一层做：Service 不做幂等判断、不重试、不直接改存储
### 现状勘察（来自 SURVEY）
- 关联变更项：C-01、C-02
- 复用检查：按 reality-audit 的 C-01 结论核对既有实现（查过别名与入口，无重复实现）
```

**GWT 与失败样例怎么想**（`golden/.trustee/DESIGN/gwt.md` 的 AC-01b + 失败样例表，节选）：

```text
## AC-01b — 重复回调只延长一次
- parent：DS-01
- 对应需求：RS-01
- 类型：异常
- 维度：D-DOMAIN
- Given：同一 paymentId 的回调已处理过
- When：回调重复到达
- Then：到期日不变，接口返回 false，且不产生第二次写入
- 证据钩子：`swift test --filter test_duplicate_callback`
- 证据强度：auto

## 失败样例（必填，防测试只认正确路径）
| 场景 | 输入 | 期望失败方式 |
|---|---|---|
| 超出宽限期 | 到期后第 8 天续费 | 不走顺延分支，从当前时间起算 |
| 支付校验失败 | 签名不匹配的回调 | 不写 expiresAt，返回 false |
| 迁移重复执行 | 同一迁移跑两次 | 第二次结果与第一次一致 |
```

## 按需再读（触发才读）

- `references/DESIGN/design.md`：片内结构四行与跨片 owner 冲突的完整理由、按风险加查表、隐性约束清单；
- `references/crosscut/granularity-ladder.md`：觉得写完了但下游无法执行时；
- `references/crosscut/layer-model.md`：争 L2 与 L3 边界时。

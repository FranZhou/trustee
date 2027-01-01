# TRACEABILITY — {FEATURE_NAME}

> 五层追溯矩阵（L0–L4 是追溯层，不是阶段或目录）。稳定 ID 一旦分配不复用、不重编号。
> 变更时新增条目并标注替代关系，不改写历史 ID。
> **平行文件**：`reality-audit.md`（SURVEY 阶段）记录代码现状与变更分类，本文件与它交叉核对——
> 设计单元须引用 C-xx，调整项的 REG-xx 须进入 `gwt.md`（L3）并有证据。
>
> **链接 L1→L2 / L2→L3 不在本文件手写**：`rollup_coverage.py` 从 `workorders.md` 的 DS 块
> （`parent` / `关系`）与 `gwt.md` 的 AC/REG 块（`parent` / `类型`）直接派生，同一事实只写一次。
> 本文件仍写 L0 清单、`链接 L0→L1`（RQ→RS 的唯一载体）与各层摘要表。
>
> **追溯层语义**：每条追溯层都是上一条的解释与补充。链接必须标关系：
> - `解释`：把上游模糊处说清，不改变意图
> - `补充`：加边界/异常/接口等细节，不扩大行为
> - `新增`：上游没有的内容——**必须先回写上游槽位并注明来源**，否则视为需求漂移
>
> **版本语法（防旧绿为新版背书）**：条目 ID 可带版本 `RS-01@2`，省略 `@` 视为 `@1`。
> 条目内容发生实质变更时，把版本号 +1，**其余位置一律不改**：
> - 指向旧版的链接被判 `predated`，不计入覆盖 → 必须重新确认覆盖关系并改成新版
> - 指向旧版的证据被判 `outdated`，不计分 → 必须重跑并登记新证据
> - 同 ID 同版本重复定义判 `duplicate`；表内 parent 与 `workorders.md` / `gwt.md` 的 parent 不一致判 `unwanted`（挂错上游）
> - 上游未 reviewed 时，其下游证据判 `transitive defect`，不计入完成度


## 原文条款

> **分母在这里，不在下面的 RQ 表里。** `check_l0.py` 自己把 `raw.md` 切成句子，
> 要求每一句都在本表有一个去向——因为「RQ 少写一条」时，覆盖缺口仍然是 0：
> 没被写进 RQ 的那句话根本不在分母里。这就是实测中把「确认 / 取消 / 关闭」
> 全漏掉却全绿的原因。
>
> 去向只有四种：`RQ-xx`（本轮承接）/ `本轮不做` / `另一轮: <切片名>` / `非需求`（背景、示例）。
> 后三种都必须写依据——**拒绝一句原文，和承接一句原文一样需要理由**。
> 需求横跨多个端 / 仓库时，别端的条款仍写在这本账本里（去向 `RQ-xx` 或 `另一轮` / `本轮不做`）；
> 它属于链路的哪一片、本轮改不改，写在 `spec.md` 的「链路分片（SL）」里，不再单开「他端」去向。
> 锚点会被按字符覆盖率核对：只摘半句，后半句会以「没进账本」报出来。

| 条款 | 原文片段 | 去向 | 依据 |
|---|---|---|---|
| CL-01 | {逐字引用一句原文，长句可拆成两行} | RQ-01 | {为什么归到这条 / 为什么本轮不做} |
| CL-02 | {另一句} | 本轮不做 | {谁决定的、什么时候做} |

## L0 干系人需求

| ID | 摘要 | 来源 | 证据锚点 |
|---|---|---|---|
| RQ-01 | {把干系人需求拆成原子条目} | {需求文档 3.2 / 会议记录} | {docs/req.md#原文片段 或 docs/req.md:行号} |
| RQ-02 | ... | ... | ... |

> 证据锚点由 `check_l0.py` 在 SPEC 门禁裁决：路径必须存在，片段必须在原文里逐字出现。
> 原文指纹由 kickoff 写入 `.trustee/state.json` 的 `l0.sha256`，改动原文必须走变更记录。

## L1 需求规格

| ID | 类型 | 摘要 | 评审 |
|---|---|---|---|
| RS-01 | req | {对 RQ-01 的初解释} | approved |
| RS-02 | constraint | {设计约束：必须离线可用 / 必须兼容的最低运行环境 等不可协商项} | draft |

> 评审状态词表：`draft` / `proposed` / `approved` / `rejected`（旧 `reviewed` 等价 approved，保持兼容）。
> 需要显式限定下游类型时可加 `Needs` 列（如 `dsn, impl, utest`）；未标类型时靠 ID 前缀隐含。

## L2 实施设计

| ID | parent | 关系 | 摘要 | 规模 | 依赖 | 变更项 |
|---|---|---|---|---|---|---|
| DS-01 | RS-01 | 解释 | {模块划分/接口/状态机} | 120 | 无 | C-01 / C-02 |
| DS-02 | RS-02 | 解释 | {把幂等约束落成存储结构} | 80 | DS-01 | C-03 |

## L3 验收契约

| ID | parent | 类型 | Acceptance Criteria（Given-When-Then） | 证据钩子 |
|---|---|---|---|---|
| AC-01a | DS-01 | Happy Path | Given... When... Then... | test_renewal() |
| AC-01b | DS-01 | 边界 | Given 重复... When 再次... Then 不叠加 | test_idempotent() |
| AC-01c | DS-01 | 异常 | Given 支付超时 When 回调重试 Then 不重复发放 | test_timeout() |
| AC-02a | DS-02 | 异常 | Given 权益更新失败... Then 待补偿 | test_compensation() |
| AC-02b | DS-02 | Happy Path | Given {页面} When 四态 Then 状态呈现+设计稿标注一致 | {界面/交互证据：UI 自动化 / 走查 / 快照比对等} |
| REG-01 | DS-01 | Regression Invariant | Given 旧版缓存v1 When 升级后读取 Then 与升级前一致 | test_legacy_cache_read() |

## L4 实现证据

| ID | 关联AC | 结果 | 强度 | 说明 |
|---|---|---|---|---|
| EV-01 | AC-01a | PASS | auto | `{test 槽位} --filter renewal` |
| EV-02 | AC-01b | PARTIAL | manual | {人工观察/走查产物，边界未覆盖} |

结果: PASS / PARTIAL / FAIL / BLOCKED　强度: auto / manual / review / self
BLOCKED 只用于「依赖未就绪、这一轮证明不了」（`BLOCKED: 依赖 <SL-xx|CT-xx> 未就绪（说明）`，目标必须是「另一轮/不做」链片或不在本轮交付面内的 Contract Edge，同时要在 evidence.md 的「残余风险」里逐条登记）；0 分，与 FAIL 区分开是因为处置方向不同。
关联 AC 若已升版，须写成 `AC-01a@2`；仍写旧版会被判 `outdated` 而不计分。


## L0→L1 解释契约

> 每条 RQ 的解释必须先由 generator 提案、再由独立 evaluator 裁决到一致，才能写完整规格。
> 裁决只认 agreed / approved（中文可用「已裁决」）；draft 不算通过。

| RQ | generator 提案 | evaluator 裁决 | 验证钩子 |
|---|---|---|---|
| RQ-01 | {我把这句理解成什么可观测行为} | agreed | {RS-01 / AC-01} |

## 链接 L0→L1

| L0 | L1 | 关系 | 解释/补充内容 |
|---|---|---|---|
| RQ-01 | RS-01 | 解释 | {把原文哪句解释成什么} |
| RQ-01 | RS-02 | 解释 | {设计约束来自 RQ-01 的哪条要求} |
| RQ-02 | RS-01 | 补充 | {补了什么边界，来自哪条约束} |

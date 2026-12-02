# TRACEABILITY — {FEATURE_NAME}

> 五层工件追溯矩阵。稳定 ID 一旦分配不复用、不重编号。
> 变更时新增条目并标注替代关系，不改写历史 ID。
> **平行文件**：`reality-audit.md`（SURVEY 阶段）记录代码现状与变更分类，本文件与它交叉核对——
> 设计单元须引用 C-xx，调整项的 REG-xx 须进入 L3 并有证据。
>
> **层级语义**：每层都是上一层的解释与补充。链接必须标关系：
> - `解释`：把上层模糊处说清，不改变意图
> - `补充`：加边界/异常/接口等细节，不扩大行为
> - `新增`：上层没有的内容——**必须先回写上层并注明来源**，否则视为需求漂移
>
> **版本语法（防旧绿为新版背书）**：条目 ID 可带版本 `RS-01@2`，省略 `@` 视为 `@1`。
> 条目内容发生实质变更时，把版本号 +1，**其余位置一律不改**：
> - 指向旧版的链接被判 `predated`，不计入覆盖 → 必须重新确认覆盖关系并改成新版
> - 指向旧版的证据被判 `outdated`，不计分 → 必须重跑并登记新证据
> - 同 ID 同版本重复定义判 `duplicate`；表内 parent 与链接表不一致判 `unwanted`（挂错上层）
> - 上游未 reviewed 时，其下游证据判 `transitive defect`，不计入完成度


## L0 干系人需求

| ID | 摘要 | 来源 | 证据锚点 |
|---|---|---|---|
| RQ-01 | {把干系人需求拆成原子条目} | {需求文档 3.2 / 会议记录} | {docs/req.md#原文片段 或 docs/req.md:行号} |
| RQ-02 | ... | ... | ... |

> 证据锚点由 `check_l0.py` 在 SPEC 门禁裁决：路径必须存在，片段必须在原文里逐字出现。
> 原文指纹由 kickoff 写入 `.ai-workflow/state.json` 的 `l0.sha256`，改动原文必须走变更记录。

## L1 需求规格

| ID | 类型 | 摘要 | 评审 |
|---|---|---|---|
| RS-01 | req | {对 RQ-01 的初解释} | approved |
| RS-02 | constraint | {设计约束：必须离线可用 / 兼容 iOS 15 等不可协商项} | draft |

> 评审状态词表：`draft` / `proposed` / `approved` / `rejected`（旧 `reviewed` 等价 approved，保持兼容）。
> 需要显式限定下游类型时可加 `Needs` 列（如 `dsn, impl, utest`）；未标类型时靠 ID 前缀隐含。

## L2 实施设计

| ID | parent | 关系 | 摘要 | 规模 | 依赖 | 变更项 |
|---|---|---|---|---|---|---|
| DS-01 | RS-01 | 解释 | {模块划分/接口/状态机} | 120 | 无 | C-01 / C-02 |
| DS-02 | RS-02 | 解释 | {把幂等约束落成存储结构} | 80 | DS-01 | C-03 |

## L3 验收契约

| ID | parent | 类型 | 验收标准（Given-When-Then） | 证据钩子 |
|---|---|---|---|---|
| AC-01a | DS-01 | 主路径 | Given... When... Then... | test_renewal() |
| AC-01b | DS-01 | 边界 | Given 重复... When 再次... Then 不叠加 | test_idempotent() |
| AC-01c | DS-01 | 异常 | Given 支付超时 When 回调重试 Then 不重复发放 | test_timeout() |
| AC-02a | DS-02 | 异常 | Given 权益更新失败... Then 待补偿 | test_compensation() |
| AC-02b | DS-02 | 主路径 | Given {页面} When 四态 Then 状态呈现+设计稿标注一致 | {UI 测试}+设计走查(manual) |
| REG-01 | DS-01 | 回归不变式 | Given 旧版缓存v1 When 升级后读取 Then 与升级前一致 | test_legacy_cache_read() |

## L4 实现证据

| ID | 关联AC | 结果 | 强度 | 说明 |
|---|---|---|---|---|
| EV-01 | AC-01a | PASS | auto | `{test 槽位} --filter renewal` |
| EV-02 | AC-01b | PARTIAL | manual | 模拟器走查，边界未覆盖 |

结果: PASS / PARTIAL / FAIL　强度: auto / manual / review / self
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

## 链接 L1→L2

| L1 | L2 | 关系 | 来源/回写记录 |
|---|---|---|---|
| RS-01 | DS-01 | 解释 | {把 RS-01 的哪个需求展开成设计单元} |
| RS-02 | DS-02 | 解释 | {把约束落成结构：幂等存储设计} |

## 链接 L2→L3

| L2 | L3 | 类型 | 说明 |
|---|---|---|---|
| DS-01 | AC-01a | 主路径 | {设计单元目标的主路径验收} |
| DS-01 | AC-01b | 边界 | {补幂等边界，来自验收发现} |
| DS-01 | AC-01c | 异常 | {失败路径验收} |
| DS-02 | AC-02a | 异常 | {失败补偿路径} |
| DS-02 | AC-02b | 主路径 | {D-VISUAL+D-INTERACTION 四态与视觉验收，走查类证据} |
| DS-01 | REG-01 | 回归不变式 | {保护老行为，来自 C-01 影响半径} |

## 门禁记录

- [ ] L0 覆盖缺口 = 0（每条干系人需求有 L1 承接）
- [ ] L1 覆盖缺口 = 0（每条需求规格条目有设计单元承接）
- [ ] L2 覆盖缺口 = 0（每个设计单元有验收契约承接）
- [ ] 无孤儿节点（反向追溯：每条 RS/DS/AC 都有上层来源，`rollup_coverage.py`）
- [ ] 无 `predated` 链接、无 `outdated` 证据（升版后旧绿不得为新版背书）
- [ ] 无 `duplicate` 重复定义、无 `unwanted` 挂错上层、无 `transitive defect`（上游未定稿）
- [ ] 每个调整类变更项（C-xx）有 REG 回归不变式承接（`check_reality.py`）
- [ ] 全量测试结果与基线快照一致，无新增 FAIL
- [ ] 完成度报告已审阅，无冲突证据


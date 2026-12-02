# SPEC 阶段：需求的澄清与补充（AC-centric SDD）

## 核心目标

**SPEC 只做一件事：把干系人需求澄清、补充成一份"验收标准（AC）为核心"的可判定规格。** 不写实现方案，不写模块划分（那是 L2 实施设计的事），不写 GWT 契约细节（那是 L3 的事）。对标来源：GitHub Spec Kit / Kiro 的 SDD 三件套——`requirements.md` 用用户故事 + EARS 验收标准组织，`/clarify` 让 AI 反过来审规格列歧义，未定项打 `[NEEDS CLARIFICATION]` 而不是猜。

**层级定位**：本阶段产出 L1（需求的初解释 + AC），供人在十几分钟内 review。同时建立 L0 原子清单（`RQ-xx`）与 L0→L1 链接表写入 `traceability.md`。G1 门禁要求 L0 覆盖缺口为零。

## 规格的组织形态：用户故事 + 验收标准

每条需求（RS-xx）按这个骨架写：

```
### RS-01 — {场景名}
- 维度：D-DOMAIN            ← 变更维度标签，见 change-dimensions.md
- 故事：作为{角色}，我想要{能力}，以便{价值}
- AC：When {触发条件}，the system shall {可观测行为}
- 边界：If {异常条件}，then the system shall {失败行为}
- 证据：{测试函数名 / 走查方式}
```

**AC 用 EARS 句式**（对标 Kiro requirements.md）：

| 模式 | 句式 |
|---|---|
| 事件触发 | When {事件}，the system shall {行为} |
| 状态约束 | While {状态}，the system shall {行为} |
| 条件分支 | If {条件}，then the system shall {行为} |
| 常驻行为 | The {组件} shall {行为} |
| 可选配置 | Where {配置启用}，the system shall {行为} |

GWT（Given-When-Then）是 AC 的合法表达形式，在 spec 里可以作 AC 摘要；但**详细的 验收契约（含失败样例表、REG）在 L3 展开**——spec 只保留每条 R 一条主 AC + 边界 AC，控制篇幅。

**规模纪律（对标 SDD 实践）**：单份规格 ≤ 2000 字 / 1–3 页。超了就拆 feature——规格越长，模型注意力越散、越容易自相矛盾。"范围外"与"范围内"同样重要（负空间）。

## 澄清回合（clarify loop）

规格初稿完成后，**AI 反过来审自己的规格**，这是性价比最高的质量门禁：

1. **列歧义**：逐条扫描下表，每个未定项在规格里打 `[NEEDS CLARIFICATION: {问题}]`，**禁止猜**。
2. **升级/消解**：能从 L0 原文或 CHARTER 消解的直接回写；消解不了的放进"Open Questions"升级给人——**必须是选择题**（2–3 个选项 + 代价 + 推荐项）。
3. **回写**：人答完立即写回规格，删除 `[NEEDS CLARIFICATION]` 标记。
4. **门禁**：G1 前规格里不允许残留任何 `[NEEDS CLARIFICATION`；`check_spec.py` 会拦截。
L0→L1 的原子化与解释同时由 `check_l0.py` 在 SPEC 门禁裁决：每条 RQ 要有原文锚点、被 RS 承接、并在 `traceability.md` 的 `## L0→L1 解释契约` 里得到 agreed/approved。

| hunting 项 | 要找什么 | 处理方式 |
|---|---|---|
| 模糊词 | "尽快""友好""支持常见格式" | 量化为可观测条件 |
| 缺失场景 | 失败、超时、重复、并发、权限不足 | 补一条 AC |
| 冲突规则 | 两个需求同时触发听谁的 | 定优先级写明 |
| 隐藏约束 | 旧接口兼容、数据迁移、合规 | 补进约束条目 |
| **维度混装** | 视觉改动想用逻辑测试验收 | 拆条，各维度各写各的 AC |
| 范围膨胀 | 看似顺手、其实不在本次交付 | 移入非目标 |

写完反过来删——每句话删掉后 Agent 不会犯错的，删掉。

## 变更维度标签（进 SPEC 必打）

每条 RS-xx 必须标维度：`D-VISUAL` / `D-DATA` / `D-DOMAIN` / `D-INTERACTION`（可多选）。**四个维度的验收条件形态完全不同**——数据要迁移 AC，视觉要标注对照走查，领域要失败样例，交互要四态覆盖。写法模板、组合拆条规则（多维拆不了按最高风险 D-DATA > D-DOMAIN > D-INTERACTION > D-VISUAL 验收）见 `references/change-dimensions.md`。**碰了存量数据却标 D-DOMAIN/"新增"，是最危险的伪装**——SURVEY 会交叉印证。契约变更加 `X-INTERFACE`（必须有兼容 AC + REG），质量属性加 `X-NFR`（必须有数字+单位阈值）。

## 验收映射表（spec 末尾必须有）

这是 VERIFY 阶段的输入契约：

| 需求 ID | 维度 | AC 摘要 | 证据类型 | 自动化 / 手工 |
|---|---|---|---|---|
| RS-01 | D-DOMAIN | 续费延长 30 天 | 单元测试 | 自动 |
| RS-02 | D-VISUAL | 续费页间距 16pt 对照设计稿 | 设计走查 | 手工 |

## G1 门禁自检

- [ ] `check_spec.py` 通过（零模糊词、每条 R 有维度 + AC + 证据、无残留 [NEEDS CLARIFICATION）
- [ ] 每条 R 有维度标签，且各维度的强制 AC 齐全
- [ ] 非目标已写，规格 ≤ 2000 字
- [ ] 澄清回合已跑，Open Questions 全部消解
- [ ] 验收映射表完整
- [ ] H1 意图确认卡无人异议（默认沉默即通过；有异议才阻断）

未通过任一项不得进入 SURVEY。变更需求时回到这里改 spec，不要在代码里直接改。

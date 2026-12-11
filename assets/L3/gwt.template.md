# ACCEPTANCE CONTRACTS — {FEATURE_NAME}

> L3 验收契约。回答"怎么证明做对了"，**只写可观测行为，不写实现方案**（那是 L2 实施设计的事）。
> 稳定 ID：`AC-xxa/b/c`，挂在 DS-xx 下。一个设计单元通常有多条验收契约（主路径 / 边界 / 异常）。
> **第四种类型：`REG-xx` 回归不变式**——证明"老行为没被改坏"，来自 SURVEY 阶段的影响半径，与功能验收同等重要。
> 每条验收契约建议带变更维度标签（D-VISUAL/D-DATA/D-DOMAIN/D-INTERACTION）：维度决定证据类型——
> D-VISUAL/D-INTERACTION 必须有走查/snapshot/review 类证据；D-DATA 必须有存量/迁移样例。见 `references/L1/change-dimensions.md`。
> **起始状态（S）**：`spec.md` 的 J 里列了多个合法起点时（`S-01` 基准之外还有 `S-02…`），
> 验其中某一条的 AC 加一行 `- 起始状态：S-02`。`check_units.py` 双向核对：引用的 S 必须在
> spec 里存在，每个非基准 S 至少被一条 AC 引用。只验主路径的 AC 不用写这一行。

## AC-01a — {主路径}

- parent：DS-01
- 对应需求：RS-01 / RQ-01
- 维度：D-DOMAIN
- 类型：主路径
- Given {前置状态}
- When {触发动作}
- Then {可观测结果，必须是能测出来的}
- 证据钩子：{测试函数名或手工走查方式}

## AC-01b — {重复/幂等}

- parent：DS-01
- 对应需求：RS-01 / RQ-02
- 类型：边界
- 起始状态：S-02
- Given {前置状态，含重复条件}
- When {同一动作第 N 次发生}
- Then {不叠加 / 幂等的可观测结果}
- 证据钩子：...

> 上面那行 `- 起始状态：S-02` 不是装饰：它让「进行中的请求再提交一次」这条状态在验收侧
> 真的有人去验。spec 里写了 S-02 而这里没人引用，`check_units.py` 会拒。

## AC-01c — {失败路径}

- parent：DS-01
- 对应需求：RS-01
- 类型：异常
- Given {前置状态}
- When {失败/超时/权限不足}
- Then {可观测的失败行为}
- 证据钩子：...

## AC-02a — {另一设计单元的主路径}

- parent：DS-02
- 对应需求：RS-02
- 类型：主路径
- Given ...
- When ...
- Then ...
- 证据钩子：...

## AC-02b — {页面四态与视觉还原}（维度示例：D-VISUAL + D-INTERACTION）

- parent：DS-02
- 对应需求：RS-02
- 维度：D-VISUAL + D-INTERACTION
- 类型：主路径
- Given 用户进入{页面}
- When 分别处于 加载中 / 空数据 / 失败 / 成功 四态
- Then 每态呈现{具体状态描述}；视觉与设计稿 v1 标注一致（色值/间距逐项核对）
- 证据钩子：{UI 测试锁定四态} + 设计走查清单（manual/review）

## REG-01 — 老回调签名调用方仍收到回调（回归不变式）

- parent：DS-02
- 变更项：C-03
- 对应需求：RS-02
- 类型：回归不变式
- Given 旧版调用方按原签名调用 didReceive(callback:)
- When 新的幂等扩展上线后收到同一回调
- Then 调用方仍收到回调，且只收到一次
- 证据钩子：test_payment_delegate_legacy()
- 基线依据：基线快照 commit abc123def 中该测试为 PASS
- 证据强度要求：auto / review（self 不计入）

## REG-02 — 老回调日志数据可读（回归不变式）

- parent：DS-02
- 变更项：C-03
- 对应需求：RS-02
- 类型：回归不变式
- Given 数据库中存在旧版回调日志记录
- When 升级后读取该记录
- Then 字段值与升级前一致，无迁移失败
- 证据钩子：test_legacy_callback_log()
- 基线依据：基线快照 commit abc123def 中该测试为 PASS
- 证据强度要求：auto / review（self 不计入）

## 失败样例（必填，防测试只认正确路径）

| GWT | 应被判失败的样例 | 期望结果 |
|---|---|---|
| AC-01a | {例如：到期时间已过期} | FAIL / 不续费 |
| AC-01b | {例如：回调间隔超出幂等窗口} | 按规则处理 |

## 门禁

- [ ] 每条 GWT 有 parent（DS-xx）与对应需求（RS-xx）
- [ ] GWT 齐全：每个 W 至少有主路径 + 一条边界或异常
- [ ] 每个调整类变更项（C-xx）都有 REG 回归不变式承接
- [ ] 每条 REG 有变更项（C-xx）、基线依据、证据强度要求（auto/review）
- [ ] Then 全部可观测、可测（无"友好""快速"等模糊词）
- [ ] 失败样例表已填
- [ ] `check_units.py gwt.md traceability.md` 通过

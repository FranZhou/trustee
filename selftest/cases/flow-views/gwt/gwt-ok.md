# GWT — 会员续费延长（golden 样例）

> L3 验收契约。只写"怎么证明做对了、失败长什么样"。
> 类型：Happy Path / 边界 / 异常 / Regression Invariant（REG-xx）。

## AC-01a — 宽限期内续费顺延 30 天

- parent：DS-01
- 对应需求：RS-01
- 类型：Happy Path
- 维度：D-DOMAIN
- 端到端：E2E-01
- User Flow：UF-01
- Screen Flow：SF-01、SF-02
- Given：会员到期日为 D，当前时间在 D 后第 3 天
- When：完成续费且支付校验通过
- Then：到期日变为 D + 30 天，且接口返回 true
- 证据钩子：`swift test --filter test_extend_within_grace`
- 证据强度：auto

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

## AC-01c — 超出宽限期从当前时间重新起算

- parent：DS-01
- 对应需求：RS-01
- 类型：边界
- 维度：D-DOMAIN
- 起始状态：S-02
- Given：会员到期日为 D，当前时间在 D 后第 10 天（超出 7 天宽限期）
- When：完成续费且支付校验通过
- Then：到期日变为付款日 + 30 天，首页提示由「已失效」变为「已生效」
- 证据钩子：`swift test --filter test_expiry_grace_overflow`
- 证据强度：auto

## AC-02a — 存量秒级时间戳读出原值

- parent：DS-02
- 对应需求：RS-02
- 类型：Happy Path
- 维度：D-DATA
- Given：旧版本写入的存量为秒级时间戳 1735689600
- When：升级后读取该记录
- Then：读出的到期时间与写入时刻一致（误差为 0 秒），旧数据不被改写
- 证据钩子：`swift test --filter test_legacy_expiry_read`
- 证据强度：auto

## REG-01 — 旧解码路径仍可读（Regression Invariant）

- parent：DS-02
- 对应需求：RS-02
- 变更项：C-03
- 类型：Regression Invariant
- 维度：D-DATA
- Given：基线中已通过的 test_legacy_adapter 用例
- When：调整解码入口后重跑基线测试
- Then：该用例仍 PASS，且旧记录的到期时间读出不早于调整前
- 证据钩子：基线测试 test_legacy_adapter + 新增 test_legacy_expiry_read
- 证据强度要求：auto
- 基线依据：基线 12 passed 中含 test_legacy_adapter（见 reality-audit.md）

## 失败样例（必填，防测试只认正确路径）

| 场景 | 输入 | 期望失败方式 |
|---|---|---|
| 超出宽限期 | 到期后第 8 天续费 | 不走顺延分支，从当前时间起算 |
| 支付校验失败 | 签名不匹配的回调 | 不写 expiresAt，返回 false |
| 迁移重复执行 | 同一迁移跑两次 | 第二次结果与第一次一致 |

## 门禁

- [x] 每条 AC 有 Given/When/Then、parent、对应需求、类型、证据钩子
- [x] 每条 REG 有变更项（C-xx）、基线依据、证据强度要求
- [x] 失败样例表覆盖 Happy Path 之外的场景

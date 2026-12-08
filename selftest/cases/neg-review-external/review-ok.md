# REVIEW — 订阅续费延长

- 审查者：独立 Reviewer（未参与实现）
- 审查时间：2026-12-04T22:30:00+08:00

## 审查输入

- 看了：`raw.md` 原文、`spec.md` 的 RS-01/RS-02 与 BR-01、`gwt.md` 的 AC-01a/AC-01b/AC-02a、`docs/` 下实现的 diff（约 90 行）
- 没看：作者的实现推理、`evidence.md` 的自评

## 需求侧发现

- spec 没写的需求：0 条
- 理由：对过 `traceability.md` 的原文条款账本，两句话各有承接；续费入口与到期判定都只落在原文写明的范围内

## 发现

### [P1-1] 重复回调的幂等键取错字段
- 文件：docs/renewal.py:63
- 事实：去重用的是 `payment_id + 天`，同一天内第二次回调换了 `payment_id` 仍会再延 30 天，与 BR-01「只延长一次」不符。

### [P2-1] 时间戳单位判定散落两处
- 文件：docs/renewal.py:88
- 事实：秒/毫秒判定在解码与展示各写一次，未来改阈值要改两处。

## 通用质量维度

| 维度 | 结论 | 依据 |
|---|---|---|
| 并发与时序 | 见 P1-1 | `docs/renewal.py:52-70` 的回调处理会被支付平台重放，去重键的取法就是这个时序问题 |
| 资源生命周期 | OK(code: docs/renewal.py:1) | `docs/renewal.py` 全文件只有纯函数与一次 `http` 调用，无句柄、缓存、监听器 |
| 错误处理 | OK(code: docs/renewal.py:74) | `docs/renewal.py:74-86` 支付失败走 BR-01 的「不延长」，异常没有吞掉 |
| 数据与状态边界 | OK(code: docs/renewal.py:40) | `docs/renewal.py:40` 对空 `expires_at` 有默认分支，天数计算用整型 |
| 安全 | OK(code: docs/renewal.py:12) | diff 里没有凭据，回调签名校验沿用既有 `verify_signature`，未改 |
| 性能 | OK(code: docs/renewal.py:95) | 一次回调只发一次查单请求，没有循环内请求 |
| 可维护性 | 见 P2-1 | `docs/renewal.py:88` 与 `:104` 两处各自判断时间戳单位 |

## 处置

| 发现 | 处置 | 依据 |
|---|---|---|
| P1-1 | 已改 | `docs/renewal.py:63` 改为只按 `payment_id` 去重，AC-01b 覆盖同日两次回调 |
| P2-1 | 关掉：展示层的判定只是格式化，不参与业务计算，合并会把 IO 逻辑拖进模型层 | `docs/renewal.py:88` 处仅做 `datetime.fromtimestamp` |

## 裁决

- 结论：APPROVED
- P0：0 · P1：1 · P2：1

## 外部输入

- `docs/renewal.py` 没有对应测试 → 开 P1-2：补幂等重放用例，覆盖「同日第二次回调换单号」
- `docs/renewal.py` 历史 27 次提交、5 次 fix → 已按热点读，P1-1 就是在这条线上找出来的
- `extendIfNeeded` 申报 2 处、实际 6 处 → 开 P2-2：设计阶段的调用方数写错了，顺带补齐另外 4 处调用点的回归

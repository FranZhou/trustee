# CONVERGENCE — {FEATURE_NAME}

- 独立性：{独立 — 载体：<未参与实现的 loop 持有者上下文标识>}（single 模式如实写 `降级 — 原因：单 agent 模式`）

> 本文件是骨架，占位符未填时门禁会失败；完整样例见 `selftest/cases/golden/.trustee/VERIFY/convergence.md`。
>
> 收敛判据的唯一记录处。每次 loop 都追加，不覆盖历史。
> 由 `scripts/VERIFY/check_convergence.py convergence.md` 自动判定。三视角理解比对不在本文件：
> 它在 SPEC 的 `perspective-merge.md`，由 `check_convergence.py perspective-merge.md --part merge` 裁决。

## 回写记录（append-only）

> AI 可回写 SPEC / DESIGN，但原文锚（L0，`raw.md`）永远只读。四要素：原因、影响面、版本号、关系标记
> （`[解释]` / `[补充]` / `[新增]`）。前两项由 `check_convergence.py` 判，后两项在评审时看。

| 轮次 | 回写层 | 变更 ID | 原因 | 影响面（失效的 RS/AC/EV） | 有信息增量 |
|---|---|---|---|---|---|
| 1 | SPEC + DESIGN（L1 + L2） | RS-03/DS-04 | {验收发现幂等边界缺失} | DS-04 改为 `DS-04@2`（旧链接与旧证据自动判 outdated） | yes |

## Loop 轮次

> 一轮"有信息增量"= 至少新增/改 GWT、改设计、发现新 P0/P1、消解分叉、新增 auto 证据之一。
> **这五列是结论的证据，不是备注**：五项全 0 却写 `yes`、合计 > 0 却写 `no`，都会被拒——
> 全 0 的一轮记成 yes，等于把无信息增量的轮次写成收敛，而「连续 2 轮 no」这条判据再也触发不了。
> 连续 2 轮 no → 判定为无信息增量的循环，强制升级或换视角重审。

| 轮次 | 新增GWT | 改设计 | 新发现P0P1 | 消解分叉 | 新增auto证据 | 有信息增量 |
|---|---|---|---|---|---|---|
| 1 | 2 | 1 | 3 | 1 | 2 | yes |
| 2 | 0 | 0 | 0 | 0 | 0 | no |

## 收敛签字

> 审查结论不在这里重复：发现与处置在 `review.md`，由 `check_review.py` 裁决
> （每条必须落到 `file:line`，P0/P1 必须有处置）。本文件只管"收敛"。

- [ ] 代码侧：`review.md` 无未处置的 P0/P1、无 self 证据、覆盖缺口 = 0
- [ ] 理解侧：`backcheck.md` 确认交付物与原文锚（L0）无偏差、追溯承接完整
- [ ] loop 侧：至少一轮有信息增量、最近 2 轮无 no-op

# ACCEPTANCE — 排班区间合并与多端展示

每条契约都必须能被外部观察到：给定输入区间集合，观察输出列表或展示文本。判据里不出现内部调用与断言代码，
否则「改断言即通过」就会重新变成可能。

## AC-01a — 相接区间必须合并并保持 start/end 字段

- parent：DS-01
- 对应需求：RS-01
- 类型：Happy Path
- 维度：D-DOMAIN
- Contract Edge：CT-01
- 验证侧：生产侧
- 端到端：E2E-01
- 证据钩子：`test_merge_touching`

Given 两个闭区间 [0,5] 与 [5,9]，端点 5 同时属于两者
When 对它们执行合并
Then 输出只有一个区间，start 等于 0、end 等于 9，输出长度等于 1

## AC-01b — 空档必须断开

- parent：DS-01
- 对应需求：RS-01
- 类型：边界
- 维度：D-DOMAIN
- 端到端：E2E-01
- 证据钩子：`test_merge_gap_stays_split`

Given 两个闭区间 [0,5] 与 [6,9]，两者之间隔着 1 个单位
When 对它们执行合并
Then 输出是两个区间，start 依次为 0 与 6，且都保持原样未被扩展

## AC-01c — 空输入不得报错

- parent：DS-01
- 对应需求：RS-01
- 类型：异常
- 维度：D-DOMAIN
- 端到端：E2E-01
- 证据钩子：`test_merge_empty`

Given 区间列表为空
When 执行合并
Then 输出为空列表，且不抛出异常

## AC-02a — 契约形状的有序区间必须渲染为展示文本

- parent：DS-02
- 对应需求：RS-02
- 类型：Happy Path
- 维度：D-DOMAIN
- Contract Edge：CT-01
- 验证侧：消费侧
- 端到端：E2E-01
- 证据钩子：`test_render_contract`

Given 服务端约定形状的区间对象（只含 start 与 end 字段，按 start 升序）
When App 执行渲染
Then 输出为 "0-9"，且渲染过程只读取 start 与 end 两个字段

## AC-02b — 空列表渲染为空字符串

- parent：DS-02
- 对应需求：RS-02
- 类型：边界
- 维度：D-DOMAIN
- 端到端：E2E-01
- 证据钩子：`test_render_empty`

Given 区间列表为空
When App 执行渲染
Then 返回空字符串，且不抛出异常

## AC-02c — 渲染保持输入顺序

- parent：DS-02
- 对应需求：RS-02
- 类型：边界
- 维度：D-DOMAIN
- 端到端：E2E-01
- 证据钩子：`test_render_schedule`

Given 有序区间 [0,3] 与 [5,9]
When App 执行渲染
Then 输出为 "0-3、5-9"，顺序与输入一致

## REG-01 — 服务端既有判定行为不得改变

- parent：DS-01
- 对应需求：RS-01
- 类型：Regression Invariant
- 维度：D-DOMAIN
- 变更项：C-03
- 保护的老行为：`contains` 与 `overlaps` 的闭区间判定语义、以及包公开面原有三项导出
- 证据强度要求：auto
- 证据钩子：`test_contains_inclusive_bounds`、`test_overlaps_touching_endpoints_count`、`test_interval_rejects_inverted_bounds`

Given 基线快照中的三条判定用例（见 baseline_tests.server.txt）
When 公开面新增合并入口后重跑全量测试
Then 三条用例仍然全部通过，一条都不允许消失或被跳过

## REG-02 — App 既有格式化行为不得改变

- parent：DS-02
- 对应需求：RS-02
- 类型：Regression Invariant
- 维度：D-DOMAIN
- 变更项：C-05
- 保护的老行为：`format_span` 的 start-end 输出格式与包公开面原有导出名
- 证据强度要求：auto
- 证据钩子：`test_format_span`

Given 基线快照中的单段格式化用例（见 baseline_tests.app.txt）
When 公开面新增渲染入口后重跑全量测试
Then 该用例仍然通过，一条都不允许消失或被跳过

---

## 失败样例（这些写法不算通过）

| 不算通过的写法 | 为什么不算 |
|---|---|
| 输出 [0,9] 但把 [6,9] 也合了 | 闭区间相隔 1 个单位仍是空档，合并即错 |
| 空输入返回 None | 调用方拿到 None 会立刻在 len() 上崩 |
| 乱序输入按原顺序返回 | 有序契约未实现，只是恰好没报错 |
| 渲染时按 start 重新排序 | 打乱服务端给定顺序，掩盖上游排序缺陷 |
| 空列表渲染时抛异常 | 列表页首屏为空即崩，属异常路径未覆盖 |
| 基线用例被删掉/改名后「全绿」 | 消失的用例不算通过，属回归 |
| 把 REG-01 或 REG-02 的证据标成 self | 自己声明自己没坏，不构成证据 |

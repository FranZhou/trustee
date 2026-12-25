# SPEC — 客户归档（backcheck 样例）

## Flow Views

| 视角 | 用不用 | 落点 / 不用原因 |
|---|---|---|
| User Journey Map（UJM） | 不用 | 核对过：夹具模拟的是流程结构校验，未改变旅程阶段、触点与入口，不画体验视图 |
| Task Flow（TF） | 用 | 见「## Task Flow」TF-01 |
| User Flow（UF） | 不用 | 核对过：夹具是单入口无权限/条件分支，合法路径就是 TF Happy Path |
| Screen Flow（SF） | 不用 | 核对过：夹具不涉及屏/浮层/状态的新增或跳转，无需 Screen Flow 节点表 |

## Task Flow（TF）

### TF-01 — 把这件事走完一趟

- 覆盖：RS-01
- 来源：推导 — 由 RS-01 的 Acceptance Criteria 推出用户这一趟流程（夹具）
- 目标：调用方拿到本功能的最终结果，不需要自己再做二次处理
- 成功判据：返回值即最终结果，调用方不再校验、过滤或重排
- 流程：
  - 起点：调用方在代码里调用本功能入口，传入待处理的数据
  - 中段：功能内部按规格处理输入，非法值当场拒绝
  - 终点：返回处理后的结果，调用方直接使用
  - 中断：输入非法时直接报错，不返回部分结果
- Happy Path：无用户操作：本功能由调用方在代码内调用，没有界面步骤
- 本次实现：RS-01 这条链上的行为
- 改动位置：`src/main.py:12` 的 `handle()`、`src/view.ts:30` 的 `render()`
- 关联功能：调用方沿用同一入口，不受影响；无其他依赖方
- 原文没说、必须有的：
  - 失败时要能看出是失败而不是没反应 → RS-01
- 考虑过但不做：
  - 跨端同步：原文没提，成本高 → 待确认：交付后问是否需要

## 核心需求（User Story + Acceptance Criteria）

### RS-01 — 管理员归档客户

- 维度：D-DOMAIN
- 故事：作为管理员，我想要把客户标记为归档，以便它不再出现在默认列表里
- AC：When 管理员对未归档客户执行归档，the system shall 返回 200 并把 status 置为 archived
- 边界：If 目标客户已归档，then the system shall 返回 409 且不重复写入
- 证据：tests/test_customer.py 的 test_archive_customer / test_archive_twice_conflict

## 枝干清单（BR）

| ID | 适用 RS | 对象 | 触发 | 期望行为 | 来源 | 锚点 | 可逆性 | 状态 |
|---|---|---|---|---|---|---|---|---|
| BR-01 | RS-01 | 客户状态 | 重复归档（二次） | 返回 409，不重复写入 | derived | 原文：重复归档应被拒绝 | reversible | confirmed |
| BR-02 | RS-01 | 归档原因 | 为空（null） | 允许为空，日志记 none | assumed | 默认值：允许为空 ｜ 反向代价：强制填原因会挡住历史数据批量归档 | reversible | assumed |

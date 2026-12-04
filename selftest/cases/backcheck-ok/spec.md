# SPEC — 客户归档（backcheck 样例）

## 核心需求（用户故事 + 验收标准）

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

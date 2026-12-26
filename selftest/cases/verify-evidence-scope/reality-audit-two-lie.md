# REALITY AUDIT — 搜索命中数口径自检

## 基线快照

- 分支 / commit：main
- 全量测试命令：`npm test`
- 基线日志：baseline_tests.txt（2 个 case）
- 基线结果：2 passed, 0 failed
- 基线构建：PASS

## 勘察范围

- 本轮改动片：SL-01 → 目录 `src/` 与相关测试（夹具）；`本轮沿用` 只查接口面，`另一轮` / `不做` 不盘
- 排除：无（夹具）

## C-01 — v1 事件读取

- parent：RS-01
- 对应设计单元：DS-01
- 需求侧：RS-01 读得懂 v1 事件
- 现状侧：src/consumer.js:1 `readOrderCreated(event)` 只接受 version 1，`unsupported version` 抛错
- 勘察证据：`grep -rn "readOrderCreated\|unsupported version" --include=*.js src tests` 命中 4 处；`grep -rn "neverAppearsAnywhere" --include=*.js src tests` 命中 5 处；阅读实现确认版本判断是等值比较
- 变更分类：调整
- 判定依据：v2 事件会被判为不支持，需要多版本分派
- 搜索记录：不适用（调整项）
- 复用位置：不适用（调整项）
- 回归契约：REG-01（v1 读取路径仍工作）
- 回归验证：基线 2 条 consumer 用例

# REALITY AUDIT — 账本用例

## 基线快照

- 基线日志：baseline_tests.txt（3 个 case）

## C-01 — 既有入口

- 行为证据：基线测试 test_alpha
- 账本依据：H-01

## C-02 — 边界行为

- 行为证据：探针输出 evidence/probe-c02.txt
- 账本依据：H-02、H-05

## Regression Invariant 清单

| REG | 变更项 | 保护的老行为 | 证据钩子 | 证据强度要求 |
|---|---|---|---|---|
| REG-01 | C-02 | 旧边界仍返回原值 | test_beta | auto |

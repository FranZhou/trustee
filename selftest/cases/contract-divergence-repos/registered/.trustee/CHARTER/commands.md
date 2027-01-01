# RUN 命令契约 — 多仓偏离（已登记）

## 仓库：server/

- test：`python3 -m unittest discover -v -s . -p 'test_*.py'`

## 仓库：app/

- test：`python3 -m unittest discover -v -p 'test_*.py'`

## 与 PROJECT 的偏离

| 仓库 | 槽位 | PROJECT | RUN | 为什么 | 影响面 |
|---|---|---|---|---|---|
| server | test | `python3 -m unittest discover -v -p 'test_*.py'` | `python3 -m unittest discover -v -s . -p 'test_*.py'` | 本轮临时显式指定发现根 | server 仓内测试，已实测通过 |

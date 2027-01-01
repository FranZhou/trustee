# RUN 命令契约

> 本次开发只动 test，其余仍走 PROJECT。

- test：`python3 -m unittest discover -v -p test_*.py`

## 与 PROJECT 的偏离

| 槽位 | PROJECT | RUN | 为什么 | 影响面 |
|---|---|---|---|---|
| test | `python3 -m unittest discover -v` | `python3 -m unittest discover -v -p test_*.py` | 本次只动 wrap，全量套件慢 | 回归面收窄到 test_*.py，其余用例不在本轮验收范围 |

# REALITY AUDIT — rst 定位

## 基线快照

- 分支 / commit：main
- 全量测试命令：`python3 -m pytest -q`
- 基线日志：baseline_tests.txt（2 个 case）
- 基线结果：2 passed, 0 failed
- 基线构建：PASS

## 现有能力地图

| 能力 | 代码叫法/别名 | 位置 | 现状语义 | 判定 |
|---|---|---|---|---|
| 现有能力（夹具） | existing / legacy | `docs/missing.rst:1` | 现状实现与本次需求相关（夹具） | 可复用 |

## 需求现状盘查

| 需求 | 需求点 | 结论 | 依据 |
|---|---|---|---|
| RS-01 | 本次需求点（夹具） | 需开发 | C-01 |

## C-01 — 文档现状说明复用

- parent：RS-01
- 对应设计单元：DS-01
- 需求侧：RQ-01 文档补充
- 现状侧：docs/missing.rst:1 已有 Markdown 标题与说明段落
- 勘察证据：`grep -rn "Markdown" docs` 命中 1 处；阅读确认文档结构
- 变更分类：复用
- 判定依据：现有说明段落可直接扩展，无需新建文档
- 复用位置：docs/missing.rst:1（标题段），语义吻合理由：同为主题文档入口

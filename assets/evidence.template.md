# EVIDENCE — {FEATURE_NAME}

- 关联规格：spec.md（G1 通过）
- 验证者：{独立 Reviewer / Verifier 标识}
- 验证环境：{OS / 运行时版本 / 设备或容器 / 模型版本}
- 基线日志：`baseline_tests.txt`（{N} 个 case，{SURVEY 阶段导出时间}）
- 当前日志：`current_tests.txt`
- 生成时间：{timestamp}

> 可复现命令一律从 `AGENTS.md` 的命令契约抄，不要在这里新写一条——两处会漂移。

## 逐条验收证据

| 需求 ID | 验收标准摘要 | 证据 | 结果 | 可复现命令（槽位） |
|---|---|---|---|---|
| RS-01 | {摘要} | {测试输出摘录 / 走查产物路径} | PASS / FAIL | `{test} + --filter ...` |
| RS-02 | {摘要} | {属性测试结果} | PASS / FAIL | `{test-log}` |

证据类型必须与验收维度匹配（`references/change-dimensions.md`）：逻辑/数据类要 `auto`；视觉/交互类要 `manual` 或 `review` 的产物路径。写"已验证"而不给产物路径，等同于 `self`。

## 失败样例验证

- 样例 1：{应被判失败的样例} → 实际结果：{按预期失败 / 未失败（问题）}
- 样例 2：...

## 必要检查（对应命令契约五个槽位）

- [ ] build：{命令} → PASS
- [ ] test：{N} passed, 0 failed
- [ ] test-log：`baseline_tests.txt` 与 `current_tests.txt` 均已产出，闸门可解析
- [ ] lint：{命令} → PASS / 未配置（登记为缺口）
- [ ] coverage：{数值} / 未配置（缺省时完成度只用追溯反推）

## 回归裁决

- 命令：`replay_gate.py baseline_tests.txt current_tests.txt`（必要时 `--protected`）
- 结果：{通过，受保护行为 N 项无回归 / 否决，列出被弄坏的 case}
- 若有基线通过、当前被跳过的 case：{逐条列出并说明，跳过不算通过}

## 边界与红线

- [ ] 未触碰受保护边界（密钥 / 生产配置 / CI）
- [ ] diff 与 workorders.md 声明的改动边界一致

## 残余风险

- {未能验证的运行时项，及原因；平台能力缺失导致的缺口必须写在这里，不能留空}

## 门禁

- [ ] `check_evidence.py` 通过
- [ ] 每条验收有对应证据，且证据强度与维度匹配
- [ ] 无 P0/P1 未解决
- [ ] G3 放行：`loopctl.py gate VERIFY pass --artifact evidence.md`，且 H3 收敛报告卡无人异议

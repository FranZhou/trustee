# EVIDENCE — {FEATURE_NAME}

- 关联规格：spec.md（G1 签字）
- 验证者：{独立 Reviewer / Verifier 标识}
- 验证环境：{OS / SDK / 设备 / 模型版本}
- 生成时间：{timestamp}

## 逐条验收证据

| 需求 ID | 验收标准摘要 | 证据 | 结果 | 可复现命令 |
|---|---|---|---|---|
| RS-01 | {摘要} | {测试输出摘录/走查记录} | PASS / FAIL | `xcodebuild test ...` |
| RS-02 | {摘要} | {属性测试结果} | PASS / FAIL | `swift test --filter ...` |

## 失败样例验证

- 样例 1：{应被判失败的样例} → 实际结果：{按预期失败 / 未失败（问题）}
- 样例 2：...

## 必要检查

- [ ] build：PASS（命令：{...}）
- [ ] test：{N} passed, 0 failed
- [ ] lint/format：PASS

## 边界与红线

- [ ] 未触碰受保护边界（密钥/生产配置/CI）
- [ ] diff 与 workorders.md 声明的改动边界一致

## 残余风险

- {未能验证的运行时项，及原因}

## 门禁

- [ ] `check_evidence.py` 通过
- [ ] 每条验收有对应证据
- [ ] 无 P0/P1 未解决
- [ ] G3 人签字：{签名/日期}

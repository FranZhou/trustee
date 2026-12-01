# REVIEW — {FEATURE_NAME}

- 审查者：{独立 Reviewer，全新上下文}
- 输入：spec.md + workorders.md + gwt.md + diff（不含作者推理过程）
- 审查范围：{changed lines + 必要上下文}

## 发现

### [P0] {一句话问题}
- 文件：{file:line}
- 事实：{客观描述，不越权拍板}
- 建议：{可选}

### [P1] {一句话问题}
- 文件：{file:line}
- 事实：...
- 建议：...

### [P2] {一句话问题}
- 文件：{file:line}
- 事实：...

## 逐条验收对照

| 需求 ID | 是否满足 | 依据 |
|---|---|---|
| RS-01 | 是/否 | {代码位置或走查结果} |

## 裁决

- APPROVED / NEEDS CHANGES
- P0/P1 数量：{N}
- 若 NEEDS CHANGES，列出需重跑的 task 与归桶建议

> 规则：只陈述事实，标注严重级别，不替人做合并决定。
> 无实质问题时，简短的 APPROVED 就是正确答案，不要制造 P3 发现。

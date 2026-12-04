#!/usr/bin/env python3
"""检查证据包完整性。成功静默，失败才输出问题列表。

用法: python3 check_evidence.py <evidence.md> <spec.md>
设计目标: 在 G3 门禁前确认"每条验收都有对应证据"。不做语义判断，只做确定性覆盖检查。
"""

from __future__ import annotations
import re
import sys
from pathlib import Path


def extract_req_ids(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return set(re.findall(r"(?:RS|R)-\d{2,}", path.read_text(encoding="utf-8")))


def main() -> int:
    if len(sys.argv) != 3:
        print("用法: python3 check_evidence.py <evidence.md> <spec.md>")
        return 2

    ev_path = Path(sys.argv[1])
    spec_path = Path(sys.argv[2])
    if not ev_path.exists():
        print(f"[ERROR] 证据文件不存在: {ev_path}")
        return 2

    evidence = ev_path.read_text(encoding="utf-8")
    problems: list[str] = []

    spec_ids = extract_req_ids(spec_path)
    ev_ids = set(re.findall(r"(?:RS|R)-\d{2,}", evidence))

    # 1. 覆盖率：spec 中每条需求都要在证据包出现
    if spec_ids:
        missing = sorted(spec_ids - ev_ids)
        if missing:
            problems.append(f"以下需求在证据包中无对应证据: {', '.join(missing)}")

    # 2. 结果列：每条证据行应有 PASS/FAIL 结论
    table_rows = [ln for ln in evidence.splitlines() if re.search(r"(?:RS|R)-\d{2,}", ln)]
    for row in table_rows:
        if "|" not in row:
            continue
        if not re.search(r"\b(PASS|FAIL)\b", row, re.I):
            rid = re.search(r"(?:RS|R)-\d{2,}", row).group(0)
            problems.append(f"{rid} 的证据行缺少 PASS/FAIL 结论")

    # 3. FAIL 处理：若有 FAIL 且无后续说明，拒绝放行
    if re.search(r"\bFAIL\b", evidence):
        if "失败样例" not in evidence and "残余风险" not in evidence:
            problems.append("存在 FAIL 但未记录失败样例或残余风险")

    # 4. 失败样例验证段
    if "失败样例验证" not in evidence and "失败样例" not in evidence:
        problems.append("缺少『失败样例验证』段 — 需包含应被判为失败的样例")

    # 5. 必要检查段
    for section in ["build", "test", "边界", "残余风险"]:
        if section not in evidence.lower() and section not in evidence:
            problems.append(f"缺少必要检查段: {section}")

    # 6. 三振计数提示
    if "连续失败" in evidence or "三振" in evidence:
        problems.append("检测到三振标记 — 应停止循环并交人接手，不进入 G3")

    # 7. 未勾选门禁
    if "- [ ]" in evidence:
        problems.append("存在未勾选的门禁项 — G3 放行前必须全部完成")

    if not problems:
        return 0

    print(f"[EVIDENCE CHECK FAILED] {ev_path} — {len(problems)} 项需要修复:")
    for i, p in enumerate(problems, 1):
        print(f"  {i}. {p}")
    return 1


if __name__ == "__main__":
    from cli import guard_help  # --help 不当作输入文件去裁决，见 cli.py
    guard_help(__doc__)
    sys.exit(main())

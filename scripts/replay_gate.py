#!/usr/bin/env python3
"""重放闸门：把『提案权』与『批准权』分离——AI 可改代码/回写文档，但能否转正由本闸门裁决。

依据：UIC + Capital One AI Lab (2026) 在 AppWorld / Terminal-Bench / τ²-Bench 上
对 383 个自我修复提案的裁决中，211 个（55%）属于『触发失败修好了，但原本正常的功能被弄坏』。
没有独立重放闸门，这些回归会被写进长期记忆，成为之后所有任务的隐形前提。

用法:
  python3 replay_gate.py <baseline-log> <current-log> [--protected <case1,case2,...>]

判定:
  - 逐 test case 对比 baseline 与 current 的状态（passed / failed / 消失）
  - baseline PASS 的 case 在 current 变 FAIL 或消失 → 回归，否决
  - 若给 --protected，只对这些 case 做『受保护回放』（其余新增失败单独列出）
  - baseline 中 FAIL 且 current PASS → 记为修复，不算回归
  - 两侧都解析不到 case → 报错退出（拒绝在无可比证据时放行）

设计原则:
  - 批准权不交给提案者：脚本只看两份真实测试日志，不看 AI 的自述。
  - 结果导向：不评 AI 走了什么路径、改了哪些文件，只看受保护行为是否保持。
  - 静默即通过。
"""

from __future__ import annotations
import re
import sys
from pathlib import Path

# XCTest / Swift Testing 单行 case 状态
CASE_RE = re.compile(r"Test Case '-\[([^\]]+)\]' (passed|failed)")
SWIFT_TESTING_RE = re.compile(r"(?:✔|✘)\s*Test\s+(?:case\s+)?(\S+)")


def parse_cases(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    out: dict[str, str] = {}
    for m in CASE_RE.finditer(text):
        name = m.group(1).split()[-1] if " " in m.group(1) else m.group(1)
        out[name] = "PASS" if m.group(2) == "passed" else "FAIL"
    for m in SWIFT_TESTING_RE.finditer(text):
        out[m.group(1)] = "PASS" if m.group(0).startswith("✔") else "FAIL"
    return out


def main() -> int:
    args = sys.argv[1:]
    if len(args) < 2:
        print("用法: python3 replay_gate.py <baseline-log> <current-log> [--protected a,b,c]")
        return 2
    base, cur = Path(args[0]), Path(args[1])
    if not base.exists() or not cur.exists():
        print(f"[ERROR] 日志不存在: {base} / {cur}")
        return 2

    before, after = parse_cases(base), parse_cases(cur)
    if not before or not after:
        print("[ERROR] 至少一份日志未解析到任何 test case — 拒绝在无可比证据时放行")
        return 2

    protected: set[str] | None = None
    if "--protected" in args:
        idx = args.index("--protected")
        if idx + 1 < len(args):
            protected = {c.strip() for c in args[idx + 1].split(",") if c.strip()}

    regressions: list[str] = []
    fixes: list[str] = []
    newfails: list[str] = []

    scope = protected if protected is not None else set(before)
    for name in sorted(scope):
        was = before.get(name)
        now = after.get(name)
        if was == "PASS" and now in ("FAIL", None):
            regressions.append(f"{name}: 基线 PASS → 当前 {now or '消失'}")
        elif was == "FAIL" and now == "PASS":
            fixes.append(name)

    for name in sorted(set(after) - set(before)):
        if after[name] == "FAIL":
            newfails.append(name)

    if regressions:
        print(f"[REPLAY GATE: 否决] {len(regressions)} 个受保护行为被弄坏（55% 类回归）:")
        for i, r in enumerate(regressions, 1):
            print(f"  {i}. {r}")
        if fixes:
            print(f"  附带修复 {len(fixes)} 项：{', '.join(fixes)} — 但不足以抵销回归")
        if newfails:
            print(f"  另新增失败 {len(newfails)} 项：{', '.join(newfails)}")
        return 1

    print(f"[REPLAY GATE: 通过] 受保护行为 {len(scope)} 项无回归"
          + (f"，修复 {len(fixes)} 项" if fixes else ""))
    if newfails:
        print(f"  注意：{len(newfails)} 个新增 case 失败（非受保护）：{', '.join(newfails)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/bin/sh
# 旧名兼容：存量产物写「## 用户旅程」「### J-01」「- 旅程：」「覆盖 J」与「## 旅程回放」仍被接受。
# 新名（任务流程 TF / 流程回放）是主名；这里钉住存量项目不必重写历史产物。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
ROOT="$ROOT" python3 - <<'PY'
from __future__ import annotations
import os, re, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(os.environ["ROOT"])
src = (ROOT / "selftest/cases/flow-real/spec.md").read_text(encoding="utf-8")
legacy = src.replace("## 任务流程", "## 用户旅程").replace("- 流程：", "- 旅程：")
legacy = re.sub(r"### TF-(\d+)", r"### J-\1", legacy)
legacy = re.sub(r"\bTF-(\d+)", r"J-\1", legacy).replace("TF-xx", "J-xx")
assert "## 用户旅程" in legacy and "### J-01" in legacy and "- 旅程：" in legacy, "夹具未转成旧名"
with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "spec-legacy.md"
    p.write_text(legacy, encoding="utf-8")
    out = subprocess.run([sys.executable, str(ROOT / "scripts/L1/check_spec.py"), str(p)],
                         cwd=d, capture_output=True, text=True)
    if out.returncode != 0:
        print("[FAIL] 旧名 spec 被拒:", (out.stdout or "") + (out.stderr or ""))
        sys.exit(1)

sys.path[:0] = [str(ROOT / "scripts" / d) if d else str(ROOT / "scripts")
                for d in ("", "L0", "L1", "L2", "L3", "L4", "AS-IS", "crosscut", "control", "dev", "meta")]
import check_backcheck as cb

row = "| J-01 | 走通 | 起点 src/a.py:10 → 终点 src/a.py:20，test_x 通过 |"
table = ["| 流程 | 走通了吗 | 依据 |", "|---|---|---|", row]
for title in ("流程回放", "旅程回放"):
    probs = cb.task_flow_problems([(title, table)], None)
    if probs:
        print(f"[FAIL] 「{title}」应被接受，实得: {probs}")
        sys.exit(1)
probs = cb.task_flow_problems([("回看结论", [])], None)
if not probs or "缺少「流程回放」小节" not in probs[0]:
    print("[FAIL] 缺节提示没有指向「流程回放」:", probs)
    sys.exit(1)
print("[OK] 旧名兼容：旧用户旅程 J-xx spec 与旅程回放标题仍被接受，新文案指向流程回放")
PY

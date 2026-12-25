#!/usr/bin/env python3
"""执行模式（multi 多身份 subagent / single 单 agent）的回归。"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FAILS: list[str] = []


def fail(msg: str) -> None:
    FAILS.append(msg)
    print(f"[FAIL] {msg}")


def run(args: list[str], cwd: Path) -> tuple[int, str]:
    proc = subprocess.run([sys.executable, *args], cwd=str(cwd),
                          capture_output=True, text=True)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def set_indep(path: Path, value: str) -> None:
    t = path.read_text(encoding="utf-8")
    if re.search(r"^[ \t]*- 独立性[ \t]*[：:]", t, re.M):
        t = re.sub(r"^[ \t]*- 独立性[ \t]*[：:].*$", "- 独立性：" + value, t,
                   count=1, flags=re.M)
    else:
        t = t.replace("# REVIEW — ", "# REVIEW — ", 1)
        t = re.sub(r"^(# .*)$", r"\1\n\n- 独立性：" + value, t, count=1, flags=re.M)
    path.write_text(t, encoding="utf-8")


with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    proj = tmp / "proj"
    proj.mkdir()
    L = [str(ROOT / "scripts/control/loopctl.py")]

    # 1) 默认 multi，state 落 mode 字段，status / next / view 露出模式与阶段角色
    rc, out = run([*L, "init", "feat"], proj)
    if rc != 0:
        fail(f"init 失败：{out[:200]}")
    state = json.loads((proj / ".trustee/state.json").read_text(encoding="utf-8"))
    if state.get("mode") != "multi":
        fail(f"init 默认 mode 应为 multi，实得 {state.get('mode')!r}")
    for sub, want in (
        ("status", "mode    : multi"),
        ("next", "[MODE] multi"),
        ("next", "CHARTER 角色：主 Agent"),
        ("view", "| 执行模式 | multi"),
    ):
        rc, out = run([*L, sub], proj)
        if want not in out:
            fail(f"multi 下 {sub} 没露出「{want}」：{out[:300]}")

    # 2) multi 下：降级声明 → 独立性未保证（status / next / view 三处都露）
    art = proj / ".trustee/L4/VERIFY/review.md"
    art.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "selftest/cases/golden/review.md", art)
    set_indep(art, "降级（同上下文）— 原因：当前环境只能同上下文")
    for sub, want in (("status", "独立性未保证"), ("next", "[独立] 独立性未保证"),
                      ("view", "⚠ 未保证")):
        rc, out = run([*L, sub], proj)
        if want not in out:
            fail(f"multi 下降级应露「{want}」({sub})：{out[:300]}")

    # 3) 切 single：state 更新并记 history，降级不再告警
    rc, out = run([*L, "mode", "single", "--note", "省 agent"], proj)
    if rc != 0 or "multi → single" not in out:
        fail(f"mode single 切换失败：rc={rc} out={out[:200]}")
    state = json.loads((proj / ".trustee/state.json").read_text(encoding="utf-8"))
    if state.get("mode") != "single":
        fail(f"切换后 state.mode 应为 single，实得 {state.get('mode')!r}")
    hist = state.get("history") or []
    if not any(h.get("event") == "mode" and h.get("to") == "single"
               and h.get("note") == "省 agent" for h in hist):
        fail("mode 切换没有记 history 事件（to=single / note）")
    rc, out = run([*L, "status"], proj)
    if "mode    : single" not in out:
        fail(f"single 下 status 没露出模式：{out[:300]}")
    if "独立性未保证" in out:
        fail(f"single 下降级是如实声明，不该标「独立性未保证」：{out[:300]}")
    if "单 agent 模式" not in out:
        fail(f"single 下 status 应说明单 agent 模式：{out[:300]}")
    rc, out = run([*L, "next"], proj)
    if "[MODE] single" not in out or "[独立] 独立性未保证" in out:
        fail(f"single 下 next 模式/独立性输出不对：{out[:300]}")
    rc, out = run([*L, "view"], proj)
    if "单 agent 模式" not in out or "⚠ 未保证" in out:
        fail(f"single 下 view 模式/独立性输出不对：{out[:300]}")

    # 4) single 下声明「独立」反而与模式不符被标出
    set_indep(art, "独立 — 载体：新会话 #9")
    rc, out = run([*L, "status"], proj)
    if "与模式不符" not in out:
        fail(f"single 下声明独立应被标「与模式不符」：{out[:300]}")
    set_indep(art, "降级（同上下文）— 原因：当前环境只能同上下文")

    # 5) 无参数 mode 只打印当前模式；非法模式拒绝
    rc, out = run([*L, "mode"], proj)
    if rc != 0 or "mode: single" not in out:
        fail(f"mode 查看输出不对：rc={rc} out={out[:200]}")
    rc, out = run([*L, "mode", "parallel"], proj)
    if rc != 1 or "未知执行模式" not in out:
        fail(f"非法模式应 exit 1 并报未知：rc={rc} out={out[:200]}")

    # 6) 切回 multi：降级重新告警
    rc, out = run([*L, "mode", "multi"], proj)
    if rc != 0 or "single → multi" not in out:
        fail(f"切回 multi 失败：rc={rc} out={out[:200]}")
    rc, out = run([*L, "status"], proj)
    if "独立性未保证" not in out:
        fail(f"切回 multi 后降级应重新告警：{out[:300]}")

    # 7) init --mode single 与 kickoff --mode single 都能落 state
    p2 = tmp / "p2"
    p2.mkdir()
    rc, out = run([*L, "init", "m", "--mode", "single"], p2)
    if rc != 0 or "mode=single" not in out:
        fail(f"init --mode single 输出不对：rc={rc} out={out[:200]}")
    s2 = json.loads((p2 / ".trustee/state.json").read_text(encoding="utf-8"))
    if s2.get("mode") != "single":
        fail(f"init --mode single 没落进 state：{s2.get('mode')!r}")

    p3 = tmp / "p3"
    p3.mkdir()
    (p3 / "req.md").write_text(
        "# 续费\n\n用户续费后应恢复完整 30 天。\n" * 12, encoding="utf-8")
    rc, out = run([str(ROOT / "scripts/control/kickoff.py"),
                   "--from", "req.md", "--goal", "付费用户续费后恢复完整 30 天",
                   "--not-do", "不动发票流程", "--accept", "pytest -q 全绿",
                   "--mode", "single", "--root", str(p3)], p3)
    if rc != 0 or "mode=single" not in out:
        fail(f"kickoff --mode single 失败：rc={rc} out={out[:300]}")
    s3 = json.loads((p3 / ".trustee/state.json").read_text(encoding="utf-8"))
    if s3.get("mode") != "single":
        fail(f"kickoff --mode single 没落进 state：{s3.get('mode')!r}")

print("[OK] 执行模式：默认 multi / 切 single 后独立性判定反转 / status·next·view 露模式"
      if not FAILS else f"[FAIL] 执行模式用例 {len(FAILS)} 项失败")
sys.exit(1 if FAILS else 0)

#!/usr/bin/env python3
"""执行模式（multi 多身份 subagent / single 单 agent）与验收选择的回归。"""
from __future__ import annotations

import json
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

    # 1) 不预设推荐：未显式选时落保守侧 single / no；status / next / view 露出两项
    rc, out = run([*L, "init", "feat"], proj)
    if rc != 0:
        fail(f"init 失败：{out[:200]}")
    state = json.loads((proj / ".trustee/state.json").read_text(encoding="utf-8"))
    if state.get("mode") != "single":
        fail(f"init 未选模式应为 single，实得 {state.get('mode')!r}")
    if state.get("acceptance_plan") != "no":
        fail(f"init 未选验收应为 no，实得 {state.get('acceptance_plan')!r}")
    for sub, want in (
        ("status", "mode    : single"),
        ("status", "plan    : 启动选择 独立验收=no"),
        ("next", "[MODE] single"),
        ("view", "| 执行模式 | single"),
        ("view", "独立验收=no"),
    ):
        rc, out = run([*L, sub], proj)
        if want not in out:
            fail(f"single 下 {sub} 没露出「{want}」：{out[:300]}")

    # 2) 显式 multi：读模式、角色、降级声明 → status / next / view 三处都标未保证
    p_multi = tmp / "pmulti"
    p_multi.mkdir()
    rc, out = run([*L, "init", "featm", "--mode", "multi"], p_multi)
    if rc != 0 or "mode=multi" not in out:
        fail(f"init --mode multi 失败：rc={rc} out={out[:200]}")
    for sub, want in (
        ("status", "mode    : multi"),
        ("next", "[MODE] multi"),
        ("next", "CHARTER 角色：主 Agent"),
        ("view", "| 执行模式 | multi"),
    ):
        rc, out = run([*L, sub], p_multi)
        if want not in out:
            fail(f"multi 下 {sub} 没露出「{want}」：{out[:300]}")
    # 2b) 每阶段角色卡随 next 打印（multi 下派单先读卡；卡是角色职责唯一权威）
    p_cards = tmp / "pcards"
    p_cards.mkdir()
    rc, out = run([*L, "init", "cardfeat", "--mode", "multi"], p_cards)
    if rc != 0:
        fail(f"角色卡用例 init 失败：{out[:200]}")
    code = (
        "import sys\n"
        f"sys.path.insert(0, {str(ROOT / 'scripts/control')!r})\n"
        f"sys.path.insert(0, {str(ROOT / 'scripts')!r})\n"
        "import loopctl\n"
        f"loopctl.set_root({str(p_cards)!r})\n"
        "s = loopctl.load()\n"
        "s['state'] = 'SPEC'\n"
        "loopctl.log(s, 'enter', target='SPEC')\n"
        "loopctl.save(s)\n"
    )
    rc, out = run(["-c", code], p_cards)
    if rc != 0:
        fail(f"置 SPEC 失败：{out[:300]}")
    rc, out = run([*L, "next"], p_cards)
    for want in ("references/roles/perspective-writer.md",
                 "references/roles/spec-writer.md", "brief 固定五段"):
        if want not in out:
            fail(f"SPEC 的 multi next 输出缺「{want}」：{out[:400]}")

    art = p_multi / ".trustee/L4/VERIFY/review.md"
    art.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "selftest/cases/golden/review.md", art)
    set_indep(art, "降级（同上下文）— 原因：当前环境只能同上下文")
    for sub, want in (("status", "独立性未保证"), ("next", "[独立] 独立性未保证"),
                      ("view", "⚠ 未保证")):
        rc, out = run([*L, sub], p_multi)
        if want not in out:
            fail(f"multi 下降级应露「{want}」({sub})：{out[:300]}")

    # 3) 切 single：state 更新并记 history，降级不再告警
    rc, out = run([*L, "mode", "single", "--note", "省 agent"], p_multi)
    if rc != 0 or "multi → single" not in out:
        fail(f"mode single 切换失败：rc={rc} out={out[:200]}")
    state = json.loads((p_multi / ".trustee/state.json").read_text(encoding="utf-8"))
    if state.get("mode") != "single":
        fail(f"切换后 state.mode 应为 single，实得 {state.get('mode')!r}")
    hist = state.get("history") or []
    if not any(h.get("event") == "mode" and h.get("to") == "single"
               and h.get("note") == "省 agent" for h in hist):
        fail("mode 切换没有记 history 事件（to=single / note）")
    rc, out = run([*L, "status"], p_multi)
    if "mode    : single" not in out:
        fail(f"single 下 status 没露出模式：{out[:300]}")
    if "独立性未保证" in out:
        fail(f"single 下降级是如实声明，不该标「独立性未保证」：{out[:300]}")
    if "单 agent 模式" not in out:
        fail(f"single 下 status 应说明单 agent 模式：{out[:300]}")
    rc, out = run([*L, "next"], p_multi)
    if "[MODE] single" not in out or "[独立] 独立性未保证" in out:
        fail(f"single 下 next 模式/独立性输出不对：{out[:300]}")
    rc, out = run([*L, "view"], p_multi)
    if "单 agent 模式" not in out:
        fail(f"single 下 view 没露出单 agent 模式：{out[:300]}")

    # 4) single 下声明「独立」反而与模式不符被标出
    set_indep(art, "独立 — 载体：新会话 #9")
    rc, out = run([*L, "status"], p_multi)
    if "与模式不符" not in out:
        fail(f"single 下声明独立应被标「与模式不符」：{out[:300]}")
    set_indep(art, "降级（同上下文）— 原因：当前环境只能同上下文")

    # 5) 无参数 mode 只打印当前设置；非法模式拒绝
    rc, out = run([*L, "mode"], p_multi)
    if rc != 0 or "mode  : single" not in out or "accept: no" not in out:
        fail(f"mode 查看输出不对：rc={rc} out={out[:300]}")
    rc, out = run([*L, "mode", "parallel"], p_multi)
    if rc != 1 or "未知执行模式" not in out:
        fail(f"非法模式应 exit 1 并报未知：rc={rc} out={out[:200]}")

    # 6) 切回 multi：降级重新告警
    rc, out = run([*L, "mode", "multi"], p_multi)
    if rc != 0 or "single → multi" not in out:
        fail(f"切回 multi 失败：rc={rc} out={out[:200]}")
    rc, out = run([*L, "status"], p_multi)
    if "独立性未保证" not in out:
        fail(f"切回 multi 后降级应重新告警：{out[:300]}")

    # 7) 只改验收选择（不改模式）：记 history，status / view 露出；可再改回
    rc, out = run([*L, "mode", "--acceptance", "yes", "--note", "验收要独立"], p_multi)
    if rc != 0 or "no → yes" not in out:
        fail(f"mode --acceptance yes 失败：rc={rc} out={out[:300]}")
    state = json.loads((p_multi / ".trustee/state.json").read_text(encoding="utf-8"))
    if state.get("acceptance_plan") != "yes" or state.get("mode") != "multi":
        fail(f"只改验收不应改模式：mode={state.get('mode')} plan={state.get('acceptance_plan')}")
    hist = state.get("history") or []
    if not any(h.get("event") == "acceptance-plan" and h.get("to") == "yes"
               and h.get("note") == "验收要独立" for h in hist):
        fail("验收选择没有记 history 事件（acceptance-plan / yes）")
    rc, out = run([*L, "status"], p_multi)
    if "plan    : 启动选择 独立验收=yes" not in out:
        fail(f"改验收后 status 没露出 yes：{out[:300]}")
    rc, out = run([*L, "view"], p_multi)
    if "独立验收=yes" not in out:
        fail(f"改验收后 view 没露出 yes：{out[:300]}")
    rc, out = run([*L, "mode", "--acceptance", "no"], p_multi)
    if rc != 0 or "yes → no" not in out:
        fail(f"mode --acceptance no 失败：rc={rc} out={out[:200]}")
    rc, out = run([*L, "mode", "multi", "--acceptance", "no"], p_multi)
    if rc != 0 or "未变化" not in out:
        fail(f"无任何变化应提示未变化：rc={rc} out={out[:200]}")

    # 8) init / kickoff 的显式选择都落 state
    p2 = tmp / "p2"
    p2.mkdir()
    rc, out = run([*L, "init", "m", "--mode", "single", "--acceptance", "yes"], p2)
    if rc != 0 or "mode=single" not in out or "acceptance=yes" not in out:
        fail(f"init --acceptance yes 输出不对：rc={rc} out={out[:200]}")
    s2 = json.loads((p2 / ".trustee/state.json").read_text(encoding="utf-8"))
    if s2.get("mode") != "single" or s2.get("acceptance_plan") != "yes":
        fail(f"init 显式选择没落进 state：{s2.get('mode')!r}/{s2.get('acceptance_plan')!r}")

    p3 = tmp / "p3"
    p3.mkdir()
    (p3 / "req.md").write_text(
        "# 续费\n\n用户续费后应恢复完整 30 天。\n" * 12, encoding="utf-8")
    rc, out = run([str(ROOT / "scripts/control/kickoff.py"),
                   "--from", "req.md", "--goal", "付费用户续费后恢复完整 30 天",
                   "--not-do", "不动发票流程", "--accept", "pytest -q 全绿",
                   "--mode", "multi", "--acceptance", "yes", "--root", str(p3)], p3)
    if rc != 0 or "mode=multi" not in out or "独立验收=yes" not in out:
        fail(f"kickoff 显式选择失败：rc={rc} out={out[:300]}")
    s3 = json.loads((p3 / ".trustee/state.json").read_text(encoding="utf-8"))
    if s3.get("mode") != "multi" or s3.get("acceptance_plan") != "yes":
        fail(f"kickoff 显式选择没落进 state：{s3.get('mode')!r}/{s3.get('acceptance_plan')!r}")

    # 9) 省略时取保守侧 single / no
    p4 = tmp / "p4"
    p4.mkdir()
    (p4 / "req.md").write_text(
        "# 续费\n\n用户续费后应恢复完整 30 天。\n" * 12, encoding="utf-8")
    rc, out = run([str(ROOT / "scripts/control/kickoff.py"),
                   "--from", "req.md", "--goal", "付费用户续费后恢复完整 30 天",
                   "--not-do", "不动发票流程", "--accept", "pytest -q 全绿",
                   "--root", str(p4)], p4)
    if rc != 0 or "mode=single" not in out or "独立验收=no" not in out:
        fail(f"kickoff 省略选择应取 single/no：rc={rc} out={out[:300]}")
    s4 = json.loads((p4 / ".trustee/state.json").read_text(encoding="utf-8"))
    if s4.get("mode") != "single" or s4.get("acceptance_plan") != "no":
        fail(f"kickoff 省略选择落 state 不对：{s4.get('mode')!r}/{s4.get('acceptance_plan')!r}")

    # 10) 旧 state（2.2 口径，无 mode / acceptance_plan / acceptance 字段）按 single / no
    p5 = tmp / "p5"
    p5.mkdir()
    run([*L, "init", "legacy"], p5)
    code = (
        "import json, sys\n"
        f"sys.path.insert(0, {str(ROOT / 'scripts/control')!r})\n"
        f"sys.path.insert(0, {str(ROOT / 'scripts')!r})\n"
        "import loopctl\n"
        f"p = {str(p5 / '.trustee/state.json')!r}\n"
        "s = json.load(open(p, encoding='utf-8'))\n"
        "for k in ('mode', 'acceptance_plan', 'acceptance'):\n"
        "    s.pop(k, None)\n"
        "fields = loopctl.LEGACY_SEALED_SETS[0][0]\n"
        "s['seal'] = loopctl._digest_with(s, fields)\n"
        "json.dump(s, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)\n"
    )
    rc, out = run(["-c", code], p5)
    if rc != 0:
        fail(f"构造旧口径 state 失败：{out[:300]}")
    rc, out = run([*L, "status"], p5)
    if rc != 0:
        fail(f"旧口径 state status 失败：{out[:300]}")
    if "按 2.2 的口径核对通过" not in out:
        fail(f"旧口径 state 没打 NOTE：{out[:400]}")
    if "mode    : single" not in out or "plan    : 启动选择 独立验收=no" not in out:
        fail(f"旧 state 缺字段应按 single / no：{out[:300]}")
    rc, out = run([*L, "next"], p5)
    if "[MODE] single" not in out:
        fail(f"旧 state 缺字段 next 应按 single：{out[:300]}")

print("[OK] 执行模式与验收选择：未选取 single/no / 切换后独立性判定反转 / "
      "acceptance 选择可改 / status·next·view 露出 / 旧 state 兼容"
      if not FAILS else f"[FAIL] 执行模式用例 {len(FAILS)} 项失败")
sys.exit(1 if FAILS else 0)

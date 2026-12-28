#!/bin/sh
# 独立性两级声明：产物头部写「独立 — 载体」或「降级 — 原因」；脚本只核格式，
# 降级不阻断但出提醒，status / next / view 标「独立性未保证」。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
ROOT="$ROOT" python3 - <<'PY'
from __future__ import annotations
import os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(os.environ["ROOT"])
FAILS: list[str] = []


def fail(msg: str) -> None:
    FAILS.append(msg)
    print(f"[FAIL] {msg}")


def run(script: str, args: list[str], cwd: Path) -> tuple[int, str]:
    proc = subprocess.run([sys.executable, str(ROOT / "scripts" / script), *args],
                          cwd=str(cwd), capture_output=True, text=True)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def set_indep(path: Path, value: str | None) -> None:
    t = path.read_text(encoding="utf-8")
    if value is None:
        t2 = re.sub(r"^[ \t]*- 独立性[ \t]*[：:].*\n?", "", t, count=1, flags=re.M)
        if t2 == t:
            raise AssertionError(f"独立性行没删到: {path}")
    elif re.search(r"^[ \t]*- 独立性[ \t]*[：:]", t, re.M):
        t2 = re.sub(r"^[ \t]*- 独立性[ \t]*[：:].*$", "- 独立性：" + value, t, count=1, flags=re.M)
    else:
        # 上一步删掉了声明行：插回标题之后，便于继续测非法值
        lines = t.splitlines()
        for i, ln in enumerate(lines):
            if ln.startswith("# "):
                lines.insert(i + 1, "")
                lines.insert(i + 2, "- 独立性：" + value)
                break
        t2 = "\n".join(lines) + ("\n" if t.endswith("\n") else "")
    path.write_text(t2, encoding="utf-8")


def cases():
    return [
        ("review", "VERIFY/check_review.py",
         [("selftest/cases/golden/.trustee/VERIFY/review.md",
           ".trustee/VERIFY/review.md")],
         [".trustee/VERIFY/review.md"]),
        ("evidence", "VERIFY/check_evidence.py",
         [("selftest/cases/golden/.trustee/VERIFY/evidence.md",
           ".trustee/VERIFY/evidence.md"),
          ("selftest/cases/golden/.trustee/SPEC/spec.md", ".trustee/SPEC/spec.md"),
          ("selftest/cases/golden/.trustee/VERIFY/build.txt",
           ".trustee/VERIFY/build.txt"),
          ("selftest/cases/golden/.trustee/VERIFY/build.txt.meta.json",
           ".trustee/VERIFY/build.txt.meta.json")],
         [".trustee/VERIFY/evidence.md", ".trustee/SPEC/spec.md"]),
        ("convergence", "VERIFY/check_convergence.py",
         [("selftest/cases/golden/.trustee/VERIFY/convergence.md",
           ".trustee/VERIFY/convergence.md")],
         [".trustee/VERIFY/convergence.md"]),
        ("backcheck", "VERIFY/check_backcheck.py",
         [("selftest/cases/backcheck-ok/.trustee/VERIFY/backcheck.md",
           ".trustee/VERIFY/backcheck.md"),
          ("selftest/cases/backcheck-ok/.trustee/SPEC/traceability.md",
           ".trustee/SPEC/traceability.md"),
          ("selftest/cases/backcheck-ok/.trustee/SPEC/spec.md",
           ".trustee/SPEC/spec.md"),
          ("selftest/cases/backcheck-ok/.trustee/CHARTER/raw.md",
           ".trustee/CHARTER/raw.md"),
          ("selftest/cases/backcheck-ok/tests", "tests")],
         [".trustee/VERIFY/backcheck.md", ".trustee/SPEC/traceability.md",
          ".trustee/SPEC/spec.md"]),
    ]


with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    for label, script, fixtures, args in cases():
        wd = tmp / label
        wd.mkdir()
        for fx, dst in fixtures:
            src = ROOT / fx
            dest = wd / dst
            dest.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(src, dest)
            else:
                shutil.copyfile(src, dest)
        target = wd / args[0]

        rc, out = run(script, args, wd)
        if rc != 0:
            fail(f"{label} 合规基线未能放行：{out[:200]}")

        # 降级：放行不阻断，但必须出提醒
        set_indep(target, "降级（同上下文）— 原因：当前环境只能同上下文")
        rc, out = run(script, args, wd)
        if rc != 0:
            fail(f"{label} 降级应放行不阻断，实得 exit {rc}：{out[:200]}")
        elif "独立性为降级" not in out:
            fail(f"{label} 降级没有打出提醒：{out[:200]}")

        # 缺声明
        set_indep(target, None)
        rc, out = run(script, args, wd)
        if rc != 1 or "缺『独立性』声明" not in out:
            fail(f"{label} 缺独立性声明应拦：exit={rc} out={out[:200]}")

        # 非法开头
        set_indep(target, "随便写写")
        rc, out = run(script, args, wd)
        if rc != 1 or "只能以「独立」或「降级」开头" not in out:
            fail(f"{label} 非法独立性值应拦：exit={rc} out={out[:200]}")

        # 独立但没写载体
        set_indep(target, "独立")
        rc, out = run(script, args, wd)
        if rc != 1 or "没写『载体：』" not in out:
            fail(f"{label} 独立缺载体应拦：exit={rc} out={out[:200]}")

        # 降级但没写原因
        set_indep(target, "降级（同上下文）")
        rc, out = run(script, args, wd)
        if rc != 1 or "没写『原因：』" not in out:
            fail(f"{label} 降级缺原因应拦：exit={rc} out={out[:200]}")

    # loopctl 的人轨/机器轨出口：status / next / view 都要露出「独立性未保证」
    proj = tmp / "proj"
    proj.mkdir()
    L = [sys.executable, str(ROOT / "scripts/control/loopctl.py")]
    proc = subprocess.run([*L, "init", "feat", "--mode", "multi"], cwd=str(proj),
                          capture_output=True, text=True)
    if proc.returncode != 0:
        fail(f"init 失败：{proc.stdout}{proc.stderr}")
    art = proj / ".trustee/VERIFY/review.md"
    art.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "selftest/cases/golden/.trustee/VERIFY/review.md", art)
    set_indep(art, "降级（同上下文）— 原因：当前环境只能同上下文")

    for sub, want in (("status", "独立性未保证"), ("next", "[独立] 独立性未保证"),
                      ("view", "⚠ 未保证")):
        p = subprocess.run([*L, sub], cwd=str(proj), capture_output=True, text=True)
        out = p.stdout + p.stderr
        if want not in out:
            fail(f"loopctl {sub} 没露出「{want}」：{out[:300]}")

    # 改回独立声明后不再报警
    set_indep(art, "独立 — 载体：新会话 #2")
    p = subprocess.run([*L, "status"], cwd=str(proj), capture_output=True, text=True)
    if "独立性未保证" in (p.stdout + p.stderr):
        fail(f"独立声明后 status 仍报警：{p.stdout[:200]}")

print("[OK] 独立性两级声明：格式核对 / 降级提醒 / status·next·view 露标" if not FAILS
      else f"[FAIL] 独立性用例 {len(FAILS)} 项失败")
sys.exit(1 if FAILS else 0)
PY

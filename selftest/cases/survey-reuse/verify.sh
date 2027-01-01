# SURVEY 基线日志一经登记就是那一刻源码的事实：重记 SURVEY 门禁（产物改动/级联重跑）时
# 即使带 --run-checks 也不能拿实现后的当前代码把基线覆盖成实现后的结果；应复用已登记的
# 基线日志并把这一决定显式打出来。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
ROOT="$ROOT" python3 - <<'PY'
from __future__ import annotations

import hashlib, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(os.environ["ROOT"])
FIX = ROOT / "selftest" / "cases" / "loopctl-enter-done"
failures: list[str] = []


def fail(msg: str) -> None:
    failures.append(msg)
    print(f"[FAIL] {msg}")


def run(args: list[str], proj: Path, *, expect: int = 0,
        contains: tuple[str, ...] = (), not_contains: tuple[str, ...] = ()) -> str:
    p = subprocess.run([sys.executable, str(ROOT / "scripts/control/loopctl.py"), *args],
                       cwd=str(proj), capture_output=True, text=True)
    out = (p.stdout or "") + (p.stderr or "")
    if p.returncode != expect:
        fail(f"loopctl {' '.join(args)}：期望 exit {expect}，实得 {p.returncode}\n{out[-1200:]}")
    for kw in contains:
        if kw not in out:
            fail(f"loopctl {' '.join(args)} 输出缺少『{kw}』\n{out[-1200:]}")
    for kw in not_contains:
        if kw in out:
            fail(f"loopctl {' '.join(args)} 输出不该出现『{kw}』\n{out[-1200:]}")
    return out


with tempfile.TemporaryDirectory(prefix="trustee-survey-reuse-") as tmp:
    proj = Path(tmp) / "project"
    proj.mkdir()
    for src in FIX.iterdir():
        if src.name == "expect.json":
            continue
        dst = proj / src.name
        if src.is_dir():
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)
    subprocess.run([sys.executable, str(ROOT / "scripts/dev/selftest.py"),
                    "--seed-handoffs", str(proj)], capture_output=True, text=True)

    run(["init", "enter-done"], proj)
    run(["gate", "CHARTER", "pass"], proj, contains=("CHARTER 门禁通过",))
    run(["gate", "SPEC", "pass"], proj, contains=("SPEC 门禁通过",))
    run(["gate", "SURVEY", "pass", "--test-log", ".trustee/SURVEY/baseline_tests.txt"],
        proj, contains=("SURVEY 门禁通过",))

    log = proj / ".trustee/SURVEY/baseline_tests.txt"
    before = hashlib.sha256(log.read_bytes()).hexdigest()

    # 改动一个 SURVEY 产物 → SURVEY 回到当前阶段，reality-audit 槽位失效需重记
    ra = proj / ".trustee/SURVEY/reality-audit.md"
    ra.write_text(ra.read_text(encoding="utf-8") + "\n补充说明：基线日志已人工核对。\n",
                  encoding="utf-8")
    run(["status"], proj, contains=("stage   : SURVEY",))
    out = run(["gate", "SURVEY", "pass", "--run-checks"], proj,
              contains=("[NOTE] SURVEY 基线已登记", "用的是上次登记的那份",
                        "SURVEY 门禁通过"),
              not_contains=("[RUN] 执行",))
    if hashlib.sha256(log.read_bytes()).hexdigest() != before:
        fail("重记 SURVEY 门禁覆盖了已登记的基线日志（应复用原件，不能重跑当前代码写回）")
    if "baseline_tests.txt" not in out:
        fail(f"SURVEY 复用路径没有提到基线日志文件：\n{out[-800:]}")
    run(["status"], proj, contains=("stage   : DESIGN",))

if failures:
    print(f"[FAIL] {len(failures)} 项不符")
    raise SystemExit(1)
print("[OK] SURVEY 基线已登记后重记门禁复用原基线日志，不拿当前代码覆盖")
PY

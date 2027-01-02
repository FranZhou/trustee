# 单元出口的代码审查（IMPLEMENT）：每个源码单元 gate 前要过一道独立代码审查——
# 没审、独立性没声明、发现没处置、P1 写「不修」、复核没闭环都拦；处置与复核齐后放行；
# 审查闭环后不再派单。顺带钉住 VERIFY 的 review.md 里 P2 必须进处置表（不再「可留空」）。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
ROOT="$ROOT" python3 - <<'PY'
from __future__ import annotations

import os, re, shutil, subprocess, sys, tempfile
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
        fail(f"loopctl {' '.join(args)}：期望 exit {expect}，实得 {p.returncode}\n{out[-1400:]}")
    for kw in contains:
        if kw not in out:
            fail(f"loopctl {' '.join(args)} 输出缺少『{kw}』\n{out[-1400:]}")
    for kw in not_contains:
        if kw in out:
            fail(f"loopctl {' '.join(args)} 输出不该出现『{kw}』\n{out[-1400:]}")
    return out


def run_check(script: Path, args: list[str], cwd: Path, expect: int,
              contains: tuple[str, ...] = ()) -> str:
    p = subprocess.run([sys.executable, str(script), *args], cwd=str(cwd),
                       capture_output=True, text=True)
    out = (p.stdout or "") + (p.stderr or "")
    if p.returncode != expect:
        fail(f"{script.name} {' '.join(args)}：期望 exit {expect}，实得 {p.returncode}\n{out[-1400:]}")
    for kw in contains:
        if kw not in out:
            fail(f"{script.name} {' '.join(args)} 输出缺少『{kw}』\n{out[-1400:]}")
    return out


def strip_code_review(text: str) -> str:
    """删掉 `## 代码审查` 节（到下一个二级标题或文末）。"""
    lines = text.splitlines(keepends=True)
    out, skip = [], False
    for ln in lines:
        if ln.startswith("## "):
            skip = ln.strip() == "## 代码审查"
        if not skip:
            out.append(ln)
    return "".join(out)


with tempfile.TemporaryDirectory(prefix="trustee-code-review-") as tmp:
    tmp_path = Path(tmp)
    proj = tmp_path / "project"
    proj.mkdir()
    for src in FIX.iterdir():
        if src.name == "expect.json":
            continue
        dst = proj / src.name
        shutil.copytree(src, dst) if src.is_dir() else shutil.copy2(src, dst)
    subprocess.run([sys.executable, str(ROOT / "scripts/dev/selftest.py"),
                    "--seed-handoffs", str(proj)], capture_output=True, text=True)

    run(["init", "enter-done"], proj)
    run(["gate", "CHARTER", "pass"], proj, contains=("CHARTER 门禁通过",))
    run(["gate", "SPEC", "pass"], proj, contains=("SPEC 门禁通过",))
    run(["gate", "SURVEY", "pass", "--test-log", ".trustee/SURVEY/baseline_tests.txt"],
        proj, contains=("SURVEY 门禁通过",))
    run(["gate", "DESIGN", "pass"], proj, contains=("DESIGN 门禁通过",))

    impl = proj / ".trustee/IMPLEMENT"
    unit = impl / "IMPLEMENT-DS-01.md"
    test_log = ".trustee/VERIFY/current_tests.txt"
    if not unit.exists():
        fail("seed_handoffs 没生成 IMPLEMENT-DS-01.md")

    # 1) 没有 `## 代码审查` 节 → gate 预检拦住，并给出派单命令
    unit.write_text(strip_code_review(unit.read_text(encoding="utf-8")), encoding="utf-8")
    run(["gate", "IMPLEMENT", "pass", "--dry-run", "--test-log", test_log], proj, expect=1,
        contains=("IMPLEMENT-DS-01.md 缺少 `## 代码审查` 节", "brief code-reviewer --unit DS-01"))
    out = run(["next"], proj, contains=("单元代码审查：loopctl.py brief code-reviewer --unit DS-01",))
    run(["brief", "coder", "--unit", "DS-01", "--fix"], proj, expect=1,
        contains=("还没有 `## 代码审查` 节",))

    # 2) 派代码审查者：退出 0，brief 带角色卡与落笔位置
    run(["brief", "code-reviewer", "--unit", "DS-01"], proj, contains=(
        "代码审查者", "roles/code-reviewer.md", "## 代码审查", "IMPLEMENT-DS-01.md",
    ))

    # 3) 独立性没声明 → 拦
    base = unit.read_text(encoding="utf-8").rstrip("\n")
    no_indep = base + """

## 代码审查

- 审查者：代码审查者
- 审查对象：DS-01 的 diff

### 发现

| ID | 位置 | 级别 | 现象与依据 |
|---|---|---|---|
| Q-1 | src/schedule.py:55 | P2 | 循环内重复排序，建议把排序移出循环 |
| Q-2 | src/schedule.py:61 | P1 | 空输入时抛 IndexError，违背既有行为 |
"""
    unit.write_text(no_indep, encoding="utf-8")
    run(["gate", "IMPLEMENT", "pass", "--dry-run", "--test-log", test_log], proj, expect=1,
        contains=("缺『独立性』声明",))

    # 4) 声明独立性后：发现没有处置 → 拦，next 指到 coder --fix
    sect = no_indep.replace("- 审查者：代码审查者\n",
                            "- 审查者：代码审查者\n- 独立性：独立 — 载体：subagent #review-1\n", 1)
    unit.write_text(sect, encoding="utf-8")
    run(["gate", "IMPLEMENT", "pass", "--dry-run", "--test-log", test_log], proj, expect=1,
        contains=("Q-1 在 `### 处置` 里没有对应行", "Q-2 在 `### 处置` 里没有对应行"))
    run(["next"], proj, contains=("DS-01 有待处置的发现 → loopctl.py brief coder --unit DS-01 --fix",))
    out = run(["brief", "coder", "--unit", "DS-01", "--fix"], proj, contains=(
        "返修范围", "Q-1 | src/schedule.py:55", "Q-2 | src/schedule.py:61",
    ))

    # 5) 处置写了，但 P1 写「不修」→ 拦
    disp_bad = sect + """
### 处置

| ID | 处置 | 依据 |
|---|---|---|
| Q-1 | 已修 | src/schedule.py:60 把排序移到循环外 |
| Q-2 | 不修：成本高 | 改动会碰到公共入口 |
"""
    unit.write_text(disp_bad, encoding="utf-8")
    run(["gate", "IMPLEMENT", "pass", "--dry-run", "--test-log", test_log], proj, expect=1,
        contains=("Q-2 是 P1 却写「不修」", "代码审查还没复核"))

    # 6) 改成关掉原判 + 仍未复核 → 拦；next 指到复核
    disp_ok = disp_bad.replace("| Q-2 | 不修：成本高 | 改动会碰到公共入口 |",
                               "| Q-2 | 关掉：原判不成立 | 输入已在上游校验（src/schedule.py:20） |", 1)
    unit.write_text(disp_ok, encoding="utf-8")
    run(["gate", "IMPLEMENT", "pass", "--dry-run", "--test-log", test_log], proj, expect=1,
        contains=("代码审查还没复核",))
    run(["next"], proj, contains=("DS-01 待复核 → loopctl.py brief code-reviewer --unit DS-01",))
    run(["brief", "code-reviewer", "--unit", "DS-01"], proj, contains=("代码审查者",))

    # 7) 复核未闭环 → 拦；复核通过 → 预检放行
    unit.write_text(disp_ok + "\n- 复核：未闭环 — Q-1 的排序还在内层循环\n", encoding="utf-8")
    run(["gate", "IMPLEMENT", "pass", "--dry-run", "--test-log", test_log], proj, expect=1,
        contains=("代码审查复核未通过",))
    unit.write_text(disp_ok + "\n- 复核：通过 — Q-1 已闭环（src/schedule.py:60），Q-2 原判不成立\n",
                    encoding="utf-8")
    run(["gate", "IMPLEMENT", "pass", "--dry-run", "--test-log", test_log], proj, expect=0)

    # 8) DS-02：「无实质发现」没给理由 → 拦；给理由 → 放行
    unit2 = impl / "IMPLEMENT-DS-02.md"
    t2 = unit2.read_text(encoding="utf-8")
    if "- 无实质发现 — " not in t2:
        fail("seed_handoffs 的代码审查节没有「无实质发现 — 理由」行")
    unit2.write_text(re.sub(r"(?m)^- 无实质发现.*$", "- 无实质发现", t2, count=1),
                     encoding="utf-8")
    run(["gate", "IMPLEMENT-DS-02.md", "pass", "--dry-run", "--test-log", test_log], proj,
        expect=1, contains=("写了「无实质发现」但没给理由",))
    unit2.write_text(t2, encoding="utf-8")
    run(["gate", "IMPLEMENT-DS-02.md", "pass", "--dry-run", "--test-log", test_log], proj, expect=0)

    # 9) 审查闭环后（单元还没正式放行）不再派代码审查者，也不让 Coder 返修
    run(["brief", "code-reviewer", "--unit", "DS-01"], proj, expect=1,
        contains=("代码审查已闭环",))
    run(["brief", "coder", "--unit", "DS-01", "--fix"], proj, expect=1,
        contains=("代码审查已闭环，无需返修",))

    # 10) 两个单元都闭环 → IMPLEMENT 门禁真正放行（之后阶段推进，IMPLEMENT 的派单一律拒）
    run(["gate", "IMPLEMENT", "pass", "--test-log", test_log], proj,
        contains=("IMPLEMENT 门禁通过",))
    run(["status"], proj, contains=("stage   : VERIFY",))
    run(["brief", "code-reviewer", "--unit", "DS-02"], proj, expect=1,
        contains=("当前阶段是 VERIFY",))

    # 11) VERIFY 的 review.md：P2 不处置也被拦（以前「可留空」）
    vdir = tmp_path / "review-p2"
    vdir.mkdir()
    src_review = ROOT / "selftest/cases/golden/.trustee/VERIFY/review.md"
    shutil.copy2(src_review, vdir / "review.md")
    run_check(ROOT / "scripts/VERIFY/check_review.py", ["review.md"], vdir, 0)
    text = (vdir / "review.md").read_text(encoding="utf-8")
    rows = [ln for ln in text.splitlines(keepends=True) if not ln.startswith("| P2-1 |")]
    if len(rows) == len(text.splitlines(keepends=True)):
        fail("golden 的 review.md 里找不到 P2-1 处置行，P2 用例无法构造")
    (vdir / "review.md").write_text("".join(rows), encoding="utf-8")
    run_check(ROOT / "scripts/VERIFY/check_review.py", ["review.md"], vdir, 1,
              contains=("P2-1 在『处置』里没有对应行",))

if failures:
    print(f"[FAIL] {len(failures)} 项不符")
    raise SystemExit(1)
print("[OK] 单元代码审查：未审 / 未声明独立性 / 未处置 / P1 不修 / 未复核 / 无发现无理由都拦；"
      "处置与复核齐后放行；闭环后不再派单；review.md 的 P2 必须进处置表")
PY

#!/usr/bin/env python3
"""带既有失败测试的工程 E2E：红色基线走通全流程，且不让门禁逼出作弊。

为什么需要它:
  前面的 E2E 基线都是全绿。真实仓库更常见的是「动手前就有几条一直红的测试」：
  如果门禁要求 `--run-checks` 全绿、`replay_gate --require-green` 只看 all_fails 非空
  就否决，那么带存量红的工程永远过不了 IMPLEMENT/VERIFY——agent 只有两条路：
  删掉/跳过那条旧测试，或把判据改成「无视失败」。这正是门禁演变成反模式的样子。

这条用例用一个小型 Python 工程（基线 3 passed + 1 failed 既有失败）从 kickoff
真走到 DONE，再在副本上做四次负向验证：
  1. 基线数字说谎（3 passed, 0 failed / 漏写 failed）→ verify_evidence 必拦；
  2. 弄坏基线通过用例 → replay_gate 判回归必拦；
  3. 本轮新增失败 → replay_gate --require-green 必拦；
  4. 删掉基线既有失败用例让日志变绿 → replay_gate 必拦（修好只能是 FAIL→PASS）。

运行: python3 selftest/cases/e2e-known-fail/e2e.py
退出码: 0 = 全流程与负向验证都成立；1 = 任一环节失败
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CASE = Path(__file__).resolve().parent
ROOT = CASE.parents[2]
FIXTURE = CASE / "fixture"
LOOPCTL = ROOT / "scripts" / "control" / "loopctl.py"
KICKOFF = ROOT / "scripts" / "control" / "kickoff.py"
SCRIPTS = ROOT / "scripts"

sys.path.insert(0, str(SCRIPTS))
import paths  # noqa: E402


def env_for_run() -> dict[str, str]:
    env = os.environ.copy()
    env.update({
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "trustee-e2e",
        "GIT_AUTHOR_EMAIL": "trustee-e2e@example.invalid",
        "GIT_COMMITTER_NAME": "trustee-e2e",
        "GIT_COMMITTER_EMAIL": "trustee-e2e@example.invalid",
    })
    return env


ENV = env_for_run()


def run(cmd: list[str], cwd: Path, *, expect: int = 0,
        want: str | list[str] | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, cwd=str(cwd), env=ENV, capture_output=True, text=True)
    body = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode != expect:
        print(f"[FAIL] {' '.join(cmd)}（cwd={cwd}）")
        print(f"       期望 exit {expect}，实得 {proc.returncode}")
        print(body[-3000:])
        raise SystemExit(1)
    wants = [want] if isinstance(want, str) else (want or [])
    for w in wants:
        if w not in body:
            print(f"[FAIL] {' '.join(cmd)} 输出缺少『{w}』")
            print(body[-3000:])
            raise SystemExit(1)
    return proc


def git(args: list[str], cwd: Path) -> str:
    return run(["git", *args], cwd).stdout.strip()


def script(name: str) -> str:
    found = paths.script(name)
    if found is None:
        print(f"[FAIL] 找不到脚本 {name}")
        raise SystemExit(1)
    return str(found)


def copy_fixture(src: Path, dst: Path) -> None:
    shutil.copytree(src, dst, dirs_exist_ok=True)


def rel(case_dir: Path, name: str) -> str:
    return paths.resolve(name, case_dir).relative_to(case_dir).as_posix()


def stamp_review_input(proj: Path) -> None:
    """review.md 记下本轮 review-input.md 的指纹——旧审查不能替新实现背书。"""
    ri = paths.resolve("review-input.md", proj)
    rv = paths.resolve("review.md", proj)
    fp = hashlib.sha256(ri.read_bytes()).hexdigest()[:16]
    text = rv.read_text(encoding="utf-8")
    stamped = text.replace("## 审查输入\n", f"## 审查输入\n\n- 输入指纹：{fp}\n", 1)
    if stamped == text:
        print("[FAIL] review.md 夹具缺「## 审查输入」小节")
        raise SystemExit(1)
    rv.write_text(stamped, encoding="utf-8")


def walk_to_done(proj: Path) -> str:
    """真跑一遍：kickoff → 六道门 → DONE。返回锁定 commit。"""
    copy_fixture(FIXTURE / "before", proj)
    git(["init", "-q", "."], proj)
    git(["add", "-A"], proj)
    git(["commit", "-qm", "baseline (含 1 条既有失败)"], proj)

    run([
        sys.executable, str(KICKOFF),
        "--from", "docs/requirements/scheduling.md",
        "--goal", "排班列表把同一人的重叠或首尾相接班次合并成一段",
        "--not-do", "不合并不同人的班次；不顺带修基线既有失败用例",
        "--accept", "python3 -m unittest discover -v 无新增失败（基线既有失败 1 条保持原样）",
    ], proj, want="CHARTER")

    commands = proj / ".trustee" / "crosscut" / "CHARTER" / "commands.md"
    commands.parent.mkdir(parents=True, exist_ok=True)
    commands.write_text(
        "# 命令契约 — RUN 级\n\n## 五槽位\n\n"
        "- build：`python3 -m compileall -q src`\n"
        "- test：`python3 -m unittest discover -v`\n"
        "- test-log：未配置\n"
        "- lint：未配置\n"
        "- coverage：未配置\n",
        encoding="utf-8",
    )

    def loop(*args: str, expect: int = 0, want: str | None = None):
        if args and args[0] == "gate":
            subprocess.run([sys.executable, str(ROOT / "scripts/dev/selftest.py"),
                            "--seed-handoffs", str(proj)], cwd=str(proj),
                           capture_output=True, text=True)
        return run([sys.executable, str(LOOPCTL), *args], proj,
                   expect=expect, want=want)

    shutil.copyfile(FIXTURE / "artifacts" / "sources.md",
                    paths.target("sources.md", proj))
    loop("gate", "CHARTER", "pass", want="CHARTER 门禁通过")
    loop("enter", "SPEC")
    for name in ("spec.md", "traceability.md", "reality-audit.md", "workorders.md",
                 "gwt.md", "evidence.md", "review.md", "convergence.md",
                 "backcheck.md"):
        target = paths.target(name, proj)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(FIXTURE / "artifacts" / name, target)
    ledger = paths.target("survey-ledger.md", proj)
    ledger.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(FIXTURE / "artifacts" / "survey-ledger.md", ledger)
    copy_fixture(FIXTURE / "artifacts" / "evidence", ledger.parent / "evidence")

    loop("gate", "SPEC", "pass", "--artifact",
         str(paths.target("spec.md", proj).relative_to(proj)), want="SPEC 门禁通过")
    loop("enter", "SURVEY")
    # 关键点 1：基线测试命令 exit 1（1 条既有失败），SURVEY 门禁仍须放行并登记红色基线。
    survey = loop("gate", "SURVEY", "pass", "--artifact",
                  str(paths.target("reality-audit.md", proj).relative_to(proj)),
                  "--artifact", str(ledger.relative_to(proj)),
                  "--run-checks", want="SURVEY 门禁通过")
    if "基线测试 exit 1" not in survey.stdout and "基线测试 exit 1" not in survey.stderr:
        print("[FAIL] SURVEY 没有如实提示基线测试 exit 1")
        print(survey.stdout[-2000:])
        raise SystemExit(1)
    loop("enter", "DESIGN")
    loop("gate", "DESIGN", "pass",
         "--artifact", str(paths.target("workorders.md", proj).relative_to(proj)),
         "--artifact", str(paths.target("gwt.md", proj).relative_to(proj)),
         want="DESIGN 门禁通过")
    loop("enter", "IMPLEMENT")

    copy_fixture(FIXTURE / "after", proj)
    git(["add", "-A"], proj)
    git(["commit", "-qm", "implement interval merge"], proj)
    # 关键点 2：当前日志仍是 1 条失败（基线既有），IMPLEMENT/VERIFY 必须放行。
    impl = loop("gate", "IMPLEMENT", "pass", "--run-checks",
                want="IMPLEMENT 门禁通过")
    if "基线既有失败 1 项仍在" not in impl.stdout:
        print("[FAIL] IMPLEMENT 重放输出没有列出基线既有失败")
        print(impl.stdout[-2000:])
        raise SystemExit(1)
    stamp_review_input(proj)
    loop("enter", "VERIFY")
    loop("gate", "VERIFY", "pass",
         "--artifact", str(paths.target("evidence.md", proj).relative_to(proj)),
         "--artifact", str(paths.target("review.md", proj).relative_to(proj)),
         "--artifact", str(paths.target("convergence.md", proj).relative_to(proj)),
         "--artifact", str(paths.target("backcheck.md", proj).relative_to(proj)),
         "--run-checks", want="VERIFY 门禁通过")
    loop("enter", "DONE", want="进入 DONE")
    status = loop("status")
    if "state   : DONE" not in status.stdout or "chain   : 完好" not in status.stdout:
        print("[FAIL] DONE 状态或封印链不对\n" + status.stdout)
        raise SystemExit(1)
    return git(["rev-parse", "HEAD"], proj)


def _clone(proj: Path, name: str) -> Path:
    dst = proj.parent / name
    run(["git", "clone", "-q", "--no-hardlinks", str(proj), str(dst)], proj.parent)
    shutil.copytree(proj / ".trustee", dst / ".trustee", dirs_exist_ok=True)
    return dst


def check_positive(proj: Path) -> None:
    base = paths.resolve("baseline_tests.txt", proj).read_text(encoding="utf-8")
    cur = paths.resolve("current_tests.txt", proj).read_text(encoding="utf-8")
    if base.count("... ok") != 3 or "... FAIL" not in base:
        print("[FAIL] 基线日志不是「3 通过 + 1 失败」\n" + base)
        raise SystemExit(1)
    if cur.count("... ok") != 9 or cur.count("... FAIL") != 1:
        print("[FAIL] 当前日志不是「9 通过 + 1 既有失败」\n" + cur)
        raise SystemExit(1)
    run([sys.executable, script("replay_gate.py"),
         rel(proj, "baseline_tests.txt"), rel(proj, "current_tests.txt"),
         "--require-green"], proj,
        want=["无回归", "基线既有失败 1 项仍在", "test_legacy_gap_expectation_pending"])
    audit = paths.resolve("reality-audit.md", proj).read_text(encoding="utf-8")
    if "3 passed, 1 failed" not in audit:
        print("[FAIL] reality-audit 没有如实写 3 passed, 1 failed")
        raise SystemExit(1)
    evidence = paths.resolve("evidence.md", proj).read_text(encoding="utf-8")
    if "9 passed, 1 failed" not in evidence or "基线既有失败" not in evidence:
        print("[FAIL] evidence 没有如实登记既有失败（不得写成 0 failed）")
        raise SystemExit(1)
    print("[OK] 红色基线语义：SURVEY 登记 3 passed, 1 failed；当前 9 passed, 1 failed；"
          "基线既有失败 1 项仍在且不算本轮回归")


def negative_checks(proj: Path, survey_base: str) -> None:
    # 1) 基线数字说谎：写成全绿 / 漏写失败数，verify_evidence 必须拦。
    c = _clone(proj, "neg-truth")
    audit = paths.resolve("reality-audit.md", c)
    orig = audit.read_text(encoding="utf-8")
    bad = orig.replace("- 基线结果：3 passed, 1 failed", "- 基线结果：3 passed, 0 failed")
    if bad == orig:
        print("[FAIL] 负向变异未命中基线结果行")
        raise SystemExit(1)
    audit.write_text(bad, encoding="utf-8")
    cmd = [sys.executable, script("verify_evidence.py"), rel(c, "reality-audit.md"), ".",
           "--test-log", rel(c, "baseline_tests.txt"), "--at", survey_base]
    run(cmd, c, expect=1, want="基线数字失实")
    audit.write_text(orig.replace("- 基线结果：3 passed, 1 failed", "- 基线结果：3 passed"),
                     encoding="utf-8")
    run(cmd, c, expect=1, want="没写失败数")
    print("[NEG] 基线数字说谎被拦：3 passed, 0 failed / 漏写 failed 数")

    # 2) 弄坏基线通过用例 → 判回归。
    c = _clone(proj, "neg-regression")
    core = c / "src" / "intervals" / "core.py"
    t = core.read_text(encoding="utf-8")
    broken = t.replace(
        "return outer.start <= inner.start and inner.end <= outer.end",
        "return outer.start < inner.start and inner.end <= outer.end")
    if broken == t:
        print("[FAIL] 负向变异未命中 contains 断言对象")
        raise SystemExit(1)
    core.write_text(broken, encoding="utf-8")
    bad_log = c / ".trustee" / "AS-IS" / "VERIFY" / "neg_regression.txt"
    run([sys.executable, script("runtests.py"), "--root", ".", "--slot", "test-log",
         "--out", str(bad_log)], c, expect=1)
    run([sys.executable, script("replay_gate.py"), rel(c, "baseline_tests.txt"),
         str(bad_log.relative_to(c)), "--require-green"], c, expect=1,
        want=["被破坏", "test_contains_inclusive_bounds"])
    print("[NEG] 弄坏基线通过用例被拦：replay_gate 判回归")

    # 3) 本轮新增失败 → --require-green 必须拦（基线既有失败不算新增）。
    c = _clone(proj, "neg-newfail")
    tm = c / "tests" / "test_merge.py"
    t = tm.read_text(encoding="utf-8")
    broken = t.replace("self.assertEqual(merge_intervals([]), [])",
                       "self.assertEqual(merge_intervals([]), [Interval(0, 1)])")
    if broken == t:
        print("[FAIL] 负向变异未命中 test_merge_empty")
        raise SystemExit(1)
    tm.write_text(broken, encoding="utf-8")
    new_log = c / ".trustee" / "AS-IS" / "VERIFY" / "neg_newfail.txt"
    run([sys.executable, script("runtests.py"), "--root", ".", "--slot", "test-log",
         "--out", str(new_log)], c, expect=1)
    run([sys.executable, script("replay_gate.py"), rel(c, "baseline_tests.txt"),
         str(new_log.relative_to(c)), "--require-green"], c, expect=1,
        want=["当前有 1 个新增失败用例", "test_merge_empty"])
    print("[NEG] 本轮新增失败被拦：--require-green 只放过基线既有失败")

    # 4) 删掉既有失败用例让日志变绿 → 必须拦（不是修好）。
    c = _clone(proj, "neg-delete-known")
    tc = c / "tests" / "test_core.py"
    t = tc.read_text(encoding="utf-8")
    idx = t.find("    def test_legacy_gap_expectation_pending")
    if idx < 0:
        print("[FAIL] 负向变异未找到既有失败用例")
        raise SystemExit(1)
    tc.write_text(t[:idx].rstrip() + "\n", encoding="utf-8")
    del_log = c / ".trustee" / "AS-IS" / "VERIFY" / "neg_deleted.txt"
    run([sys.executable, script("runtests.py"), "--root", ".", "--slot", "test-log",
         "--out", str(del_log)], c, expect=0)
    run([sys.executable, script("replay_gate.py"), rel(c, "baseline_tests.txt"),
         str(del_log.relative_to(c)), "--require-green"], c, expect=1,
        want=["基线既有失败", "消失", "test_legacy_gap_expectation_pending"])
    print("[NEG] 删掉既有失败用例让日志变绿被拦：修好只能是 FAIL→PASS")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="trustee-e2e-known-fail-") as tmp:
        proj = Path(tmp) / "project"
        proj.mkdir()
        walk_to_done(proj)
        state = json.loads((proj / ".trustee" / "state.json").read_text(encoding="utf-8"))
        survey_base = state.get("survey_base") or ""
        if not survey_base:
            print("[FAIL] state.json 没有 survey_base")
            return 1
        check_positive(proj)
        negative_checks(proj, survey_base)
    print("[E2E] 已知失败工程全流程通过：kickoff → CHARTER → SPEC → SURVEY → "
          "DESIGN → IMPLEMENT → VERIFY → DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())

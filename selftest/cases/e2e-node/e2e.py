#!/usr/bin/env python3
"""非 Python 语言工程 E2E：一个 Node.js 项目从 kickoff 真走到 DONE，再在锁定 commit 上重跑。

为什么需要它（接在 e2e-real / repos-e2e 之后）:
  e2e-real 与 repos-e2e 都是 Python + unittest，验证的只是「一种测试框架下门禁串起来能通」。
  skill 对外的承诺是语言无关：契约五槽位、runtests 来源戳、replay_gate 逐 case 重放
  （解析器表里的 tap / jest / go / cargo / xctest / junit）、check_reality 的搜索回译、
  verify_evidence 的 LOC 核对、review 的 OK(tool:) 日志佐证——任何一处偷偷写着
  `.py`/unittest 口径，只有非 Python 工程走到 VERIFY 才会暴露。本文件用一个小型
  Node 工程（只用 Node 内置 node:test、零依赖）真改代码、真跑 `node --test`、
  真过六道门，并克隆到锁定 commit 重跑全部裁决与测试重放 + 负向变异。

流程: kickoff → CHARTER → SPEC → SURVEY(--run-checks) → DESIGN → 改代码并提交
      → IMPLEMENT(--run-checks) → VERIFY(--run-checks) → DONE；再 clone 到锁定
      commit 重跑 15 项产物裁决、测试命令语义重放与一次负向变异验证。

运行: python3 selftest/cases/e2e-node/e2e.py
退出码: 0 = 全流程与重跑都通过（或本机没有 Node >= 18.15，打印 [SKIP]）；1 = 失败
"""

from __future__ import annotations

import hashlib
import json
import os
import re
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
        "GIT_AUTHOR_NAME": "trustee-e2e-node",
        "GIT_AUTHOR_EMAIL": "trustee-e2e-node@example.invalid",
        "GIT_COMMITTER_NAME": "trustee-e2e-node",
        "GIT_COMMITTER_EMAIL": "trustee-e2e-node@example.invalid",
    })
    return env


ENV = env_for_run()


# 实测下限：18.15.0 起 node --test 对逐条用例输出顶层 TAP（`ok N - 用例名`），
# replay_gate 的逐 case 重放与 e2e 的用例级断言才成立。18.1–18.14 只按文件输出
# 嵌套 TAP（`ok N - 文件路径`），18.0 甚至还没有 `--test` 标志。
NODE_MIN = (18, 15)


def node_version_ok(text: str) -> bool:
    """版本串是否达到下限（按 major.minor 比，18.15.0 起算）。"""
    m = re.match(r"v(\d+)\.(\d+)\.", text.strip())
    return bool(m) and (int(m.group(1)), int(m.group(2))) >= NODE_MIN


def node_ok() -> bool:
    """Node >= 18.15（内置 node:test 逐用例 TAP 输出）。缺了返回 False，由 main 打印 SKIP。"""
    if not shutil.which("node"):
        return False
    try:
        out = subprocess.run(["node", "-v"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False
    return node_version_ok(out.stdout)


def run(cmd: list[str], cwd: Path, *, expect: int = 0,
        want: str | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, cwd=str(cwd), env=ENV, capture_output=True, text=True)
    body = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode != expect:
        print(f"[FAIL] {' '.join(cmd)}（cwd={cwd}）")
        print(f"       期望 exit {expect}，实得 {proc.returncode}")
        print(body[-3000:])
        raise SystemExit(1)
    if want and want not in body:
        print(f"[FAIL] {' '.join(cmd)} 输出缺少『{want}』")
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
    git(["commit", "-qm", "baseline"], proj)

    run([
        sys.executable, str(KICKOFF),
        "--from", "docs/requirements/scheduling.md",
        "--goal", "排班列表把同一人的重叠或首尾相接班次合并成一段",
        "--not-do", "不合并不同人的班次",
        "--accept", "node --test test/*.test.js 全绿",
    ], proj, want="CHARTER")

    commands = proj / ".trustee" / "crosscut" / "CHARTER" / "commands.md"
    commands.parent.mkdir(parents=True, exist_ok=True)
    commands.write_text(
        "# 命令契约 — RUN 级\n\n## 五槽位\n\n"
        "- build：`for f in src/*.js test/*.js; do node --check \"$f\" || exit 1; done`\n"
        "- test：`node --test test/*.test.js`\n"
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
    loop("gate", "SURVEY", "pass", "--artifact",
         str(paths.target("reality-audit.md", proj).relative_to(proj)),
         "--artifact", str(ledger.relative_to(proj)),
         "--run-checks", want="SURVEY 门禁通过")
    loop("enter", "DESIGN")
    loop("gate", "DESIGN", "pass",
         "--artifact", str(paths.target("workorders.md", proj).relative_to(proj)),
         "--artifact", str(paths.target("gwt.md", proj).relative_to(proj)),
         want="DESIGN 门禁通过")
    loop("enter", "IMPLEMENT")

    copy_fixture(FIXTURE / "after", proj)
    git(["add", "-A"], proj)
    git(["commit", "-qm", "implement interval merge in node"], proj)
    loop("gate", "IMPLEMENT", "pass", "--run-checks",
         want="IMPLEMENT 门禁通过")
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
    # 非 Python 工程走通的标志：current_tests.txt 来自 node --test 的逐 case 输出
    cur_log = paths.resolve("current_tests.txt", proj).read_text(encoding="utf-8")
    if not re.search(r"(?m)^(?:ok \d+ - |✔ )merge same start\b", cur_log):
        print("[FAIL] current_tests.txt 不是 node --test 的逐 case 日志：\n" + cur_log[-1500:])
        raise SystemExit(1)
    return git(["rev-parse", "HEAD"], proj)


def rerun_gates(proj: Path, locked: str, survey_base: str) -> None:
    """在干净 clone 的锁定 commit 上重跑全部门禁 + 测试命令重放。"""
    rerun = proj.parent / "rerun"
    run(["git", "clone", "-q", "--no-hardlinks", str(proj), str(rerun)], proj.parent)
    head = git(["rev-parse", "HEAD"], rerun)
    if head != locked:
        print(f"[FAIL] 重跑副本 HEAD {head[:7]} ≠ 锁定 commit {locked[:7]}")
        raise SystemExit(1)
    shutil.copytree(proj / ".trustee", rerun / ".trustee", dirs_exist_ok=True)

    def rel(name: str) -> str:
        return paths.resolve(name, rerun).relative_to(rerun).as_posix()

    commands = [
        ["check_spec.py", rel("spec.md")],
        ["check_granularity.py", rel("spec.md")],
        ["check_reality.py", rel("reality-audit.md")],
        ["check_survey.py", rel("survey-ledger.md"), rel("reality-audit.md")],
        ["check_units.py", rel("workorders.md"), rel("traceability.md")],
        ["check_granularity.py", rel("workorders.md")],
        ["check_units.py", rel("gwt.md"), rel("traceability.md")],
        ["check_granularity.py", rel("gwt.md")],
        ["check_evidence.py", rel("evidence.md"), rel("spec.md"), rel("changed.txt")],
        ["check_review.py", rel("review.md")],
        ["check_convergence.py", rel("convergence.md")],
        ["check_backcheck.py", rel("backcheck.md"), rel("traceability.md"), rel("spec.md")],
        ["check_l0.py", rel("traceability.md"),
         "--source", "docs/requirements/scheduling.md", "--spec", rel("spec.md")],
        ["verify_evidence.py", rel("reality-audit.md"), ".",
         "--test-log", rel("baseline_tests.txt"), "--at", survey_base],
        ["rollup_coverage.py", rel("traceability.md"), rel("reality-audit.md")],
        ["replay_gate.py", rel("baseline_tests.txt"), rel("current_tests.txt"),
         "--require-green"],
    ]
    for argv in commands:
        run([sys.executable, script(argv[0]), *argv[1:]], rerun)

    # 语义重放：不采信记录日志，按命令契约重新执行测试，再与记录日志双向比对
    fresh_log = rerun / ".trustee" / "L4" / "VERIFY" / "current_tests.replay.txt"
    run([sys.executable, script("runtests.py"), "--root", ".", "--slot", "test-log",
         "--out", str(fresh_log)], rerun, want="9 个用例")
    recorded = rel("current_tests.txt")
    run([sys.executable, script("replay_gate.py"), recorded, str(fresh_log),
         "--require-green"], rerun)
    run([sys.executable, script("replay_gate.py"), str(fresh_log), recorded,
         "--require-green"], rerun)

    # 负向验证：重跑并非无效重复。把相接判定改坏，重放必须拦住
    core = rerun / "src" / "intervals.js"
    broken = core.read_text(encoding="utf-8").replace(
        "if (cur.start <= last.end) {", "if (cur.start < last.end) {")
    if broken == core.read_text(encoding="utf-8"):
        print("[FAIL] 负向变异没有命中目标行")
        raise SystemExit(1)
    core.write_text(broken, encoding="utf-8")
    bad_log = rerun / ".trustee" / "L4" / "VERIFY" / "current_tests.broken.txt"
    run([sys.executable, script("runtests.py"), "--root", ".", "--slot", "test-log",
         "--out", str(bad_log)], rerun, expect=1)
    run([sys.executable, script("replay_gate.py"), recorded, str(bad_log),
         "--require-green"], rerun, expect=1, want="被破坏")

    print(f"[RERUN] 门禁重跑通过：16 项产物裁决 + 1 次测试命令重放（锁定 {locked[:7]}）")


def main() -> int:
    if not node_ok():
        print("[SKIP] 本机没有 Node >= 18.15（node --test 逐用例输出需要），跳过非 Python 工程 E2E")
        return 0
    with tempfile.TemporaryDirectory(prefix="trustee-e2e-node-") as tmp:
        proj = Path(tmp) / "project"
        proj.mkdir()
        locked = walk_to_done(proj)
        state = json.loads((proj / ".trustee" / "state.json").read_text(encoding="utf-8"))
        survey_base = state.get("survey_base") or ""
        if not survey_base:
            print("[FAIL] state.json 没有 survey_base")
            return 1
        rerun_gates(proj, locked, survey_base)
    print("[E2E] 全流程通过：kickoff → CHARTER → SPEC → SURVEY → DESIGN → IMPLEMENT → "
          "VERIFY → DONE（Node.js / node:test 9 用例）")
    return 0


if __name__ == "__main__":
    sys.exit(main())

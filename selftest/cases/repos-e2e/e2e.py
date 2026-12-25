#!/usr/bin/env python3
"""多仓多链路真实工程 E2E：需求工作区根 + server/ 与 app/ 两个端仓。

为什么需要它（接在 e2e-real 之后）:
  1. e2e-real 只走单仓 `.`，多仓支持——SL 的端/仓库列、按仓命令契约、逐仓基线/当前
     日志、逐仓改动清单、跨仓 Contract Edge 两侧验证、按仓 review 日志佐证——每条机制各有一组
     夹具，但拼起来能不能走完六道门没有任何端到端用例。本文件用同一套「排班区间合并」
     领域拆成两个独立 git 仓，真改代码、真跑两仓 unittest、真过六道门。
  2. 工作区根不是 git 仓库、两个端仓各自是独立 git 仓库。kickoff、gate、enter、
     changed.txt、verify_evidence --at repo=sha 都必须在这种布局下成立。
  3. review.md 的 OK(tool: …) 一条指向 server 仓日志里的测试、一条指向 app 仓日志里的
     测试：只读单仓日志的实现在这里会被门禁拦下。

流程: kickoff → CHARTER → SPEC → SURVEY(--run-checks) → DESIGN → 改两仓并各自提交
      → IMPLEMENT(--run-checks) → VERIFY(--run-checks) → DONE；
      再把两个端仓 clone 到锁定 commit 上重跑全部产物裁决、按仓测试重放，
      并做一次负向变异验证。

运行: python3 selftest/cases/repos-e2e/e2e.py
退出码: 0 = 全流程与重跑都通过；1 = 任一环节失败（打印失败命令与输出）
"""

from __future__ import annotations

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

REPOS = ("server", "app")
ARTIFACTS = ("spec.md", "traceability.md", "reality-audit.md", "survey-ledger.md",
             "workorders.md", "gwt.md", "evidence.md", "review.md",
             "convergence.md", "backcheck.md")


def fail(msg: str) -> None:
    print(f"[FAIL] {msg}")
    raise SystemExit(1)


def env_for_run() -> dict[str, str]:
    env = os.environ.copy()
    env.update({
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "trustee-repos-e2e",
        "GIT_AUTHOR_EMAIL": "trustee-repos-e2e@example.invalid",
        "GIT_COMMITTER_NAME": "trustee-repos-e2e",
        "GIT_COMMITTER_EMAIL": "trustee-repos-e2e@example.invalid",
    })
    return env


ENV = env_for_run()


def run(cmd: list[str], cwd: Path, *, expect: int = 0,
        want: str | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, cwd=str(cwd), env=ENV, capture_output=True, text=True)
    body = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode != expect:
        print(f"[FAIL] {' '.join(cmd)}（cwd={cwd}）")
        print(f"       期望 exit {expect}，实得 {proc.returncode}")
        print(body[-4000:])
        raise SystemExit(1)
    if want and want not in body:
        print(f"[FAIL] {' '.join(cmd)} 输出缺少『{want}』")
        print(body[-4000:])
        raise SystemExit(1)
    return proc


def require(body: str, needles: list[str], label: str) -> None:
    missing = [n for n in needles if n not in body]
    if missing:
        print(f"[FAIL] {label} 缺少：{'、'.join(missing)}")
        print(body[-4000:])
        raise SystemExit(1)


def git(args: list[str], cwd: Path) -> str:
    return run(["git", *args], cwd).stdout.strip()


def script(name: str) -> str:
    found = find_script(name)
    return str(found)


def find_script(name: str) -> Path:
    sys.path.insert(0, str(SCRIPTS))
    import paths  # noqa: PLC0415
    found = paths.script(name)
    if found is None:
        fail(f"找不到脚本 {name}")
    return found


def copy_fixture(src: Path, dst: Path) -> None:
    shutil.copytree(src, dst, dirs_exist_ok=True)


def stamp_review_input(proj: Path) -> None:
    """review.md 记下本轮 review-input.md 的指纹——旧审查不能替新实现背书。"""
    import hashlib  # noqa: PLC0415
    sys.path.insert(0, str(SCRIPTS))
    import paths  # noqa: PLC0415
    ri = paths.resolve("review-input.md", proj)
    rv = paths.resolve("review.md", proj)
    fp = hashlib.sha256(ri.read_bytes()).hexdigest()[:16]
    text = rv.read_text(encoding="utf-8")
    stamped = text.replace("## 审查输入\n", f"## 审查输入\n\n- 输入指纹：{fp}\n", 1)
    if stamped == text:
        fail("review.md 夹具缺「## 审查输入」小节")
    rv.write_text(stamped, encoding="utf-8")


def repo_rel(repo: str, name: str, root: Path) -> str:
    sys.path.insert(0, str(SCRIPTS))
    import paths  # noqa: PLC0415
    return paths.repo_target(name, repo, root).relative_to(root).as_posix()


def walk_to_done(proj: Path) -> tuple[dict[str, str], dict[str, str]]:
    """真跑一遍多仓流程：kickoff → 六道门 → DONE。返回 (锁定 commit, 基线 sha)。"""
    sys.path.insert(0, str(SCRIPTS))
    import paths  # noqa: PLC0415

    copy_fixture(FIXTURE / "docs", proj / "docs")
    for repo in REPOS:
        copy_fixture(FIXTURE / repo, proj / repo)
        git(["init", "-q", "."], proj / repo)
        git(["add", "-A"], proj / repo)
        git(["commit", "-qm", f"baseline {repo}"], proj / repo)

    run([
        sys.executable, str(KICKOFF),
        "--from", "docs/requirements/scheduling.md",
        "--goal", "排班列表把同一人的重叠或首尾相接班次在服务端合并成有序区间，App 端渲染成一行展示文本",
        "--not-do", "不合并不同人的班次",
        "--accept", "两仓 python3 -m unittest discover -v 全绿",
    ], proj, want="CHARTER")

    commands = proj / ".trustee" / "crosscut" / "CHARTER" / "commands.md"
    commands.parent.mkdir(parents=True, exist_ok=True)
    commands.write_text(
        "# 命令契约 — RUN 级（多仓）\n\n"
        "## 仓库：server/\n\n"
        "- build：`python3 -m compileall -q src`\n"
        "- test：`python3 -m unittest discover -v`\n"
        "- test-log：未配置\n"
        "- lint：未配置\n"
        "- coverage：未配置\n\n"
        "## 仓库：app/\n\n"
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

    def rel(name: str) -> str:
        return paths.target(name, proj).relative_to(proj).as_posix()

    shutil.copyfile(FIXTURE / "artifacts" / "sources.md",
                    paths.target("sources.md", proj))

    # CHARTER：toolchain-probe 按 commands.md 的仓库分节逐仓实测（两仓各跑一次 test）
    probe = run([sys.executable, script("toolchain-probe.py"), "--root", "."], proj)
    require(probe.stdout + probe.stderr,
            ["=== 仓库 server", "=== 仓库 app", "契约已实测"],
            "CHARTER 多仓探针")
    out = loop("gate", "CHARTER", "pass")
    require(out.stdout + out.stderr, ["CHARTER 门禁通过"], "CHARTER 门禁")

    loop("enter", "SPEC")
    for name in ARTIFACTS:
        target = paths.target(name, proj)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(FIXTURE / "artifacts" / name, target)
    copy_fixture(FIXTURE / "artifacts" / "evidence",
                 paths.target("survey-ledger.md", proj).parent / "evidence")

    loop("gate", "SPEC", "pass", "--artifact", rel("spec.md"),
         want="SPEC 门禁通过")
    loop("enter", "SURVEY")

    out = loop("gate", "SURVEY", "pass", "--artifact", rel("reality-audit.md"),
               "--artifact", rel("survey-ledger.md"), "--run-checks")
    require(out.stdout + out.stderr, [
        "执行 build（SURVEY · server）",
        "执行 build（SURVEY · app）",
        "执行 test-log（SURVEY · server）",
        "执行 test-log（SURVEY · app）",
        "SURVEY 门禁通过",
    ], "SURVEY 逐仓基线")
    for repo in REPOS:
        for base in ("baseline_tests.txt", "build-baseline.txt"):
            if not paths.repo_target(base, repo, proj).exists():
                fail(f"SURVEY 缺端仓 {repo} 的 {base}")

    state = json.loads((proj / ".trustee" / "state.json").read_text(encoding="utf-8"))
    bl = (state.get("baseline_log") or {}).get("repos") or {}
    if sorted(bl) != ["app", "server"]:
        fail(f"baseline_log 应按端仓记 server/app，实得 {bl}")
    surveys = state.get("survey_base") or {}
    if sorted(surveys) != ["app", "server"] or any(len(v) != 40 for v in surveys.values()):
        fail(f"survey_base 应按端仓记两条 40 位 sha，实得 {surveys}")

    loop("enter", "DESIGN")
    loop("gate", "DESIGN", "pass",
         "--artifact", rel("workorders.md"), "--artifact", rel("gwt.md"),
         want="DESIGN 门禁通过")
    loop("enter", "IMPLEMENT")
    state = json.loads((proj / ".trustee" / "state.json").read_text(encoding="utf-8"))
    if state.get("implement_base") != surveys:
        fail(f"implement_base 应等于 survey_base（{surveys}），实得 {state.get('implement_base')}")

    for repo in REPOS:
        copy_fixture(FIXTURE / f"{repo}-after", proj / repo)
        git(["add", "-A"], proj / repo)
        git(["commit", "-qm", f"implement {repo}"], proj / repo)

    out = loop("gate", "IMPLEMENT", "pass", "--run-checks")
    require(out.stdout + out.stderr, [
        "current_tests.server.txt",
        "current_tests.app.txt",
        "改动清单 5 个文件",
        "等 2 个仓",
        "IMPLEMENT 门禁通过",
    ], "IMPLEMENT 逐仓门禁")

    changed_path = paths.resolve("changed.txt", proj)
    if not changed_path.exists():
        fail("changed.txt 没有生成")
    changed = sorted(changed_path.read_text(encoding="utf-8").split())
    want_changed = sorted([
        "app/src/render.py", "app/tests/test_render.py",
        "server/src/intervals/__init__.py", "server/src/intervals/core.py",
        "server/tests/test_merge.py",
    ])
    if changed != want_changed:
        fail(f"changed.txt 应为需求根相对路径（含端仓前缀）：期望 {want_changed}，实得 {changed}")

    state = json.loads((proj / ".trustee" / "state.json").read_text(encoding="utf-8"))
    cur = (state.get("current_log") or {}).get("repos") or {}
    if sorted(cur) != ["app", "server"]:
        fail(f"current_log 应记两个端仓，实得 {cur}")

    loop("enter", "VERIFY")
    stamp_review_input(proj)
    out = loop("gate", "VERIFY", "pass",
               "--artifact", rel("evidence.md"),
               "--artifact", rel("review.md"),
               "--artifact", rel("convergence.md"),
               "--artifact", rel("backcheck.md"),
               "--run-checks")
    require(out.stdout + out.stderr, [
        "VERIFY 门禁通过",
        "日志来源已验证（端仓 server）",
        "日志来源已验证（端仓 app）",
        "质量证据：跑过 2 个维度",
    ], "VERIFY 多仓门禁")

    for repo, cases in (("server", 9), ("app", 5)):
        for base in ("current_tests.txt", "build.txt"):
            p = paths.repo_target(base, repo, proj)
            if not p.exists():
                fail(f"VERIFY 缺端仓 {repo} 的 {base}")
        log = paths.repo_target("current_tests.txt", repo, proj)
        meta = json.loads(Path(str(log) + ".meta.json").read_text(encoding="utf-8"))
        if meta.get("repo") != repo or meta.get("cases") != cases:
            fail(f"{repo} 当前日志来源戳不对：repo={meta.get('repo')} cases={meta.get('cases')}")
        if meta.get("git_dirty"):
            fail(f"{repo} 跑测试时工作区有未提交改动 — 日志对应的是哪棵树说不清")

    verify_status = loop("status").stdout
    require(verify_status, [
        "state   : VERIFY",
        "gate    : pass",
        "[server] 日志来源: 已验证",
        "[app] 日志来源: 已验证",
    ], "VERIFY 状态与逐仓日志来源")

    loop("enter", "DONE", want="进入 DONE")
    status = loop("status").stdout
    require(status, [
        "state   : DONE",
        "chain   : 完好",
    ], "DONE 状态")

    locked = {r: git(["rev-parse", "HEAD"], proj / r) for r in REPOS}
    return locked, surveys


def rerun_gates(proj: Path, locked: dict[str, str],
                surveys: dict[str, str]) -> None:
    """在两个端仓的锁定 commit 上重跑全部产物裁决 + 逐仓测试重放 + 负向变异。"""
    sys.path.insert(0, str(SCRIPTS))
    import paths  # noqa: PLC0415

    rerun = proj.parent / "rerun"
    rerun.mkdir()
    for repo in REPOS:
        run(["git", "clone", "-q", "--no-hardlinks", str(proj / repo),
             str(rerun / repo)], rerun)
        head = git(["rev-parse", "HEAD"], rerun / repo)
        if head != locked[repo]:
            fail(f"{repo} 重跑副本 HEAD {head[:7]} ≠ 锁定 commit {locked[repo][:7]}")
    shutil.copytree(proj / ".trustee", rerun / ".trustee", dirs_exist_ok=True)
    shutil.copytree(proj / "docs", rerun / "docs", dirs_exist_ok=True)

    def rel(name: str) -> str:
        return paths.resolve(name, rerun).relative_to(rerun).as_posix()

    base_logs = [paths.repo_target("baseline_tests.txt", r, rerun).relative_to(rerun).as_posix()
                 for r in REPOS]
    at_args: list[str] = []
    for repo in REPOS:
        at_args += ["--at", f"{repo}={surveys[repo]}"]

    commands = [
        ["check_spec.py", rel("spec.md")],
        ["check_granularity.py", rel("spec.md")],
        ["check_reality.py", rel("reality-audit.md"), rel("gwt.md")],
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
         "--test-log", base_logs[0], "--test-log", base_logs[1], *at_args],
        ["rollup_coverage.py", rel("traceability.md"), rel("reality-audit.md")],
        ["toolchain-probe.py", "--root", "."],
    ]
    for argv in commands:
        run([sys.executable, script(argv[0]), *argv[1:]], rerun)

    # 语义重放：不采信记录日志，按两仓各自的命令契约重新执行测试，再与记录日志双向比对
    for repo, cases in (("server", 9), ("app", 5)):
        recorded = paths.repo_target("current_tests.txt", repo, rerun).relative_to(rerun).as_posix()
        fresh = f".trustee/L4/VERIFY/current_tests.replay.{repo}.txt"
        run([sys.executable, script("runtests.py"), "--root", ".", "--repo", repo,
             "--slot", "test-log", "--out", fresh], rerun, want=f"解析到 {cases} 个用例")
        run([sys.executable, script("replay_gate.py"), recorded, fresh,
             "--require-green"], rerun)
        run([sys.executable, script("replay_gate.py"), fresh, recorded,
             "--require-green"], rerun)

    # 负向验证：重跑并非无效重复。把 server 仓的相接判定改坏，重放必须拦住
    core = rerun / "server" / "src" / "intervals" / "core.py"
    broken = core.read_text(encoding="utf-8").replace(
        "if cur.start <= last.end:", "if cur.start < last.end:")
    if broken == core.read_text(encoding="utf-8"):
        fail("负向变异没有命中目标行")
    core.write_text(broken, encoding="utf-8")
    bad_log = ".trustee/L4/VERIFY/current_tests.broken.server.txt"
    run([sys.executable, script("runtests.py"), "--root", ".", "--repo", "server",
         "--slot", "test-log", "--out", bad_log], rerun, expect=1)
    recorded_server = paths.repo_target("current_tests.txt", "server",
                                        rerun).relative_to(rerun).as_posix()
    run([sys.executable, script("replay_gate.py"), recorded_server, bad_log,
         "--require-green"], rerun, expect=1, want="被破坏")

    print(f"[RERUN] 多仓门禁重跑通过：16 项产物裁决 + 2 仓测试重放 + 负向变异（锁定 "
          + " / ".join(f"{r}@{locked[r][:7]}" for r in REPOS) + "）")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="trustee-repos-e2e-") as tmp:
        proj = Path(tmp) / "workspace"
        proj.mkdir()
        locked, surveys = walk_to_done(proj)
        rerun_gates(proj, locked, surveys)
    print("[E2E] 多仓全流程通过：kickoff → CHARTER → SPEC → SURVEY → DESIGN → "
          "IMPLEMENT → VERIFY → DONE（server 9 用例 + app 5 用例）")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/bin/sh
# 版本管理无关：不用 git 的项目（hg / jj / svn / 普通目录）也能走完整流程。
#
# 钉五件事（全部在**没有 git init** 的临时工程里跑）：
#   1. kickoff → CHARTER → SPEC → SURVEY → DESIGN → IMPLEMENT → VERIFY → DONE 全绿；
#   2. basline 标识自动落到文件快照号 snap-…（survey_base / implement_base）；
#   3. changed.txt 由快照比对生成，内容与真实改动一致（新增 / 修改都算）；
#   4. verify_evidence 的 --at <snap-id> 回到基线那一刻的源码（改后失实、按快照放行）；
#   5. 非 git 项目不产生「暂存区为空（还没 git add）」这类 git 专属警告，
#      .trustee/.snapshots 不被当成散落文件，review-input 仍能生成。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
ROOT="$ROOT" python3 - <<'PY'
from __future__ import annotations

import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(os.environ["ROOT"])
CASE = ROOT / "selftest" / "cases" / "e2e-real"
FIXTURE = CASE / "fixture"
sys.path.insert(0, str(ROOT / "scripts"))
import paths  # noqa: E402

failures: list[str] = []


def fail(msg: str) -> None:
    failures.append(msg)
    print(f"[FAIL] {msg}")


def run(cmd, cwd, *, expect: int = 0, want: str | None = None) -> str:
    p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True)
    body = (p.stdout or "") + (p.stderr or "")
    if p.returncode != expect:
        fail(f"{' '.join(str(c) for c in cmd)}：期望 exit {expect}，实得 {p.returncode}\n{body[-1500:]}")
    elif want and want not in body:
        fail(f"{' '.join(str(c) for c in cmd)} 输出缺少『{want}』\n{body[-1500:]}")
    return body


with tempfile.TemporaryDirectory(prefix="trustee-nogit-") as tmp:
    proj = Path(tmp) / "project"
    proj.mkdir()
    shutil.copytree(FIXTURE / "before", proj, dirs_exist_ok=True)
    if (proj / ".git").exists():
        fail("夹具里意外带了 .git；这条用例要的正是非 git 项目")
    ra_src = (FIXTURE / "artifacts" / "reality-audit.md").read_text(encoding="utf-8")
    ra_src = ra_src.replace(
        "- 分支 / commit：main（基线提交见 git 历史，基线日志随 SURVEY 记录）",
        "- 分支 / commit：基线快照（无版本管理项目，基线日志随 SURVEY 记录）",
    )
    assert "基线快照" in ra_src

    run([sys.executable, str(ROOT / "scripts/control/kickoff.py"),
         "--from", "docs/requirements/scheduling.md",
         "--goal", "排班列表把同一人的重叠或首尾相接班次合并成一段",
         "--not-do", "不合并不同人的班次",
         "--accept", "python3 -m unittest discover -v 全绿"], proj)
    commands = proj / ".trustee" / "crosscut" / "CHARTER" / "commands.md"
    commands.parent.mkdir(parents=True, exist_ok=True)
    commands.write_text(
        "# 命令契约 — RUN 级\n\n## 五槽位\n\n"
        "- build：`python3 -m compileall -q src`\n"
        "- test：`python3 -m unittest discover -v`\n"
        "- test-log：未配置\n- lint：未配置\n- coverage：未配置\n",
        encoding="utf-8",
    )
    shutil.copyfile(FIXTURE / "artifacts" / "sources.md", paths.target("sources.md", proj))

    def loop(*args: str, expect: int = 0, want: str | None = None) -> str:
        if args and args[0] == "gate":
            subprocess.run([sys.executable, str(ROOT / "scripts/dev/selftest.py"),
                            "--seed-handoffs", str(proj)], cwd=str(proj),
                           capture_output=True, text=True)
        return run([sys.executable, str(ROOT / "scripts/control/loopctl.py"), *args],
                   proj, expect=expect, want=want)

    loop("gate", "CHARTER", "pass", want="CHARTER 门禁通过")
    loop("enter", "SPEC")
    for name in ("spec.md", "traceability.md", "reality-audit.md", "workorders.md",
                 "gwt.md", "evidence.md", "review.md", "convergence.md", "backcheck.md"):
        target = paths.target(name, proj)
        target.parent.mkdir(parents=True, exist_ok=True)
        if name == "reality-audit.md":
            target.write_text(ra_src, encoding="utf-8")
        else:
            shutil.copyfile(FIXTURE / "artifacts" / name, target)
    ledger = paths.target("survey-ledger.md", proj)
    ledger.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(FIXTURE / "artifacts" / "survey-ledger.md", ledger)
    shutil.copytree(FIXTURE / "artifacts" / "evidence",
                    ledger.parent / "evidence", dirs_exist_ok=True)
    loop("gate", "SPEC", "pass", "--artifact",
         str(paths.target("spec.md", proj).relative_to(proj)), want="SPEC 门禁通过")
    loop("enter", "SURVEY")
    out = loop("gate", "SURVEY", "pass", "--artifact",
               str(paths.target("reality-audit.md", proj).relative_to(proj)),
               "--artifact", str(ledger.relative_to(proj)),
               "--run-checks", want="SURVEY 门禁通过")
    if "暂存区" in out or "git add" in out:
        fail("非 git 项目的 SURVEY 门禁冒出 git 专属提示（暂存区 / git add）")
    loop("enter", "DESIGN")
    loop("gate", "DESIGN", "pass", "--artifact",
         str(paths.target("workorders.md", proj).relative_to(proj)),
         "--artifact", str(paths.target("gwt.md", proj).relative_to(proj)),
         want="DESIGN 门禁通过")
    loop("enter", "IMPLEMENT")

    state = json.loads((proj / ".trustee/state.json").read_text(encoding="utf-8"))
    survey_base = state.get("survey_base") or ""
    implement_base = state.get("implement_base") or ""
    if not str(survey_base).startswith("snap-"):
        fail(f"非 git 项目的 survey_base 应为快照号 snap-…，实得 {survey_base!r}")
    if survey_base != implement_base:
        fail(f"implement_base 应钉在 survey_base 上：{implement_base!r} ≠ {survey_base!r}")

    shutil.copytree(FIXTURE / "after", proj, dirs_exist_ok=True)
    out = loop("gate", "IMPLEMENT", "pass", "--run-checks", want="IMPLEMENT 门禁通过")
    if "暂存区为空" in out or "git add" in out:
        fail("非 git 项目的 IMPLEMENT 门禁冒出 git 专属警告")

    changed = paths.resolve("changed.txt", proj).read_text(encoding="utf-8").split()
    want_changed = sorted(["src/intervals/__init__.py", "src/intervals/core.py",
                           "tests/test_merge.py"])
    if sorted(changed) != want_changed:
        fail(f"快照生成的 changed.txt 不对：期望 {want_changed}，实得 {changed}")

    snap_dir = proj / ".trustee" / ".snapshots" / survey_base
    if not (snap_dir / "src" / "intervals" / "core.py").is_file():
        fail(f"快照未保存基线源码副本：缺 {snap_dir}/src/intervals/core.py")

    review_input = paths.resolve("review-input.md", proj).read_text(encoding="utf-8")
    if "无版本历史" not in review_input:
        fail("review-input.md 没有说明非 git 项目的版本历史不可得")
    if "tests/test_merge.py" not in review_input:
        fail("review-input.md 未识别到新增/修改的测试文件 tests/test_merge.py")

    # 事实回译的 --at：按改后的源码核 → 必须判失实；按快照号核 → 必须放行。
    probe = proj / "probe-audit.md"
    probe.write_text(
        "# REALITY AUDIT — 非 git 快照探针\n\n"
        "## C-99 — 合并入口\n\n"
        "- parent：RS-01\n- 对应设计单元：DS-01\n"
        "- 需求侧：RS-01 合并入口存在\n"
        "- 现状侧：src/intervals/core.py:1 旧版没有合并函数\n"
        "- 勘察证据：`grep -rn \"merge_intervals\" src` 命中 0 处\n"
        "- 变更分类：新增\n- 判定依据：当前源码不存在该函数\n"
        "- 搜索记录：grep 命中 0 处\n- 复用位置：无\n"
        "- 回归契约：REG-01（原有行为不变）\n- 回归验证：基线 3 条用例\n",
        encoding="utf-8",
    )
    now = subprocess.run([sys.executable, str(ROOT / "scripts/AS-IS/verify_evidence.py"),
                          "probe-audit.md", "."], cwd=str(proj),
                         capture_output=True, text=True)
    if now.returncode != 1 or "勘察失实" not in (now.stdout + now.stderr):
        fail(f"按改后源码核对应判失实：exit={now.returncode}\n{now.stdout}{now.stderr}")
    at = subprocess.run([sys.executable, str(ROOT / "scripts/AS-IS/verify_evidence.py"),
                         "probe-audit.md", ".", "--at", survey_base], cwd=str(proj),
                        capture_output=True, text=True)
    if at.returncode != 0:
        fail(f"按快照号 --at {survey_base} 应放行：exit={at.returncode}\n{at.stdout}{at.stderr}")

    # review.md 记下本轮 review-input.md 的指纹——旧审查不能替新实现背书
    import hashlib
    _ri = paths.resolve("review-input.md", proj)
    _rv = paths.resolve("review.md", proj)
    _fp = hashlib.sha256(_ri.read_bytes()).hexdigest()[:16]
    _text = _rv.read_text(encoding="utf-8")
    _stamped = _text.replace("## 审查输入\n", f"## 审查输入\n\n- 输入指纹：{_fp}\n", 1)
    assert _stamped != _text, "review.md 夹具缺「## 审查输入」小节"
    _rv.write_text(_stamped, encoding="utf-8")

    loop("enter", "VERIFY")
    loop("gate", "VERIFY", "pass", "--artifact",
         str(paths.target("evidence.md", proj).relative_to(proj)), "--artifact",
         str(paths.target("review.md", proj).relative_to(proj)), "--artifact",
         str(paths.target("convergence.md", proj).relative_to(proj)), "--artifact",
         str(paths.target("backcheck.md", proj).relative_to(proj)),
         "--run-checks", want="VERIFY 门禁通过")
    loop("enter", "DONE", want="进入 DONE")
    status = loop("status")
    if "state   : DONE" not in status:
        fail("非 git 项目没有走到 DONE")
    if "stray" in status or "非本轮文件" in status:
        fail(f".trustee/.snapshots 被当成散落文件：\n{status}")

if failures:
    print(f"[FAIL] {len(failures)} 项不符")
    raise SystemExit(1)
print("[OK] 非 git 项目全流程走通：快照基线 / changed.txt / --at 快照 / 无 git 专属警告")
PY

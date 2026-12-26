#!/bin/sh
# 门禁预检（--dry-run）：跑与正式 gate 相同的裁决，但不写 state、不计连败、不落产物。
#
# 钉五件事：
#   1. 预检通过时退出 0、输出 [DRY-RUN] 预检通过，state.json 一字节不变；
#   2. 预检失败（产物不合格 / 缺裁决对象）时退出 1、输出会拦下的原因，
#      state.json 一字节不变，attempts / deny 都不增——同一个错不会把连败预算烧到 BLOCKED；
#   3. IMPLEMENT 出口预检不落 changed.txt / review-input.md（只算不落盘）；
#   4. 预检通过后去掉 --dry-run 正式记 pass 能成功，并真的落盘；
#   5. 预检不改变当前状态（不能靠 --dry-run 跳过 enter）。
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


def run(cmd, cwd, *, expect=None, want=None):
    p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True)
    body = (p.stdout or "") + (p.stderr or "")
    if expect is not None and p.returncode != expect:
        fail(f"{' '.join(str(c) for c in cmd)}：期望 exit {expect}，实得 {p.returncode}\n{body[-1500:]}")
    if want and want not in body:
        fail(f"{' '.join(str(c) for c in cmd)} 输出缺少『{want}』\n{body[-1500:]}")
    return p.returncode, body


with tempfile.TemporaryDirectory(prefix="trustee-dryrun-") as tmp:
    proj = Path(tmp) / "project"
    proj.mkdir()
    shutil.copytree(FIXTURE / "before", proj, dirs_exist_ok=True)

    def loop(*args: str, expect=None, want=None):
        if args and args[0] == "gate":
            subprocess.run([sys.executable, str(ROOT / "scripts/dev/selftest.py"),
                            "--seed-handoffs", str(proj)], cwd=str(proj),
                           capture_output=True, text=True)
        return run([sys.executable, str(ROOT / "scripts/control/loopctl.py"), *args],
                   proj, expect=expect, want=want)

    st = proj / ".trustee" / "state.json"

    def snap_state() -> str:
        return st.read_text(encoding="utf-8")

    run([sys.executable, str(ROOT / "scripts/control/kickoff.py"),
         "--from", "docs/requirements/scheduling.md",
         "--goal", "排班列表把同一人的重叠或首尾相接班次合并成一段",
         "--not-do", "不合并不同人的班次",
         "--accept", "python3 -m unittest discover -v 全绿"], proj, expect=0)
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

    # 1) 预检通过：exit 0 + 不写 state
    before = snap_state()
    rc, out = loop("gate", "CHARTER", "pass", "--artifact",
                   str(paths.target("sources.md", proj).relative_to(proj)), "--dry-run")
    if rc != 0 or "[DRY-RUN] 预检通过" not in out:
        fail(f"CHARTER 预检应通过并打印 [DRY-RUN] 预检通过（rc={rc}）\n{out[-800:]}")
    if snap_state() != before:
        fail("CHARTER 预检改动了 state.json — 预检必须不写 state")
    if json.loads(snap_state())["state"] != "CHARTER":
        fail("CHARTER 预检改变了当前状态")

    # 正式记一次，进入 SPEC
    loop("gate", "CHARTER", "pass", "--artifact",
         str(paths.target("sources.md", proj).relative_to(proj)), expect=0)
    loop("enter", "SPEC", expect=0)

    # 2) 预检失败：garbage spec.md → 必须 exit 1、会拦下、state/attempts/deny 不变
    spec_target = paths.target("spec.md", proj)
    spec_target.parent.mkdir(parents=True, exist_ok=True)
    spec_target.write_text("# 伪造规格\n\n随便写点不算规格的话。\n", encoding="utf-8")
    spec_rel = str(spec_target.relative_to(proj))
    before = snap_state()
    rc, out = loop("gate", "SPEC", "pass", "--artifact", spec_rel, "--dry-run")
    if rc != 1:
        fail(f"不合格 spec.md 的预检应 exit 1，实得 {rc}\n{out[-800:]}")
    if "[DRY-RUN] 正式记 gate 会被拦下" not in out:
        fail(f"预检失败时应打出「正式记 gate 会被拦下」\n{out[-1200:]}")
    after = json.loads(snap_state())
    if snap_state() != before:
        fail("预检失败改动了 state.json — 预检不能计连败")
    if after.get("attempts", {}).get("SPEC", 0) != 0 or after.get("deny", {}).get("SPEC", 0) != 0:
        fail(f"预检失败计了连败：attempts={after.get('attempts')} deny={after.get('deny')}")
    if after["state"] != "SPEC":
        fail(f"预检失败改变了状态：{after['state']}")

    # 3) 补齐合规产物后：预检通过且不落文件；正式 gate 才落盘
    for name in ("spec.md", "traceability.md", "reality-audit.md", "workorders.md",
                 "gwt.md", "evidence.md", "review.md", "convergence.md", "backcheck.md"):
        target = paths.target(name, proj)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(FIXTURE / "artifacts" / name, target)
    ledger = paths.target("survey-ledger.md", proj)
    ledger.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(FIXTURE / "artifacts" / "survey-ledger.md", ledger)
    shutil.copytree(FIXTURE / "artifacts" / "evidence",
                    ledger.parent / "evidence", dirs_exist_ok=True)
    before = snap_state()
    rc, out = loop("gate", "SPEC", "pass", "--artifact", spec_rel, "--dry-run")
    if rc != 0 or "[DRY-RUN] 预检通过" not in out:
        fail(f"合规 SPEC 预检应通过（rc={rc}）\n{out[-1200:]}")
    if snap_state() != before:
        fail("合规 SPEC 预检改动了 state.json")
    loop("gate", "SPEC", "pass", "--artifact",
         str(paths.target("spec.md", proj).relative_to(proj)), expect=0)

    loop("enter", "SURVEY", expect=0)
    loop("gate", "SURVEY", "pass", "--artifact",
         str(paths.target("reality-audit.md", proj).relative_to(proj)),
         "--artifact", str(ledger.relative_to(proj)),
         "--run-checks", expect=0)
    loop("enter", "DESIGN", expect=0)
    loop("gate", "DESIGN", "pass", "--artifact",
         str(paths.target("workorders.md", proj).relative_to(proj)),
         "--artifact", str(paths.target("gwt.md", proj).relative_to(proj)), expect=0)
    loop("enter", "IMPLEMENT", expect=0)

    # 4) IMPLEMENT 出口：预检跑完（含 --run-checks）但不落 changed.txt / review-input.md
    shutil.copytree(FIXTURE / "after", proj, dirs_exist_ok=True)
    before = snap_state()
    rc, out = loop("gate", "IMPLEMENT", "pass", "--run-checks", "--dry-run")
    if rc != 0:
        fail(f"IMPLEMENT 预检应通过（rc={rc}）\n{out[-1500:]}")
    for marker in ("[DRY-RUN] 预检通过", "[DRY-RUN] 改动清单（预检只算不落盘）"):
        if marker not in out:
            fail(f"IMPLEMENT 预检输出缺少『{marker}』\n{out[-1200:]}")
    if paths.resolve("changed.txt", proj).exists():
        fail("IMPLEMENT 预检落了 changed.txt — 预检必须不改工作区文件")
    if paths.resolve("review-input.md", proj).exists():
        fail("IMPLEMENT 预检落了 review-input.md — 预检必须不改工作区文件")
    if snap_state() != before:
        fail("IMPLEMENT 预检改动了 state.json")

    # 正式记一次：文件落下、能继续进入 VERIFY
    loop("gate", "IMPLEMENT", "pass", "--run-checks", expect=0)
    if not paths.resolve("changed.txt", proj).exists():
        fail("正式记 IMPLEMENT pass 后没有 changed.txt")
    if not paths.resolve("review-input.md", proj).exists():
        fail("正式记 IMPLEMENT pass 后没有 review-input.md")
    loop("enter", "VERIFY", expect=0)

if failures:
    print(f"[FAIL] {len(failures)} 项不符")
    raise SystemExit(1)
print("[OK] 门禁预检 --dry-run：不改 state / 不计连败 / 不落产物；通过后可正式记 pass")
PY

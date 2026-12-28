#!/usr/bin/env python3
"""交付后自主演进 evolve：只在 DONE 可用、--from 出处必须真在产物里、演进后回 SPEC 且不吃返工预算。"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FAILS: list[str] = []
FIX = ROOT / "selftest/cases/e2e-real/fixture"

sys.path.insert(0, str(ROOT / "scripts"))
import paths  # noqa: E402


def fail(msg: str) -> None:
    FAILS.append(msg)
    print(f"[FAIL] {msg}")


def run(args: list[str], cwd: Path) -> tuple[int, str]:
    proc = subprocess.run([sys.executable, *args], cwd=str(cwd),
                          capture_output=True, text=True)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def loopctl(proj: Path, *args: str) -> tuple[int, str]:
    return run([str(ROOT / "scripts/control/loopctl.py"), *args], proj)


def cmd(argv: list[str], cwd: Path) -> tuple[int, str]:
    proc = subprocess.run(argv, cwd=str(cwd), capture_output=True, text=True)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def make_done(proj: Path, feature: str) -> None:
    """真跑一遍全流程到 DONE（与 acceptance 用例同一套夹具与路径）。"""
    shutil.copytree(FIX / "before", proj, dirs_exist_ok=True)
    for argv in (["git", "init", "-q", "."],
                 ["git", "-c", "user.email=t@t", "-c", "user.name=t", "add", "-A"],
                 ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "baseline"]):
        rc, out = cmd(argv, proj)
        if rc != 0:
            raise AssertionError(f"{' '.join(argv)} 失败：{out[:300]}")
    rc, out = run([str(ROOT / "scripts/control/kickoff.py"),
                   "--from", "docs/requirements/scheduling.md",
                   "--goal", "排班列表把同一人的重叠或首尾相接班次合并成一段",
                   "--not-do", "不合并不同人的班次",
                   "--accept", "python3 -m unittest discover -v 全绿",
                   "--feature", feature], proj)
    if rc != 0:
        raise AssertionError(f"kickoff 失败：{out[:400]}")
    commands = paths.target("commands.md", proj)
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

    def loop(*args: str, want: str | None = None) -> str:
        if args and args[0] == "gate":
            subprocess.run([sys.executable, str(ROOT / "scripts/dev/selftest.py"),
                            "--seed-handoffs", str(proj)], cwd=str(proj),
                           capture_output=True, text=True)
        rc_, out_ = loopctl(proj, *args)
        if rc_ != 0:
            raise AssertionError(f"{' '.join(args)} 失败：{out_[-1200:]}")
        if want and want not in out_:
            raise AssertionError(f"{' '.join(args)} 缺「{want}」：{out_[-1200:]}")
        return out_

    shutil.copyfile(FIX / "artifacts" / "sources.md",
                    paths.target("sources.md", proj))
    loop("gate", "CHARTER", "pass", want="CHARTER 门禁通过")
    for name in ("spec.md", "traceability.md", "reality-audit.md", "workorders.md",
                 "gwt.md", "evidence.md", "review.md", "convergence.md",
                 "backcheck.md"):
        target = paths.target(name, proj)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(FIX / "artifacts" / name, target)
    ledger = paths.target("survey-ledger.md", proj)
    ledger.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(FIX / "artifacts" / "survey-ledger.md", ledger)
    shutil.copytree(FIX / "artifacts" / "evidence",
                    ledger.parent / "evidence", dirs_exist_ok=True)
    loop("gate", "SPEC", "pass", want="SPEC 门禁通过")
    loop("gate", "SURVEY", "pass", "--run-checks", want="SURVEY 门禁通过")
    loop("gate", "DESIGN", "pass", want="DESIGN 门禁通过")
    shutil.copytree(FIX / "after", proj, dirs_exist_ok=True)
    for argv in (["git", "-c", "user.email=t@t", "-c", "user.name=t", "add", "-A"],
                 ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "impl"]):
        rc, out = cmd(argv, proj)
        if rc != 0:
            raise AssertionError(f"{' '.join(argv)} 失败：{out[:300]}")
    loop("gate", "IMPLEMENT", "pass", "--run-checks", want="IMPLEMENT 门禁通过")
    ri = paths.resolve("review-input.md", proj)
    rv = paths.resolve("review.md", proj)
    fp = hashlib.sha256(ri.read_bytes()).hexdigest()[:16]
    text = rv.read_text(encoding="utf-8")
    rv.write_text(text.replace("## 审查输入\n", f"## 审查输入\n\n- 输入指纹：{fp}\n", 1),
                  encoding="utf-8")
    loop("gate", "VERIFY", "pass", "--run-checks", want="VERIFY 门禁通过")


def state_of(proj: Path) -> dict:
    return json.loads((proj / ".trustee/state.json").read_text(encoding="utf-8"))


with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)

    # 0) 轮内不得演进：还没交付就走 evolve 一律拒绝
    proj0 = tmp / "proj0"
    proj0.mkdir()
    rc, _ = loopctl(proj0, "init", "early")
    if rc != 0:
        fail("init early 失败")
    rc, out = loopctl(proj0, "evolve", "补一条回归", "--from", "evidence.md:残余风险")
    if rc != 1 or "只在交付后" not in out:
        fail(f"非 DONE 时 evolve 应被拒：rc={rc} out={out[:200]}")

    # 1) 到达 DONE：next 列出演进入口与候选
    proj = tmp / "proj"
    proj.mkdir()
    make_done(proj, "evolvecase")
    rc, out = loopctl(proj, "next")
    if rc != 0 or "[DONE] 已收敛" not in out or "loopctl.py evolve" not in out:
        fail(f"DONE 后 next 应给出演进入口：rc={rc} out={out[:400]}")
    if "候选：" not in out:
        fail(f"DONE 后 next 应列出演进候选：out={out[-500:]}")

    # 2) --from 必填，且出处必须真在产物里
    rc, out = loopctl(proj, "evolve", "把残余风险补成回归用例")
    if rc != 1 or "--from" not in out:
        fail(f"缺 --from 应被拒：rc={rc} out={out[:300]}")
    rc, out = loopctl(proj, "evolve", "把残余风险补成回归用例", "--from", "no-such.md:残余风险")
    if rc != 1 or "--from" not in out:
        fail(f"不存在的产物应被拒：rc={rc} out={out[:300]}")
    rc, out = loopctl(proj, "evolve", "把残余风险补成回归用例", "--from", "evidence.md:不存在的锚点")
    if rc != 1 or "锚点" not in out:
        fail(f"产物里找不到的锚点应被拒：rc={rc} out={out[:300]}")

    # 3) 合规演进：写 change-log、重置 impact.md、作废下游、回 SPEC，且不吃返工预算
    rc, out = loopctl(proj, "evolve", "把残余风险里登记的边界补成回归用例",
                      "--from", "evidence.md:残余风险")
    if rc != 0 or "回到 SPEC" not in out:
        fail(f"合规 evolve 应放行并回 SPEC：rc={rc} out={out[:400]}")
    cl = (proj / ".trustee/CHARTER/change-log.md").read_text(encoding="utf-8")
    if "把残余风险里登记的边界补成回归用例" not in cl or "ai-evolve" not in cl \
            or "evidence.md:残余风险" not in cl:
        fail(f"change-log 缺演进方向 / 来源 / 出处：{cl[-400:]}")
    imp = (proj / ".trustee/CHARTER/impact.md").read_text(encoding="utf-8")
    if "待确认" not in imp:
        fail(f"evolve 应把 impact.md 处置退回待确认：{imp[:300]}")
    st = state_of(proj)
    if st.get("acceptance") is not None:
        fail("evolve 后旧验收记录应清空")
    if (st.get("slots") or {}).get("spec.md", {}).get("result") == "pass":
        fail("evolve 后 SPEC 槽位放行应作废")
    rc, out = loopctl(proj, "status")
    if "stage   : SPEC" not in out:
        fail(f"evolve 后应回到 SPEC：{out[:300]}")
    if "reworks : 0/6" not in out:
        fail(f"evolve 不应消耗返工预算：{out[:300]}")
    rc, out = loopctl(proj, "next")
    if rc != 0 or "当前 SPEC" not in out:
        fail(f"evolve 后 next 应是 SPEC：rc={rc} out={out[:300]}")

    if FAILS:
        sys.exit(1)
    print("[OK] 交付后自主演进：DONE 限制 / --from 出处核验 / 回 SPEC / 不吃返工预算")

#!/usr/bin/env python3
"""DONE 之后的可选独立验收（accept / skip / check_acceptance / rework）回归。"""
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


def make_done(proj: Path, feature: str, *extra: str) -> None:
    """真跑一遍全流程到 DONE（用 e2e-real 夹具，与真实交付同一条路径）。"""
    shutil.copytree(FIX / "before", proj, dirs_exist_ok=True)
    for argv in (["git", "init", "-q", "."],
                 ["git", "-c", "user.email=t@t", "-c", "user.name=t", "add", "-A"],
                 ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "baseline"]):
        rc, out = cmd(argv, proj)
        if rc != 0:
            raise AssertionError(f"{' '.join(argv)} 失败：{out[:300]}")
    rc, out = loopctl(proj, "init", feature, *extra)
    # 用 kickoff 生成 CHARTER 产物，保留测试选择的 feature 名/验收选择
    (proj / ".trustee").exists() and shutil.rmtree(proj / ".trustee")
    rc, out = run([str(ROOT / "scripts/control/kickoff.py"),
                   "--from", "docs/requirements/scheduling.md",
                   "--goal", "排班列表把同一人的重叠或首尾相接班次合并成一段",
                   "--not-do", "不合并不同人的班次",
                   "--accept", "python3 -m unittest discover -v 全绿",
                   "--feature", feature, *extra], proj)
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


ROW_PASS = "| ACC-01 | charter.md | 跑 `python3 -m unittest -q` | PASS | 2 passed, 0 failed |"
ROW_PASS2 = "| AC-01 | gwt.md | 核对 src/app.py:1 | PASS | 输出与预期一致 |"
FINDINGS_NONE = "- 无 — 逐条核对 ACC-01 与 AC-01 并重跑命令，无新发现"


def doc(*, indep: str | None = "独立 — 载体：子代理 accept-1",
        rows: tuple[str, ...] = (ROW_PASS, ROW_PASS2),
        findings: str = FINDINGS_NONE,
        verdict: str = "通过",
        exec_body: str = "- 命令：`python3 -m unittest -q`\n- 结果：2 passed，与 evidence.md 一致",
        basis: str = "- 用户目标：charter.md「目标」— 完成示例功能\n"
                     "- 验收口径：charter.md ACC-01；spec.md AC-01\n- 原始需求：raw.md 第 1 节",
        handoff: bool = True) -> str:
    head = "# ACCEPTANCE — acceptcase\n\n- 验收者：子代理 accept-1\n"
    if indep is not None:
        head += f"- 独立性：{indep}\n"
    head += "- 验收时间：2026-12-25T10:00:00+08:00\n"
    body = [
        head,
        "## 验收依据",
        "",
        basis,
        "",
        "## 逐条验收",
        "",
        "| 验收项 | 来源 | 验收方式 | 结果 | 证据 |",
        "|---|---|---|---|---|",
        *rows,
        "",
        "## 独立执行",
        "",
        exec_body,
        "",
        "## 发现",
        "",
        findings,
        "",
        "## 结论",
        "",
        f"- 结论：{verdict}",
        "- 理由：逐条验收与独立执行的结果决定这个结论",
        "",
    ]
    if handoff:
        body += [
            "## 交接",
            "",
            "### 产出与落点",
            "- 验收记录写入 .trustee/DONE/acceptance.md",
            "",
            "### 关键发现",
            "- 无",
            "",
            "### 未决与风险",
            "- 无",
            "",
            "### 对下游的约束",
            "- 无",
            "",
        ]
    return "\n".join(body)


def check_doc(proj: Path, tmp: Path, name: str, text: str) -> tuple[int, str]:
    p = tmp / name
    p.write_text(text, encoding="utf-8")
    return run([str(ROOT / "scripts/VERIFY/check_acceptance.py"), str(p)], proj)


with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    proj0 = tmp / "proj0"
    proj0.mkdir()

    # 0) 非 DONE 时 accept 一律拒绝
    rc, _ = loopctl(proj0, "init", "early")
    if rc != 0:
        fail("init early 失败")
    rc, out = loopctl(proj0, "accept", "--skip")
    if rc != 1 or "只在 DONE 之后" not in out:
        fail(f"非 DONE 时 accept 应被拒：rc={rc} out={out[:200]}")

    # 1) 到达 DONE：next / status 露出可选验收入口
    proj = tmp / "proj"
    proj.mkdir()
    make_done(proj, "acceptcase", "--acceptance", "yes")
    rc, out = loopctl(proj, "next")
    if rc != 0 or "[DONE] 已收敛" not in out or "accept --artifact" not in out:
        fail(f"DONE 后 next 应提示可选验收：rc={rc} out={out[:300]}")
    rc, out = loopctl(proj, "status")
    if "accept  : 未做" not in out:
        fail(f"DONE 后 status 应显示验收未做：{out[:300]}")

    # 1b) 缺独立验收者交接单：accept --artifact 先拒绝（DONE 无 gate，由 accept 核）
    acc_dir = proj / ".trustee/DONE"
    acc_dir.mkdir(parents=True, exist_ok=True)
    acc = acc_dir / "acceptance.md"
    acc.write_text(doc(handoff=False), encoding="utf-8")
    rc, out = loopctl(proj, "accept", "--artifact", ".trustee/DONE/acceptance.md")
    if rc != 1 or "## 交接" not in out:
        fail(f"缺「## 交接」四节应被 accept 拒：rc={rc} out={out[:400]}")

    # 2) 模板照抄被拒（占位符）
    tpl = (ROOT / "assets/VERIFY/acceptance.template.md").read_text(encoding="utf-8")
    acc.write_text(tpl + "\n## 交接\n\n### 产出与落点\n- 见上\n\n"
                   "### 关键发现\n- 无\n\n### 未决与风险\n- 无\n\n"
                   "### 对下游的约束\n- 无\n", encoding="utf-8")
    rc, out = loopctl(proj, "accept", "--artifact", ".trustee/DONE/acceptance.md")
    if rc != 1 or "占位符" not in out:
        fail(f"照抄模板应被 accept 拒：rc={rc} out={out[:400]}")

    # 3) checker 负向：结论与内容矛盾 / 缺独立性 / 未执行还通过
    bad_cases = [
        ("pass-with-fail.md", doc(rows=(ROW_PASS, ROW_PASS2.replace("PASS", "FAIL")),
                                  verdict="通过"), "结论为「通过」，但逐条验收有 1 条 FAIL"),
        ("pass-with-p1.md", doc(findings="- [P1] src/app.py:1 — 字段缺失 — 影响交付（补字段）",
                                verdict="通过"), "发现里有 0 条 P0 / 1 条 P1"),
        ("fail-without-fail.md", doc(verdict="不通过"), "结论为「不通过」，但逐条验收无 FAIL"),
        ("reserve-without-reason.md", doc(verdict="有保留"), "既无未验证行也无 P1 发现"),
        ("missing-indep.md", doc(indep=None), "缺『独立性』声明"),
        ("exec-skipped-pass.md", doc(exec_body="- 未执行：当前环境无法安装依赖", verdict="通过"),
         "结论不能是「通过」"),
    ]
    for name, text, want in bad_cases:
        rc, out = check_doc(proj, tmp, name, text)
        if rc != 1 or want not in out:
            fail(f"checker 应拒 {name}（含「{want}」）：rc={rc} out={out[:300]}")

    # 4) 合规记录：checker 静默放行，accept 登记通过
    good = doc()
    acc.write_text(good, encoding="utf-8")
    rc, out = run([str(ROOT / "scripts/VERIFY/check_acceptance.py"), str(acc)], proj)
    if rc != 0 or out.strip():
        fail(f"合规验收记录应静默放行：rc={rc} out={out[:300]}")
    rc, out = loopctl(proj, "accept", "--artifact", ".trustee/DONE/acceptance.md")
    if rc != 0 or "独立交付验收已登记：通过" not in out:
        fail(f"accept 合规记录失败：rc={rc} out={out[:400]}")
    st = state_of(proj)
    a = st.get("acceptance") or {}
    if a.get("result") != "pass" or a.get("conclusion") != "通过":
        fail(f"acceptance 状态未落盘：{a}")
    if a.get("artifact") != ".trustee/DONE/acceptance.md" or len(a.get("sha", "")) != 16:
        fail(f"acceptance 记录的 artifact / sha 不对：{a}")
    for sub, want in (("status", "accept  : 通过"), ("next", "独立验收：通过"),
                      ("view", "| 交付验收 | 通过")):
        rc, out = loopctl(proj, sub)
        if want not in out:
            fail(f"{sub} 没露出「{want}」：{out[:300]}")

    # 5) 记录被改 → 标失效；恢复原样 → 不再失效
    acc.write_text(good + "\n- 追加一行\n", encoding="utf-8")
    rc, out = loopctl(proj, "status")
    if "失效" not in out:
        fail(f"验收记录被改后 status 应标失效：{out[:300]}")
    rc, out = loopctl(proj, "next")
    if "失效" not in out:
        fail(f"验收记录被改后 next 应标失效：{out[:300]}")
    acc.write_text(good, encoding="utf-8")
    rc, out = loopctl(proj, "status")
    if "失效" in out:
        fail(f"验收记录恢复原样后不该再标失效：{out[:300]}")

    # 6) 有保留：未验证行合规，accept 登记并提醒
    reserved = doc(rows=(ROW_PASS, ROW_PASS2.replace("PASS", "未验证")),
                   verdict="有保留")
    rc, out = check_doc(proj, tmp, "reserved.md", reserved)
    if rc != 0:
        fail(f"有保留（含未验证行）应合规：rc={rc} out={out[:300]}")
    acc.write_text(reserved, encoding="utf-8")
    rc, out = loopctl(proj, "accept", "--artifact", ".trustee/DONE/acceptance.md")
    if rc != 0 or "有保留" not in out or "NOTE" not in out:
        fail(f"有保留登记应成功并提醒：rc={rc} out={out[:300]}")
    if (state_of(proj).get("acceptance") or {}).get("result") != "pass-with-reservations":
        fail("有保留应记为 pass-with-reservations")

    # 7) 不通过：登记 fail 并提示 rework；rework 从 DONE 回退并清掉旧验收记录
    failed = doc(rows=(ROW_PASS, ROW_PASS2.replace("PASS", "FAIL")),
                 verdict="不通过")
    rc, out = check_doc(proj, tmp, "failed.md", failed)
    if rc != 0:
        fail(f"结论不通过但自洽的记录应合规（由 accept 按 fail 登记）：rc={rc} out={out[:300]}")
    acc.write_text(failed, encoding="utf-8")
    rc, out = loopctl(proj, "accept", "--artifact", ".trustee/DONE/acceptance.md")
    if rc != 0 or "不通过" not in out or "rework <SPEC|SURVEY|DESIGN|IMPLEMENT>" not in out:
        fail(f"验收不通过应登记并提示 rework：rc={rc} out={out[:400]}")
    if (state_of(proj).get("acceptance") or {}).get("result") != "fail":
        fail("不通过应记为 fail")
    rc, out = loopctl(proj, "rework", "IMPLEMENT", "--reason", "验收不通过：AC-01 FAIL")
    if rc != 0 or "验收记录已作废" not in out:
        fail(f"从 DONE rework 应成功并作废旧验收记录：rc={rc} out={out[:300]}")
    st = state_of(proj)
    _, st_out = loopctl(proj, "status")
    if "stage   : IMPLEMENT" not in st_out or st.get("acceptance") is not None:
        fail(f"rework 后阶段/验收记录不对：out={st_out[:120]} acc={st.get('acceptance')}")

    # 8) skip 路径与 gate DONE 被拒
    proj2 = tmp / "proj2"
    proj2.mkdir()
    make_done(proj2, "skipped", "--acceptance", "yes")
    rc, out = loopctl(proj2, "accept", "--skip", "--note", "用户选择跳过")
    if rc != 0 or "已跳过" not in out:
        fail(f"accept --skip 失败：rc={rc} out={out[:300]}")
    a2 = state_of(proj2).get("acceptance") or {}
    if a2.get("result") != "skipped" or a2.get("note") != "用户选择跳过":
        fail(f"skip 记录不对：{a2}")
    rc, out = loopctl(proj2, "next")
    if "已跳过" not in out:
        fail(f"skip 后 next 应显示已跳过：{out[:300]}")
    rc, out = loopctl(proj2, "status")
    if "accept  : 已跳过" not in out:
        fail(f"skip 后 status 应显示已跳过：{out[:300]}")
    rc, out = loopctl(proj2, "gate", "DONE", "pass")
    if rc != 1 or "DONE 是终点" not in out:
        fail(f"gate DONE 应被拒并提示用 accept：rc={rc} out={out[:300]}")

    # 9) 启动选择：plan=no 时 next 引导 --skip；startup 选择 yes 但记录被跳过时提示可补做
    proj3 = tmp / "proj3"
    proj3.mkdir()
    make_done(proj3, "plan-no", "--acceptance", "no")
    rc, out = loopctl(proj3, "next")
    if rc != 0 or "启动时选择不做独立验收" not in out or "已跳过" not in out:
        fail(f"plan=no 时 DONE 已自动记跳过并在 next 说明：rc={rc} out={out[:300]}")
    rc, out = loopctl(proj3, "status")
    if "plan    : 启动选择 独立验收=no" not in out:
        fail(f"plan=no 时 status 应露出选择：{out[:300]}")
    if "accept  : 已跳过" not in out:
        fail(f"plan=no 时 status 应显示已跳过：{out[:300]}")
    rc, out = loopctl(proj3, "mode", "--acceptance", "yes")
    if rc != 0 or "no → yes" not in out:
        fail(f"DONE 后把选择改为 yes 失败：rc={rc} out={out[:200]}")
    rc, out = loopctl(proj3, "next")
    if "已改为要独立验收" not in out or "accept --artifact" not in out:
        fail(f"改为 yes 后 next 应提示做验收：{out[:300]}")

print("[OK] 交付验收：accept 登记 / skip / 失效 / 结论自洽 / rework 回退 / 启动选择"
      if not FAILS else f"[FAIL] 交付验收用例 {len(FAILS)} 项失败")
sys.exit(1 if FAILS else 0)

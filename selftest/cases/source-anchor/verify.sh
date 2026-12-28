#!/bin/sh
# 分母来源锚点（Task Flow / 交付面控件清单）与回看目标复核。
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


def expect(tag: str, rc: int, out: str, want_rc: int, needle: str = "") -> None:
    if rc != want_rc:
        fail(f"{tag} 期望 exit {want_rc}，实得 {rc}：{out[:240]}")
    elif needle and needle not in out:
        fail(f"{tag} 缺少预期提示「{needle}」：{out[:240]}")


def set_j_source(path: Path, value: str | None) -> None:
    t = path.read_text(encoding="utf-8")
    line = r"^[-*]\s*来源[ \t]*[：:].*$"
    if value is None:
        t2 = re.sub(r"^([ \t]*- 来源[ \t]*[：:].*\n?)", "", t, count=1, flags=re.M)
    elif re.search(line, t, re.M):
        t2 = re.sub(line, "- 来源：" + value, t, count=1, flags=re.M)
    else:
        # 插回 TF-01 的「成功判据」之后
        t2 = re.sub(r"(^- 成功判据：.*\n)", r"\1- 来源：" + value + "\n", t, count=1, flags=re.M)
        if t2 == t:
            raise AssertionError("TF 来源行没插进去")
    if t2 == t:
        raise AssertionError("TF 来源行没改到")
    path.write_text(t2, encoding="utf-8")


def set_goal(path: Path, value: str | None, handle: str | None = None) -> None:
    t = path.read_text(encoding="utf-8")
    if value is None:
        t = re.sub(r"^[-*]\s*目标复核[ \t]*[：:].*\n?", "", t, count=1, flags=re.M)
    elif re.search(r"^[-*]\s*目标复核[ \t]*[：:]", t, re.M):
        t = re.sub(r"^[-*]\s*目标复核[ \t]*[：:].*$", "- 目标复核：" + value, t, count=1, flags=re.M)
    else:
        t = re.sub(r"(## 回看结论[^\n]*\n)", r"\1- 目标复核：" + value + "\n", t, count=1)
    t = re.sub(r"^[-*]\s*处理[ \t]*[：:].*\n?", "", t, count=1, flags=re.M)
    if handle is not None:
        t = re.sub(r"(## 回看结论[^\n]*\n)", r"\1" + handle + "\n", t, count=1)
    path.write_text(t, encoding="utf-8")


with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)

    # ── A. Task Flow 来源锚点 ─────────────────────────────────────────
    proj = tmp / "specproj"
    spec = proj / ".trustee/SPEC/spec.md"
    spec.parent.mkdir(parents=True)
    shutil.copyfile(ROOT / "selftest/cases/golden/.trustee/SPEC/spec.md", spec)
    raw = proj / ".trustee/CHARTER/raw.md"
    raw.parent.mkdir(parents=True)
    raw.write_text("会员在到期后 7 天内续费时，有效期按自然日顺延 30 天，且重复回调只延长一次。\n",
                   encoding="utf-8")
    args = [str(spec)]
    run_spec = lambda: run("SPEC/check_spec.py", args, proj)  # noqa: E731

    rc, out = run_spec()
    expect("spec 基线", rc, out, 0)

    set_j_source(spec, '原文 — "会员在到期后 7 天内续费时"')
    rc, out = run_spec()
    expect("原文来源逐字命中", rc, out, 0)

    set_j_source(spec, '原文 — "这句话原文里根本没有出现过"')
    rc, out = run_spec()
    expect("原文来源未命中", rc, out, 1, "没有逐字出现在 raw.md")

    set_j_source(spec, None)
    rc, out = run_spec()
    expect("缺来源", rc, out, 1, "缺「来源」")

    set_j_source(spec, "问同事")
    rc, out = run_spec()
    expect("来源非法开头", rc, out, 1, "只能以「原文 / 现有 / 推导」开头")

    set_j_source(spec, "现有 页面清单 — 首页续费入口")
    rc, out = run_spec()
    expect("现有来源无锚点", rc, out, 1, "没带可核对位置")

    set_j_source(spec, "现有 页面清单 — src/Home.tsx:12")
    rc, out = run_spec()
    expect("现有来源带锚点", rc, out, 0)

    set_j_source(spec, "推导 — 感觉是用户会走的")
    rc, out = run_spec()
    expect("推导无锚点", rc, out, 1, "没写清依据或没带锚点")

    set_j_source(spec, "推导 — 由 RS-01 的 Acceptance Criteria 推出")
    rc, out = run_spec()
    expect("推导带锚点", rc, out, 0)

    # ── B. 交付面控件清单来源列 ─────────────────────────────────────
    flow = proj / ".trustee/SPEC/flow.md"
    shutil.copyfile(ROOT / "selftest/cases/flow-real/.trustee/SPEC/spec.md", flow)
    fargs = [str(flow)]
    run_flow = lambda: run("SPEC/check_spec.py", fargs, proj)  # noqa: E731

    rc, out = run_flow()
    expect("交互表基线", rc, out, 0)

    base = flow.read_text(encoding="utf-8")
    bad_cell = base.replace("| 推导 — 由 RS-01 的交互描述推出该控件（夹具） |", "| 问同事 |", 1)
    flow.write_text(bad_cell, encoding="utf-8")
    rc, out = run_flow()
    expect("控件来源非法", rc, out, 1, "只能以「原文 / 现有 / 推导」开头")

    empty_cell = base.replace("| 推导 — 由 RS-01 的交互描述推出该控件（夹具） |", "| - |", 1)
    flow.write_text(empty_cell, encoding="utf-8")
    rc, out = run_flow()
    expect("控件来源为空", rc, out, 1, "『来源』没填")

    fake_text = base.replace("| 推导 — 由 RS-01 的交互描述推出该控件（夹具） |",
                             '| 原文 — "原文里根本没有的控件描述" |', 1)
    flow.write_text(fake_text, encoding="utf-8")
    rc, out = run_flow()
    expect("控件原文来源未命中", rc, out, 1, "没有逐字出现在 raw.md")

    real_text = base.replace("| 推导 — 由 RS-01 的交互描述推出该控件（夹具） |",
                             '| 原文 — "会员在到期后 7 天内续费时" |', 1)
    flow.write_text(real_text, encoding="utf-8")
    rc, out = run_flow()
    expect("控件原文来源命中", rc, out, 0)

    # ── C. 回看目标复核 ─────────────────────────────────────────────
    wd = tmp / "bc"
    wd.mkdir()
    for fx, dst in (("backcheck-ok/.trustee/VERIFY/backcheck.md", "backcheck.md"),
                    ("backcheck-ok/.trustee/SPEC/traceability.md", "traceability.md"),
                    ("backcheck-ok/.trustee/SPEC/spec.md", ".trustee/SPEC/spec.md"),
                    ("backcheck-ok/.trustee/CHARTER/raw.md", ".trustee/CHARTER/raw.md")):
        target = wd / dst
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / "selftest/cases" / fx, target)
    shutil.copytree(ROOT / "selftest/cases/backcheck-ok/tests", wd / "tests")
    bc = wd / "backcheck.md"
    bargs = ["backcheck.md", "traceability.md", ".trustee/SPEC/spec.md"]
    run_bc = lambda: run("VERIFY/check_backcheck.py", bargs, wd)  # noqa: E731

    rc, out = run_bc()
    expect("回看基线", rc, out, 0)

    set_goal(bc, None)
    rc, out = run_bc()
    expect("缺目标复核", rc, out, 1, "缺『目标复核：』一栏")

    set_goal(bc, "大概 — 见 RQ-01 的验证方式")
    rc, out = run_bc()
    expect("目标复核非法值", rc, out, 1, "只接受 成立 / 部分成立 / 不成立")

    set_goal(bc, "成立 — 感觉可以")
    rc, out = run_bc()
    expect("目标复核无锚点", rc, out, 1, "没给可核对的证据锚点")

    set_goal(bc, "部分成立 — 见 RQ-01 的验证方式")
    rc, out = run_bc()
    expect("部分成立缺处理", rc, out, 1, "却没写『处理：』")

    set_goal(bc, "部分成立 — 见 RQ-01 的验证方式", "- 处理：先记着")
    rc, out = run_bc()
    expect("处理非法", rc, out, 1, "只能写")

    set_goal(bc, "部分成立 — 见 RQ-01 的验证方式", "- 处理：回写 回头再说")
    rc, out = run_bc()
    expect("回写无位置", rc, out, 1, "没有指向具体位置")

    set_goal(bc, "部分成立 — 见 RQ-01 的验证方式", "- 处理：升级 看看")
    rc, out = run_bc()
    expect("升级没写问题", rc, out, 1, "没写清要问什么")

    set_goal(bc, "部分成立 — 见 RQ-01 的验证方式", "- 处理：回写 RS-01@2")
    rc, out = run_bc()
    expect("部分成立带回写", rc, out, 0)

    set_goal(bc, "不成立 — 见 RQ-01 的验证方式", "- 处理：升级 是否回滚到上一版方案")
    rc, out = run_bc()
    expect("不成立带升级", rc, out, 0)

    set_goal(bc, "成立 — 见 RQ-01 的验证方式", None)
    rc, out = run_bc()
    expect("成立无需处理", rc, out, 0)

print("[OK] 来源锚点与目标复核：TF 来源 / 控件来源 / raw 逐字命中 / 目标复核格式与处理" if not FAILS
      else f"[FAIL] 来源锚点与目标复核用例 {len(FAILS)} 项失败")
sys.exit(1 if FAILS else 0)
PY

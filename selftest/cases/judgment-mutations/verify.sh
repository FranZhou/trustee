#!/bin/sh
# 判据变异测试：拿一份**合规**产物，逐个只改坏一个点，检查器必须每改一处都拦住。
#
# 为什么需要：负向用例是手写的，很容易只覆盖"缺一大段"这种一眼可见的坏；而真实
# 漏报长在"字段在、值不对"的细处（空结果、占位待补、模糊词、悬空引用）。这里从
# 合规基线出发做定点变异，基线必须先放行（否则"拦住"可能只是夹具本身坏了），
# 每一处变异都必须被拒且报出对的原因。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
ROOT="$ROOT" python3 - <<'PY'
from __future__ import annotations

import os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(os.environ["ROOT"])
FAILS: list[str] = []
TOTAL = 0


def fail(msg: str) -> None:
    FAILS.append(msg)
    print(f"[FAIL] {msg}")


def run(script: Path, args: list[str], cwd: Path) -> tuple[int, str]:
    p = subprocess.run([sys.executable, str(script), *args], cwd=str(cwd),
                       capture_output=True, text=True)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def mutate(base_text: str, fn) -> str:
    out = fn(base_text)
    if out == base_text:
        raise AssertionError("变异没有改到文本（夹具变了？）")
    return out


with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)

    # ── 1) 规格：check_spec.py ─────────────────────────────────────────
    spec_fix = ROOT / "selftest/cases/spec-chain"
    spec_dir = tmp / "spec"
    shutil.copytree(spec_fix, spec_dir)
    base_spec = (spec_fix / "spec-ok.md").read_text(encoding="utf-8")
    spec_target = spec_dir / "spec.md"
    script = ROOT / "scripts/SPEC/check_spec.py"

    spec_target.write_text(base_spec, encoding="utf-8")
    rc, out = run(script, ["spec.md"], spec_dir)
    if rc != 0:
        fail(f"check_spec 合规基线未能放行（夹具问题）: {out[:200]}")
    else:
        print("[OK] 规格基线放行")

    spec_mutations = [
        ("删链路分片表", lambda s: re.sub(r"## 链路分片（SL）.*?(?=\n## )", "", s, flags=re.S),
         "链路分片"),
        ("删端到端验收", lambda s: re.sub(r"## 端到端验收（E2E）.*?(?=\n## )", "", s, flags=re.S),
         "端到端验收"),
        ("删一条 AC", lambda s: s.replace(
            "- AC：When 会员在到期后 7 天内完成续费，the system shall 把有效期设为原到期日加 30 天\n", ""),
         "Acceptance Criteria"),
        ("把 AC 改成模糊说法", lambda s: s.replace(
            "When 会员在到期后 7 天内完成续费，the system shall 把有效期设为原到期日加 30 天",
            "尽快把有效期延长，大约两周左右"), "模糊词"),
        ("删 RS-02 整节", lambda s: re.sub(r"### RS-02.*?(?=\n## )", "", s, flags=re.S),
         "RS-02"),
        ("改坏 RS-01 编号（悬空引用）", lambda s: s.replace(
            "### RS-01 — 到期后续费延长 30 天", "### 到期后续费延长 30 天"), "RS-01"),
        ("删设计约束表行", lambda s: re.sub(r"## 设计约束登记（CON）.*?(?=\n## )", "", s, flags=re.S),
         "约束"),
    ]
    for name, fn, want in spec_mutations:
        TOTAL += 1
        spec_target.write_text(mutate(base_spec, fn), encoding="utf-8")
        rc, out = run(script, ["spec.md"], spec_dir)
        if rc == 0:
            fail(f"规格变异「{name}」漏报（检查器放行了）")
        elif want not in out:
            fail(f"规格变异「{name}」被拦但不是因为「{want}」: {out[:160]}")
        else:
            print(f"[OK] 规格变异被拦：{name}")

    # ── 2) 证据包：check_evidence.py ───────────────────────────────────
    ev_fix = ROOT / "selftest/cases/neg-evidence-diff"
    ev_dir = tmp / "ev"
    shutil.copytree(ev_fix, ev_dir)
    base_ev = (ev_fix / ".trustee/VERIFY/evidence.md").read_text(encoding="utf-8")
    ev_target = ev_dir / ".trustee/VERIFY/evidence.md"
    ev_script = ROOT / "scripts/VERIFY/check_evidence.py"

    ev_target.write_text(base_ev, encoding="utf-8")
    rc, out = run(ev_script, [".trustee/VERIFY/evidence.md", ".trustee/SPEC/spec.md",
                              "changed-ok.md"], ev_dir)
    if rc != 0:
        fail(f"check_evidence 合规基线未能放行（夹具问题）: {out[:200]}")
    else:
        print("[OK] 证据基线放行")

    ev_mutations = [
        ("删失败样例验证", lambda s: re.sub(r"## 失败样例验证.*?(?=\n## )", "", s, flags=re.S),
         "失败样例"),
        ("删改动边界", lambda s: re.sub(r"## 改动边界.*?(?=\n## )", "", s, flags=re.S),
         "改动边界"),
        ("删必要检查", lambda s: re.sub(r"## 必要检查.*?(?=\n## )", "", s, flags=re.S),
         "必要检查"),
        # 勾选状态本身不再是被判的对象（模板里的自检勾选已退役）：一条「待补」之所以被拦，
        # 是因为它顶掉了 build / test-log / lint 槽位——沉默等于没人想过这件事。
        ("必要检查只剩一条未勾选的占位", lambda s: re.sub(
            r"## 必要检查\n\n(?:- \[x\] .*\n)+", "## 必要检查\n\n- [ ] 待补\n", s),
         "没有 build 这一行"),
        ("清空验收结果列", lambda s: s.replace("| PASS |", "|  |"), "结果无效"),
        ("删残余风险", lambda s: re.sub(r"## 残余风险.*?(?=\n## )", "", s, flags=re.S),
         "残余风险"),
    ]
    for name, fn, want in ev_mutations:
        TOTAL += 1
        ev_target.write_text(mutate(base_ev, fn), encoding="utf-8")
        rc, out = run(ev_script, [".trustee/VERIFY/evidence.md", ".trustee/SPEC/spec.md",
                                  "changed-ok.md"], ev_dir)
        if rc == 0:
            fail(f"证据变异「{name}」漏报（检查器放行了）")
        elif want not in out:
            fail(f"证据变异「{name}」被拦但不是因为「{want}」: {out[:160]}")
        else:
            print(f"[OK] 证据变异被拦：{name}")

    # ── 3) 收敛：check_convergence.py ───────────────────────────────────
    conv_base = (ROOT / "selftest/cases/convergence-self-proof/ok.md").read_text(encoding="utf-8")
    conv_dir = tmp / "conv"
    conv_dir.mkdir()
    conv_target = conv_dir / "convergence.md"
    conv_script = ROOT / "scripts/VERIFY/check_convergence.py"

    conv_target.write_text(conv_base, encoding="utf-8")
    rc, out = run(conv_script, ["convergence.md"], conv_dir)
    if rc != 0:
        fail(f"check_convergence 合规基线未能放行（夹具问题）: {out[:200]}")
    else:
        print("[OK] 收敛基线放行")

    # 三视角比对 3.0 拆到 perspective-merge.md（check_convergence --part merge）
    TOTAL += 1
    pm_target = conv_dir / "perspective-merge.md"
    pm_target.write_text(mutate(
        conv_base,
        lambda s: s.replace(
            "| P-02 | 重复回调不再延长 | 支付平台重发同一回调 | 同一 paymentId 第二次到达不得写入 |",
            "| P-02 | 重复回调不再延长 | 重复回调不再延长 | 重复回调不再延长 |")),
        encoding="utf-8")
    rc, out = run(conv_script, ["--part", "merge", "perspective-merge.md"], conv_dir)
    if rc == 0:
        fail("三视角比对变异「写成同一句话」漏报（检查器放行了）")
    elif "三个视角逐字相同" not in out:
        fail(f"三视角比对变异被拦但不是因为「三个视角逐字相同」: {out[:160]}")
    else:
        print("[OK] 三视角比对变异被拦：写成同一句话")

    TOTAL += 1
    pm_target.write_text(mutate(
        conv_base,
        lambda s: s.replace(
            "| 查 RQ-02 原文与 11-28 会议记录：字段单位为秒，旧代码注释亦标注 seconds since epoch |",
            "| - |")),
        encoding="utf-8")
    rc, out = run(conv_script, ["--part", "merge", "perspective-merge.md"], conv_dir)
    if rc == 0:
        fail("三视角比对变异「一致=no 却删掉消解依据」漏报（检查器放行了）")
    elif "分叉未消解" not in out:
        fail(f"三视角比对变异被拦但不是因为「分叉未消解」: {out[:160]}")
    else:
        print("[OK] 三视角比对变异被拦：一致=no 却删掉消解依据")

    conv_mutations = [
        ("回写缺影响面", lambda s: s.replace(
            "| 首轮验收发现幂等条件未写进 AC | EV-02 待重验 | yes |",
            "| 首轮验收发现幂等条件未写进 AC | - | yes |"), "缺少影响面"),
        ("五项计数全 0 却写 yes", lambda s: s.replace(
            "| 2 | 1 | 1 | 0 | 1 | 1 | yes |", "| 2 | 0 | 0 | 0 | 0 | 0 | yes |"),
         "五项计数全是 0"),
        ("收敛签字没勾", lambda s: s.replace(
            "- [x] 代码侧：", "- [ ] 代码侧："), "没勾"),
    ]
    for name, fn, want in conv_mutations:
        TOTAL += 1
        conv_target.write_text(mutate(conv_base, fn), encoding="utf-8")
        rc, out = run(conv_script, ["convergence.md"], conv_dir)
        if rc == 0:
            fail(f"收敛变异「{name}」漏报（检查器放行了）")
        elif want not in out:
            fail(f"收敛变异「{name}」被拦但不是因为「{want}」: {out[:160]}")
        else:
            print(f"[OK] 收敛变异被拦：{name}")

    # ── 4) 回看：check_backcheck.py ─────────────────────────────────────
    bc_fix = ROOT / "selftest/cases/backcheck-ok"
    bc_dir = tmp / "backcheck"
    shutil.copytree(bc_fix, bc_dir)
    bc_base = (bc_fix / ".trustee/VERIFY/backcheck.md").read_text(encoding="utf-8")
    bc_target = bc_dir / ".trustee/VERIFY/backcheck.md"
    bc_script = ROOT / "scripts/VERIFY/check_backcheck.py"

    bc_target.write_text(bc_base, encoding="utf-8")
    rc, out = run(bc_script, [".trustee/VERIFY/backcheck.md",
                              ".trustee/SPEC/traceability.md", ".trustee/SPEC/spec.md"],
                  bc_dir)
    if rc != 0:
        fail(f"check_backcheck 合规基线未能放行（夹具问题）: {out[:200]}")
    else:
        print("[OK] 回看基线放行")

    bc_mutations = [
        ("原文锚点改成转述", lambda s: s.replace(
            "`新增 groupIds 字段，用于标识客户所属的分组`",
            "`新增分组字段，用于标识客户所属的分组`"), "没有逐字出现在 raw.md"),
        ("成立却记了缺口", lambda s: s.replace(
            "- 缺口：无\n- 回写：无", "- 缺口：历史数据未迁移\n- 回写：无"), "却记了缺口"),
        ("部分却没写缺口", lambda s: s.replace(
            "- 缺口：无分组的历史数据走的是同一个过滤分支，会被判为不可见",
            "- 缺口：无"), "却没写缺口"),
        ("部分回写不指向具体位置", lambda s: s.replace(
            "- 回写：RS-02@2 已补「无分组视为公共」；change-log 第 2 条", "- 回写：已回写"),
         "没有指向具体位置"),
        ("删掉流程回放整节", lambda s: re.sub(
            r"## 流程回放.*?(?=\n## )", "", s, flags=re.S), "缺少「流程回放」小节"),
        ("删掉 assumed 枝干核对", lambda s: re.sub(
            r"\| BR-02 \|.*?\n", "", s), "BR-02 是 assumed 枝干但没有核对结论"),
    ]
    for name, fn, want in bc_mutations:
        TOTAL += 1
        bc_target.write_text(mutate(bc_base, fn), encoding="utf-8")
        rc, out = run(bc_script, [".trustee/VERIFY/backcheck.md",
                              ".trustee/SPEC/traceability.md", ".trustee/SPEC/spec.md"],
                  bc_dir)
        if rc == 0:
            fail(f"回看变异「{name}」漏报（检查器放行了）")
        elif want not in out:
            fail(f"回看变异「{name}」被拦但不是因为「{want}」: {out[:160]}")
        else:
            print(f"[OK] 回看变异被拦：{name}")

if FAILS:
    print(f"变异测试：{len(FAILS)}/{TOTAL} 处漏报")
    raise SystemExit(1)
print(f"[OK] 判据变异测试：{TOTAL}/{TOTAL} 处全部被拦")
PY

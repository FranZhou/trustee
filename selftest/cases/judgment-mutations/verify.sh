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
    script = ROOT / "scripts/L1/check_spec.py"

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
         "验收标准"),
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
    base_ev = (ev_fix / "evidence.md").read_text(encoding="utf-8")
    ev_target = ev_dir / "evidence.md"
    ev_script = ROOT / "scripts/L4/check_evidence.py"

    ev_target.write_text(base_ev, encoding="utf-8")
    rc, out = run(ev_script, ["evidence.md", "spec.md", "changed-ok.md"], ev_dir)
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
        ("必要检查全改未勾选", lambda s: re.sub(
            r"## 必要检查\n\n(?:- \[x\] .*\n)+", "## 必要检查\n\n- [ ] 待补\n", s),
         "未勾选"),
        ("清空验收结果列", lambda s: s.replace("| PASS |", "|  |"), "结果无效"),
        ("删残余风险", lambda s: re.sub(r"## 残余风险.*?(?=\n## )", "", s, flags=re.S),
         "残余风险"),
    ]
    for name, fn, want in ev_mutations:
        TOTAL += 1
        ev_target.write_text(mutate(base_ev, fn), encoding="utf-8")
        rc, out = run(ev_script, ["evidence.md", "spec.md", "changed-ok.md"], ev_dir)
        if rc == 0:
            fail(f"证据变异「{name}」漏报（检查器放行了）")
        elif want not in out:
            fail(f"证据变异「{name}」被拦但不是因为「{want}」: {out[:160]}")
        else:
            print(f"[OK] 证据变异被拦：{name}")

if FAILS:
    print(f"变异测试：{len(FAILS)}/{TOTAL} 处漏报")
    raise SystemExit(1)
print(f"[OK] 判据变异测试：{TOTAL}/{TOTAL} 处全部被拦")
PY

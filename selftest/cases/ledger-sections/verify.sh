# 共享账本 traceability.md 按节记账：下游阶段追加自己的小节（DESIGN 补 L2/L3、VERIFY 补 L4）
# 不能把上游已放行的节判成被改、把阶段打回；反过来，本阶段自己的节缺失或被改必须拦下/指回
# 本阶段重记，且重记账本不级联作废下游已通过的单元与证据。顺带钉住 DESIGN 门禁接上
# rollup_coverage（挂错上游在设计出口就拦）与 VERIFY 的 next 把逐单元占位符展开。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
ROOT="$ROOT" python3 - <<'PY'
from __future__ import annotations

import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(os.environ["ROOT"])
FIX = ROOT / "selftest" / "cases" / "loopctl-enter-done"
failures: list[str] = []


def fail(msg: str) -> None:
    failures.append(msg)
    print(f"[FAIL] {msg}")


def run(args: list[str], proj: Path, *, expect: int = 0,
        contains: tuple[str, ...] = (), not_contains: tuple[str, ...] = ()) -> str:
    p = subprocess.run([sys.executable, str(ROOT / "scripts/control/loopctl.py"), *args],
                       cwd=str(proj), capture_output=True, text=True)
    out = (p.stdout or "") + (p.stderr or "")
    if p.returncode != expect:
        fail(f"loopctl {' '.join(args)}：期望 exit {expect}，实得 {p.returncode}\n{out[-1200:]}")
    for kw in contains:
        if kw not in out:
            fail(f"loopctl {' '.join(args)} 输出缺少『{kw}』\n{out[-1200:]}")
    for kw in not_contains:
        if kw in out:
            fail(f"loopctl {' '.join(args)} 输出不该出现『{kw}』\n{out[-1200:]}")
    return out


def split_sections(text: str) -> tuple[str, dict[str, str]]:
    parts = re.split(r"(?m)^(?=## )", text)
    blocks: dict[str, str] = {}
    for p in parts[1:]:
        title = p.splitlines()[0][3:].strip()
        blocks[title] = p.strip("\n") + "\n"
    return parts[0].rstrip("\n") + "\n", blocks


RS_TITLES = ["原文条款", "L0 干系人需求", "L1 需求规格", "L0→L1 解释契约", "链接 L0→L1"]


with tempfile.TemporaryDirectory(prefix="trustee-ledger-") as tmp:
    proj = Path(tmp) / "project"
    proj.mkdir()
    for src in FIX.iterdir():
        if src.name == "expect.json":
            continue
        dst = proj / src.name
        if src.is_dir():
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)
    subprocess.run([sys.executable, str(ROOT / "scripts/dev/selftest.py"),
                    "--seed-handoffs", str(proj)], capture_output=True, text=True)

    run(["init", "enter-done"], proj)
    run(["gate", "CHARTER", "pass"], proj, contains=("CHARTER 门禁通过",))

    tp = proj / ".trustee/SPEC/traceability.md"
    head, blocks = split_sections(tp.read_text(encoding="utf-8"))
    base = head + "\n" + "\n\n".join(blocks[t].strip("\n") for t in RS_TITLES) + "\n"
    tp.write_text(base, encoding="utf-8")

    run(["gate", "SPEC", "pass"], proj, contains=("SPEC 门禁通过",))
    run(["gate", "SURVEY", "pass", "--test-log", ".trustee/SURVEY/baseline_tests.txt"],
        proj, contains=("SURVEY 门禁通过",))

    # 1) 本阶段的账本节完全缺失 → DESIGN 门禁拦下并说明应含哪些小节
    run(["gate", "DESIGN", "pass"], proj, expect=1,
        contains=("缺少本阶段的共享账本节: DS+AC", "应含小节: L2 实施设计、L3 验收契约"))

    # 2) DESIGN 门禁接 rollup_coverage：表内 parent 与 gwt 块头不符（挂错上游）在设计出口就拦
    l2 = blocks["L2 实施设计"].strip("\n")
    l3_ok = blocks["L3 验收契约"].strip("\n")
    l3_bad = l3_ok.replace("| AC-02a | DS-02 | Happy Path", "| AC-02a | DS-01 | Happy Path")
    if l3_bad == l3_ok:
        fail("夹具的 L3 表里找不到 AC-02a 行，无法制造挂错上游")
    tp.write_text(base.rstrip("\n") + "\n\n" + l2 + "\n\n" + l3_bad + "\n", encoding="utf-8")
    run(["gate", "DESIGN", "pass"], proj, expect=1,
        contains=("rollup_coverage.py exit 1", "挂错上游"))

    # 3) 修正 L3 后 DESIGN 通过（此刻 L2/L3 位于文件末尾，尚无 L4）
    tp.write_text(base.rstrip("\n") + "\n\n" + l2 + "\n\n" + l3_ok + "\n", encoding="utf-8")
    run(["gate", "DESIGN", "pass"], proj, contains=("DESIGN 门禁通过",))

    # 4) VERIFY 阶段在文件末尾追加 L4：不能把已放行的 RS / DS+AC 节判成被改而把阶段打回
    l4 = blocks["L4 实现证据"].strip("\n")
    tp.write_text(tp.read_text(encoding="utf-8").rstrip("\n") + "\n\n" + l4 + "\n", encoding="utf-8")
    run(["status"], proj, contains=("stage   : IMPLEMENT",),
        not_contains=("traceability.md（共享账本", "traceability.md："))
    run(["next"], proj, not_contains=("[STALE]",))

    run(["gate", "IMPLEMENT", "pass", "--test-log", ".trustee/VERIFY/current_tests.txt"],
        proj, contains=("IMPLEMENT 门禁通过",))
    # 5) VERIFY 的 next 把逐单元占位符展开成真实单元，不再报「IMPLEMENT-<DS>.md 不存在」
    run(["next"], proj, contains=("IMPLEMENT-<DS>.md（2 份逐单元，已齐）",))
    run(["gate", "VERIFY", "pass", "--test-log", ".trustee/VERIFY/current_tests.txt"],
        proj, contains=("VERIFY 门禁通过",))
    run(["status"], proj, contains=("stage   : DONE",))

    # 6) 改 DS+AC 节 → 回到 DESIGN，status 点名哪一节、next 给出重跑命令
    txt = tp.read_text(encoding="utf-8")
    new = txt.replace("\n## L3 验收契约", "\n备注：设计说明补充一行（不改表）。\n\n## L3 验收契约", 1)
    if new == txt:
        fail("夹具的 traceability 缺 ## L3 验收契约 标题")
    tp.write_text(new, encoding="utf-8")
    run(["status"], proj, contains=(
        "stage   : DESIGN",
        "traceability.md（共享账本「DS+AC」节）：未登记或已修改",
    ))
    run(["next"], proj, expect=1, contains=(
        "[STALE] 共享账本 traceability.md 的「DS+AC」节待重记（属于 DESIGN）",
    ))

    # 7) 重记 DESIGN：产物槽位内容没变，只刷新账本节，不级联作废下游已通过的单元/证据
    run(["gate", "DESIGN", "pass"], proj, contains=("DESIGN 门禁通过",))
    run(["status"], proj, contains=("stage   : DONE",), not_contains=("stage   : IMPLEMENT",))
    state = json.loads((proj / ".trustee/state.json").read_text(encoding="utf-8"))
    secs = (state.get("slots", {}).get("traceability.md") or {}).get("sections") or {}
    if set(secs) != {"RS", "DS+AC", "EV"}:
        fail(f"共享账本应逐节记 RS / DS+AC / EV，实得 {sorted(secs)}")

if failures:
    print(f"[FAIL] {len(failures)} 项不符")
    raise SystemExit(1)
print("[OK] 共享账本按节记账：追加下游节不打回上游 / 缺节与挂错上游在设计出口拦住 / 重记不级联")
PY

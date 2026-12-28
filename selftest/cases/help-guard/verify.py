#!/usr/bin/env python3
"""--help 守卫的回归：手写 argv 脚本必须调 guard_help；--help 必须 exit 0、给用法、不落文件。

为什么盯这个：cli.py 的 guard_help 是 28 个脚本共用的行为，但先前只有 1 个用例碰过 --help。
某个脚本把 guard_help 挪错位置或忘了调，--help 就会当成输入文件跑一遍门禁裁决、exit 1
（例：toolchain-probe.py --help 会真跑探针），AI 只是想查参数却收到「你的文档不合格」。
这里正向盯 14 个脚本的 --help/-h，反向用静态扫描 + 变异副本证明漏调能被抓住。
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "scripts"
FAIL = 0


def bad(msg: str, detail: str = "") -> None:
    global FAIL
    FAIL = 1
    print(f"[FAIL] {msg}")
    for line in detail.splitlines()[:6]:
        print("       " + line)


def handwritten(scripts_dir: Path) -> list[tuple[Path, str]]:
    """有 __main__ 且不用 argparse 的脚本——--help 只能靠 guard_help。"""
    out = []
    for p in sorted(scripts_dir.rglob("*.py")):
        t = p.read_text(encoding="utf-8")
        if not re.search(r"^\s*if\s+__name__\s*==\s*['\"]__main__['\"]", t, re.M):
            continue
        if re.search(r"^\s*(?:import|from)\s+argparse\b", t, re.M):
            continue
        out.append((p, t))
    return out


def missing_guard(scripts_dir: Path) -> list[Path]:
    return [p for p, t in handwritten(scripts_dir) if "guard_help(" not in t]


def run_help(script: Path, flag: str = "--help"):
    d = tempfile.mkdtemp(prefix="help-guard-")
    try:
        r = subprocess.run([sys.executable, str(script), flag],
                           capture_output=True, text=True, cwd=d, timeout=30)
        left = [x.name for x in Path(d).iterdir()]
        return r, left
    finally:
        shutil.rmtree(d, ignore_errors=True)


def strip_guard(text: str) -> str:
    text = re.sub(r"^\s*guard_help\(__doc__, usage=\(.*?\n\s*\)\)\s*$", "", text,
                  flags=re.M | re.S)
    return re.sub(r"^\s*guard_help\(.*\)\s*(?:#.*)?$", "", text, flags=re.M)


# 1) 静态完整性：手写 argv 脚本一个都不能漏调 guard_help。
hand = handwritten(SCRIPTS)
miss = missing_guard(SCRIPTS)
if miss:
    bad("有手写 argv 脚本没调 guard_help（--help 会被当成输入文件）",
        "\n".join(str(p.relative_to(ROOT)) for p in miss))
else:
    print(f"[OK] 手写 argv 脚本都调 guard_help（{len(hand)} 个）")

# 2) 正向：所有 guard_help 调用者 + 手写 argv 脚本，--help 与 -h 都必须安全退出并给用法。
targets = {p for p, _ in hand}
for p in sorted(SCRIPTS.rglob("*.py")):
    if p.name != "cli.py" and "guard_help(" in p.read_text(encoding="utf-8"):
        targets.add(p)
errors = []
for flag in ("--help", "-h"):
    for p in sorted(targets):
        r, left = run_help(p, flag)
        out = r.stdout or ""
        rel = p.relative_to(ROOT)
        if r.returncode != 0:
            errors.append(f"{rel} {flag}: exit {r.returncode}: {(r.stderr or out).strip()[:120]}")
        elif not ("用法" in out or "usage" in out.lower()):
            errors.append(f"{rel} {flag}: 输出里没有用法（first={out.strip().splitlines()[:1]}）")
        elif "Traceback" in (r.stderr or ""):
            errors.append(f"{rel} {flag}: stderr 有 Traceback")
        elif left:
            errors.append(f"{rel} {flag}: 在空目录里落下了文件 {left}")
if errors:
    bad(f"--help 守卫有 {len(errors)} 项不对", "\n".join(errors))
else:
    print(f"[OK] {len(targets)} 个脚本 --help / -h 均 exit 0、给用法、不落文件")

# 3) 反向：变异副本里去掉 guard_help 调用，静态扫描必须报出。
tmp = Path(tempfile.mkdtemp(prefix="help-guard-copy-"))
try:
    copy_scripts = tmp / "scripts"
    shutil.copytree(SCRIPTS, copy_scripts, ignore=shutil.ignore_patterns("__pycache__"))
    victims = ["VERIFY/check_evidence.py", "paths.py"]
    for rel in victims:
        v = copy_scripts / rel
        v.write_text(strip_guard(v.read_text(encoding="utf-8")), encoding="utf-8")
    caught = {str(p.relative_to(copy_scripts)) for p in missing_guard(copy_scripts)}
    if not set(victims) <= caught:
        bad("漏调 guard_help 没被静态扫出", f"want={victims} got={sorted(caught)}")
    else:
        print("[OK] 漏调 guard_help 被静态扫出")

    # 4) 漏调后的实际行为：check_evidence 把 --help 当证据文件判非零；paths 打印索引表而不是用法。
    r1, _ = run_help(copy_scripts / "VERIFY/check_evidence.py", "--help")
    r2, _ = run_help(copy_scripts / "paths.py", "--help")
    if r1.returncode != 0 and not (r2.stdout or "").lstrip().startswith("用法"):
        print("[OK] 漏调副本的 --help 不再给用法（check_evidence 非零 / paths 打印索引表）")
    else:
        bad("漏调 guard_help 后 --help 仍然安全",
            f"check_evidence exit={r1.returncode}; paths first={(r2.stdout or '')[:80]!r}")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

sys.exit(FAIL)

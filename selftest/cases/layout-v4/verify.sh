#!/bin/sh
# 产物布局是「层 / 阶段」两级，且同一个阶段跨层时产物不同。
#
# 为什么需要这条用例：所有写入方都走 `paths.target()`，所以布局整个搬错位、
# 或者某一层的值写反，现有用例照样全绿——它们只是"跟着 paths 走"。这里不跟着，
# 直接把期望的字符串写死：`.trustee/<层>/<阶段>/<工件>` 一个都不能差。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
W=work; rm -rf "$W"; mkdir -p "$W"; cd "$W"

python3 - "$ROOT" <<'PY'
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(sys.argv[1]) / "scripts"))
import paths

root = pathlib.Path.cwd()
want = {
    "raw.md": "L0/CHARTER",
    "intake.md": "L0/CHARTER",
    "change-log.md": "L0/CHARTER",
    "charter.md": "crosscut/CHARTER",
    "constraints.md": "crosscut/CHARTER",
    "spec.md": "L1/SPEC",
    "traceability.md": "L1/SPEC",
    "requirements-checklist.md": "L1/SPEC",
    "reality-audit.md": "AS-IS/SURVEY",
    "baseline_tests.txt": "AS-IS/SURVEY",
    "current_tests.txt": "AS-IS/VERIFY",
    "workorders.md": "L2/DESIGN",
    "gwt.md": "L3/DESIGN",
    "evidence.md": "L4/VERIFY",
    "review.md": "L4/VERIFY",
    "convergence.md": "L4/VERIFY",
    "backcheck.md": "L0/VERIFY",
}
bad = []
for name, d in want.items():
    got = paths.target(name, root).relative_to(root / paths.TRUSTEE_DIR).as_posix()
    if got != f"{d}/{name}":
        bad.append(f"{name}: 期望 .trustee/{d}/{name}，实得 .trustee/{got}")
if bad:
    print("\n".join(bad))
    sys.exit(1)
print("[OK] 每个工件的落点都是 <层>/<阶段>/<工件>")

# 同一个阶段跨层：VERIFY 必须落在三个层目录，DESIGN 两个。
cross = {s: [p.parts[-2] + "/" + p.parts[-1] for p in paths.dirs_of_stage(s, root)]
         for s in ("VERIFY", "DESIGN", "CHARTER")}
if cross["VERIFY"] != ["L0/VERIFY", "AS-IS/VERIFY", "L4/VERIFY"]:
    print(f"VERIFY 应跨三层，实得 {cross['VERIFY']}")
    sys.exit(1)
if cross["DESIGN"] != ["L2/DESIGN", "L3/DESIGN"]:
    print(f"DESIGN 应跨两层，实得 {cross['DESIGN']}")
    sys.exit(1)
if cross["CHARTER"] != ["L0/CHARTER", "crosscut/CHARTER"]:
    print(f"CHARTER 应跨 L0 与 crosscut，实得 {cross['CHARTER']}")
    sys.exit(1)
print("[OK] 同一阶段跨层的产物落在不同的层目录")

# 回退优先级：同一份工件在 v4 与 v3 各有一份时，读新的那份。
base = root / paths.TRUSTEE_DIR
(base / "L1/SPEC").mkdir(parents=True)
(base / "SPEC").mkdir(parents=True)
(base / "L1/SPEC/spec.md").write_text("# 新版规格\n", encoding="utf-8")
(base / "SPEC/spec.md").write_text("# 旧版规格\n", encoding="utf-8")
got = paths.resolve("spec.md", root).relative_to(root).as_posix()
if got != ".trustee/L1/SPEC/spec.md":
    print(f"读到的是 {got}，v4 必须优先于 v3")
    sys.exit(1)
print("[OK] v4 优先于 v3，存量项目不需要先迁移")
PY

# 空目录不该被建出来：init 之后除了 state/README 不落任何目录。
W2=work2; rm -rf "$W2"; mkdir -p "$W2"; cd "$W2"
python3 "$ROOT/scripts/control/loopctl.py" init lay > /dev/null 2>&1 || { echo "init 失败"; exit 1; }
extra=$(find .trustee -mindepth 1 -type d | head -1)
[ -z "$extra" ] || { echo "init 建出了空目录：$extra"; exit 1; }
echo "[OK] init 只落 state.json 与 README.md，不预建空目录"

cd ..; rm -rf "$W" "$W2"

#!/bin/sh
# 3.0 布局：`.trustee/<阶段>/<槽位>` 一级目录，落点由槽位表唯一决定。
# 所有写入方都走 paths.target()，布局搬错位现有用例照样全绿（只是跟着 paths 走）；
# 这里把期望写死：CHARTER/SPEC/SURVEY/DESIGN/IMPLEMENT/VERIFY/DONE 各自平铺在自己的阶段目录下。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
W=work; rm -rf "$W"; mkdir -p "$W"; cd "$W"

python3 - "$ROOT" <<'PY'
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(sys.argv[1]) / "scripts"))
import paths
from model import slots as S

root = pathlib.Path.cwd()
bad = []
for d in paths.SLOTS:
    sid = d["id"]
    names = [sid]
    if d.get("block") == "per_unit":
        names = [sid.replace("<DS>", "DS-01")]
    for name in names:
        got = paths.target(name, root).relative_to(root / paths.TRUSTEE_DIR).as_posix()
        want = f"{d['stage']}/{name}"
        if got != want:
            bad.append(f"{name}: 期望 .trustee/{want}，实得 .trustee/{got}")
if bad:
    print("\n".join(bad))
    sys.exit(1)
print(f"[OK] 每个槽位的落点都是 .trustee/<阶段>/<槽位>（{len(paths.SLOTS)} 个槽位）")

# 阶段目录必须是一级：任何槽位路径的父目录都只能是 .trustee/<STAGE>
stages = set(S.STAGES)
dirs = {p.parent.relative_to(root / paths.TRUSTEE_DIR).as_posix()
        for d in paths.SLOTS
        for p in [paths.target(d["id"].replace("<DS>", "DS-01"), root)]}
if dirs != stages:
    print(f"阶段目录集合不对：{sorted(dirs)}")
    sys.exit(1)
print("[OK] 阶段目录一级、无层/阶段二级嵌套")
PY

# 空目录不该被建出来：init 之后除了 state/README 不落任何目录。
W2=work2; rm -rf "$W2"; mkdir -p "$W2"; cd "$W2"
python3 "$ROOT/scripts/control/loopctl.py" init lay > /dev/null 2>&1 || { echo "init 失败"; exit 1; }
extra=$(find .trustee -mindepth 1 -type d | head -1)
[ -z "$extra" ] || { echo "init 建出了空目录：$extra"; exit 1; }
echo "[OK] init 只落 state.json 与 README.md，不预建空目录"

cd ..; rm -rf "$W" "$W2"

# 设计单元按依赖拓扑排序：workorders.md 里先写的单元可能依赖后写的单元，
# next / brief 给出的「下一单元」必须是依赖都已完成的那一个，否则派单被拒只能人工回头找。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
mkdir -p .trustee/DESIGN
cat > .trustee/DESIGN/workorders.md <<'EOF'
# WORK ORDERS — 依赖排序夹具

## DS-02 — 依赖 DS-01 的一步

- parent：RS-02
- 依赖：DS-01

## DS-03 — 依赖前两步的收尾

- parent：RS-03
- 依赖：DS-01、DS-02

## DS-01 — 无依赖的起点

- parent：RS-01
- 依赖：无

## DS-04 — 同层保持文档顺序的前一项

- parent：RS-04
- 依赖：无

## DS-05 — 同层保持文档顺序的后一项

- parent：RS-05
- 依赖：无
EOF

PYTHONPATH="$ROOT/scripts:$ROOT/scripts/control" python3 - <<'PY'
import sys
import loopctl

fail = 0

def say(msg):
    global fail
    print(f"[FAIL] {msg}")
    fail = 1

got = loopctl.ordered_units()
want = ["DS-01", "DS-02", "DS-03", "DS-04", "DS-05"]
if got != want:
    say(f"依赖拓扑排序应为 {want}，实得 {got}")
# 被依赖者一定排在依赖者之前
if got.index("DS-01") > got.index("DS-02") or got.index("DS-02") > got.index("DS-03"):
    say(f"依赖顺序不对：{got}")
# 同层（无依赖）保持文档顺序
if got.index("DS-04") > got.index("DS-05"):
    say(f"同层未保持文档顺序：{got}")
if fail == 0:
    print("[OK] 设计单元依赖拓扑排序：被依赖者先出，同层保持文档顺序")
sys.exit(fail)
PY

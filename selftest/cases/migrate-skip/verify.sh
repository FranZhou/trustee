#!/bin/sh
# 目标已存在时必须跳过：覆盖别人的文档比少搬一份严重得多。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
W=work; rm -rf "$W"; mkdir -p "$W/.trustee/L2/DESIGN"
printf '# 新版本的实施设计\n' > "$W/.trustee/L2/DESIGN/workorders.md"
printf '# 旧版本的实施设计\n' > "$W/workorders.md"

python3 "$ROOT/scripts/control/migrate_layout.py" --root "$W" > out.txt 2>&1 || { cat out.txt; exit 1; }
grep -q "新版本" "$W/.trustee/L2/DESIGN/workorders.md" || { echo "目标被旧文件覆盖了"; exit 1; }
test -f "$W/workorders.md"                          || { echo "旧位置被删了——跳过不等于删除"; exit 1; }
grep -q "SKIP" out.txt                              || { echo "没有报告跳过"; cat out.txt; exit 1; }
echo "目标已存在时跳过且不覆盖"

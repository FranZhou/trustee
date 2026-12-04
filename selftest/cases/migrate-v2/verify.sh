#!/bin/sh
# v2（.trustee/L0..L4 按层号）搬到 v3。重点在 L4：
# 一个目录管 IMPLEMENT 与 VERIFY 两件事，目标必须按工件自身的阶段分流，不能按目录名。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
W=work; rm -rf "$W"; mkdir -p "$W/.trustee/L2" "$W/.trustee/L3" "$W/.trustee/L4"
printf '# 实施设计\n'  > "$W/.trustee/L2/workorders.md"
printf '# 验收契约\n'  > "$W/.trustee/L3/gwt.md"
printf '# 证据\n'      > "$W/.trustee/L4/evidence.md"
printf '# 变更审计\n'  > "$W/.trustee/L4/diff-audit.md"

python3 "$ROOT/scripts/migrate_layout.py" --root "$W" > out.txt 2>&1 || { cat out.txt; exit 1; }
test -f "$W/.trustee/DESIGN/workorders.md"    || { echo "L2 没有并入 DESIGN/"; cat out.txt; exit 1; }
test -f "$W/.trustee/DESIGN/gwt.md"           || { echo "L3 没有并入 DESIGN/"; cat out.txt; exit 1; }
test -f "$W/.trustee/VERIFY/evidence.md"      || { echo "L4 的 evidence.md 没按阶段分到 VERIFY/"; cat out.txt; exit 1; }
test -f "$W/.trustee/IMPLEMENT/diff-audit.md" || { echo "L4 的 diff-audit.md 没按阶段分到 IMPLEMENT/"; cat out.txt; exit 1; }
test ! -f "$W/.trustee/L4/evidence.md"        || { echo "L4 残留：搬迁器跳过了整个目录"; exit 1; }
echo "v2 → v3 搬迁正确（含 L4 分流）"

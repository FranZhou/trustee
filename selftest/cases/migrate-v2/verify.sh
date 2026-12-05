#!/bin/sh
# v2（.trustee/L0..L4 按层号）搬到 v3（按阶段）。
# 重点在 L4：一个 v2 目录里的工件要按工件自身的阶段分流，不能按目录名一刀切。
# 1.13 起 IMPLEMENT 不再有独立工件（diff-audit.md 并进 evidence.md），所以 L4 的已知
# 工件全部落 VERIFY；v2 时代遗留的 diff-audit.md 已不是工件，不该被搬到任何地方。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
W=work; rm -rf "$W"; mkdir -p "$W/.trustee/L2" "$W/.trustee/L3" "$W/.trustee/L4"
printf '# 实施设计\n'  > "$W/.trustee/L2/workorders.md"
printf '# 验收契约\n'  > "$W/.trustee/L3/gwt.md"
printf '# 证据\n'      > "$W/.trustee/L4/evidence.md"
printf '# 审查\n'      > "$W/.trustee/L4/review.md"
printf '# 变更审计\n'  > "$W/.trustee/L4/diff-audit.md"

python3 "$ROOT/scripts/control/migrate_layout.py" --root "$W" > out.txt 2>&1 || { cat out.txt; exit 1; }
test -f "$W/.trustee/DESIGN/workorders.md" || { echo "L2 没有并入 DESIGN/"; cat out.txt; exit 1; }
test -f "$W/.trustee/DESIGN/gwt.md"        || { echo "L3 没有并入 DESIGN/"; cat out.txt; exit 1; }
test -f "$W/.trustee/VERIFY/evidence.md"   || { echo "L4 的 evidence.md 没按阶段分到 VERIFY/"; cat out.txt; exit 1; }
test -f "$W/.trustee/VERIFY/review.md"     || { echo "L4 的 review.md 没按阶段分到 VERIFY/"; cat out.txt; exit 1; }
test ! -f "$W/.trustee/L4/evidence.md"     || { echo "L4 残留：搬迁器跳过了整个目录"; exit 1; }
test -f "$W/.trustee/L4/diff-audit.md"     || { echo "已废弃的 diff-audit.md 被搬走了（它不是工件，应原地不动）"; exit 1; }
test ! -d "$W/.trustee/IMPLEMENT"          || { echo "IMPLEMENT 已无工件，不该被建出空目录"; exit 1; }
echo "v2 → v3 搬迁正确（L4 按工件阶段分流）"

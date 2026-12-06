#!/bin/sh
# v2（.trustee/L0..L4 按层号）搬到 v4（.trustee/<层>/<阶段>/）。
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
test -f "$W/.trustee/L2/DESIGN/workorders.md" || { echo "L2 没落到 L2/DESIGN/"; cat out.txt; exit 1; }
test -f "$W/.trustee/L3/DESIGN/gwt.md"        || { echo "L3 没落到 L3/DESIGN/（同一阶段的工件必须按层分开）"; cat out.txt; exit 1; }
test -f "$W/.trustee/L4/VERIFY/evidence.md"   || { echo "evidence.md 没按层落到 L4/VERIFY/"; cat out.txt; exit 1; }
test -f "$W/.trustee/L4/VERIFY/review.md"     || { echo "review.md 没按层落到 L4/VERIFY/"; cat out.txt; exit 1; }
test ! -f "$W/.trustee/L4/evidence.md"     || { echo "L4 残留：搬迁器跳过了整个目录"; exit 1; }
test -f "$W/.trustee/L4/diff-audit.md"     || { echo "已废弃的 diff-audit.md 被搬走了（它不是工件，应原地不动）"; exit 1; }
test ! -d "$W/.trustee/IMPLEMENT"          || { echo "IMPLEMENT 已无工件，不该被建出空目录"; exit 1; }
test -f "$W/.trustee/L4/diff-audit.md" || { echo "非工件被搬走了"; exit 1; }
echo "v2 → v4 搬迁正确（层/阶段两级，非工件原地不动）"

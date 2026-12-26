#!/bin/sh
# L0 只读锚必须有机器指纹：原文快照被偷改后不能再放行——否则整个流程建在被改写的意图上，
# 事后无法回答判断基于哪一版原文。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
LDIR=$(cd "$(dirname "$0")/../loopctl-flow" && pwd)
d=$(mktemp -d)
LOG=$(mktemp -d)
trap 'rm -rf "$d" "$LOG"' EXIT
cd "$d"
cp -R "$LDIR"/. .
rm -f expect.json
rm -rf .trustee
git init -q .

python3 "$ROOT/scripts/control/kickoff.py" \
  --from docs/requirements/scheduling.md \
  --goal "排班列表把同一人的重叠或首尾相接班次合并成一段" \
  --not-do "不合并不同人的班次" \
  --accept "PYTHONPATH=src python3 -m unittest discover -v 全绿" \
  > "$LOG/kickoff.log" 2>&1 || { echo "[FAIL] kickoff 失败"; cat "$LOG/kickoff.log"; exit 1; }
cp "$LDIR/.trustee/CHARTER/commands.md" "$LDIR/.trustee/CHARTER/sources.md" .trustee/CHARTER/

printf '\n（原文被偷改）\n' >> .trustee/CHARTER/raw.md
set +e
python3 "$ROOT/scripts/control/loopctl.py" gate CHARTER pass > "$LOG/gate.log" 2>&1
rc=$?
set -e
if [ "$rc" != 1 ]; then
  echo "[FAIL] 原文被偷改后 CHARTER 门禁应拒绝放行，实得 exit=$rc"
  cat "$LOG/gate.log"
  exit 1
fi
grep -q "L0 原文已变更" "$LOG/gate.log" || { echo "[FAIL] 没报 L0 原文已变更"; cat "$LOG/gate.log"; exit 1; }
grep -q "只读锚" "$LOG/gate.log" || { echo "[FAIL] 没提只读锚"; cat "$LOG/gate.log"; exit 1; }
echo "[OK] L0 只读锚指纹：原文被偷改后 CHARTER 门禁拒绝放行"

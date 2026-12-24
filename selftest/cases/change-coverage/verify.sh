#!/bin/sh
# C-xx ↔ DS-xx 关联在 DESIGN 阶段建立：
# 1) SURVEY 不再要求预写尚未存在的 DS 编号（check_reality 接受不带「对应设计单元」的 C 项）；
# 2) DESIGN 反向核对：每个 C-xx 至少被一个设计单元的 `- 关联变更项：C-xx` 引用，
#    没有承接的 C 必须报出来，否则现状差距会在 L1→L2 覆盖里被当作已覆盖。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
G="$ROOT/selftest/cases/golden"
T=$(mktemp -d)
P="$T/proj"
mkdir -p "$P/.trustee/AS-IS/SURVEY" "$P/.trustee/L2/DESIGN"
cp "$G/workorders.md" "$G/traceability.md" "$P/.trustee/L2/DESIGN/"
cp "$G/reality-audit.md" "$G/baseline_tests.txt" "$P/.trustee/AS-IS/SURVEY/"

# 1) 去掉「对应设计单元」后 check_reality 仍通过
sed -i.bak '/^- 对应设计单元：/d' "$P/.trustee/AS-IS/SURVEY/reality-audit.md"
(cd "$P" && python3 "$ROOT/scripts/AS-IS/check_reality.py" .trustee/AS-IS/SURVEY/reality-audit.md) \
  || { echo "FAIL no-ds-field"; exit 1; }
echo "ok no-ds-field"

# 2) 每个 C 都被 DS 引用时 check_units 放行
(cd "$P" && python3 "$ROOT/scripts/L2/check_units.py" \
    .trustee/L2/DESIGN/workorders.md .trustee/L2/DESIGN/traceability.md) \
  || { echo "FAIL c-covered"; exit 1; }
echo "ok c-covered"

# 3) 新增一个无人承接的 C 必须被拦
printf '\n## C-04 — 未被设计单元引用的差距\n- parent：RS-01\n' \
  >> "$P/.trustee/AS-IS/SURVEY/reality-audit.md"
set +e
OUT=$(cd "$P" && python3 "$ROOT/scripts/L2/check_units.py" \
      .trustee/L2/DESIGN/workorders.md .trustee/L2/DESIGN/traceability.md 2>&1)
GOT=$?
set -e
if [ "$GOT" != "1" ] || ! printf '%s' "$OUT" | grep -q "C-04"; then
  echo "FAIL c-uncovered: exit=$GOT"; echo "$OUT"; exit 1
fi
echo "ok c-uncovered"
rm -rf "$T"

#!/bin/sh
# 规范成分提示：情态/量词漂移只 WARN 不阻断；数字漂移仍是硬失败；显性承接则无 WARN。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cp -R "$(dirname "$0")/." "$d/"
cd "$d"
fail=0

# 1) RS 摘要丢了「必须」「至少」：必须 exit 0 且打印 [WARN]（情态 + 量词），硬检查仍通过
out=$(python3 "$ROOT/scripts/SPEC/check_l0.py" .trustee/SPEC/traceability.md --source docs/req.md --spec .trustee/SPEC/spec.md 2>&1) \
  && rc=0 || rc=$?
if [ "$rc" = 0 ]; then :; else echo "[FAIL] 限定词缺失不应阻断（exit=$rc）"; fail=1; fi
echo "$out" | grep -Fq "[WARN]" || { echo "[FAIL] 情态/量词漂移没有提示"; fail=1; }
echo "$out" | grep -Fq "情态『必须』" || { echo "[FAIL] 未点名丢失的情态"; fail=1; }
echo "$out" | grep -Fq "量词/范围" || { echo "[FAIL] 未点名丢失的量词/范围"; fail=1; }
echo "$out" | grep -Fq "不阻断" || { echo "[FAIL] 提示没说明不阻断"; fail=1; }

# 2) 数字漂移仍是硬失败（30→45），不能被「只提示」弱化
sed 's/30 天/45 天/g' .trustee/SPEC/spec.md > .trustee/SPEC/spec-bad.md
sed 's/续费后可延长 30 天/续费后可延长 45 天/' .trustee/SPEC/traceability.md > .trustee/SPEC/traceability-bad.md
if python3 "$ROOT/scripts/SPEC/check_l0.py" .trustee/SPEC/traceability-bad.md --source docs/req.md --spec .trustee/SPEC/spec-bad.md >out-bad.txt 2>&1; then
  echo "[FAIL] 数字漂移仍应拦截"; fail=1
fi
grep -Fq "数字未承接" out-bad.txt || { echo "[FAIL] 数字漂移没报数字未承接"; fail=1; }

# 3) 显性承接（RS 摘要保留必须/至少）：不应出现 [WARN]
sed 's/续费后可延长 30 天/续费后必须至少延长 30 天/' .trustee/SPEC/traceability.md > .trustee/SPEC/traceability-ok.md
out2=$(python3 "$ROOT/scripts/SPEC/check_l0.py" .trustee/SPEC/traceability-ok.md --source docs/req.md --spec .trustee/SPEC/spec.md 2>&1) \
  || { echo "[FAIL] 显性承接版本应通过"; fail=1; }
if echo "$out2" | grep -Fq "[WARN]"; then
  echo "[FAIL] 显性承接却仍打警告"; fail=1
fi

[ "$fail" = 0 ] && echo "[OK] 规范成分提示：情态/量词漂移 WARN 不阻断、数字漂移仍直接拦截、显性承接无警告"
exit "$fail"

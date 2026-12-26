#!/bin/sh
# raw.md 是人工复核的原文锚：内联 Markdown 原文里的 ## 标题、表格、列表、代码围栏必须原样保留，
# 不能被 intake 字段解析截断或压平；二进制来源（PDF/DOCX 等）必须明确拒绝，不能读成乱码写进 raw.md。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/L0:$ROOT/scripts/L1:$ROOT/scripts/L2:$ROOT/scripts/L3:$ROOT/scripts/L4:$ROOT/scripts/AS-IS:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"

fail=0
cp "$ROOT/selftest/cases/kickoff-inline/.trustee/CHARTER/intake.md" intake.md
python3 "$ROOT/scripts/control/kickoff.py" intake.md --root . --force >/dev/null 2>&1 || { echo "[FAIL] kickoff 失败"; exit 1; }
raw=.trustee/CHARTER/raw.md
for pat in '^# 购物车促销算价需求' '^## 一、金额与商品' '^| subtotalCents | 商品原价合计（分） |' '^- 满减规则从配置读取' '^## 目标$' '^## 二、满减'; do
  if ! grep -q "$pat" "$raw"; then
    echo "[FAIL] raw.md 缺少原文结构行: $pat"
    fail=1
  fi
done
if grep -q '让用户看到每一项优惠' "$raw"; then
  echo "[FAIL] intake 的真实「目标」字段被写进了 raw.md"
  fail=1
fi
# 围栏里的「## 目标」属于原文示例，必须留在 raw.md 里
if ! grep -q '这行在围栏里' "$raw"; then
  echo "[FAIL] 代码围栏里的原文被截断"
  fail=1
fi

# 二进制来源必须被拒，且不生成 raw.md
printf '\000\001PDF-1.7 fake' > req.pdf
if python3 "$ROOT/scripts/control/kickoff.py" --from req.pdf --goal x --not-do y --accept z --root sub >out.txt 2>&1; then
  echo "[FAIL] 二进制来源竟然启动成功"
  fail=1
fi
if ! grep -q '不是纯文本' out.txt; then
  echo "[FAIL] 二进制来源没有明确报错"
  fail=1
fi
if [ -e sub/.trustee/CHARTER/raw.md ]; then
  echo "[FAIL] 二进制来源不应生成 raw.md"
  fail=1
fi

if [ "$fail" -eq 0 ]; then
  echo "原文结构保留 / 二进制来源已拒绝"
else
  exit 1
fi

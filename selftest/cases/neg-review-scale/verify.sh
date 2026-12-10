#!/bin/sh
# 改动规模进审查输入：三档判定都要对。
#   1) ≤200 行 → 单片可读完；
#   2) 200–400 → 可逐行读，但要分轮；
#   3) >400   → 明确提示发现率会掉，要么拆片，要么写明只审哪一部分。
# 依据不是偏好：SmartBear/Cisco 2,500 次评审实测，超过 400 行缺陷发现率明显下降。
# 用真实 git 仓库，不 mock：行数就是从 diff 里现算的。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
git init -q .
git config user.email t@t && git config user.name t
mkdir -p Sources

echo "def a():" > Sources/a.py
echo "    return 1" >> Sources/a.py
git add -A && git commit -qm base
BASE=$(git rev-parse HEAD)

probe() {
  PYTHONPATH="$ROOT/scripts:$ROOT/scripts/L0:$ROOT/scripts/L1:$ROOT/scripts/L2:$ROOT/scripts/L3:$ROOT/scripts/L4:$ROOT/scripts/AS-IS:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta" \
  python3 -c "import loopctl,sys; loopctl.write_review_input({'implement_base': sys.argv[1]})" "$BASE" >/dev/null
  cat .trustee/L4/VERIFY/review-input.md
}

fail=0

# 第一档：+10 行
i=0; while [ $i -lt 10 ]; do echo "x = $i" >> Sources/a.py; i=$((i+1)); done
out=$(probe)
echo "$out" | grep -q "单片可一次逐行读完" || { echo "[FAIL] 小片没判成单片：$out"; fail=1; }

# 第二档：再 +250 行，累计约 261
i=0; while [ $i -lt 250 ]; do echo "y = $i" >> Sources/a.py; i=$((i+1)); done
out=$(probe)
echo "$out" | grep -q "200–400 行之间" || { echo "[FAIL] 中片没进第二档：$out"; fail=1; }

# 第三档：再 +300 行，累计约 561
i=0; while [ $i -lt 300 ]; do echo "z = $i" >> Sources/a.py; i=$((i+1)); done
out=$(probe)
echo "$out" | grep -q "超过 400 行" || { echo "[FAIL] 大片没提示拆片：$out"; fail=1; }
echo "$out" | grep -q "只审哪一部分" || { echo "[FAIL] 大片提示里没有出路：$out"; fail=1; }

[ "$fail" = 0 ] && echo "[OK] 小片放行 / 中片分轮提示 / 大片要求拆片"
exit "$fail"

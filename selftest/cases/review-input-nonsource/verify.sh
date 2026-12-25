#!/bin/sh
# 没有源码改动的交付（只补一份防复发测试）也必须有 review-input.md。
# 它是 review.md 输入指纹的来源：以前无源码改动时静默不生成，返工后重跑，
# 旧的 review.md 没有任何东西能判它过期——上一轮的审查可以原样替新一轮的测试背书。
# calcure #178 就是这种交付：缺陷早已修好，本轮只加 7 条用例。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/L0:$ROOT/scripts/L1:$ROOT/scripts/L2:$ROOT/scripts/L3:$ROOT/scripts/L4:$ROOT/scripts/AS-IS:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
mkdir -p work/src/pkg work/tests
cd work
git init -q .
git config user.email t@t && git config user.name t
printf 'def run():\n    return 1\n' > src/pkg/mod.py
printf 'from pkg.mod import run\n\n\ndef test_runs():\n    assert run() == 1\n' > tests/test_mod.py
git add -A && git commit -qm base

fail=0
ri=.trustee/L4/VERIFY/review-input.md

# 1) 只改测试 → 必须生成，且把测试改动标成需要处置
printf '\n\ndef test_runs_again():\n    assert run() == 1\n' >> tests/test_mod.py
python3 -c "import loopctl; loopctl.write_review_input({'implement_base': 'HEAD'})" >/dev/null
[ -f "$ri" ] || { echo "[FAIL] 只改测试时没有生成 review-input.md"; fail=1; }
grep -q "本轮没有源码改动" "$ri" || { echo "[FAIL] 没标明本轮无源码改动"; fail=1; }
grep -q 'tests/test_mod.py' "$ri" || { echo "[FAIL] 改动的测试文件没进清单"; fail=1; }
grep -q '断言是否够紧' "$ri" || { echo "[FAIL] 测试改动没有给出审查重点"; fail=1; }
grep -q '⚠' "$ri" || { echo "[FAIL] 没有 ⚠ 处置项，check_review 会以为没有外部输入"; fail=1; }

# 2) 一个文件都没改 → 不生成空表
git checkout -q -- tests
rm -f "$ri"
python3 -c "import loopctl; loopctl.write_review_input({'implement_base': 'HEAD'})" >/dev/null
[ -f "$ri" ] && { echo "[FAIL] 零改动也生成了 review-input.md"; fail=1; }

[ "$fail" = 0 ] && echo "[OK] 只改测试也生成 review-input / 零改动不生成空表"
exit "$fail"

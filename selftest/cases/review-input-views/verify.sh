#!/bin/sh
# CR 的两类视角：这段 diff 在需求里是哪一条（业务坐标），以及它在整仓里排第几（全局现状）。
# 只看「diff vs 契约」的审查，两件事都看不见：
#   · 业务坐标缺失时，审查者只能判「这段代码自己写对没有」，判不了「它是不是这件事该有的样子」；
#   · 全局视角缺失时，「两个 PR 各自绿、合起来错」在任一个 diff 里都不存在——它在 diff 与 diff 之间。
# 这条用例钉四件事：业务坐标能把 文件→DS→AC→RS→流程 串起来、没有设计归属的改动被标 ⚠、
# 全局现状给出入度、以及主干上同期改过同一批文件的提交被列出来（本轮自己的提交不算）。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"

fail=0
step() {
  want=$1; why=$2; shift 2
  set +e
  "$@" > out.log 2>&1
  got=$?
  set -e
  if [ "$got" != "$want" ]; then
    echo "[FAIL] $why：期望 exit $want，实得 $got"
    cat out.log
    fail=1
  fi
}

step 0 "建仓库" git init -q -b main .
git config user.email t@t
git config user.name t

mkdir -p Sources/BillingCore tests .trustee/SPEC .trustee/DESIGN .trustee/DESIGN
printf 'v1\n' > Sources/BillingCore/Subscription.swift
printf 'def test_a():\n    assert 1 == 1\n' > tests/test_billing.py
step 0 "首个提交" git add -A
step 0 "首个提交" git commit -qm "base"

# 本轮分支：改一个设计里声明过的文件，顺带夹带一个没声明的
step 0 "切分支" git checkout -q -b feat
printf 'v2\n' > Sources/BillingCore/Subscription.swift
printf 'x\n' > Sources/BillingCore/Stray.swift
printf 'import unittest\n\n@unittest.skip("later")\ndef test_a():\n    pass\n' > tests/test_billing.py
step 0 "本轮提交" git add -A
step 0 "本轮提交" git commit -qm "feat: 本轮改动"

# 主干上同期有别人动过同一个文件——与本轮 diff 从未一起验证
step 0 "切回主干" git checkout -q main
printf 'v3 别人\n' > Sources/BillingCore/Subscription.swift
step 0 "同期提交" git add -A
step 0 "同期提交" git commit -qm "fix: 同期修了同一文件"
step 0 "回到本轮分支" git checkout -q feat

cp "$ROOT/selftest/cases/golden/.trustee/SPEC/spec.md" .trustee/SPEC/spec.md
cp "$ROOT/selftest/cases/golden/.trustee/DESIGN/workorders.md" .trustee/DESIGN/workorders.md
cp "$ROOT/selftest/cases/golden/.trustee/DESIGN/gwt.md" .trustee/DESIGN/gwt.md
BASE=$(git rev-parse main)

step 0 "生成审查输入" python3 - "$ROOT" "$BASE" <<'PY'
import sys
root, base = sys.argv[1], sys.argv[2]
sys.path[:0] = [f"{root}/scripts"] + [f"{root}/scripts/{d}" for d in
                ("control", "CHARTER", "SPEC", "SURVEY", "DESIGN", "VERIFY", "crosscut", "dev", "meta")]
import loopctl
loopctl.write_review_input({"implement_base": base})
PY

OUT=.trustee/VERIFY/review-input.md
for w in 业务坐标 全局现状 同期改动; do
  if ! grep -q "$w" "$OUT"; then echo "[FAIL] 审查输入缺「$w」这一节"; fail=1; fi
done
# 业务坐标：声明过的文件要能串到 DS/AC/RS/流程
if ! grep -q 'Subscription.swift` | DS-01' "$OUT"; then
  echo "[FAIL] 业务坐标没把 Subscription.swift 串到 DS-01"; fail=1
fi
if ! grep -q 'AC-01a' "$OUT" || ! grep -q 'TF-01' "$OUT"; then
  echo "[FAIL] 业务坐标没串到验收契约或流程"; fail=1
fi
# 夹带的文件必须被标出来
if ! grep -q 'Stray.swift` | —' "$OUT" || ! grep -q '没有设计归属' "$OUT"; then
  echo "[FAIL] 没有设计归属的改动没被标出来"; fail=1
fi
# 同期改动：别人的提交要列；本轮自己的提交不能出现（那是恒真的噪音）
if ! grep -q '同期修了同一文件' "$OUT"; then
  echo "[FAIL] 主干上同期改同一文件的提交没被列出"; fail=1
fi
if grep -q 'feat: 本轮改动' "$OUT"; then
  echo "[FAIL] 本轮自己的提交被当成了「同期改动」"; fail=1
fi

# 测试文件不进「改动规模」与符号表，但删断言 / 加 skip 要在审查者眼前
if ! grep -q '^## 测试改动' "$OUT"; then echo "[FAIL] 审查输入缺「测试改动」一节"; fail=1; fi
if ! grep -q 'test_billing.py` | 修改' "$OUT"; then echo "[FAIL] 测试改动没列出被改的测试文件"; fail=1; fi
if ! grep -q '删了 1 行含断言的代码' "$OUT" || ! grep -q 'skip/only/xfail' "$OUT"; then
  echo "[FAIL] 测试改动没标出删断言 / 加 skip"; fail=1
fi
if [ "$fail" = 0 ]; then
  echo "[OK] 业务坐标串起 文件→DS→AC→RS→流程 / 夹带被标 / 全局现状含同期改动且排除本轮提交 / 测试改动标出删断言与 skip"
fi
exit "$fail"

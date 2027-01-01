#!/bin/sh
# 事实回译必须绑在「勘察那一刻」的源码上。
# SURVEY 写「命中 0 处」是对的（那时确实没有），到 VERIFY 拿改完的代码重数，
# 自然变成几十处，于是诚实的勘察被判「勘察失实」——这不是造假，是核对的时间点错了。
# 钉两件事：按当前源码核 → 必须拦；按 --at <勘察时 commit> 核 → 必须放行。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
mkdir work
cd work
mkdir -p src
git init -q .
git config user.email t@t && git config user.name t
printf 'def handle():\n    return 1\n' > src/a.py
git add -A && git commit -qm "勘察时点"
BASE=$(git rev-parse HEAD)

cat > reality-audit.md <<'EOF'
# REALITY AUDIT — 快照绑定自检

## C-01 — 处理入口

- parent：RS-01
- 对应设计单元：DS-01
- 需求侧：RS-01 处理入口要多一种输入
- 现状侧：src/a.py:1 `handle()` 只处理一种输入
- 勘察证据：`grep -rn "needle" src` 命中 0 处；阅读实现确认没有该分支
- 变更分类：调整
- 判定依据：新输入走同一条入口
- 搜索记录：不适用（调整项）
- 复用位置：不适用（调整项）
- 回归契约：REG-01（原有输入仍工作）
- 回归验证：基线 2 条用例
EOF

export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/CHARTER:$ROOT/scripts/SPEC:$ROOT/scripts/SURVEY:$ROOT/scripts/DESIGN:$ROOT/scripts/VERIFY:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"
fail=0

# 实现之后：同一个搜索现在命中 3 处
printf 'needle = 1\nneedle = 2\nneedle = 3\n' >> src/a.py

set +e
python3 "$ROOT/scripts/SURVEY/verify_evidence.py" reality-audit.md . > now.log 2>&1
now=$?
python3 "$ROOT/scripts/SURVEY/verify_evidence.py" reality-audit.md . --at "$BASE" > at.log 2>&1
at=$?
set -e

[ "$now" = 1 ] || { echo "[FAIL] 按交付时源码核对应判失实，实得 exit=$now"; cat now.log; fail=1; }
grep -q "勘察失实" now.log || { echo "[FAIL] 拦住的地方不对：$(cat now.log)"; fail=1; }
[ "$at" = 0 ] || { echo "[FAIL] 按勘察时快照核对应放行，实得 exit=$at"; cat at.log; fail=1; }
grep -q "的源码核对" at.log && { echo "[FAIL] 放行路径不该有失败输出"; fail=1; }

# 快照取不到时要说清按什么核的，不能静默改口径
set +e
python3 "$ROOT/scripts/SURVEY/verify_evidence.py" reality-audit.md . --at deadbeefdeadbeef > bad.log 2>&1
bad=$?
set -e
[ "$bad" = 1 ] || { echo "[FAIL] 取不到快照时应退回当前源码并照常裁决，实得 exit=$bad"; fail=1; }
grep -q "快照取不到，按当前源码核对" bad.log || { echo "[FAIL] 退回时没说明核对基准：$(cat bad.log)"; fail=1; }

[ "$fail" = 0 ] && echo "[OK] 按交付源码拦截 / 按勘察快照放行 / 快照取不到时说明基准"
exit "$fail"

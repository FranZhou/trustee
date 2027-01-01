#!/bin/sh
# 多仓需求工作区的事实回译：--at 必须按仓各铺一份快照、叠成需求根视图再核对，
# 否则多仓下 --at 要么只认第一个仓、要么整体退回当前源码，勘察的「命中 0 处」全成失实。
# 同时钉住 --test-log 可重复、按各仓通过数之和核对基线声称数。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"

mkdir -p server/src app/src
for r in server app; do
  git init -q "$r"
  git -C "$r" config user.email t@t
  git -C "$r" config user.name t
done
printf 'def handle():\n    return 1\n' > server/src/a.py
printf 'def render():\n    return "x"\n' > app/src/b.py
for r in server app; do
  git -C "$r" add -A
  git -C "$r" commit -qm "勘察时点"
done
SERVER_BASE=$(git -C server rev-parse HEAD)
APP_BASE=$(git -C app rev-parse HEAD)

cat > reality-audit.md <<'EOF_MD'
# REALITY AUDIT — 多仓快照绑定自检

## 基线快照

- 分支 / commit：各端仓 main
- 基线日志：baseline_tests.server.txt（1 个 case）、baseline_tests.app.txt（1 个 case）
- 基线结果：2 passed, 0 failed

## 勘察范围

- 本轮改动片：SL-01 → 目录 `src/` 与相关测试（夹具）；`本轮沿用` 只查接口面，`另一轮` / `不做` 不盘
- 排除：无（夹具）

## C-01 — 处理入口

- parent：RS-01
- 对应设计单元：DS-01
- 需求侧：RS-01 处理入口要多一种输入
- 现状侧：server/src/a.py:1 `handle()` 只处理一种输入
- 勘察证据：`grep -rn "needle" server` 命中 0 处；阅读实现确认没有该分支
- 变更分类：调整
- 判定依据：新输入走同一条入口
- 搜索记录：不适用（调整项）
- 复用位置：不适用（调整项）
- 回归契约：REG-01（原有输入仍工作）
- 回归验证：基线 2 条用例
EOF_MD

cat > baseline_tests.server.txt <<'EOF_TXT'
test_handle (test_a.HandleTest) ... ok

----------------------------------------------------------------------
Ran 1 test in 0.001s

OK
EOF_TXT
cat > baseline_tests.app.txt <<'EOF_TXT'
test_render (test_b.RenderTest) ... ok

----------------------------------------------------------------------
Ran 1 test in 0.001s

OK
EOF_TXT

export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/CHARTER:$ROOT/scripts/SPEC:$ROOT/scripts/SURVEY:$ROOT/scripts/DESIGN:$ROOT/scripts/VERIFY:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"
fail=0

# 实现之后：server 仓现在命中的 needle 有 3 处（app 也改了，证明多仓快照都铺到了）
printf 'needle = 1\nneedle = 2\nneedle = 3\n' >> server/src/a.py
printf '# changed\n' >> app/src/b.py

set +e
python3 "$ROOT/scripts/SURVEY/verify_evidence.py" reality-audit.md . > now.log 2>&1
now=$?
python3 "$ROOT/scripts/SURVEY/verify_evidence.py" reality-audit.md . \
  --test-log baseline_tests.server.txt --test-log baseline_tests.app.txt \
  --at "server=$SERVER_BASE" --at "app=$APP_BASE" > at.log 2>&1
at=$?
python3 "$ROOT/scripts/SURVEY/verify_evidence.py" reality-audit.md . \
  --at "server=$SERVER_BASE" --at "app=deadbeefdeadbeef" > fallback.log 2>&1
fb=$?
python3 "$ROOT/scripts/SURVEY/verify_evidence.py" reality-audit.md . \
  --test-log baseline_tests.server.txt \
  --at "server=$SERVER_BASE" --at "app=$APP_BASE" > one.log 2>&1
one=$?
set -e

[ "$now" = 1 ] || { echo "[FAIL] 按交付时源码核对应判失实，实得 exit=$now"; cat now.log; fail=1; }
grep -q "勘察失实" now.log || { echo "[FAIL] 拦住的地方不对：$(cat now.log)"; fail=1; }

[ "$at" = 0 ] || { echo "[FAIL] 按两仓勘察快照核对应放行，实得 exit=$at"; cat at.log; fail=1; }

[ "$fb" = 1 ] || { echo "[FAIL] 一个仓快照取不到时应整份退回当前源码并照常裁决，实得 exit=$fb"; fail=1; }
grep -q "按仓快照取不到，按当前源码核对" fallback.log || { echo "[FAIL] 退回时没说明核对基准：$(cat fallback.log)"; fail=1; }
grep -q "勘察失实" fallback.log || { echo "[FAIL] 退回当前源码后应判勘察失实：$(cat fallback.log)"; fail=1; }

[ "$one" = 1 ] || { echo "[FAIL] 只交一个仓的日志应与声称的总数不符而被拦，实得 exit=$one"; fail=1; }
grep -q "基线结果声称 2 passed" one.log || { echo "[FAIL] 基线总数口径不对：$(cat one.log)"; fail=1; }
grep -q "实际测试日志 1 tests" one.log || { echo "[FAIL] 未按各仓日志求和：$(cat one.log)"; fail=1; }

[ "$fail" = 0 ] && echo "[OK] 多仓按仓快照核对 / 多仓日志求和 / 快照缺失整份退回并说明"
exit "$fail"

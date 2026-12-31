#!/bin/sh
# 端仓是同一个 git 仓的子目录（monorepo 式多仓）时，--at 按仓快照必须仍铺到需求根视图：
# ls-tree 的默认路径相对 cwd，而 `rev:path` 取对象按仓库根解析——不对齐就会取到
# 父仓同名文件或缺对象，把诚实的勘察判成「文件不存在 / 命中 0 处」。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"

git init -q .
git config user.email t@t && git config user.name t
mkdir -p server/src app/src
printf 'def handle():\n    return 1\n' > server/src/a.py
printf 'def render():\n    return "x"\n' > app/src/b.py
# 父仓根同名文件：若仓内相对路径与仓库根路径错位，会误取到它
printf 'root readme\n' > README.md
printf 'server readme\n' > server/README.md
git add -A && git commit -qm "勘察时点"
BASE=$(git rev-parse HEAD)

cat > reality-audit.md <<'EOF_MD'
# REALITY AUDIT — 嵌套端仓快照自检

## 基线快照

- 分支 / commit：单仓 main（端仓为子目录）
- 基线日志：baseline_tests.server.txt（1 个 case）、baseline_tests.app.txt（1 个 case）
- 基线结果：2 passed, 0 failed

## 勘察范围

- 本轮改动片：SL-01 → 目录 `src/` 与相关测试（夹具）；`本轮沿用` 只查接口面，`另一轮` / `不做` 不盘
- 排除：无（夹具）

## C-01 — 处理入口

- parent：RS-01
- 对应设计单元：DS-01
- 需求侧：RS-01 处理入口要多一种输入
- 现状侧：server/src/a.py:1 `handle()` 只处理一种输入；app/src/b.py:1 `render()` 输出固定值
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

printf 'needle = 1\nneedle = 2\nneedle = 3\n' >> server/src/a.py
printf '# changed\n' >> app/src/b.py

set +e
python3 "$ROOT/scripts/SURVEY/verify_evidence.py" reality-audit.md . \
  --test-log baseline_tests.server.txt --test-log baseline_tests.app.txt \
  --at "server=$BASE" --at "app=$BASE" > at.log 2>&1
at=$?
set -e

[ "$at" = 0 ] || { echo "[FAIL] 嵌套端仓按勘察快照核对应放行，实得 exit=$at"; cat at.log; fail=1; }
grep -q "的源码核对" at.log && { echo "[FAIL] 放行路径不该有失败输出"; cat at.log; fail=1; }

[ "$fail" = 0 ] && echo "[OK] 嵌套端仓按仓快照核对（monorepo 式多仓）"
exit "$fail"

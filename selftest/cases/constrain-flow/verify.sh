#!/bin/sh
# constrain 的编号不是装饰：它是这条约束后来能否被裁决的唯一抓手。
# 钉住四件事：
#   1) 每条约束发稳定编号 C-01 / C-02
#   2) 状态回到 SPEC（约束变化必须重跑 L0→L1）
#   3) next 打印本阶段清单——跨会话的 AI 只会读这一句
#   4) 台账带 ID 列，check_spec 才有东西可追
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
git init -q . && git config user.email t@t && git config user.name t
export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/CHARTER:$ROOT/scripts/SPEC:$ROOT/scripts/SURVEY:$ROOT/scripts/DESIGN:$ROOT/scripts/VERIFY:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"
lc() { python3 "$ROOT/scripts/control/loopctl.py" "$@"; }

fail=0
lc init feat >/dev/null


mkdir -p .trustee/CHARTER
cat > .trustee/CHARTER/sources.md <<'EOF'
# SOURCES — 外部能力接入（样例）

## 可用外部能力

- 无可用外部能力（已核对当前会话的 skill / MCP / 工具列表）

## 取用记录

- 未取用：当前会话没有可用的外部 skill / MCP，需求信息全部来自原文与仓库现状

## 冲突与裁决

- 无冲突：没有外部来源，本轮以需求原文与本仓库约束为准
EOF
python3 "$ROOT/scripts/CHARTER/toolchain-probe.py" --root . --write >/dev/null 2>&1 || true
lc gate CHARTER pass >/dev/null

lc constrain "只在一个位置持有那份可变状态" --reason "用户口述" >/dev/null
lc constrain "另一条不可协商项" --reason "用户口述" >/dev/null
grep -q '| C-01 |' .trustee/CHARTER/constraints.md || { echo "[FAIL] 第一条约束没有编号"; fail=1; }
grep -q '| C-02 |' .trustee/CHARTER/constraints.md || { echo "[FAIL] 第二条约束没有递增编号"; fail=1; }
grep -q '| ID | 时间 |' .trustee/CHARTER/constraints.md || { echo "[FAIL] 台账缺 ID 列"; fail=1; }
lc status | grep -q "stage   : SPEC" || { echo "[FAIL] 约束变化没有回到 SPEC"; fail=1; }

out=$(lc next)
echo "$out" | grep -q "待过槽位" || { echo "[FAIL] next 没有打印本阶段待过槽位"; fail=1; }
echo "$out" | grep -q "gate SPEC pass" || { echo "[FAIL] next 没有给出本阶段门禁命令"; fail=1; }
echo "$out" | grep -q "constraints.md" || { echo "[FAIL] next 没有点名先读 constraints.md"; fail=1; }

[ "$fail" = 0 ] && echo "[OK] 编号递增 / 回到 SPEC / 清单打印 / 台账带 ID"
exit "$fail"

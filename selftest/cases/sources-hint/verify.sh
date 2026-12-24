#!/bin/sh
# 外部能力补充的调用时机：sources.md 登记了可用能力，next 必须点名；不可用/没有登记时不打扰。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
git init -q . && git config user.email t@t && git config user.name t
export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/L0:$ROOT/scripts/L1:$ROOT/scripts/L2:$ROOT/scripts/L3:$ROOT/scripts/L4:$ROOT/scripts/AS-IS:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"
lc() { python3 "$ROOT/scripts/control/loopctl.py" "$@"; }
fail=0

lc init feat >/dev/null
mkdir -p .trustee/crosscut/CHARTER
cat > .trustee/crosscut/CHARTER/sources.md <<'EOF'
# SOURCES — 外部能力接入（样例）

## 可用外部能力

| ID | 类型 | 名称 / 工具 | 能提供什么 | 可用性 | 取用边界 |
|---|---|---|---|---|---|
| SRC-01 | tool | codegraph | 调用链与 Blast Radius 查询 | 可用 | 只读；只作上下文输入，命中仍要回仓库核实 |
| SRC-02 | mcp | 需求单服务 | 读取工单字段 | 不可用 | 只读 |

## 取用记录

- 未取用：尚未进入需要外部信息的阶段

## 冲突与裁决

- 无冲突：本轮尚未取用外部信息
EOF

# 0) 用户补充后登记的这份 sources.md 本身要过外部能力门禁
python3 "$ROOT/scripts/L0/check_sources.py" .trustee/crosscut/CHARTER/sources.md --root . >/dev/null \
  || { echo "[FAIL] 登记的 sources.md 没过 check_sources"; fail=1; }

# 1) 可用项必须在 next 里被点名（名称、能提供什么、边界），不可用项不列
out=$(lc next)
echo "$out" | grep -Fq "外部能力（sources.md 登记 1 项可用" || { echo "[FAIL] next 没点名可用外部能力"; fail=1; }
for want in "SRC-01" "[tool] codegraph" "调用链与 Blast Radius 查询" "边界：只读"; do
  echo "$out" | grep -Fq "$want" || { echo "[FAIL] next 缺少 $want"; fail=1; }
done
echo "$out" | grep -Fq "SRC-02" && { echo "[FAIL] 不可用项也被列出来了"; fail=1; }
echo "$out" | grep -Fq "输入，不是证据" || { echo "[FAIL] 没提醒外部能力是输入不是证据"; fail=1; }

# 2) 只登记「无可用外部能力」时不输出该块
cat > .trustee/crosscut/CHARTER/sources.md <<'EOF'
# SOURCES — 外部能力接入（样例）

## 可用外部能力

- 无可用外部能力（已核对当前会话的 skill / MCP / 工具列表）

## 取用记录

- 未取用：当前没有可用的外部能力

## 冲突与裁决

- 无冲突：没有外部来源
EOF
out=$(lc next)
echo "$out" | grep -Fq "外部能力（sources.md" && { echo "[FAIL] 无可用能力时仍打印外部能力块"; fail=1; }

# 3) sources.md 尚未生成时不报错、不输出
rm .trustee/crosscut/CHARTER/sources.md
out=$(lc next) || { echo "[FAIL] 没有 sources.md 时 next 非零退出"; fail=1; }
echo "$out" | grep -Fq "外部能力（sources.md" && { echo "[FAIL] 没有 sources.md 时仍打印外部能力块"; fail=1; }

[ "$fail" = 0 ] && echo "[OK] 登记可用即点名 / 不可用不列 / 无登记不输出 / 输入不是证据"
exit "$fail"

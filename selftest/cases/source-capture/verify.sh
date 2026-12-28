#!/bin/sh
# 用户中途零散补充外部能力：捕获（原话）→ 识别归类（sources.md 用户补充）→ 增量登记 → next 点名。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
git init -q . && git config user.email t@t && git config user.name t
export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/CHARTER:$ROOT/scripts/SPEC:$ROOT/scripts/SURVEY:$ROOT/scripts/DESIGN:$ROOT/scripts/VERIFY:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"
lc() { python3 "$ROOT/scripts/control/loopctl.py" "$@"; }
SRC=.trustee/CHARTER/sources.md
fail=0

lc init feat >/dev/null

# 0) next 每次都要把「中途补充先分类再落盘」摆出来（跨会话 AI 只读 next 的输出）
out=$(lc next)
echo "$out" | grep -Fq "需求→amend" || { echo "[FAIL] next 没提示需求归类入口"; fail=1; }
echo "$out" | grep -Fq "外部能力/信息源→source" || { echo "[FAIL] next 没提示外部能力归类入口"; fail=1; }
echo "$out" | grep -Fq "不静默丢弃" || { echo "[FAIL] next 没提示拿不准要问人而不是静默丢弃"; fail=1; }

# 1) 还没有 sources.md 时用户途中想起一句能力：当场建文件登记（原话留痕、缺省边界、自动 SRC-01）
o=$(lc source "可以用 codegraph 查调用链" --name codegraph --provides "查调用链与 Blast Radius") \
  || { echo "[FAIL] 首次 source 登记失败"; fail=1; }
echo "$o" | grep -Fq "[OK] 外部能力 SRC-01 已登记" || { echo "[FAIL] 首次未登记 SRC-01"; fail=1; }
grep -Fq "SRC-01" "$SRC" || { echo "[FAIL] sources.md 缺 SRC-01"; fail=1; }
grep -Fq '`codegraph`（用户补充）' "$SRC" || { echo "[FAIL] 没标用户补充"; fail=1; }
grep -Fq "「可以用 codegraph 查调用链」" "$SRC" || { echo "[FAIL] 用户原话没留痕"; fail=1; }
grep -Fq "只读；只作输入，不写外部系统" "$SRC" || { echo "[FAIL] 缺省边界没写进表"; fail=1; }
python3 "$ROOT/scripts/CHARTER/check_sources.py" "$SRC" --root . >/dev/null \
  || { echo "[FAIL] 自动登记的 sources.md 没过 check_sources"; fail=1; }
out=$(lc next)
echo "$out" | grep -Fq "外部能力（sources.md 登记 1 项可用" || { echo "[FAIL] next 没点名新登记的能力"; fail=1; }
echo "$out" | grep -Fq "codegraph" || { echo "[FAIL] next 点名缺名称"; fail=1; }

# 2) 再补一句细节（--id 更新原项，不新增重复编号）
o=$(lc source "codegraph 只能读不能写" --id SRC-01 --boundary "只读，禁止写操作") \
  || { echo "[FAIL] --id 更新失败"; fail=1; }
echo "$o" | grep -Fq "SRC-01 已更新" || { echo "[FAIL] 未提示已更新"; fail=1; }
[ "$(grep -c '^| SRC-' "$SRC")" = 1 ] || { echo "[FAIL] 更新却新增了编号"; fail=1; }
grep -Fq "只读，禁止写操作" "$SRC" || { echo "[FAIL] 边界没更新"; fail=1; }
grep -Fq "更新 SRC-01" "$SRC" || { echo "[FAIL] 更新原话没留痕"; fail=1; }

# 3) 又想起第二条能力：缺省 --provides 取原话、缺省 --type 为 tool、追加 SRC-02
o=$(lc source "内部 MCP 能读需求单" --name 需求单MCP --type mcp) \
  || { echo "[FAIL] 第二条登记失败"; fail=1; }
grep -Fq "| SRC-02 | mcp | \`需求单MCP\`（用户补充） | 内部 MCP 能读需求单 | 可用 |" "$SRC" \
  || { echo "[FAIL] 第二条字段/默认值不对"; fail=1; }
out=$(lc next)
echo "$out" | grep -Fq "外部能力（sources.md 登记 2 项可用" || { echo "[FAIL] next 没同时点名两项"; fail=1; }

# 4) 改可用性为不可用：next 不再点名，但清单里保留记录
lc source "这个 MCP 还没装" --id SRC-02 --availability 不可用 >/dev/null \
  || { echo "[FAIL] 改可用性失败"; fail=1; }
out=$(lc next)
echo "$out" | grep -Fq "外部能力（sources.md 登记 1 项可用" || { echo "[FAIL] 不可用项仍被算作可用"; fail=1; }
echo "$out" | grep -Fq "SRC-02" && { echo "[FAIL] 不可用项仍被 next 点名"; fail=1; }
python3 "$ROOT/scripts/CHARTER/check_sources.py" "$SRC" --root . >/dev/null \
  || { echo "[FAIL] 多轮更新后 sources.md 没过 check_sources"; fail=1; }

# 5) CHARTER 里原本写「无可用外部能力」：用户途中补一句要能把占位行换成清单（不能并存）
cat > "$SRC" <<'TXT'
# SOURCES

## 可用外部能力

- 无可用外部能力（已核对当前会话的 skill / MCP 列表）

## 取用记录

- 未取用：当前没有可用外部能力可用

## 冲突与裁决

- 无冲突：没有外部来源可取用
TXT
lc source "截图对比用某 skill" --name shot-diff --type skill >/dev/null \
  || { echo "[FAIL] 占位行存在时补录失败"; fail=1; }
grep -Fq "无可用外部能力" "$SRC" && { echo "[FAIL] 补录后仍留着无可用外部能力占位行"; fail=1; }
grep -Fq '`shot-diff`（用户补充）' "$SRC" || { echo "[FAIL] 占位替换后没有 SRC-01 行"; fail=1; }
grep -Fq '| skill |' "$SRC" || { echo "[FAIL] 类型没写对"; fail=1; }
python3 "$ROOT/scripts/CHARTER/check_sources.py" "$SRC" --root . >/dev/null \
  || { echo "[FAIL] 占位替换后的 sources.md 没过 check_sources"; fail=1; }
out=$(lc next)
echo "$out" | grep -Fq "外部能力（sources.md 登记 1 项可用" || { echo "[FAIL] 占位替换后 next 没点名"; fail=1; }

# 6) 负向：--id 不存在要拒绝且不动文件；非法 id 同理
before=$(cat "$SRC")
if lc source "改个不存在的" --id SRC-99 --boundary "只读" >/dev/null 2>&1; then
  echo "[FAIL] 不存在的 --id 未被拒绝"; fail=1
fi
[ "$before" = "$(cat "$SRC")" ] || { echo "[FAIL] 失败时改动了 sources.md"; fail=1; }
if lc source "改个不存在的" --id SRC-99 --boundary "只读" 2>&1 | grep -Fq "未登记"; then :; else
  echo "[FAIL] 拒绝时没说清 SRC-99 未登记"; fail=1
fi
if lc source "x" --id SRC-99 --availability 不可用 >/dev/null 2>&1; then
  echo "[FAIL] 更新不存在的编号也返回 0"; fail=1
fi

[ "$fail" = 0 ] && echo "[OK] source 原话登记 / 默认字段 / --id 增量更新 / 不可用不点名 / 占位替换 / 拒绝未知编号"
exit "$fail"

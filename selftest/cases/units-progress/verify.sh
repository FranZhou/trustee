#!/bin/sh
# IMPLEMENT 逐单元状态（state.units）与两种模式统一的交接单/顺序闸：
#   - single 下 brief 缺前置交接单同样拒单、gate 同样核本阶段交接单
#   - enter IMPLEMENT 初始化 state.units（plan/current/done）
#   - brief coder 必带 --unit；通过后记 current 与 unit-start 事件
#   - 未完成单元（缺交接单）时 gate IMPLEMENT 按单元拦；全部交接后放行并结算 done
#   - next / status / view 露出单元进度
#   - rework 回退到 DESIGN 清空 state.units
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
LDIR=$(cd "$(dirname "$0")/../loopctl-flow" && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
cp -R "$LDIR"/. .
rm -f expect.json

export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/L0:$ROOT/scripts/L1:$ROOT/scripts/L2:$ROOT/scripts/L3:$ROOT/scripts/L4:$ROOT/scripts/AS-IS:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"
L="python3 $ROOT/scripts/control/loopctl.py"
fail=0
seed() { python3 "$ROOT/scripts/dev/selftest.py" --seed-handoffs "$d" >/dev/null; }
hit() {
  if printf '%s\n' "$2" | grep -Fq -- "$3"; then
    echo "[OK] $1"
  else
    echo "[FAIL] $1 — 输出缺少『$3』："
    printf '%s\n' "$2" | head -12
    fail=1
  fi
}
run_fail() {
  if "$@" >"$d/.out" 2>&1; then
    echo "[FAIL] 本应被拦却放行：$*"
    fail=1
  else
    cat "$d/.out"
  fi
}
write_coder() {
  cat > ".trustee/handoff/IMPLEMENT-$1.md" <<EOF
# 交接单 — coder($1)

## 产出与落点
- $1 的改动与测试已落盘（夹具）

## 关键发现
- 无

## 未决与风险
- 无

## 对下游的约束
- 遵守 spec.md 与 gwt.md
EOF
}

$L init units >/dev/null
$L gate CHARTER pass >/dev/null
$L enter SPEC >/dev/null

# single 模式（默认）同一规则：前置交接单未落盘时 brief 拒绝派单
out=$(run_fail $L brief spec-writer)
hit "single 下前置交接单缺失拒绝派单" "$out" "前置角色尚未交回交接单"
hit "点名缺失的视角交接单" "$out" ".trustee/handoff/SPEC-perspective-a.md"
# gate 在 single 下同样核本阶段交接单
out=$(run_fail $L gate SPEC pass --artifact spec.md)
hit "single 下 gate 也核交接单" "$out" "缺少交接单 .trustee/handoff/SPEC-perspective-a.md"

seed
out=$($L brief perspective-a)
hit "补齐交接单后 SPEC 派单放行" "$out" "[BRIEF] perspective-a"
$L gate SPEC pass --artifact spec.md >/dev/null
$L enter SURVEY >/dev/null

seed
$L gate SURVEY pass --artifact reality-audit.md --artifact survey-ledger.md \
  --test-log baseline_tests.txt >/dev/null
$L enter DESIGN >/dev/null

seed
$L gate DESIGN pass --artifact workorders.md >/dev/null
$L gate DESIGN pass --artifact gwt.md >/dev/null
$L enter IMPLEMENT >/dev/null

# 清掉预置的 coder 交接单：从「未完成」起点测进度（DS-01 / DS-02 来自夹具 workorders.md）
rm -f .trustee/handoff/IMPLEMENT-DS-01.md .trustee/handoff/IMPLEMENT-DS-02.md
out=$($L status)
hit "enter IMPLEMENT 后 status 露出 0/2 与未完成单元" "$out" \
  "units   : 设计单元 已完成 0/2；未完成 DS-01 → DS-02"
out=$($L next)
hit "next 给出本单元派单命令" "$out" "本单元派单：loopctl.py brief coder --unit DS-01"

out=$(run_fail $L brief coder)
hit "brief coder 不带 --unit 被拒" "$out" "必须带 --unit"
out=$($L brief coder --unit DS-01)
hit "brief coder --unit 给出逐单元交接单路径" "$out" ".trustee/handoff/IMPLEMENT-DS-01.md"
hit "brief coder 显示单元进度" "$out" "已完成 0/2；本次 DS-01"

python3 - <<'PY' || fail=1
import json, sys
s = json.load(open(".trustee/state.json", encoding="utf-8"))
u = s.get("units") or {}
ok = (u.get("plan") == ["DS-01", "DS-02"] and u.get("current") == "DS-01"
      and u.get("done") == []
      and any(h.get("event") == "unit-start" and h.get("unit") == "DS-01"
              for h in s.get("history", [])))
if not ok:
    print("[FAIL] state.units / unit-start 事件不对：", u, s.get("history")); sys.exit(1)
print("[OK] brief coder 落盘 state.units.current 与 unit-start 事件")
PY

write_coder DS-01
out=$($L status)
hit "DS-01 交接单落盘后 status 计入已完成 1/2" "$out" \
  "units   : 设计单元 已完成 1/2（DS-01）"
hit "status 仍列出未完成 DS-02" "$out" "未完成 DS-02"

# 缺 DS-02 交接单：gate IMPLEMENT 逐单元拦，不放行
out=$(run_fail $L gate IMPLEMENT pass --test-log current_tests.txt)
hit "gate IMPLEMENT 逐单元核：缺 DS-02 交接单不放行" "$out" \
  "缺少交接单 .trustee/handoff/IMPLEMENT-DS-02.md"

# 已完成单元不能再次派单
out=$(run_fail $L brief coder --unit DS-01)
hit "已完成单元再派单被拒" "$out" "DS-01 已完成"
hit "拒绝时给出下一单元" "$out" "下一单元：DS-02"

out=$($L brief coder --unit DS-02)
hit "下一单元 DS-02 可派单" "$out" "本次 DS-02"
write_coder DS-02
out=$($L gate IMPLEMENT pass --test-log current_tests.txt)
hit "两单元交接齐全后 gate IMPLEMENT 放行" "$out" "IMPLEMENT 门禁通过"

python3 - <<'PY' || fail=1
import json, sys
s = json.load(open(".trustee/state.json", encoding="utf-8"))
u = s.get("units") or {}
if u != {"plan": ["DS-01", "DS-02"], "current": None, "done": ["DS-01", "DS-02"]}:
    print("[FAIL] gate IMPLEMENT 后 units 未结算为全部完成：", u); sys.exit(1)
print("[OK] gate IMPLEMENT 结算 state.units.done")
PY

out=$($L status)
hit "结算后 status 显示全部完成" "$out" \
  "units   : 设计单元 已完成 2/2（DS-01、DS-02）；全部完成"
out=$($L view)
hit "view 露出 handoff 目录与单元交接单进度" "$out" ".trustee/handoff/"
hit "view 露出 IMPLEMENT 单元交接单 2/2" "$out" "IMPLEMENT 单元交接单 2/2"

# rework 回退到 DESIGN：state.units 清空
$L rework DESIGN --reason "重跑单元进度（夹具）" >/dev/null
python3 - <<'PY' || fail=1
import json, sys
s = json.load(open(".trustee/state.json", encoding="utf-8"))
if "units" in s:
    print("[FAIL] rework 到 DESIGN 后 state.units 应清空：", s.get("units")); sys.exit(1)
print("[OK] rework 回退清空 state.units")
PY

if [ "$fail" -ne 0 ]; then
  echo "[FAIL] units-progress：state.units / 两模式统一交接单未全部生效"
  exit 1
fi
echo "[OK] IMPLEMENT 逐单元状态与两模式统一的交接单/顺序闸"

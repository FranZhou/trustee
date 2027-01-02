#!/bin/sh
# IMPLEMENT 逐单元进度与两种模式统一的交接规则：
#   - single 下 brief 缺前置槽位产物/交接体同样拒单、gate 同样核本阶段交接体
#   - brief coder 必带 --unit；通过后记 unit-start 事件与当前单元
#   - 未完成单元（缺 IMPLEMENT-<DS>.md 交接四节）时 gate IMPLEMENT 逐单元拦；齐全后放行并落槽位记录
#   - status / next 露出单元进度
#   - rework 回退到 DESIGN 作废逐单元槽位记录
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
LDIR=$(cd "$(dirname "$0")/../loopctl-flow" && pwd)
d=$(mktemp -d)
LOGD=$(mktemp -d)
trap 'rm -rf "$d" "$LOGD"' EXIT
cd "$d"

export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/CHARTER:$ROOT/scripts/SPEC:$ROOT/scripts/SURVEY:$ROOT/scripts/DESIGN:$ROOT/scripts/VERIFY:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"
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
  if "$@" >"$LOGD/out" 2>&1; then
    echo "[FAIL] 本应被拦却放行：$*"
    fail=1
  else
    cat "$LOGD/out"
  fi
}
write_coder() {
  mkdir -p .trustee/IMPLEMENT
  cat > ".trustee/IMPLEMENT/IMPLEMENT-$1.md" <<DOC
# IMPLEMENT — $1

- 改动边界：按 workorders.md 的 $1 范围落盘

## 代码审查

- 审查者：代码审查者（夹具）
- 独立性：独立 — 载体：夹具
- 审查对象：$1 的改动（夹具）

### 发现

- 无实质发现 — 夹具占位：本用例只测逐单元进度，不测代码审查

## 交接

### 产出与落点
- $1 的改动与测试已落盘（夹具）

### 关键发现
- 无

### 未决与风险
- 无

### 对下游的约束
- 遵守 spec.md 与 gwt.md
DOC
}

# ── A. 空 SPEC 槽位：single 下 brief 与 gate 都按槽位产物/交接体拦 ─────
mkdir "$d/a"
cp -R "$LDIR/.trustee/CHARTER" "$d/a/.trustee-charter"
cp -R "$LDIR/src" "$LDIR/tests" "$LDIR/docs" "$d/a/"
mkdir -p "$d/a/.trustee"
mv "$d/a/.trustee-charter" "$d/a/.trustee/CHARTER"
cd "$d/a"
$L init units >/dev/null
$L gate CHARTER pass >/dev/null
out=$(run_fail $L brief spec-writer)
hit "single 下前置槽位未产出拒绝派单" "$(printf '%s\n' "$out")" "前置槽位尚未产出合规产物"
hit "点名缺失的视角产物" "$(printf '%s\n' "$out")" ".trustee/SPEC/SPEC-perspective-a.md"
out=$(run_fail $L gate SPEC pass)
hit "single 下 gate 也核槽位产物" "$(printf '%s\n' "$out")" "缺少槽位产物 .trustee/SPEC/SPEC-perspective-a.md"
cd "$d"

# ── B. 全夹具推进到 IMPLEMENT，测逐单元进度 ───────────────────────────
cp -R "$LDIR"/. .
rm -f expect.json
$L init units >/dev/null
$L gate CHARTER pass >/dev/null

seed
$L gate SPEC pass >/dev/null
seed
$L gate SURVEY pass --test-log .trustee/SURVEY/baseline_tests.txt >/dev/null
seed
$L gate DESIGN pass >/dev/null
# seed_handoffs 预铺了单元占位产物：清掉，从「未完成」起点测进度
rm -f .trustee/IMPLEMENT/IMPLEMENT-DS-01.md .trustee/IMPLEMENT/IMPLEMENT-DS-02.md

# 初始没有 IMPLEMENT-DS-xx.md：从「未完成」起点测进度
out=$($L status)
hit "进入 IMPLEMENT 后 status 露出 0/2 与未完成单元" "$out" \
  "units   : 设计单元 已完成 0/2；未完成 DS-01 → DS-02"
out=$($L next)
hit "next 给出本单元派单命令" "$out" "本单元派单：loopctl.py brief coder --unit DS-01"

out=$(run_fail $L brief coder)
hit "brief coder 不带 --unit 被拒" "$(printf '%s\n' "$out")" "必须带 --unit"
out=$($L brief coder --unit DS-01)
hit "brief coder --unit 给出逐单元产物路径" "$out" ".trustee/IMPLEMENT/IMPLEMENT-DS-01.md"
hit "brief coder 显示单元进度" "$out" "单元进度：已通过 0/2；本次 DS-01"

python3 - <<'PY' || fail=1
import json, sys
s = json.load(open(".trustee/state.json", encoding="utf-8"))
ok = (any(h.get("event") == "unit-start" and h.get("unit") == "DS-01"
          for h in s.get("history", []))
      and "units" not in s)
if not ok:
    print("[FAIL] unit-start 事件 / state 没有 units 字段不对：",
          s.get("history", [])[-3:], "units" in s); sys.exit(1)
print("[OK] brief coder 记录 unit-start 事件（进度由产物派生，不入 state）")
PY

write_coder DS-01
out=$($L status)
hit "DS-01 产物落盘后 status 计入已完成 1/2" "$out" \
  "units   : 设计单元 已完成 1/2（DS-01）"
hit "status 仍列出未完成 DS-02" "$out" "未完成 DS-02"

# 缺 DS-02 产物：gate IMPLEMENT 逐单元拦，不放行
out=$(run_fail $L gate IMPLEMENT pass --test-log .trustee/VERIFY/current_tests.txt)
hit "gate IMPLEMENT 逐单元核：缺 DS-02 产物不放行" "$(printf '%s\n' "$out")" \
  "缺少槽位产物 .trustee/IMPLEMENT/IMPLEMENT-DS-02.md"

# 已完成单元不能再次派单
out=$(run_fail $L brief coder --unit DS-01)
hit "已完成单元再派单被拒" "$(printf '%s\n' "$out")" "DS-01 已完成"
hit "拒绝时给出下一单元" "$(printf '%s\n' "$out")" "下一单元：DS-02"

out=$($L brief coder --unit DS-02)
hit "下一单元 DS-02 可派单" "$out" "本次 DS-02"
write_coder DS-02
out=$($L status)
hit "两单元齐全后 status 显示全部完成" "$out" \
  "units   : 设计单元 已完成 2/2（DS-01、DS-02）；全部完成"
out=$($L view)
hit "view 露出当前阶段与执行模式" "$out" "| 阶段 | **IMPLEMENT**"

out=$($L gate IMPLEMENT pass --test-log .trustee/VERIFY/current_tests.txt)
hit "两单元产物齐全后 gate IMPLEMENT 放行" "$out" "IMPLEMENT 门禁通过"

python3 - <<'PY' || fail=1
import json, sys
s = json.load(open(".trustee/state.json", encoding="utf-8"))
units = (s.get("slots") or {}).get("IMPLEMENT-<DS>.md", {}).get("units", {})
if sorted(units) != ["DS-01", "DS-02"] or any(
        (units[u] or {}).get("result") != "pass" for u in units):
    print("[FAIL] gate IMPLEMENT 后逐单元槽位记录未落盘：", units); sys.exit(1)
print("[OK] gate IMPLEMENT 结算逐单元槽位记录")
PY

# rework 回退到 DESIGN：逐单元槽位记录作废
$L rework DESIGN --reason "重跑单元进度（夹具）" >/dev/null
python3 - <<'PY' || fail=1
import json, sys
s = json.load(open(".trustee/state.json", encoding="utf-8"))
if "IMPLEMENT-<DS>.md" in (s.get("slots") or {}):
    print("[FAIL] rework 到 DESIGN 后逐单元槽位记录应作废：",
          s.get("slots", {}).get("IMPLEMENT-<DS>.md")); sys.exit(1)
print("[OK] rework 回退作废逐单元槽位记录")
PY

if [ "$fail" -ne 0 ]; then
  echo "[FAIL] units-progress：逐单元进度 / 两模式统一交接规则未全部生效"
  exit 1
fi
echo "[OK] IMPLEMENT 逐单元进度与两模式统一的交接/顺序闸"

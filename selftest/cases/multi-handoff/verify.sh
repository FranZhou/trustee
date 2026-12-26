#!/bin/sh
# multi 模式下跨 agent 信息与顺序的两道机制：
#   - brief 卡阶段（不能跳阶段）与前置交接单（perspective→spec-writer、surveyor→challenger）
#   - gate 核本阶段每份交接单齐全、四节完整、Perspective 有 `## 理解条目` 表
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
CASE=$(cd "$(dirname "$0")" && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cp "$CASE/spec.md" "$CASE/traceability.md" "$CASE/sources.md" "$d/"
cp -R "$CASE/docs" "$d/"
cd "$d"

export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/L0:$ROOT/scripts/L1:$ROOT/scripts/L2:$ROOT/scripts/L3:$ROOT/scripts/L4:$ROOT/scripts/AS-IS:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"
lc() { python3 "$ROOT/scripts/control/loopctl.py" "$@"; }

fail=0
hit() {
  if printf '%s\n' "$2" | grep -Fq -- "$3"; then
    echo "[OK] $1"
  else
    echo "[FAIL] $1 — 输出缺少『$3』："
    printf '%s\n' "$2" | head -10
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

lc init demo --mode multi --acceptance no >/dev/null
out=$(run_fail lc brief perspective-a)
hit "阶段不符拒绝派单" "$out" "顺序不能跳"
lc gate CHARTER pass >/dev/null
lc enter SPEC >/dev/null

out=$(run_fail lc brief spec-writer)
hit "前置视角未交回拒绝 spec-writer" "$out" "前置角色尚未交回交接单"
hit "点名缺失的视角交接单" "$out" ".trustee/handoff/SPEC-perspective-a.md"
out=$(lc brief perspective-a)
hit "perspective 派单带交接单路径" "$out" ".trustee/handoff/SPEC-perspective-a.md"
hit "perspective 派单点明理解条目表" "$out" "理解条目"

mkdir -p .trustee/handoff
write_full() {
  # $1=路径 $2=标题 $3=是否带理解条目（yes/no）
  {
    printf '# 交接单 — %s\n\n' "$2"
    printf '## 产出与落点\n- 夹具产出已落盘\n\n'
    printf '## 关键发现\n- 需求可复用现有入口（夹具）\n\n'
    printf '## 未决与风险\n- 无\n\n'
    printf '## 对下游的约束\n- 必须覆盖 P-01\n'
    if [ "$3" = "yes" ]; then
      printf '\n## 理解条目\n\n| ID | 条目 |\n|---|---|\n| P-01 | 需求要求可复用现有入口 |\n'
    fi
  } > "$1"
}
write_full .trustee/handoff/SPEC-perspective-a.md perspective-a yes
# b 缺一节；c 缺理解条目表
{
  printf '# 交接单 — perspective-b\n\n## 产出与落点\n- 已落盘\n\n'
  printf '## 关键发现\n- 无\n\n## 未决与风险\n- 无\n'
} > .trustee/handoff/SPEC-perspective-b.md
write_full .trustee/handoff/SPEC-perspective-c.md perspective-c no
write_full .trustee/handoff/SPEC-spec-writer.md spec-writer no

out=$(run_fail lc gate SPEC pass --artifact spec.md)
hit "gate 拦截缺节的交接单" "$out" "缺少『## 对下游的约束』节"
hit "gate 拦截无理解条目的 perspective" "$out" "缺 \`## 理解条目\` 表"

write_full .trustee/handoff/SPEC-perspective-b.md perspective-b yes
write_full .trustee/handoff/SPEC-perspective-c.md perspective-c yes
out=$(lc gate SPEC pass --artifact spec.md)
hit "补齐交接单后 SPEC 放行" "$out" "SPEC 门禁通过"
lc enter SURVEY >/dev/null

out=$(run_fail lc brief challenger)
hit "surveyor 未交回拒绝 challenger" "$out" "SURVEY-surveyor.md"
out=$(lc brief surveyor)
hit "surveyor 派单成功" "$out" "[BRIEF] surveyor"
hit "surveyor 交接单路径" "$out" ".trustee/handoff/SURVEY-surveyor.md"
write_full .trustee/handoff/SURVEY-surveyor.md surveyor no
out=$(lc brief challenger)
hit "交回后 challenger 可派单" "$out" "上游交接单"
hit "challenger 读到 surveyor 交接单" "$out" ".trustee/handoff/SURVEY-surveyor.md"

if [ "$fail" -ne 0 ]; then
  echo "[FAIL] multi-handoff：brief 顺序闸 / 交接单 gate 未全部生效"
  exit 1
fi
echo "[OK] multi 模式：brief 卡阶段与前置交接单，gate 核四节与理解条目表"

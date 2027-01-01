#!/bin/sh
# multi 模式下跨 agent 信息与顺序的两道机制（3.0 槽位模型）：
#   - brief 卡阶段（不能跳阶段）与前置槽位产物（perspective→spec-writer、surveyor→challenger）
#   - gate 核每个 handoff 槽位产物末尾 `## 交接` 四节；视角槽位以 `## 理解条目` 表为交接体
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
CASE=$(cd "$(dirname "$0")" && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cp -R "$CASE/docs" "$d/"
cd "$d"

export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/CHARTER:$ROOT/scripts/SPEC:$ROOT/scripts/SURVEY:$ROOT/scripts/DESIGN:$ROOT/scripts/VERIFY:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"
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

python3 "$ROOT/scripts/control/kickoff.py" --from docs/requirements/scheduling.md \
  --feature demo --goal "排班列表把同一人的重叠或首尾相接班次合并成一段" \
  --not-do "不合并不同人的班次" --accept "python3 -m unittest discover -v 全绿" \
  --mode multi --acceptance no >/dev/null
cat > .trustee/CHARTER/sources.md <<'EOF_MD'
# SOURCES — 外部能力接入（样例）

## 可用外部能力

- 无可用外部能力（已核对当前会话的 skill / MCP / 工具列表）

## 取用记录

- 未取用：当前会话没有可用的外部 skill / MCP，需求信息全部来自原文与仓库现状

## 冲突与裁决

- 无冲突：没有外部来源，本轮以需求原文与本仓库约束为准
EOF_MD
python3 "$ROOT/scripts/CHARTER/toolchain-probe.py" --root . --write >/dev/null 2>&1 || true

# 阶段不符：CHARTER 阶段不能给 SPEC 的视角派单
out=$(run_fail lc brief perspective-a)
hit "阶段不符拒绝派单" "$out" "顺序不能跳"
lc gate CHARTER pass >/dev/null

# SPEC 阶段：前置视角槽位还没产出
out=$(run_fail lc brief spec-writer)
hit "前置视角未交回拒绝 spec-writer" "$out" "前置槽位尚未产出合规产物"
hit "点名缺失的视角槽位" "$out" ".trustee/SPEC/SPEC-perspective-a.md"
out=$(lc brief perspective-a)
hit "perspective 派单带槽位路径" "$out" ".trustee/SPEC/SPEC-perspective-a.md"
hit "perspective 派单点明理解条目表" "$out" "理解条目"

mkdir -p .trustee/SPEC
cp "$CASE/.trustee/SPEC/spec.md" .trustee/SPEC/spec.md
cp "$CASE/.trustee/SPEC/traceability.md" .trustee/SPEC/traceability.md

write_full() {
  # $1=路径 $2=标题
  {
    printf '# %s\n\n' "$2"
    printf '## 交接\n\n'
    printf '### 产出与落点\n- 夹具产出已落盘\n\n'
    printf '### 关键发现\n- 需求可复用现有入口（夹具）\n\n'
    printf '### 未决与风险\n- 无\n\n'
    printf '### 对下游的约束\n- 必须覆盖 P-01\n'
  } > "$1"
}
write_persp() {
  # $1=路径 $2=标题 $3=是否带理解条目（yes/no）
  {
    printf '# %s\n\n' "$2"
    printf '## 理解条目\n\n| ID | 条目 | 依据 |\n|---|---|---|\n'
    printf '| P-01 | 需求要求可复用现有入口 | raw.md 第 1 节 |\n'
  } > "$1"
}

# a/b 合规；c 缺 `## 理解条目` 表
write_persp .trustee/SPEC/SPEC-perspective-a.md perspective-a
write_persp .trustee/SPEC/SPEC-perspective-b.md perspective-b
{
  printf '# 视角 c\n\n## 理解条目清单\n\n- 只有文字没有表\n'
} > .trustee/SPEC/SPEC-perspective-c.md
# spec.md 夹具正文有效，但交接体缺「对下游的约束」一节
python3 - <<'PY'
from pathlib import Path
p = Path('.trustee/SPEC/spec.md')
s = p.read_text(encoding='utf-8').rstrip("\n")
s += ("\n\n## 交接\n\n### 产出与落点\n- spec.md 已落盘\n\n"
      "### 关键发现\n- 无（夹具）\n\n### 未决与风险\n- 待验证项见验收映射表\n")
p.write_text(s + "\n", encoding='utf-8')
PY
cat > .trustee/SPEC/perspective-merge.md <<'EOF_MD'
# 视角比对

## 理解视角比对

| ID | A 功能视角 | B 场景视角 | C 约束反例视角 | 一致 | 消解依据 |
|---|---|---|---|---|---|
| P-01 | 功能：跑通流程 | 场景：按夹具走一遍 | 反例：空档保持断开 | yes | — |
EOF_MD

# gate 拦截缺节的 spec 交接（缺「对下游的约束」）与无理解条目表的 perspective
out=$(run_fail lc gate SPEC pass)
hit "gate 拦截缺节的交接单" "$out" "缺少『对下游的约束』节"
hit "gate 拦截无理解条目的 perspective" "$out" "缺 \`## 理解条目\` 表"

# 补齐后 SPEC 放行
python3 - <<'PY'
from pathlib import Path
p = Path('.trustee/SPEC/spec.md')
s = p.read_text(encoding='utf-8')
if "### 对下游的约束" not in s:
    s += "\n### 对下游的约束\n- 覆盖 RS-01/RS-02\n"
p.write_text(s, encoding='utf-8')
PY
write_persp .trustee/SPEC/SPEC-perspective-c.md perspective-c
out=$(lc gate SPEC pass)
hit "补齐交接单后 SPEC 放行" "$out" "SPEC 门禁通过"

# SURVEY：surveyor 未交回 reality-audit（交接体）时 challenger 不能派单
out=$(run_fail lc brief challenger)
hit "surveyor 未交回拒绝 challenger" "$out" ".trustee/SURVEY/reality-audit.md"
out=$(lc brief surveyor)
hit "surveyor 派单成功" "$out" "[BRIEF] surveyor"
hit "surveyor 产出槽位路径" "$out" ".trustee/SURVEY/reality-audit.md"
write_full .trustee/SURVEY/reality-audit.md reality-audit
out=$(lc brief challenger)
hit "交回后 challenger 可派单" "$out" "前置槽位产物"
hit "challenger 读到 surveyor 产物" "$out" ".trustee/SURVEY/reality-audit.md"

if [ "$fail" -ne 0 ]; then
  echo "[FAIL] multi-handoff：brief 顺序闸 / 交接单 gate 未全部生效"
  exit 1
fi
echo "[OK] multi 模式：brief 卡阶段与前置槽位产物，gate 核四节与理解条目表"

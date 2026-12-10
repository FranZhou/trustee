#!/bin/sh
# 「跨层重复」里机器能判的那一半：新增的那一份在 diff 里，已有的那一份在 diff 外。
#   1) 新增符号在别处已有定义 → 必须报（重复实现）；
#   2) 声明「唯一持有」的符号出现第二处定义 → 必须报（第二份持有）；
#   3) 都没有 → 不许出现这一节（误报会让人把整节当噪音跳过）。
# 用真实 git 仓库：判据的全部依据是 git 现算的文件内容，不 mock。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
git init -q .
git config user.email t@t && git config user.name t
mkdir -p Sources .trustee/L2/DESIGN

cat > Sources/Legacy.swift <<'EOF'
struct ExpiryDecoder {
    func decode() {}
}
EOF
cat > Sources/Store.swift <<'EOF'
final class CalendarStore {
}
EOF
git add -A && git commit -qm base
BASE=$(git rev-parse HEAD)

cat > Sources/Service.swift <<'EOF'
final class CalendarService {
}
EOF

cat > .trustee/L2/DESIGN/workorders.md <<'EOF'
# WORK ORDERS

## DS-01 — 日历封存

### 片内结构

- 归属与触达：串行队列由 `CalendarStore` 唯一持有；`CalendarService` 只调 `store.perform(_:completion:)`
- 不在这一层做：Service 不排队、不重试
- 函数与错误：每函数 40 行，错误以回调返回
- 依赖方向：Service → Store，单向

### 新增符号（对外形态）

| 符号 | 形态 | 文件 | 可见性 | 调用方数 | 不做的话谁会疼 |
|---|---|---|---|---|---|
| `ExpiryDecoder` | struct | `Sources/Service.swift` | internal | 1 | 回放侧读不回旧格式 |
EOF

OUT=.trustee/L4/VERIFY/review-input.md
run() {
  PYTHONPATH="$ROOT/scripts:$ROOT/scripts/L0:$ROOT/scripts/L1:$ROOT/scripts/L2:$ROOT/scripts/L3:$ROOT/scripts/L4:$ROOT/scripts/AS-IS:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta" \
  python3 -c "import loopctl; loopctl.write_review_input({'implement_base': '$BASE'})" >/dev/null
  cat "$OUT"
}

fail=0
out=$(run)
echo "$out" | grep -q "已有同名实现" || { echo "[FAIL] 重复实现没被报出"; fail=1; }
echo "$out" | grep -q "ExpiryDecoder" || { echo "[FAIL] 重复的符号名没进表"; fail=1; }

echo 'final class CalendarStore {}' > Sources/Other.swift
out=$(run)
echo "$out" | grep -q "CalendarStore" || { echo "[FAIL] 第二份持有者没被报出"; fail=1; }

rm -f Sources/Other.swift
python3 - <<'PY'
from pathlib import Path
p = Path(".trustee/L2/DESIGN/workorders.md")
t = p.read_text()
t = t.split("### 新增符号（对外形态）")[0] + "### 新增符号（对外形态）\n\n- 无新增符号：复用 ExpiryDecoder\n"
p.write_text(t)
PY
out=$(run)
echo "$out" | grep -q "已有同名实现" && { echo "[FAIL] 干净时仍报了重复"; fail=1; }

[ "$fail" = 0 ] && echo "[OK] 重复实现被报出 / 第二份持有被报出 / 干净时不误报"
exit "$fail"

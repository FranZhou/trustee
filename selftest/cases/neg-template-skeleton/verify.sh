#!/bin/sh
# 官方模板整份照抄必须被拒：模板首行承诺「占位符未填时门禁会失败」。
# 不复制夹具，直接读 assets/——于是「模板与门禁是否一致」本身被测：
# 哪天模板和检查一起漂回「原样提交也能过」，这条用例立刻红。
# 反向也要成立：代码块里的花括号是示例，不能把填好的文档判成骨架。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
fail=0

# 不用 $(run ...)：命令替换会开子 shell，exit code 带不回来。
run() {
    if (cd "$d" && python3 "$ROOT/scripts/DESIGN/check_units.py" "$1") > "$d/out.txt" 2>&1; then
        rc=0
    else
        rc=$?
    fi
    out=$(cat "$d/out.txt")
}

for pair in "DESIGN/workorders.template.md:workorders.md" "DESIGN/gwt.template.md:gwt.md"; do
    src=${pair%%:*}; dst=${pair##*:}
    cp "$ROOT/assets/$src" "$d/$dst"
    run "$dst"
    if [ "$rc" != 1 ]; then
        echo "[FAIL] $src 原样提交却没被拒（exit=$rc）— 模板说「占位符未填时门禁会失败」，实际没失败"
        fail=1
    elif ! echo "$out" | grep -q "占位符"; then
        echo "[FAIL] $src 被拒的理由不是占位符：$out"
        fail=1
    fi
done

# 填好的文档 + 代码块里的花括号：必须放行
cp "$ROOT/selftest/cases/golden/.trustee/DESIGN/workorders.md" "$d/filled.md"
cat >> "$d/filled.md" <<'EOF'

### 示例（代码块里的花括号不是占位符）

```swift
let payload = [11: 22]
```
EOF
run filled.md
if [ "$rc" != 0 ]; then
    echo "[FAIL] 代码块里的花括号把填好的文档判成了骨架：$out"
    fail=1
fi

[ "$fail" = 0 ] && echo "[OK] 照抄模板被拒（两份） / 代码块不误伤"
exit "$fail"

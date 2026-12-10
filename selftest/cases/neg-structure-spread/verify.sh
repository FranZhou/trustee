#!/bin/sh
# 结构盲区：审查者拿到的只有 diff 与本轮契约。「两个类都在管队列」在 diff 里
# 只是两行 `= DispatchQueue(...)`，在结构上却是同一件事有了两个持有者——
# 只看 diff 读不出这件事，因为连「一共有几个持有者」这个分母都不在视野里。
# 钉住两件事：两个文件各有一份并发原语 → 必须进审查输入；只有一处 → 不许出现。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
mkdir work && cd work
git init -q .
git config user.email t@t && git config user.name t
mkdir -p Sources .trustee/L2/DESIGN
printf 'final class A {}\n' > Sources/A.swift
git add -A && git commit -qm base
BASE=$(git rev-parse HEAD)

cat > .trustee/L2/DESIGN/workorders.md <<'EOF'
# WORK ORDERS

## DS-01 — 存储层

### 片内结构

- 归属与触达：串行队列由 `A` 唯一持有
- 不在这一层做：不做业务判断
- 函数与错误：每函数 40 行，错误以回调返回
- 依赖方向：单向

### 新增符号（对外形态）

| 符号 | 形态 | 文件 | 可见性 | 调用方数 | 不做的话谁会疼 |
|---|---|---|---|---|---|
| `B` | class | `Sources/B.swift` | internal | 1 | 没有入口 |
EOF

cat > Sources/B.swift <<'EOF'
final class B {
    private let queue = DispatchQueue(label: "b")
    func run() { queue.sync {} }
}
EOF
cat > Sources/C.swift <<'EOF'
final class C {
    private let queue = DispatchQueue(label: "c")
    func run() { queue.sync {} }
}
EOF

export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/L0:$ROOT/scripts/L1:$ROOT/scripts/L2:$ROOT/scripts/L3:$ROOT/scripts/L4:$ROOT/scripts/AS-IS:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"
python3 -c "import loopctl; loopctl.write_review_input({'implement_base': '$BASE'})" >/dev/null
OUT=.trustee/L4/VERIFY/review-input.md

fail=0
grep -q "结构原语分散" "$OUT" || { echo "[FAIL] 没有结构原语一节"; fail=1; }
grep -q "并发控制" "$OUT" || { echo "[FAIL] 没认出并发控制"; fail=1; }
grep -q "同一件事散在 2 个文件" "$OUT" || { echo "[FAIL] 没报出分散在两个文件"; fail=1; }

rm -f Sources/C.swift
python3 -c "import loopctl; loopctl.write_review_input({'implement_base': '$BASE'})" >/dev/null
grep -q "结构原语分散" "$OUT" && { echo "[FAIL] 只有一处时仍报分散（纯噪音）"; fail=1; }

[ "$fail" = 0 ] && echo "[OK] 分散被列出 / 关注点认得出 / 单处不误报"
exit "$fail"

#!/bin/sh
# 设计声明 vs 实际改动：三个场景都要成立，缺一个这套对账就是形同虚设。
#   1) 改了设计没声明的源码文件 → 必须报出来（设计漏判）；
#   2) 声明了但没动 → 必须提示（计划变了要改设计，不能只改代码）；
#   3) 两边对得上 → 必须一声不吭（误报会训练人加 --note 绕过）；
#   4) 设计单元只改测试（补防复发测试，calcure #178 就是这种交付）→ 不得提示「本轮没动」。
# 用真实 git 仓库，不 mock：这条判据的全部依据就是 git 现算的 diff。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
git init -q .
git config user.email t@t && git config user.name t
mkdir -p Sources

mkdir -p .trustee/DESIGN
cat > .trustee/DESIGN/workorders.md <<'EOF'
# WORK ORDERS — 对账测试

## DS-01 — 埋点上报

- parent：RS-01
- 关系：[解释]
- 目标：上报
- 规模：80
- 依赖：无
- 可并行：是

### 改动边界

- 会改的模块：Sources/Tracker.swift
- 明确不能动的模块：无

### 接口契约

- 数据结构：Event
- 方法签名 / API：`report(_:)`
- 模块依赖变化：无

### 新增符号（对外形态）

| 符号 | 形态 | 文件 | 可见性 | 调用方数 | 不做的代价 |
|---|---|---|---|---|---|
| `Reporter` | protocol | `Sources/Reporter.swift` | internal | 1 | 回放侧要按同一份序列化读回字段，两处各写一份必然分叉 |

### 既有符号（本片改动）

| 符号 | 动作 | 文件 | 调用方数 | 为什么改 |
|---|---|---|---|---|
| `Tracker.start()` | 改签名 | `Sources/Tracker.swift` | 3 | 录制要带 sessionId 才能和回放对齐，旧签名拿不到这个值 |

### 状态流转

空闲 → 录制。

### 异常与恢复

- 失败路径：丢弃
- 超时 / 重试：无
- 回滚 / 补偿：无

### 验收契约指针

- 对应 GWT：AC-01a
EOF

echo a > Sources/Tracker.swift
echo b > Sources/Reporter.swift
git add -A && git commit -qm base
BASE=$(git rev-parse HEAD)

probe() {
  PYTHONPATH="$ROOT/scripts:$ROOT/scripts/L0:$ROOT/scripts/L1:$ROOT/scripts/L2:$ROOT/scripts/L3:$ROOT/scripts/L4:$ROOT/scripts/AS-IS:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta" \
  python3 -c "import loopctl,sys; print(loopctl.check_design_scope({'policy': {'implement_base': sys.argv[1]}}))" "$BASE"
}

fail=0

echo changed >> Sources/Tracker.swift
echo new > Sources/LegacyAdapter.swift
out=$(probe)
echo "$out" | grep -q "设计没声明的源码文件" || { echo "[FAIL] 夹带没被报出来：$out"; fail=1; }

git checkout -q -- Sources && rm -f Sources/LegacyAdapter.swift
echo changed >> Sources/Tracker.swift
out=$(probe)
echo "$out" | grep -q "本轮没动" || { echo "[FAIL] 未动未被提示：$out"; fail=1; }

echo x >> Sources/Reporter.swift
out=$(probe)
[ "$out" = "([], [])" ] || { echo "[FAIL] 对得上却报了问题：$out"; fail=1; }

# 4) 只改测试的设计单元：声明的就是测试文件，它也真改了 → 不该有「声明未动」提示
#    （DS-01 的两个源码文件照常在改动里，这样唯一的变量就是 DS-02 的测试文件）
git checkout -q -- Sources
echo changed >> Sources/Tracker.swift
echo changed >> Sources/Reporter.swift
cat >> .trustee/DESIGN/workorders.md <<'ORDERS'

## DS-02 — 防复发测试

- parent：RS-01
- 关系：补充
- 目标：锁住合并行为
- 规模：20
- 依赖：DS-01
- 可并行：是

### 改动边界

- 会改的模块：Tests/TrackerTests.swift
- 明确不能动的模块：无

### 接口契约

- 数据结构：无新增
- 方法签名 / API：无
- 模块依赖变化：无

### 新增符号（对外形态）

| 符号 | 形态 | 文件 | 可见性 | 调用方数 | 不做的代价 |
|---|---|---|---|---|---|
| `test_merge_lock` | func | `Tests/TrackerTests.swift` | internal | 0 | 合并行为被改坏时没有一条用例会红 |

### 既有符号（本片改动）

| 符号 | 动作 | 文件 | 调用方数 | 为什么改 |
|---|---|---|---|---|

### 状态流转

无。

### 异常与恢复

- 失败路径：断言失败即红
- 超时 / 重试：无
- 回滚 / 补偿：无

### 验收契约指针

- 对应 GWT：AC-02a
ORDERS
mkdir -p Tests
echo t > Tests/TrackerTests.swift
out=$(probe)
echo "$out" | grep -q "本轮没动" && { echo "[FAIL] 只改测试的设计单元被判「声明未动」：$out"; fail=1; }
echo "$out" | grep -q "设计没声明的源码文件" && { echo "[FAIL] 测试文件被当成夹带源码：$out"; fail=1; }

[ "$fail" = 0 ] && echo "[OK] 夹带被拦 / 声明未动被提示 / 对得上放行 / 只改测试不误报"
exit "$fail"

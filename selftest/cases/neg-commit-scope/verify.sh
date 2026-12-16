#!/bin/sh
# 提交阶段的检查：diff 只证明工作区改过什么，git add 之后才决定哪些行进历史。
# 现场是五轮纠正才把 .trustee/、runs/、.gitignore 与非需求文件从提交里摘出去。
# 钉住四件事：
#   1) .trustee/ 下的产物进了暂存区 → 必须拦
#   2) 被 .gitignore 命中却仍被 add 的文件 → 必须拦（那是 -f 强加的）
#   3) 设计没申报的文件 → 必须拦（申报一行就够）
#   4) 申报过的文件 → 必须放行（不许把正常提交当夹带）
#   5) 已推送历史被改写（amend 已推送提交）→ 必须拦，除非用户写下红线
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
mkdir work
cd work
git init -q .
git config user.email t@t && git config user.name t
mkdir -p Sources .trustee/L0/CHARTER
printf 'class A {}\n' > Sources/A.swift
git add -A && git commit -qm base
mkdir -p .trustee/L2/DESIGN
cat > .trustee/L2/DESIGN/workorders.md <<'EOF'
# WORK ORDERS

## DS-01 — 一件小事

### 片内结构

- 归属与触达：状态归 `A` 唯一持有
- 不在这一层做：不做别的事
- 函数与错误：每函数 40 行
- 依赖方向：单向

### 改动边界

- 会改的模块：Sources/A.swift

### 新增符号（对外形态）

| 符号 | 形态 | 文件 | 可见性 | 调用方数 | 不做的话谁会疼 |
|---|---|---|---|---|---|
| `B` | class | `Sources/B.swift` | internal | 1 | 没人调 |

## DS-02 — 第二片（每个 DS 都有自己的一节改动边界）

### 改动边界

- 会改的模块：docs/notes.md

### 测试分层

- 单元测试：`tests/BTest.swift` 验证 B 的行为
EOF

export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/L0:$ROOT/scripts/L1:$ROOT/scripts/L2:$ROOT/scripts/L3:$ROOT/scripts/L4:$ROOT/scripts/AS-IS:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"
q() {
  python3 -c "
import loopctl
r, n = loopctl.check_commit_scope()
print('|'.join(r + n))
"
}

fail=0
git reset -q
printf 'artifact\n' > .trustee/L0/CHARTER/charter.md
git add .trustee/L0/CHARTER/charter.md
out=$(q)
echo "$out" | grep -q "\.trustee/ 下的产物" || { echo "[FAIL] 产物进暂存区没被拦：$out"; fail=1; }
git reset -q

printf 'runs/\n' > .gitignore
mkdir -p runs && printf 'log\n' > runs/x.log
git add -f runs/x.log
out=$(q)
echo "$out" | grep -q "被 .gitignore 命中" || { echo "[FAIL] 强加被忽略文件没被拦：$out"; fail=1; }
git reset -q

printf 'notes\n' > Sources/random.swift
git add Sources/random.swift
out=$(q)
echo "$out" | grep -q "设计里没申报" || { echo "[FAIL] 未申报文件没被拦：$out"; fail=1; }
git reset -q

git add Sources/A.swift Sources/B.swift 2>/dev/null || { printf 'class B {}\n' > Sources/B.swift; git add Sources/A.swift Sources/B.swift; }
out=$(q)
[ -z "$out" ] || { echo "[FAIL] 申报过的提交被误拦：$out"; fail=1; }
git reset -q

# 多 DS：第二片的改动边界与测试分层里申报的文件也要放行（只扫第一处改动边界会误拦）
mkdir -p docs tests && printf 'notes\n' > docs/notes.md && printf 'test\n' > tests/BTest.swift
git add docs/notes.md tests/BTest.swift
out=$(q)
[ -z "$out" ] || { echo "[FAIL] 第二片改动边界/测试分层申报的文件被误拦：$out"; fail=1; }
git reset -q

# 已推送历史被改写：先真的推到一个远端，再把那个已推送的提交 amend 掉
git init -q --bare ../remote.git
git remote add origin ../remote.git
git push -q -u origin HEAD:main
git commit -q --amend -m "base rewritten"
python3 -c "
import loopctl
print(loopctl.git_history_rewrite())
" | grep -q "origin/main" || { echo "[FAIL] 改写已推送历史没被检出"; fail=1; }
python3 -c "
import loopctl
state = {'rules': [{'scope': 'git', 'text': '允许改写'}]}
print(loopctl.git_redline_allowed(state))
" | grep -q True || { echo "[FAIL] 写下红线后仍不放行"; fail=1; }

[ "$fail" = 0 ] && echo "[OK] 产物拦截 / 强加忽略拦截 / 未申报拦截 / 已申报与多片申报放行 / 改写历史检出"
exit "$fail"

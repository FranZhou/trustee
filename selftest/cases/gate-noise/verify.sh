#!/bin/sh
# 判据过窄造成的误报：误报比漏报更贵——它训练人绕过门禁，而一个总被绕过的门禁等于没有。
# 这里钉住 calcure 实战里踩到的五处，每一处都曾让「完全正确的产物」被判失败：
#   1) 触发面按类名写（模板示例就是「空/边界/重复」），词表里却没有类名本身
#   2) 「可用」既可能是弱断言，也可能是「可用宽度」这种正常量词
#   3) 符号表里带行号（`x.py:456`）被当成文件路径比对 → 同时误报「改了没声明」与「声明了没动」
#   4) feature 命名的测试（test_ics_event_description 覆盖 data.py）按名字永远对不上
#   5) 点号符号（`Class.method`）按字面量 grep 恒为 0
# 另钉两处口径：暂存区为空时不能虚报查过；技能装进项目不算这一轮改动。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
mkdir work
cd work
git init -q .
git config user.email t@t && git config user.name t
mkdir -p src/pkg tests .trustee/L2/DESIGN
printf 'def run():\n    return 1\n' > src/pkg/mod.py
printf 'from pkg.mod import run\n\n\ndef test_runs():\n    assert run() == 1\n' \
  > tests/test_weird_feature_name.py
git add -A && git commit -qm base

cat > .trustee/L2/DESIGN/workorders.md <<'EOF'
# WORK ORDERS

## DS-01 — 一件小事

### 片内结构

- 归属与触达：状态归 `Runner` 唯一持有
- 不在这一层做：不做别的事
- 函数与错误：每函数 40 行
- 依赖方向：单向

### 改动边界

- 会改的模块：src/pkg/mod.py

### 既有符号

| 符号 | 动作 | 文件 | 调用方数 | 为什么改 |
|---|---|---|---|---|
| `Runner.run` | 改职责 | `src/pkg/mod.py:12` | 1 | 需要新行为 |
EOF

export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/L0:$ROOT/scripts/L1:$ROOT/scripts/L2:$ROOT/scripts/L3:$ROOT/scripts/L4:$ROOT/scripts/AS-IS:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"

fail=0
chk() {  # chk "<描述>" <期望> <实际>
  [ "$2" = "$3" ] || { echo "[FAIL] $1：期望 $2，实际 $3"; fail=1; }
}

# 1) 触发面：类名当标签写要认，「空白字符」这种词里的空不算
chk "触发面按类名写「空：」应认" True "$(python3 -c "
import check_spec
print(check_spec.trigger_hit('空', '空：描述缺失'))")"
chk "触发面「空白字符」不该算空值面" False "$(python3 -c "
import check_spec
print(check_spec.trigger_hit('空', '空白字符要剔除'))")"

# 2) 弱断言：「可用宽度」是量词，「可用。」才是断言
chk "「超出可用宽度」不该判弱断言" "" "$(python3 -c "
import check_spec
print(check_spec.weak_assert_in('- AC：超出可用宽度时报错'))")"
chk "「验收：可用。」该判弱断言" "可用" "$(python3 -c "
import check_spec
print(check_spec.weak_assert_in('- AC：功能可用。'))")"
chk "「不可用」是另一个词，不该判弱断言" "" "$(python3 -c "
import check_spec
print(check_spec.weak_assert_in('- AC：配置错误时不可用，then 保留旧列表'))")"

# 2b) 全量测试命令不按长度卡：`npm test` 合法，「跑测试」/占位符才拒
chk "短命令 npm test 应认" True "$(python3 -c "
import check_reality
print(check_reality.command_like('npm test'))")"
chk "泛词「跑测试」应拒" False "$(python3 -c "
import check_reality
print(check_reality.command_like('跑测试'))")"
chk "占位符应拒" False "$(python3 -c "
import check_reality
print(check_reality.command_like('{测试命令}'))")"

# 3) 符号表带行号：比对的单位是文件
chk "符号表的文件列带行号应剥掉" "src/pkg/mod.py" "$(python3 -c "
import loopctl
print(','.join(sorted(loopctl.design_declared_files())))")"

# 4) feature 命名的测试也要算覆盖
chk "feature 命名的测试应算覆盖" True "$(python3 -c "
import loopctl
tracked = [f for f in loopctl._git(['ls-files']).splitlines() if f.strip()]
tests = {t for t in tracked if loopctl.TEST_PATH_RE.search(t)}
print(loopctl._has_test('src/pkg/mod.py', [t.split('/')[-1][:-3] for t in tests], tests))")"

# 5) 暂存区为空：放行但不能虚报查过
out=$(python3 -c "
import loopctl
printf_ = 0
p, n = loopctl.check_commit_scope({})
print('PROBLEMS=%d NOTES=%d' % (len(p), len(n)))
print('|'.join(n))")
echo "$out" | grep -q "PROBLEMS=0" || { echo "[FAIL] 空暂存区不该拦：$out"; fail=1; }
echo "$out" | grep -q "暂存区为空" || { echo "[FAIL] 空暂存区没提示「此刻没有可核对象」：$out"; fail=1; }

# 6) 技能装进项目不算这一轮改动
printf 'def run():\n    return 2\n' > src/pkg/mod.py
mkdir -p .workbuddy/skills/trustee/scripts
printf 'x\n' > .workbuddy/skills/trustee/scripts/loopctl.py
chk "技能家目录不该算进改动清单" "src/pkg/mod.py" "$(python3 -c "
import loopctl
print(','.join(loopctl.changed_files('HEAD')))")"

# 7) 空暂存区 + 真有改动 → 同样要提示（真实现场：全程没 add，十几次门禁全绿）
out=$(python3 -c "
import loopctl
p, n = loopctl.check_commit_scope({})
print('|'.join(n))")
echo "$out" | grep -q "暂存区为空" || { echo "[FAIL] 有改动却没提示暂存区为空：$out"; fail=1; }

# 8) 点号符号：字面量 grep 恒 0，要退到末段成员名并写明口径
python3 -c "
import loopctl
loopctl.write_review_input({'implement_base': 'HEAD'})" >/dev/null
ri=.trustee/L4/VERIFY/review-input.md
grep -q '| `Runner.run` | 1 | 2 | run |' "$ri" \
  || { echo "[FAIL] 点号符号没有退到成员名计数：$(grep 'Runner.run' "$ri")"; fail=1; }

[ "$fail" = 0 ] && echo "[OK] 触发面类名 / 可用宽度 / 符号行号 / feature 测试 / 点号符号 / 暂存区空集 / 技能家目录"
exit "$fail"

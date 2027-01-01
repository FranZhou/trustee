# 测试改动里「新增 skip/only/xfail 标记」的提示只看代码里的真实标记：
# 注释里提到 XCTSkip / xfail 等词（解释为什么不用跳过）不能算成新增跳过标记，
# 否则审查输入会满屏误报，人开始习惯忽略这一栏。真实加的跳过标记仍要报出来。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
mkdir -p tests
cat > tests/test_x.py <<'EOF'
def test_a():
    assert True
EOF
git init -q
git config user.email t@t
git config user.name t
git add -A
git commit -qm base
BASE=$(git rev-parse HEAD)

PYTHONPATH="$ROOT/scripts:$ROOT/scripts/control" BASE="$BASE" python3 - <<'PY'
import os
import sys
import loopctl

fail = 0

def say(msg):
    global fail
    print(f"[FAIL] {msg}")
    fail = 1

# 1) 行级判定：注释里提到不算，代码里的才算
cases = [
    ("    # 不要用 XCTSkip 绕过验收", False),
    ("    // XCTSkip 只是说明用词", False),
    ("    /* 这里不写 xfail */", False),
    ("    try XCTSkip(\"not ready\")", True),
    ("@unittest.skip(\"later\")", True),
]
for line, want in cases:
    got = loopctl._has_skip_mark(line)
    if got != want:
        say(f"_has_skip_mark({line!r}) 应为 {want}，实得 {got}")

# 2) test_changes：只在测试里加注释提到 XCTSkip → 不应报新增跳过标记
from pathlib import Path
p = Path("tests/test_x.py")
p.write_text("def test_a():\n    # XCTSkip 只是注释里提到，不算新增跳过标记\n    assert True\n",
             encoding="utf-8")
rows = loopctl.test_changes(os.environ["BASE"], ["tests/test_x.py"])
flags = rows[0]["flags"] if rows else ["<无行>"]
if any("skip/only/xfail" in f for f in flags):
    say(f"注释里的 XCTSkip 被误报为新增跳过标记：{flags}")

# 3) 真的加了跳过标记 → 仍要报出来
p.write_text("def test_a():\n    # XCTSkip 只是注释里提到，不算新增跳过标记\n"
             "    throw XCTSkip('manual')\n    assert True\n", encoding="utf-8")
rows = loopctl.test_changes(os.environ["BASE"], ["tests/test_x.py"])
flags = rows[0]["flags"] if rows else ["<无行>"]
if not any("skip/only/xfail" in f for f in flags):
    say(f"真实新增的 XCTSkip 未被报出：{flags}")
elif "1 处" not in " ".join(flags):
    say(f"新增跳过标记计数不对：{flags}")

if fail == 0:
    print("[OK] 注释里提到 skip 不算新增跳过标记，代码里真加仍按 1 处报出")
sys.exit(fail)
PY

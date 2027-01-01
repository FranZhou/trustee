# 证据钩子点名的带路径文件：要么仓库里已有（复用既有测试/文件），要么在 workorders.md
# 某个设计单元的『会改的模块』里申报过（设计期还没创建的新文件）。拼错文件名、漏申报
# 会让实现期没人认领测试文件一路漏到 VERIFY 才暴露——设计出口就要拦住，续行里的路径也扫描。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cp -R "$(dirname "$0")/." "$d/"
cd "$d"
fail=0
say() { echo "[FAIL] $*"; fail=1; }
check() { python3 "$ROOT/scripts/DESIGN/check_units.py" .trustee/DESIGN/gwt.md .trustee/SPEC/traceability.md; }

# 0) 基线（钩子是裸用例名，不涉及路径）：应放行
out=$(check 2>&1) && rc=0 || rc=$?
[ "$rc" = 0 ] || say "基线 gwt 应通过，实得 exit=$rc：$out"

# 1) 钩子指向带路径的文件，仓库里不存在且没申报 → 拦
python3 - <<'PY'
from pathlib import Path
p = Path(".trustee/DESIGN/gwt.md")
t = p.read_text(encoding="utf-8")
old = "- 证据钩子：`test_merge_touching`"
if old not in t:
    raise SystemExit("夹具缺 AC-01a 证据钩子行")
p.write_text(t.replace(old, "- 证据钩子：`tests/test_merge.py::test_merge_touching`", 1),
             encoding="utf-8")
PY
out=$(check 2>&1) && rc=0 || rc=$?
[ "$rc" = 1 ] || say "钩子指向未申报的新文件应被拦，实得 exit=$rc：$out"
echo "$out" | grep -Fq "AC-01a 的证据钩子指向 tests/test_merge.py" || say "诊断没点名 AC 与文件：$out"
echo "$out" | grep -Fq "会改的模块" || say "诊断没指出应去会改的模块申报：$out"

# 2) 文件已在仓库里 → 放行（复用既有测试文件不用申报）
mkdir -p tests && : > tests/test_merge.py
out=$(check 2>&1) && rc=0 || rc=$?
[ "$rc" = 0 ] || say "钩子指向仓库已有文件应放行，实得 exit=$rc：$out"

# 3) 文件尚不存在，但已在 workorders 的『会改的模块』里申报 → 放行
rm -f tests/test_merge.py
sed 's#src/intervals/core.py（新增合并函数，复用已有 Interval）#&；tests/test_merge.py（新增用例）#' \
  .trustee/DESIGN/workorders.md > workorders.tmp
mv workorders.tmp .trustee/DESIGN/workorders.md
out=$(check 2>&1) && rc=0 || rc=$?
[ "$rc" = 0 ] || say "钩子指向已申报的会改模块应放行，实得 exit=$rc：$out"

# 4) 证据钩子字段的续行里点名的未申报路径同样要拦（不能只看第一行）
python3 - <<'PY'
from pathlib import Path
p = Path(".trustee/DESIGN/gwt.md")
t = p.read_text(encoding="utf-8")
old = "- 证据钩子：`tests/test_merge.py::test_merge_touching`"
new = old + "\n  说明：辅以 tests/test_missing.py::helper"
if old not in t:
    raise SystemExit("夹具缺 AC-01a 的证据钩子行")
p.write_text(t.replace(old, new, 1), encoding="utf-8")
PY
out=$(check 2>&1) && rc=0 || rc=$?
[ "$rc" = 1 ] || say "续行里点名的未申报路径应被拦，实得 exit=$rc：$out"
echo "$out" | grep -Fq "AC-01a 的证据钩子指向 tests/test_missing.py" || say "续行路径没被识别：$out"

[ "$fail" = 0 ] && echo "[OK] 证据钩子文件路径须存在或在会改模块申报，续行同样扫描"
exit "$fail"

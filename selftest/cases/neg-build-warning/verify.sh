#!/bin/sh
# 构建门禁不能只看退出码：编译器告警是未来的 error（Swift 6 的并发告警、
# .NET 的 CS/NU、Java 的 unchecked），exit 0 也可能满屏 warning。
# 钉住四种判定：
#   1) 无基线 + 告警落在本轮改动文件上 → 必须拦（那一定是这一轮带进来的）
#   2) 有基线 + 与基线相同 → 必须放行（存量债务不是这一轮的事）
#   3) 有基线 + 多出一条 → 必须拦，并说出多的是哪条
#   4) 日志干净 → 不许误报
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
mkdir -p .trustee/L4/VERIFY .trustee/AS-IS/SURVEY

cat > .trustee/L4/VERIFY/build.txt <<'EOF'
Sources/A.swift:12:5: warning: passing 'X' risks causing data races; this is an error in Swift 6
Sources/B.swift:3:1: warning: 'foo' is deprecated
Sources/C.swift:9:2: warning: unused variable 'tmp'
Build succeeded with 3 warnings
** BUILD SUCCEEDED **
EOF
cat > .trustee/L4/VERIFY/build.txt.meta.json <<'EOF'
{"tool":"runtests.py","slot":"build","exit":0,"warnings":3}
EOF
cat > .trustee/L4/VERIFY/evidence.md <<'EOF'
## 必要检查

- [x] build：PASS（sh build.sh）
EOF

export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/L0:$ROOT/scripts/L1:$ROOT/scripts/L2:$ROOT/scripts/L3:$ROOT/scripts/L4:$ROOT/scripts/AS-IS:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"
run() {
  python3 -c "
import sys, check_evidence as c
from pathlib import Path
secs = c.parse_sections(Path('.trustee/L4/VERIFY/evidence.md').read_text())
ch = Path('changed.txt') if Path('changed.txt').exists() else None
print('|'.join(c.check_build_warnings(secs, Path('.trustee/L4/VERIFY'), Path('.'), ch)))
"
}

fail=0
printf 'Sources/C.swift\n' > changed.txt
out=$(run)
echo "$out" | grep -q "本轮改动文件上出现 1 条编译告警" || { echo "[FAIL] 改动文件上的告警没被拦：$out"; fail=1; }

cp .trustee/L4/VERIFY/build.txt .trustee/AS-IS/SURVEY/build-baseline.txt
out=$(run)
[ -z "$out" ] || { echo "[FAIL] 与基线相同时误报：$out"; fail=1; }

grep -v deprecated .trustee/L4/VERIFY/build.txt > .trustee/AS-IS/SURVEY/build-baseline.txt
out=$(run)
echo "$out" | grep -q "相对基线新增 1 条告警" || { echo "[FAIL] 相对基线的新增没被拦：$out"; fail=1; }
echo "$out" | grep -q "deprecated" || { echo "[FAIL] 没说出多的是哪一条：$out"; fail=1; }

rm -f .trustee/AS-IS/SURVEY/build-baseline.txt
printf 'Build succeeded.\n** BUILD SUCCEEDED **\n' > .trustee/L4/VERIFY/build.txt
out=$(run)
[ -z "$out" ] || { echo "[FAIL] 干净日志被误判：$out"; fail=1; }

[ "$fail" = 0 ] && echo "[OK] 改动文件上的告警拦截 / 基线相同放行 / 新增拦截并指认 / 干净时不误报"
exit "$fail"

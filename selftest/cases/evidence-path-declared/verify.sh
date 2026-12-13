#!/bin/sh
# 证据路径写了就得找得到。实测现场：契约写 `docs/evidence/pty-snapshot.txt`，
# 实际存到了 `.trustee/L4/VERIFY/`，审查者按图索骥找不到——「证据在此」只是一句承诺。
# 只查带目录的日志/二进制后缀：`.md` 与源码后缀是引用，不是证据，查了只会变噪音。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
mkdir -p .trustee/L3/DESIGN .trustee/L4/VERIFY docs/evidence
printf 'snapshot\n' > .trustee/L4/VERIFY/real.txt
cat > .trustee/L3/DESIGN/gwt.md <<'EOF'
# GWT

## AC-01 — 日视图显示描述

- 起始状态：单一起点
- Given 有一条带描述的事件
- When 切到日视图
- Then 事件下方多一行描述
- 证据：auto（见 .trustee/L4/VERIFY/real.txt）、review（见 docs/evidence/missing-shot.txt）
- 参考：docs/spec-reference.md 与 src/a.py 只是引用，不是证据路径
EOF

export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/L0:$ROOT/scripts/L1:$ROOT/scripts/L2:$ROOT/scripts/L3:$ROOT/scripts/L4:$ROOT/scripts/AS-IS:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"
fail=0
out=$(python3 -c "
import check_evidence
from pathlib import Path
print('|'.join(check_evidence.check_declared_evidence_paths([Path('.')])))")

echo "$out" | grep -q "docs/evidence/missing-shot.txt" \
  || { echo "[FAIL] 契约里写丢的证据路径没被拦：$out"; fail=1; }
echo "$out" | grep -q "\.trustee/L4/VERIFY/real.txt" \
  && { echo "[FAIL] 存在的证据路径被误报：$out"; fail=1; }
echo "$out" | grep -q "docs/spec-reference.md\|src/a.py" \
  && { echo "[FAIL] 文档/源码引用被当成证据路径：$out"; fail=1; }

[ "$fail" = 0 ] && echo "[OK] 缺失证据拦截 / 存在证据放行 / 引用不误报"
exit "$fail"

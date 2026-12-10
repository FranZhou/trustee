#!/bin/sh
# 需求追加的传播：amend 只保证原文与追溯链更新，不保证仓库里其它文档跟着改。
# 现场是需求改了六次、amend 用了、change-log 也有，最后仍然是靠人说
# 「我们现在需要更新一下文档」——因为没有任何东西把「要确认哪些」列出来。
# 钉住三件事：amend 生成清单 / 待确认必须拦 / 处置后放行。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
mkdir -p .trustee/L1/SPEC .trustee/L2/DESIGN
printf '# spec\n' > .trustee/L1/SPEC/spec.md
printf '# wo\n' > .trustee/L2/DESIGN/workorders.md

export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/L0:$ROOT/scripts/L1:$ROOT/scripts/L2:$ROOT/scripts/L3:$ROOT/scripts/L4:$ROOT/scripts/AS-IS:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"
python3 "$ROOT/scripts/control/loopctl.py" init demo >/dev/null
python3 "$ROOT/scripts/control/loopctl.py" amend "退款要加审批门槛" --source stated >/dev/null
[ -f .trustee/L0/CHARTER/impact.md ] || { echo "[FAIL] amend 没生成影响清单"; exit 1; }

q() {
  python3 -c "
import check_backcheck as c
p = []
c.check_impact(p)
print('|'.join(p))
"
}

fail=0
q | grep -q "没有处置" || { echo "[FAIL] 待确认的工件没被拦"; fail=1; }

python3 - <<'PY'
from pathlib import Path
p = Path(".trustee/L0/CHARTER/impact.md")
t = p.read_text()
t = t.replace("| `spec.md` | 已存在 | 待确认 |", "| `spec.md` | 已存在 | 已更新：补了 RS-07 |")
t = t.replace("| `workorders.md` | 已存在 | 待确认 |",
              "| `workorders.md` | 已存在 | 无需同步：这次只动 L1，设计没变 |")
p.write_text(t)
PY
out=$(q)
[ -z "$out" ] || { echo "[FAIL] 处置后仍报：$out"; fail=1; }

[ "$fail" = 0 ] && echo "[OK] 清单生成 / 待确认拦截 / 处置后放行"
exit "$fail"

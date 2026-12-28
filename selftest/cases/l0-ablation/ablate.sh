#!/bin/sh
# 消融验证：一次移除一个检查，证明每个检查都是 load-bearing。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/crosscut${PYTHONPATH:+:$PYTHONPATH}"
cp "$ROOT/scripts/SPEC/check_l0.py" check_l0_ablated.py
python3 - <<'PY'
from pathlib import Path
p = Path("check_l0_ablated.py")
t = p.read_text(encoding="utf-8")
subs = [
 ('problems.extend(f"{rid} {p}" for p in anchor_problems)', 'pass  # ablated: anchor'),
 ('problems.append(f"{rid} 解释契约未裁决（evaluator 裁决须为 agreed/approved）")', 'pass  # ablated: contract'),
 ('problems.append(f"{rid} 无 L1 承接 — 链接 L0→L1 缺这一行")', 'pass  # ablated: coverage'),
 ('if len(c) - len(hit) > max(6, len(c) * 0.1):', 'if False:  # ablated: clause-ledger'),
]
for old, new in subs:
    assert old in t, old
    t = t.replace(old, new, 1)
p.write_text(t, encoding="utf-8")
PY
fail=0
for f in bad_anchor.md bad_contract.md bad_coverage.md bad_clause.md; do
  if python3 check_l0_ablated.py "$f" --source docs/requirements/scheduling.md >/dev/null 2>&1; then
    echo "[ABLATION] $f 通过（该检查已移除）"
  else
    echo "[ABLATION FAILED] $f 仍被拦住"
    fail=1
  fi
done
exit $fail

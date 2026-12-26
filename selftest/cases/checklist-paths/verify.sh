#!/bin/sh
# 3.0 用槽位表统一回答「这份东西写在哪、谁该读什么、哪一层补什么」：
#   1) 落点从槽位表换算（paths.display/target），不是手抄目录名；
#   2) 证据包落在 VERIFY 目录——IMPLEMENT 阶段不靠猜别处路径；
#   3) traceability 的 RS / DS+AC / EV 三节分属 SPEC / DESIGN / VERIFY；
#   4) 审查/回看角色禁读实现推理，输入只给落盘产物。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/L0:$ROOT/scripts/L1:$ROOT/scripts/L2:$ROOT/scripts/L3:$ROOT/scripts/L4:$ROOT/scripts/AS-IS:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"
fail=0

# 1) 路径换算走槽位表
got=$(python3 -c "
import paths, pathlib
print(paths.display('evidence.md', pathlib.Path('.')))")
echo "$got" | grep -q "\.trustee/VERIFY/evidence.md" \
  || { echo "[FAIL] 证据包落点没换算对：$got"; fail=1; }

# 2) IMPLEMENT 阶段也能从槽位归属知道证据包该落在哪：stage_for + target
python3 -c "
import paths, pathlib, sys
r = pathlib.Path('.')
assert paths.stage_for('evidence.md') == 'VERIFY'
assert paths.target('evidence.md', r).as_posix() == '.trustee/VERIFY/evidence.md'
assert paths.stage_for('IMPLEMENT-DS-01.md') == 'IMPLEMENT'
" || { echo "[FAIL] 证据包槽位归属/落点不对"; fail=1; }

# 3) traceability 共享账本三节分属三个阶段，逐层补
python3 -c "
import loopctl
m = loopctl.LEDGER_STAGE_OF
assert m.get('RS') == 'SPEC' and m.get('DS+AC') == 'DESIGN' and m.get('EV') == 'VERIFY', m
assert loopctl.paths.slot_def('traceability.md').get('shared_ledger') is True
for st, sid in (('SPEC', 'traceability.md'), ('DESIGN', 'workorders.md'), ('VERIFY', 'evidence.md')):
    pass
assert 'traceability.md' in loopctl.paths.slot_def('workorders.md')['inputs']
assert 'traceability.md' in loopctl.paths.slot_def('backcheck.md')['inputs']
" || { echo "[FAIL] traceability 逐层补的槽位输入不对"; fail=1; }

# 4) 审查与回看换上下文：禁读实现推理，输入不含 evidence 等自评结论
python3 -c "
import loopctl
rev = loopctl.TASK_SPECS['reviewer']
bc = loopctl.TASK_SPECS['backchecker']
assert '实现者推理' in rev['forbidden'], rev['forbidden']
assert '实现推理' in bc['forbidden'] or '实现者推理' in bc['forbidden'], bc['forbidden']
assert 'evidence.md' not in rev['inputs']
assert 'evidence.md' not in bc['inputs']
" || { echo "[FAIL] 审查/回看没要求换上下文（禁读实现推理、不读证据自评）"; fail=1; }

[ "$fail" = 0 ] && echo "[OK] 证据落点换算 / 实现期点名 / traceability 逐层 / 审查换上下文"
exit "$fail"

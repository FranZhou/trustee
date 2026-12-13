#!/bin/sh
# 阶段清单必须说清「这份东西写在哪」和「哪些格子到后面才要」。
# 实测现场三处：证据包写在 IMPLEMENT 目录，落点却在 VERIFY 目录（跨阶段靠猜，
# 被拒后复制三份去凑）；traceability 的 DS/AC/EV 行到 VERIFY 才发现 0/12；
# 审查与回看由实现者自己在同一上下文里写，等于没审。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/L0:$ROOT/scripts/L1:$ROOT/scripts/L2:$ROOT/scripts/L3:$ROOT/scripts/L4:$ROOT/scripts/AS-IS:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"
fail=0

# 1) 路径占位符换成真实落点（不是手抄目录名）
got=$(python3 -c "
import loopctl
print(loopctl._fill_artifact_paths('证据包 → {path:evidence.md}'))")
echo "$got" | grep -q "\.trustee/L4/VERIFY/evidence.md" \
  || { echo "[FAIL] 证据包落点没换算对：$got"; fail=1; }

# 2) IMPLEMENT 清单必须点名这个落点
python3 -c "
import loopctl
print('\n'.join(loopctl.STAGE_CHECKLIST['IMPLEMENT']))" | grep -q "{path:evidence.md}" \
  || { echo "[FAIL] IMPLEMENT 清单没说证据包写在哪"; fail=1; }

# 3) SPEC 与 DESIGN 都要交代 traceability 逐层补（VERIFY 的 rollup 靠它）
python3 -c "
import loopctl
print('\n'.join(loopctl.STAGE_CHECKLIST['SPEC'] + loopctl.STAGE_CHECKLIST['DESIGN']))" \
  | grep -q "traceability" || { echo "[FAIL] SPEC/DESIGN 清单没提 traceability 逐层补"; fail=1; }

# 4) VERIFY 清单必须要求审查与回看换上下文
python3 -c "
import loopctl
print('\n'.join(loopctl.STAGE_CHECKLIST['VERIFY']))" | grep -q "没参与实现的上下文" \
  || { echo "[FAIL] VERIFY 清单没要求审查/回看换上下文"; fail=1; }

[ "$fail" = 0 ] && echo "[OK] 证据落点换算 / 实现期点名 / traceability 逐层 / 审查换上下文"
exit "$fail"

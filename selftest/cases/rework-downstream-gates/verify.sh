#!/bin/sh
# 返工作废的不只是「这一层」的放行，而是**它下游全部的放行**。
# 3.0 由槽位派生阶段：rework DESIGN 作废 DESIGN 及其下游槽位记录；
# 未重跑 DESIGN 前 stage 仍是 DESIGN（gate IMPLEMENT 被拒），
# 重跑 DESIGN 后 IMPLEMENT 旧放行已失效，必须重跑 IMPLEMENT 才推进到 VERIFY。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
LDIR=$(cd "$(dirname "$0")/../loopctl-flow" && pwd)
d=$(mktemp -d)
LOG=$(mktemp -d)
trap 'rm -rf "$d" "$LOG"' EXIT
cd "$d"
seed_handoffs() { python3 "$ROOT/scripts/dev/selftest.py" --seed-handoffs "$d" >/dev/null; }
cp -R "$LDIR"/. .
rm -f expect.json

export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/L0:$ROOT/scripts/L1:$ROOT/scripts/L2:$ROOT/scripts/L3:$ROOT/scripts/L4:$ROOT/scripts/AS-IS:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"
L="python3 $ROOT/scripts/control/loopctl.py"
fail=0
step() {  # step <期望退出码> <说明> <命令...>
  want=$1; why=$2; shift 2
  set +e
  "$@" > $LOG/out.log 2>&1
  got=$?
  set -e
  if [ "$got" != "$want" ]; then
    echo "[FAIL] ${why}：期望 exit ${want}，实得 ${got}"
    cat $LOG/out.log
    fail=1
  fi
}

step 0 "init"            $L init rework
seed_handoffs
step 0 "CHARTER 放行"     $L gate CHARTER pass
seed_handoffs
step 0 "SPEC 放行"        $L gate SPEC pass
seed_handoffs
step 0 "SURVEY 放行"      $L gate SURVEY pass --test-log .trustee/SURVEY/baseline_tests.txt
seed_handoffs
step 0 "DESIGN 放行"      $L gate DESIGN pass
seed_handoffs
step 0 "IMPLEMENT 放行"   $L gate IMPLEMENT pass --test-log .trustee/VERIFY/current_tests.txt

# 返工回设计层：DESIGN 与 IMPLEMENT 的放行都该作废
set +e
$L rework DESIGN --reason "验收契约漏了失败路径" > $LOG/rework.log 2>&1
rw=$?
set -e
[ "$rw" = 0 ] || { echo "[FAIL] 返工应成功，实得 exit=$rw"; cat $LOG/rework.log; fail=1; }
grep -q "返工到 DESIGN" $LOG/rework.log || { echo "[FAIL] 没报出返工目标：$(cat $LOG/rework.log)"; fail=1; }
grep -q "下游放行" $LOG/rework.log || { echo "[FAIL] 返工没说明作废了哪些下游放行：$(cat $LOG/rework.log)"; fail=1; }
grep -q "workorders.md" $LOG/rework.log || { echo "[FAIL] 作废清单里没有 DESIGN 槽位：$(cat $LOG/rework.log)"; fail=1; }
grep -q "IMPLEMENT-DS-01.md" $LOG/rework.log || { echo "[FAIL] 作废清单里没有 IMPLEMENT 逐单元槽位：$(cat $LOG/rework.log)"; fail=1; }

# 行为判据：没有重跑 DESIGN 就记 IMPLEMENT 必须被拒（当前阶段仍是 DESIGN）
set +e
$L gate IMPLEMENT pass --test-log .trustee/VERIFY/current_tests.txt > $LOG/skip.log 2>&1
sk=$?
set -e
if [ "$sk" = 0 ]; then
  echo "[FAIL] 返工后没重跑 DESIGN 就记了 IMPLEMENT 门禁"
  cat $LOG/skip.log
  fail=1
else
  grep -q "当前阶段是 DESIGN" $LOG/skip.log || { echo "[FAIL] 拦住了但理由不对：$(cat $LOG/skip.log)"; fail=1; }
fi

# 重跑 DESIGN 后，IMPLEMENT 的旧放行已作废：此时当前阶段是 IMPLEMENT，
# 直接记 VERIFY 必须被拒
seed_handoffs
step 0 "重跑 DESIGN"      $L gate DESIGN pass
set +e
$L gate VERIFY pass --run-checks > $LOG/skip2.log 2>&1
sk2=$?
set -e
if [ "$sk2" = 0 ]; then
  echo "[FAIL] 返工后没重跑 IMPLEMENT 门禁就进了 VERIFY —— 下游放行没有被作废"
  cat $LOG/skip2.log
  fail=1
else
  grep -q "当前阶段是 IMPLEMENT" $LOG/skip2.log || { echo "[FAIL] 拦住了但理由不对：$(cat $LOG/skip2.log)"; fail=1; }
fi

# 重跑 IMPLEMENT 后必须能继续走（作废不等于死锁）
seed_handoffs
step 0 "重跑 IMPLEMENT"   $L gate IMPLEMENT pass --test-log .trustee/VERIFY/current_tests.txt
out=$($L status)
printf '%s\n' "$out" | grep -q "stage   : VERIFY" || { echo "[FAIL] 重跑 IMPLEMENT 后没推进到 VERIFY：$out"; fail=1; }

[ "$fail" = 0 ] && echo "[OK] 返工作废下游放行 / 未重跑不得进下一层 / 重跑后可继续"
exit "$fail"

#!/bin/sh
# 返工作废的不只是「这一层」的放行，而是**它下游全部的放行**。
#
# 原先 `rework <目标>` 只 pop 掉目标层的 gates。于是有一条不需要任何伪造的捷径：
# 在 IMPLEMENT 记过 pass 之后 rework 到 DESIGN，改完重新过 DESIGN 门禁、`enter
# IMPLEMENT`——此时 IMPLEMENT 的旧 pass 还在，而它作为证据冻结的文件
# （changed.txt / evidence.md）在「重新实现」之前一个字节都没变，`gate_stale()`
# 因此判不出失效，`enter VERIFY` 直接放行。这不是"跳过了一道形式检查"，是让
# 下游那道门禁去为一个它从没见过的上游背书。
#
# 钉三件事：返工明确报出作废了哪些放行；作废后再 `enter` 必须被拒；重跑该层
# 门禁后能正常推进（作废不等于死锁）。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
LDIR=$(cd "$(dirname "$0")/../loopctl-flow" && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
seed_handoffs() { python3 "$ROOT/scripts/dev/selftest.py" --seed-handoffs "$d" >/dev/null; }
# 夹具借用 loopctl-flow 的那份最小工程（spec / 追溯矩阵 / 现状 / 契约 / 源码 / 两份
# 日志与来源戳）。复用它而不是另抄一份：两份会各自漂，而漂掉的正是「流程能不能
# 走到底」这件事——第一次只搬了 8 个文件，SPEC 门禁就因为缺 `docs/requirements/`
# 下的原文锚点而拦下，等于把「门禁会查原文」这件事又证了一遍。
cp -R "$LDIR"/. .
rm -f expect.json

export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/L0:$ROOT/scripts/L1:$ROOT/scripts/L2:$ROOT/scripts/L3:$ROOT/scripts/L4:$ROOT/scripts/AS-IS:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"
L="python3 $ROOT/scripts/control/loopctl.py"
fail=0
step() {  # step <期望退出码> <说明> <命令...>
  want=$1; why=$2; shift 2
  set +e
  "$@" > out.log 2>&1
  got=$?
  set -e
  if [ "$got" != "$want" ]; then
    # 变量一律加花括号：`$why：` 在非 UTF-8 locale 的 sh 里会把中文标点的首字节
    # 当成变量名的一部分吞掉（实测把「期望」前的全角冒号截成半个字节，输出变成
    # 非法 UTF-8，harness 解码直接崩），报错信息本身先坏掉就无人能理解。
    echo "[FAIL] ${why}：期望 exit ${want}，实得 ${got}"
    cat out.log
    fail=1
  fi
}

step 0 "init"            $L init rework
seed_handoffs
step 0 "CHARTER 放行"     $L gate CHARTER pass
step 0 "进 SPEC"          $L enter SPEC
seed_handoffs
step 0 "SPEC 放行"        $L gate SPEC pass --artifact spec.md
step 0 "进 SURVEY"        $L enter SURVEY
seed_handoffs
step 0 "SURVEY 放行"      $L gate SURVEY pass --artifact reality-audit.md --artifact survey-ledger.md --test-log baseline_tests.txt
step 0 "进 DESIGN"        $L enter DESIGN
seed_handoffs
step 0 "DESIGN 放行 1"    $L gate DESIGN pass --artifact workorders.md
seed_handoffs
step 0 "DESIGN 放行 2"    $L gate DESIGN pass --artifact gwt.md
step 0 "进 IMPLEMENT"     $L enter IMPLEMENT
seed_handoffs
step 0 "IMPLEMENT 放行"   $L gate IMPLEMENT pass --test-log current_tests.txt
step 0 "进 VERIFY"        $L enter VERIFY

# 返工回设计层：DESIGN 与 IMPLEMENT 的放行都该作废（VERIFY 还没记过 pass）
set +e
$L rework DESIGN --reason "验收契约漏了失败路径" > rework.log 2>&1
rw=$?
set -e
[ "$rw" = 0 ] || { echo "[FAIL] 返工应成功，实得 exit=$rw"; cat rework.log; fail=1; }
grep -q "返工到 DESIGN" rework.log || { echo "[FAIL] 没报出返工目标：$(cat rework.log)"; fail=1; }
grep -q "/ 作废" rework.log || true          # 措辞不锁定，下面按行为判
grep -q "下游放行" rework.log && {
  grep -q "DESIGN" rework.log || { echo "[FAIL] 作废清单里没有 DESIGN：$(cat rework.log)"; fail=1; }
  grep -q "IMPLEMENT" rework.log || { echo "[FAIL] 作废清单里没有 IMPLEMENT：$(cat rework.log)"; fail=1; }
} || { echo "[FAIL] 返工没说明作废了哪些下游放行：$(cat rework.log)"; fail=1; }

# 行为判据：重跑 DESIGN 门禁、重新进入 IMPLEMENT 之后，不得直接进 VERIFY
seed_handoffs
step 0 "重跑 DESIGN 1"    $L gate DESIGN pass --artifact workorders.md
seed_handoffs
step 0 "重跑 DESIGN 2"    $L gate DESIGN pass --artifact gwt.md
step 0 "重进 IMPLEMENT"   $L enter IMPLEMENT
set +e
$L enter VERIFY > enter.log 2>&1
unfenced=$?
set -e
if [ "$unfenced" = 0 ]; then
  echo "[FAIL] 返工后没重跑 IMPLEMENT 门禁就进了 VERIFY —— 下游放行没有被作废"
  cat enter.log
  fail=1
else
  grep -q "门禁尚未通过" enter.log || { echo "[FAIL] 拦住了但理由不对：$(cat enter.log)"; fail=1; }
fi

# 重跑下游门禁后必须能继续走（作废不等于死锁）
seed_handoffs
step 0 "重跑 IMPLEMENT"   $L gate IMPLEMENT pass --test-log current_tests.txt
step 0 "再进 VERIFY"      $L enter VERIFY

[ "$fail" = 0 ] && echo "[OK] 返工作废下游放行 / 未重跑不得进下一层 / 重跑后可继续"
exit "$fail"

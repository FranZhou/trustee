#!/bin/sh
# 整轮止损与度量落地：回到退上限 6 次后停止自愈，给未完成交付的真实失败面；
# status / view 固定输出四个能从 history 现算的数；人工回答后预算重新计。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
LDIR=$(cd "$(dirname "$0")/../loopctl-flow" && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
L="python3 $ROOT/scripts/control/loopctl.py"
fail=0
say() { echo "[FAIL] $*"; fail=1; }

cp -R "$LDIR"/. .
rm -f expect.json
$L init feat >/dev/null
$L gate CHARTER pass >/dev/null
$L amend "追加一条需求" >/dev/null
out=$($L status 2>&1)
echo "$out" | grep -q "reworks : 0/6" || say "amend 的用户回退不该计入整轮预算：$out"

$L rework SURVEY --reason "第1次" >/dev/null
$L rework SPEC   --reason "第2次" >/dev/null
$L rework SURVEY --reason "第3次" >/dev/null
$L rework SPEC   --reason "第4次" >/dev/null
$L rework SURVEY --reason "第5次" >/dev/null
out=$($L next 2>&1)
echo "$out" | grep -q "\[BUDGET\] 整轮回退已用 5/6" || say "第 5 次没提醒预算将尽：$out"
out=$($L status 2>&1)
echo "$out" | grep -q "reworks : 5/6" || say "status 没显示 5/6：$out"
echo "$out" | grep -q "metrics : 门禁 1 次（一次通过 1/1 阶段）· 升级 0 次 · 回退 6 次（SPEC 3 · SURVEY 3）" || say "metrics 计数不对：$out"

$L rework SPEC --reason "第6次" >/dev/null
out=$($L status 2>&1)
echo "$out" | grep -q "reworks : 6/6" || say "status 没显示 6/6：$out"

out=$($L rework SURVEY --reason "第7次" 2>&1) && rc=0 || rc=$?
[ "$rc" = 1 ] || say "超过上限应拒绝且 exit 1，实得 $rc：$out"
echo "$out" | grep -q "\[STOP\] 整轮回退已达上限 6/6" || say "没有 STOP 文案：$out"
echo "$out" | grep -q "\[UNFINISHED\] 本次未完成交付" || say "没有未完成交付失败面：$out"
echo "$out" | grep -q "卡在: SPEC" || say "失败面没写卡在哪层：$out"
echo "$out" | grep -q "已试: 回退 6 次" || say "失败面没写已试什么：$out"
echo "$out" | grep -q "下一步:" || say "失败面没给下一步：$out"

out=$($L next 2>&1) && rc=0 || rc=$?
[ "$rc" = 1 ] || say "BLOCKED 的 next 应 exit 1，实得 $rc"
echo "$out" | grep -q "\[BLOCKED\] 等待人工决策" || say "next 没进 BLOCKED：$out"
echo "$out" | grep -q "\[UNFINISHED\]" || say "next 没带未完成交付：$out"
$L status | grep -q "stage   : BLOCKED" || say "status 没显示 BLOCKED"
grep -q '"kind": "budget"' .trustee/state.json || say "escalation 缺 kind=budget"

out=$($L view 2>&1)
echo "$out" | grep -q "未完成交付（整轮止损）" || say "view 没露未完成交付：$out"
echo "$out" | grep -q "整轮回退 | 6/6" || say "view 没显示整轮回退：$out"

$L answer A >/dev/null
out=$($L status 2>&1)
echo "$out" | grep -q "reworks : 0/6" || say "人工回答后预算未重置：$out"
echo "$out" | grep -q "stage   : SPEC" || say "answer A 没回到原层 SPEC：$out"
echo "$out" | grep -q "升级 1 次" || say "metrics 升级次数不对：$out"
echo "$out" | grep -q "回退 7 次" || say "metrics 回退次数不对：$out"
$L rework SURVEY --reason "新方向" >/dev/null
[ "$fail" = 0 ] && echo "[OK] 整轮止损 / 未完成交付失败面 / 度量落地"
exit "$fail"

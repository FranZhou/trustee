#!/bin/sh
# sources.md 骨架：calcure 实跑里照模板手抄 sources.md 连漏小节、CHARTER 连拒 5 次升级。
# 修法是 kickoff 先把三节铺好，AI 只按当前会话填空。这条用例钉三件事：
#   1) kickoff 之后 sources.md 已存在，三节标题齐；
#   2) 空骨架过不了 check_sources，但报错是「哪节没填」，不再出现「缺少小节」；
#   3) 原位填好后过 check_sources；已有的 sources.md 不被 kickoff 覆盖。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/L0:$ROOT/scripts/L1:$ROOT/scripts/L2:$ROOT/scripts/L3:$ROOT/scripts/L4:$ROOT/scripts/AS-IS:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"

fail=0
cp "$ROOT/selftest/cases/kickoff/intake-ok.md" intake.md
cp "$ROOT/selftest/cases/kickoff/req.md" req.md
if ! python3 "$ROOT/scripts/control/kickoff.py" intake.md --root . --force > out.log 2>&1; then
  echo "[FAIL] kickoff 失败"
  cat out.log
  exit 1
fi

SRC=.trustee/crosscut/CHARTER/sources.md
if [ ! -f "$SRC" ]; then
  echo "[FAIL] kickoff 没有生成 sources.md 骨架"
  exit 1
fi
for sec in "## 可用外部能力" "## 取用记录" "## 冲突与裁决"; do
  if ! grep -qx "$sec" "$SRC"; then
    echo "[FAIL] 骨架缺小节: $sec"
    fail=1
  fi
done

# 2) 空骨架被拒，但报的是「哪节没填」而不是「缺少小节」
set +e
python3 "$ROOT/scripts/L0/check_sources.py" "$SRC" --root . > out.log 2>&1
got=$?
set -e
if [ "$got" = 0 ]; then
  echo "[FAIL] 空骨架竟然过了 check_sources"
  fail=1
fi
if grep -q '缺少「##' out.log; then
  echo "[FAIL] 骨架仍被报缺少小节"
  cat out.log
  fail=1
fi
for needle in '既没有清单表' '既没有表' '是空的'; do
  if ! grep -q "$needle" out.log; then
    echo "[FAIL] 空骨架的报错没有指到该填的节: $needle"
    cat out.log
    fail=1
  fi
done

# 3) 原位填好后通过；已有的 sources.md 不被 --force 重跑覆盖
cat > "$SRC" <<'MD'
# SOURCES — 外部能力接入

## 可用外部能力

- 无可用外部能力（已核对当前会话的 skill / MCP 列表）

## 取用记录

- 未取用：这次需求的输入都在仓库里，外部能力补不出新的完成证据

## 冲突与裁决

- 无冲突：外部信息与本轮原文、约束、仓库现状一致
MD
set +e
python3 "$ROOT/scripts/L0/check_sources.py" "$SRC" --root . > out.log 2>&1
got=$?
set -e
if [ "$got" != 0 ]; then
  echo "[FAIL] 填好的 sources.md 仍过不了 check_sources"
  cat out.log
  fail=1
fi
before=$(cksum < "$SRC")
if ! python3 "$ROOT/scripts/control/kickoff.py" intake.md --root . --force > out.log 2>&1; then
  echo "[FAIL] 重跑 kickoff 失败"
  cat out.log
  fail=1
fi
after=$(cksum < "$SRC")
if [ "$before" != "$after" ]; then
  echo "[FAIL] kickoff --force 覆盖了已有的 sources.md"
  fail=1
fi

if [ "$fail" = 0 ]; then
  echo "[OK] sources.md 骨架已生成 / 空骨架报「该填哪节」/ 原位填好通过 / 已有文件不覆盖"
fi
exit "$fail"

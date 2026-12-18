#!/bin/sh
# 升级不该把途中那次运行判成篡改。
#
# 封印覆盖的字段集会随版本增长（1.7.0 加了 `survey_base`）。按「当前全集」算摘要，
# 1.6.0 写下的 state.json 一升级就必然对不上，于是 load() 直接拒绝，给出的理由是
# 「它在 loopctl 之外被改过」——对一个一个字都没改过的文件，唯一出路是 reset，
# 门禁记录与历史一起丢。实测复现：init 之后换成旧口径的封印，`enter` 直接 exit 1。
#
# 但同时要证明这件宽恕只针对「旧口径」这一种形状：真把 state 改掉（比如把 state
# 从 CHARTER 直接写成 VERIFY）仍然必须被判篡改。否则这条"兼容"就成了后门。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"

export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/L0:$ROOT/scripts/L1:$ROOT/scripts/L2:$ROOT/scripts/L3:$ROOT/scripts/L4:$ROOT/scripts/AS-IS:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"
L="python3 $ROOT/scripts/control/loopctl.py"
fail=0

export ROOT
$L init upgrade >/dev/null


mkdir -p .trustee/crosscut/CHARTER
cat > .trustee/crosscut/CHARTER/sources.md <<'EOF'
# SOURCES — 外部能力接入（样例）

## 可用外部能力

- 无可用外部能力（已核对当前会话的 skill / MCP / 工具列表）

## 取用记录

- 未取用：当前会话没有可用的外部 skill / MCP，需求信息全部来自原文与仓库现状

## 冲突与裁决

- 无冲突：没有外部来源，本轮以需求原文与本仓库约束为准
EOF

# 1) 换成 1.6.0 的封印口径：应当认下，且必须说明是旧口径
python3 - <<'PY'
import json, os, pathlib, sys
sys.path.insert(0, os.path.join(os.environ["ROOT"], "scripts/control"))
import loopctl
p = pathlib.Path(".trustee/state.json")
s = json.loads(p.read_text(encoding="utf-8"))
s["seal"] = loopctl._digest_with(s, loopctl.LEGACY_SEALED_FIELDS)
p.write_text(json.dumps(s, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
PY

set +e
$L status > status.log 2>&1
st=$?
set -e
[ "$st" = 0 ] || { echo "[FAIL] 旧口径封印下 status 应正常退出，实得 exit=$st"; cat status.log; fail=1; }
grep -q "按 1.6.0 的口径核对通过" status.log || { echo "[FAIL] 没说明是按旧口径认下的：$(cat status.log)"; fail=1; }
grep -q "校验失败" status.log && { echo "[FAIL] 旧口径封印被误判成篡改：$(cat status.log)"; fail=1; }

set +e
$L gate CHARTER pass > gate.log 2>&1
gt=$?
set -e
[ "$gt" = 0 ] || { echo "[FAIL] 升级后应能继续记门禁，实得 exit=$gt"; cat gate.log; fail=1; }
$L status > status2.log 2>&1
grep -q "按 1.6.0 的口径" status2.log && { echo "[FAIL] 重封之后还在提旧口径：$(cat status2.log)"; fail=1; }
grep -q "完好" status2.log || { echo "[FAIL] 重封之后链应完好：$(cat status2.log)"; fail=1; }

# 2) 真篡改仍要判出来：直接把 state 改成 VERIFY，不动封印
python3 - <<'PY'
import json, pathlib
p = pathlib.Path(".trustee/state.json")
s = json.loads(p.read_text(encoding="utf-8"))
s["state"] = "VERIFY"
p.write_text(json.dumps(s, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
PY
set +e
$L status > tamper.log 2>&1
set -e
grep -q "校验失败" tamper.log || { echo "[FAIL] 直接改 state 字段必须被判篡改：$(cat tamper.log)"; fail=1; }

[ "$fail" = 0 ] && echo "[OK] 旧口径封印认下并重封 / 真改字段仍判篡改"
exit "$fail"

#!/bin/sh
# 「状态读到哪」与「状态写到哪」必须是两个名字。
#
# 以前只有一个 STATE_FILE（`.trustee/state.json`），写入位兼读取位：
#   · v1/v2 项目的状态在 `.ai-workflow/state.json` → `loopctl status` 直接
#     「未找到 .trustee/state.json」，老项目连看都看不到自己在哪一段；
#   · 报错还教人跑 `init`，那会新建一份空状态——历史（已裁决的门禁、
#     升级记录）当场没了。
# 只认写入位的另一半代价更隐蔽：写入跟着读到哪写到哪，旧代项目永远升不到 v4。
#
# 本脚本钉四件事：v1/v2 的旧状态能读；v4 存在时 v4 优先；写入只落 v4 且不动旧文件；
# 两处都没有时，报错要同时点名两个位置。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
HERE=$(cd "$(dirname "$0")" && pwd)
L="$ROOT/scripts/control/loopctl.py"
W=$HERE/work
rm -rf "$W"; mkdir -p "$W"

st() { printf '{"version":1,"feature":"%s","state":"SPEC","attempts":{},"deny":{},"gates":{},"escalation":null,"rules":[],"history":[]}\n' "$1"; }

# ── v1：状态与工件全在旧根 ─────────────────────────────────────────
mkdir -p "$W/v1/.ai-workflow/L0"
st v1-feature > "$W/v1/.ai-workflow/state.json"
printf '# 需求原文\n' > "$W/v1/.ai-workflow/L0/raw.md"

# ── v2：工件在 .trustee/<层号>/，状态在旧根 ────────────────────────
mkdir -p "$W/v2/.trustee/L1" "$W/v2/.ai-workflow"
st v2-feature > "$W/v2/.ai-workflow/state.json"
printf '# 规格\n' > "$W/v2/.trustee/L1/spec.md"

# ── 两处都有：v4 必须赢 ───────────────────────────────────────────
mkdir -p "$W/both/.trustee" "$W/both/.ai-workflow"
st v4-wins > "$W/both/.trustee/state.json"
st stale-legacy > "$W/both/.ai-workflow/state.json"

# ── 两处都没有 ───────────────────────────────────────────────────
mkdir -p "$W/none"

run() { set +e; out=$(cd "$1" && python3 "$L" status 2>&1); got=$?; set -e; }

# 1) v1 能读
run "$W/v1"
[ "$got" = 0 ] || { echo "FAIL v1: status exit=$got"; echo "$out"; exit 1; }
case "$out" in *v1-feature*) ;; *) echo "FAIL v1: 没读到旧状态的 feature"; echo "$out"; exit 1;; esac
echo "ok v1 读旧状态"

# 2) v2 能读
run "$W/v2"
[ "$got" = 0 ] || { echo "FAIL v2: status exit=$got"; echo "$out"; exit 1; }
case "$out" in *v2-feature*) ;; *) echo "FAIL v2: 没读到旧状态的 feature"; echo "$out"; exit 1;; esac
echo "ok v2 读旧状态"

# 3) v4 优先
run "$W/both"
case "$out" in *stale-legacy*) echo "FAIL both: 读到了旧位置，v4 没有优先"; echo "$out"; exit 1;; esac
case "$out" in *v4-wins*) ;; *) echo "FAIL both: 没读到 v4 状态"; echo "$out"; exit 1;; esac
echo "ok v4 优先"

# 4) 写入只落 v4，旧文件一个字节都不动
before=$(cksum "$W/v1/.ai-workflow/state.json")
set +e
(cd "$W/v1" && python3 "$L" gate SPEC fail --note "原文缺字段" > /dev/null 2>&1)
set -e
test -f "$W/v1/.trustee/state.json" || { echo "FAIL write: 写入没落 v4"; exit 1; }
grep -q '"feature": "v1-feature"' "$W/v1/.trustee/state.json" || {
  echo "FAIL write: v4 状态没能继承旧状态的 feature"; cat "$W/v1/.trustee/state.json"; exit 1; }
after=$(cksum "$W/v1/.ai-workflow/state.json")
[ "$before" = "$after" ] || { echo "FAIL write: 旧状态被改了（两份同时被写会互相打架）"; exit 1; }
echo "ok 写入落 v4 且不动旧文件"

# 5) 都没有时，报错要点名两个位置
run "$W/none"
[ "$got" != 0 ] || { echo "FAIL none: 没有状态却 exit 0"; exit 1; }
case "$out" in *".trustee/state.json"*) ;; *) echo "FAIL none: 报错没点新位置"; echo "$out"; exit 1;; esac
case "$out" in *".ai-workflow/state.json"*) ;; *) echo "FAIL none: 报错没点旧位置（老项目会以为做完迁移了）"; echo "$out"; exit 1;; esac
echo "ok 两处都点名"

rm -rf "$W"

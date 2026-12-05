#!/bin/sh
# v1（全堆项目根 + .ai-workflow/state.json）搬到 v3。
# 夹具在运行时现造：selftest 的隔离复制会忽略 .trustee/（那是运行残留），
# 静态提交一份夹具在别的机器上会被悄悄剥掉，用例就变成了假通过。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
W=work; rm -rf "$W"; mkdir -p "$W/.ai-workflow"
printf '# 规格\n' > "$W/spec.md"
printf '{"state":"SPEC","version":1}\n' > "$W/.ai-workflow/state.json"

python3 "$ROOT/scripts/control/migrate_layout.py" --root "$W" > out.txt 2>&1 || { cat out.txt; exit 1; }
test -f "$W/.trustee/SPEC/spec.md" || { echo "spec.md 没有落到 SPEC/"; cat out.txt; exit 1; }
test -f "$W/.trustee/state.json"   || { echo "state.json 没有收进 .trustee/"; cat out.txt; exit 1; }
test ! -f "$W/spec.md"             || { echo "项目根还留着已搬走的 spec.md"; exit 1; }
# 空壳会被尽力收掉，但删空目录在沙箱 / 只读挂载上会被拒——真正要防的是
# "第二处状态还留着内容"，所以断言的是它已经空了，而不是它不存在。
if [ -d "$W/.ai-workflow" ] && [ -n "$(ls -A "$W/.ai-workflow" 2>/dev/null)" ]; then
  echo ".ai-workflow 里还有没搬走的内容"; cat out.txt; exit 1
fi
echo "v1 → v3 搬迁正确"

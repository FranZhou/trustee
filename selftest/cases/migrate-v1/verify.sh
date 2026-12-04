#!/bin/sh
# v1（全堆项目根 + .ai-workflow/state.json）搬到 v3。
# 夹具在运行时现造：selftest 的隔离复制会忽略 .trustee/（那是运行残留），
# 静态提交一份夹具在别的机器上会被悄悄剥掉，用例就变成了假通过。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
W=work; rm -rf "$W"; mkdir -p "$W/.ai-workflow"
printf '# 规格\n' > "$W/spec.md"
printf '{"state":"SPEC","version":1}\n' > "$W/.ai-workflow/state.json"

python3 "$ROOT/scripts/migrate_layout.py" --root "$W" > out.txt 2>&1 || { cat out.txt; exit 1; }
test -f "$W/.trustee/SPEC/spec.md" || { echo "spec.md 没有落到 SPEC/"; cat out.txt; exit 1; }
test -f "$W/.trustee/state.json"   || { echo "state.json 没有收进 .trustee/"; cat out.txt; exit 1; }
test ! -f "$W/spec.md"             || { echo "项目根还留着已搬走的 spec.md"; exit 1; }
test ! -d "$W/.ai-workflow"        || { echo ".ai-workflow 空壳没有收掉"; exit 1; }
echo "v1 → v3 搬迁正确"

#!/bin/sh
# v1 搬到 v4。夹具在运行时现造：selftest 的隔离复制会忽略 .trustee/（那是运行残留），
# 静态提交一份夹具在别的机器上会被悄悄剥掉，用例就变成了假通过。
#
# 关键：v1 的真实形状是 `.ai-workflow/<层号>/<工件> + state.json`，不是「项目根平铺 +
# 一个 state.json」。老用例只造了后者，于是「层号目录里的工件全被漏搬」这条 bug
# 在 301 条检查里一路绿灯——直到真项目上 `.ai-workflow` 永远删不掉才暴露。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
W=work; rm -rf "$W"
mkdir -p "$W/.ai-workflow/L0" "$W/.ai-workflow/L1" "$W/.ai-workflow/L2" \
         "$W/.ai-workflow/L3" "$W/.ai-workflow/L4" "$W/.ai-workflow/SURVEY"
printf '# 需求原文\n' > "$W/.ai-workflow/L0/raw.md"
printf '# 立项\n'       > "$W/.ai-workflow/L0/charter.md"
printf '# 规格\n'       > "$W/.ai-workflow/L1/spec.md"
printf '# 追溯\n'       > "$W/.ai-workflow/L1/traceability.md"
printf '# 现状\n'       > "$W/.ai-workflow/SURVEY/reality-audit.md"
printf '# 工单\n'       > "$W/.ai-workflow/L2/workorders.md"
printf '# 验收\n'       > "$W/.ai-workflow/L3/gwt.md"
printf '# 证据\n'       > "$W/.ai-workflow/L4/evidence.md"
printf '{"state":"SPEC","version":1}\n' > "$W/.ai-workflow/state.json"
# v1 里也存在直接堆在项目根的，两路都要认
printf '# 路根立项\n' > "$W/intake.md"

python3 "$ROOT/scripts/control/migrate_layout.py" --root "$W" > "$W/out.txt" 2>&1 || {
  cat "$W/out.txt"; exit 1; }

for want in \
  ".trustee/L0/CHARTER/raw.md" ".trustee/crosscut/CHARTER/charter.md" \
  ".trustee/L0/CHARTER/intake.md" ".trustee/L1/SPEC/spec.md" \
  ".trustee/L1/SPEC/traceability.md" ".trustee/AS-IS/SURVEY/reality-audit.md" \
  ".trustee/L2/DESIGN/workorders.md" ".trustee/L3/DESIGN/gwt.md" \
  ".trustee/L4/VERIFY/evidence.md" ".trustee/state.json"
do
  test -f "$W/$want" || { echo "$want 没有落地"; cat "$W/out.txt"; exit 1; }
done
test ! -f "$W/intake.md" || { echo "项目根还留着已搬走的 intake.md"; exit 1; }

# 搬完必须真的收掉旧根。允许它存在的唯一理由是里面还有没搬的文件，
# 而那种情况脚本会以非零退出并在 out.txt 里列出清单（见下一条）。
if [ -d "$W/.ai-workflow" ]; then
  echo ".ai-workflow 没被收掉，里面残留："
  find "$W/.ai-workflow" -type f
  cat "$W/out.txt"
  exit 1
fi

# 反向用例：旧根里放一个不属于工件表的文件，脚本必须报 INCOMPLETE 并返回非零，
# 而不是静默留一个非空目录、把「漏搬」说成「删不掉」。
W2=work2; rm -rf "$W2"; mkdir -p "$W2/.ai-workflow/L0"
printf '# 规格\n' > "$W2/.ai-workflow/L0/spec.md"
printf 'x\n'      > "$W2/.ai-workflow/stranger.md"
set +e
python3 "$ROOT/scripts/control/migrate_layout.py" --root "$W2" > "$W2/out2.txt" 2>&1
rc=$?
set -e
test "$rc" -ne 0 || { echo "还有未搬文件却返回 0"; cat "$W2/out2.txt"; exit 1; }
grep -q "INCOMPLETE" "$W2/out2.txt" || { echo "没有报 INCOMPLETE"; cat "$W2/out2.txt"; exit 1; }
grep -q "stranger.md" "$W2/out2.txt" || { echo "残留清单里没列出 stranger.md"; cat "$W2/out2.txt"; exit 1; }

rm -rf "$W" "$W2"
echo "v1 → v4 搬迁正确（含旧根收尾与未搬清单）"

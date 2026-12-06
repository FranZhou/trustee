#!/bin/sh
# 运行期只写 .trustee/：skill 产出的每一份文档都必须落在 .trustee/ 里，没有特例。
#
# 为什么需要这条：AGENTS.md 曾经是第二个写入口——`rule --write` 会往项目根追加一段
# 「追加约束」。于是同一个项目里两处记着规矩（state.json 一份、AGENTS.md 一份），
# 重装 skill 时没人说得清哪一段该留、哪一段是本轮的。现在只留一个家，但"只写一个家"
# 这种约束靠人记必然复发，所以用文件系统快照钉住：跑完一轮命令后，.trustee/ 之外
# 不许新增任何文件，已有文件也不许被改写。
#
# 反过来说，真正的钉子是这个：**能改项目根文件的能力就是能被误用的能力**。删掉写入口
# 不算修好；要有一条用例在它回来时立刻红。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
W=work; rm -rf "$W"; mkdir -p "$W"; cd "$W"

# 预置一份 AGENTS.md：既证明我们不去改它，也证明它存在时不会被顺手追加。
cat > AGENTS.md <<'EOF'
# AGENTS

用户自己维护的一行。
EOF
before=$(cksum AGENTS.md)

printf '# 需求\n能导出报表。\n' > req.md
S="$ROOT/scripts"
python3 "$S/control/kickoff.py" --feature scope --from req.md --goal "导出报表" \
    --not-do "不做图表" --accept "能导出CSV" >/dev/null
# 顺序要紧：amend / constrain 会把状态拉回 SPEC，之后再记 CHARTER 的门禁会被拒。
python3 "$S/control/loopctl.py" gate CHARTER pass >/dev/null
# --write 是 1.12 起停用的旧参数：老文档里还写着，跑起来必须不报错、不写文件。
python3 "$S/control/loopctl.py" rule "用 Xcodebuild MCP" --scope commands --write >/dev/null
python3 "$S/control/loopctl.py" amend "导出要带表头" --reason "对话中补充" >/dev/null
python3 "$S/control/loopctl.py" constrain "只读，不许写库" --reason "用户补充" >/dev/null
python3 "$S/control/loopctl.py" advice "VERIFY 前先回放" >/dev/null
python3 "$S/control/loopctl.py" status >/dev/null
python3 "$S/control/loopctl.py" next >/dev/null

after=$(cksum AGENTS.md)
if [ "$before" != "$after" ]; then
    echo "FAIL: AGENTS.md 被改写了——运行期不该碰项目根的文件"
    exit 1
fi

# req.md 与 AGENTS.md 是本用例自己放进去的输入，不是产物。
stray=$(find . -type f -not -path './.trustee/*' -not -name 'AGENTS.md' -not -name 'req.md' | sort)
if [ -n "$stray" ]; then
    echo "FAIL: .trustee/ 之外出现了文件："
    echo "$stray"
    exit 1
fi

# 规矩落在 .trustee/ 里，而且要能被人看见——写进 state 但视图不显示，等于没落。
grep -q "用 Xcodebuild MCP" .trustee/README.md \
    || { echo "FAIL: 规矩没出现在 .trustee/README.md"; exit 1; }

echo "运行期只写 .trustee/：之外没有新增或改写任何文件，规矩出现在视图里"

#!/bin/sh
# 两条「形状对、结论错」的回归：
#
# 1) 段切分。RS 段原来只认「下一个 RS 标题」为边界，于是最后一条 RS 一路吃到
#    文件末尾——写在 `## Task Flow` 里的 `改动位置：Sources/App/View.swift` 被
#    算成 L1 泄漏，报在最后一条 RS 头上。真项目上就是这么误报的。
# 2) 规格字数。加了「交互闭环」五列表之后，一条交互需求约 180 字，六七条就吃掉
#    上限的一半，于是「按门禁补齐」和「≤ 2000 字」互斥。表格是结构化条目，
#    与枝干清单同性质，不该被字数惩罚；膨胀由「一个 RS 一张表」自己兜住。
#    上限本身只警告不拦：它是质量代理指标，不该触发人工中断。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
W=work; rm -rf "$W"; mkdir -p "$W"

cp "$ROOT/selftest/cases/golden/.trustee/SPEC/spec.md" "$W/spec.md"

python3 - "$W/spec.md" <<'PY'
import re, sys
from pathlib import Path
p = Path(sys.argv[1]); text = p.read_text(encoding="utf-8")

# 1) 把「## Task Flow」整节挪到文件末尾，并在「改动位置」写一个源码路径。
m = re.search(r"^## Task Flow[^\n]*\n.*?(?=^##\s)", text, flags=re.M | re.S)
tflow = m.group(0)
text = text[:m.start()] + text[m.end():]
tflow = tflow.replace(
    "- 目标：", "- 改动位置：`Sources/App/View.swift:12`、`PickerViewModel.confirm()`\n- 目标：", 1)
if "Sources/App/View.swift" not in tflow:      # 骨架变了就直说，别静默跳过
    raise SystemExit("golden 流程里没有「- 目标：」行，夹具要跟着模板改")
p.write_text(text.rstrip() + "\n\n" + tflow.strip() + "\n", encoding="utf-8")
PY

python3 "$ROOT/scripts/crosscut/check_granularity.py" "$W/spec.md" > "$W/g.log" 2>&1 || {
  echo "流程里的源码路径被算进了 RS 段（段切分仍按 ID 而非标题）"; cat "$W/g.log"; exit 1; }

# 2) 一张 60 行的大表：原样应通过；把 | 换成逗号变成散文，就会被字数拦下。
python3 - "$W/spec.md" <<'PY'
import sys
from pathlib import Path
p = Path(sys.argv[1]); text = p.read_text(encoding="utf-8")
rows = ["| 项 | 说明 | 依据 |", "|---|---|---|"]
rows += [f"| 压测项{i} | 这是一行用于验证表格不计入规格字数的说明文字 | 压测 |" for i in range(60)]
p.write_text(text.rstrip() + "\n\n## 压力测试\n\n" + "\n".join(rows) + "\n", encoding="utf-8")
PY
python3 "$ROOT/scripts/SPEC/check_spec.py" "$W/spec.md" > "$W/s1.log" 2>&1 || {
  echo "大表格被算进了规格字数（表格应是结构化条目，不是散文）"; head -3 "$W/s1.log"; exit 1; }

python3 - "$W/spec.md" <<'PY'
import sys
from pathlib import Path
p = Path(sys.argv[1]); text = p.read_text(encoding="utf-8")
head, _, table = text.partition("## 压力测试")
prose = [ln.replace("|", "，").strip("， ") for ln in table.splitlines() if ln.strip()]
p.write_text(head + "## 压力测试\n\n" + "。".join(prose) + "\n", encoding="utf-8")
PY
# 同一批内容换成散文后：应报出超限，但**不拦**。
# 长度是质量的代理指标——抓得住写太长，抓不住写得不对。直接拦截的代价是真实发生过的：
# 「2003 字 > 2000」连撞 5 次把状态推进 BLOCKED，等于多写三个字换一次人工中断。
if ! python3 "$ROOT/scripts/SPEC/check_spec.py" "$W/spec.md" > "$W/s2.log" 2>&1; then
  echo "散文超限把门禁拦红了 — 上限类判据只该警告，直接拦截留给结构缺项"; head -3 "$W/s2.log"; exit 1
fi
grep -q "规格 .* 字 >" "$W/s2.log" || { echo "散文超限没报字数"; head -3 "$W/s2.log"; exit 1; }
grep -q "\[WARN\]" "$W/s2.log" || { echo "超限没有以警告形式出现"; head -3 "$W/s2.log"; exit 1; }

rm -rf "$W"
echo "段边界与字数口径正确（流程计流程、表格不计散文、上限只警告）"

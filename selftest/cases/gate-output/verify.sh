#!/bin/sh
# 门禁的回显要在两个方向上都对，两件事都在 run_scripts 这一个出口上：
#   1) 校验器失败输出很长（rollup_coverage 先铺几十行数字、结论在最后一行）时，
#      只保留前 12 行等于门禁在最需要说话的时候沉默——AI 只能猜，然后赌连败预算。
#      现在保留头尾、中间标明省略。
#   2) 校验器通过时的输出必须原样透传：replay_gate 通过时仍会列出「基线既有失败 N 项仍在
#      （不算本轮回归，但也不是全绿）」，rollup_coverage 通过时也可能带 [未验证]。
#      放行不等于全绿——按关键词只留「提醒行」的过滤曾把这句话滤掉，这里钉死不许回来。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/L0:$ROOT/scripts/L1:$ROOT/scripts/L2:$ROOT/scripts/L3:$ROOT/scripts/L4:$ROOT/scripts/AS-IS:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
printf 'for i in range(80): print(f"L{i}")\nimport sys; sys.exit(1)\n' > "$d/deny_long.py"
printf 'print("[REPLAY GATE: 通过] 受保护行为 10 项无回归")\nprint("  基线既有失败 1 项仍在（不算本轮回归，但也不是全绿；交付说明必须逐条列出）")\nprint("    1. test_old_bug")\n' > "$d/pass_caveat.py"

python3 - "$d" <<'PY'
import io, sys
from contextlib import redirect_stdout
from pathlib import Path
import loopctl

d = Path(sys.argv[1])
loopctl.paths.script = lambda name: Path(name)   # 用例自带的临时脚本，不去技能目录找

fail = 0
def chk(desc, ok):
    global fail
    if not ok:
        print(f"[FAIL] {desc}"); fail = 1

# 1) 拒绝：头尾都在，中间标省略
reasons = loopctl.run_scripts([[str(d / "deny_long.py")]])
chk("失败应记为阻塞原因", len(reasons) == 1)
r = reasons[0] if reasons else ""
chk("拒绝输出应保留首行", "L0" in r)
chk("拒绝输出应保留末行（结论所在）", "L79" in r)
chk("拒绝输出应标明中间省略", "中间省略" in r)
chk("拒绝输出不该整篇照搬", "L40" not in r)

# 2) 放行：输出原样透传，附带的说明一句都不能少
buf = io.StringIO()
with redirect_stdout(buf):
    reasons = loopctl.run_scripts([[str(d / "pass_caveat.py")]])
chk("通过的校验器不应产生阻塞原因", reasons == [])
out = buf.getvalue()
chk("通过时的结论行要打印", "[REPLAY GATE: 通过]" in out)
chk("通过时「基线既有失败仍在」必须打印", "基线既有失败 1 项仍在" in out)
chk("通过时既有失败的用例清单必须打印", "test_old_bug" in out)

sys.exit(fail)
PY
echo "[OK] 拒绝保留头尾 / 放行原样透传"

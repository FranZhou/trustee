#!/bin/sh
# 文档命令检查的两向回归：真实文档必须放行，错误参数/子命令/跨子命令错位必须被拦。
# 每个场景一份只含文档、references、scripts 与 install.sh 的轻量副本（检查器只读这些）。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
fail=0

new_copy() {
  d=$(mktemp -d)
  cp "$ROOT/README.md" "$ROOT/SKILL.md" "$ROOT/install.sh" "$d/"
  cp -R "$ROOT/references" "$d/references"
  cp -R "$ROOT/scripts" "$d/scripts"
  echo "$d"
}

run() {
  python3 "$1/scripts/meta/check_doc_commands.py" --root "$1" 2>&1
}

# 1) 干净副本必须放行：否则后面的"拦住了"可能只是副本本身坏了。
d1=$(new_copy)
out=$(run "$d1" || true)
if echo "$out" | grep -q "\[OK\] 文档命令"; then
  echo "[OK] 干净副本放行"
else
  echo "[FAIL] 干净副本就没过："
  echo "$out" | head -5
  fail=1
fi

# 2) 围栏代码块里的参数拼错。
d2=$(new_copy)
printf '\n```bash\npython3 "$TRUSTEE/scripts/control/loopctl.py" gate SPEC pass --artifcat spec.md\n```\n' >> "$d2/README.md"
out=$(run "$d2" || true)
if echo "$out" | grep -q '未知参数 `--artifcat`' && echo "$out" | grep -q "README.md"; then
  echo "[OK] 未知参数被拦"
else
  echo "[FAIL] 未知参数没被拦："
  echo "$out" | head -5
  fail=1
fi

# 3) 行内反引号里的子命令拼错。
d3=$(new_copy)
printf '\n补充：`loopctl.py gte SPEC pass` 不成立。\n' >> "$d3/references/control/loop-controller.md"
out=$(run "$d3" || echo "") 
if echo "$out" | grep -q '未知子命令 `gte`' && echo "$out" | grep -q "loop-controller.md"; then
  echo "[OK] 未知子命令被拦"
else
  echo "[FAIL] 未知子命令没被拦："
  echo "$out" | head -5
  fail=1
fi

# 4) 参数存在，但属于另一个子命令（next 没有 --artifact）。
d4=$(new_copy)
printf '\n补充：`loopctl.py next --artifact spec.md` 写法错误。\n' >> "$d4/SKILL.md"
out=$(run "$d4" || true)
if echo "$out" | grep -q '参数 `--artifact` 不属于子命令 `next`' && echo "$out" | grep -q "SKILL.md"; then
  echo "[OK] 跨子命令参数错位被拦"
else
  echo "[FAIL] 跨子命令参数错位没被拦："
  echo "$out" | head -5
  fail=1
fi

rm -rf "$d1" "$d2" "$d3" "$d4"
exit $fail

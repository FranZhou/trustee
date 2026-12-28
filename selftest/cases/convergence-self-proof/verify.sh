#!/bin/sh
# 收敛判定曾经是唯一无人核对内容的地方：模板给了五项可数的格子（新增 GWT / 改设计 /
# 新发现 P0P1 / 消解分叉 / 新增 auto 证据），脚本一个都不读，只读最后那个自己填的 yes/no。
# 于是「五项全 0 + 有信息增量=yes」一路放行——无信息增量被记成了收敛，而「连续 2 轮 no」
# 这条判据再也触发不了，因为它要等的两个 no 不会有人写。三视角那边同理：三列抄成
# 同一句话、一致写 yes，也没人管。
#
# 本脚本按「同一条 ok 文档改一处」造五个变体，逐个钉住新判据：
#   全 0 写 yes / 有产出写 no / 三视角同一句 / 一项没勾 / 计数不是数字
# 外加一条 ok 放行。每个变体只改一处，红了才能确定是这一条判据抓的。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
HERE=$(cd "$(dirname "$0")" && pwd)
W=$HERE/work
rm -rf "$W"; mkdir -p "$W"
cp "$HERE/ok.md" "$W/ok.md"

python3 - "$HERE/ok.md" "$W" <<'PY'
import pathlib, sys
base = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
out = pathlib.Path(sys.argv[2])

loop = """| 1 | 2 | 1 | 3 | 1 | 2 | yes |
| 2 | 1 | 1 | 0 | 1 | 1 | yes |"""
assert loop in base
p1 = "| P-01 | 续费后到期日加 30 天 | 到期后第 3 天付费，用户看到新到期日 | 不能对已过期 8 天的用户顺延 | yes | - |"
assert p1 in base

# 1) 五项全 0，却写 yes —— 无信息增量被记成收敛
out.joinpath("zero-yes.md").write_text(
    base.replace(loop, "| 1 | 0 | 0 | 0 | 0 | 0 | yes |\n| 2 | 1 | 1 | 0 | 1 | 1 | yes |"),
    encoding="utf-8")

# 2) 明明有产出，却写 no —— 有效轮次被算成无信息增量
out.joinpath("work-no.md").write_text(
    base.replace(loop, "| 1 | 2 | 1 | 3 | 1 | 2 | no |\n| 2 | 1 | 1 | 0 | 1 | 1 | yes |"),
    encoding="utf-8")

# 3) 三视角写成同一句话 —— 比对没有真的发生
out.joinpath("same-view.md").write_text(
    base.replace(p1, "| P-01 | 续费后到期日加 30 天 | 续费后到期日加 30 天 | 续费后到期日加 30 天 | yes | - |"),
    encoding="utf-8")

# 4) 有一侧没勾 —— 结论写在了没读过的证据上
out.joinpath("unchecked.md").write_text(
    base.replace("- [x] loop 侧：至少一轮有信息增量、最近 2 轮无 no-op",
                 "- [ ] loop 侧：至少一轮有信息增量、最近 2 轮无 no-op"),
    encoding="utf-8")

# 5) 计数写成「有/无」而不是次数 —— 对账就废了
out.joinpath("word-count.md").write_text(
    base.replace(loop, "| 1 | 有 | 有 | 有 | 有 | 有 | yes |\n| 2 | 1 | 1 | 0 | 1 | 1 | yes |"),
    encoding="utf-8")
print("ok")
PY

expect() {                                  # $1 文件 $2 期望 exit $3 期望输出片段
  set +e
  out=$(python3 "$ROOT/scripts/VERIFY/check_convergence.py" "$W/$1" 2>&1)
  got=$?
  set -e
  if [ "$got" != "$2" ]; then
    echo "FAIL $1: exit=${got}, 期望 ${2}"
    echo "$out"
    exit 1
  fi
  case "$out" in
    *"$3"*) ;;
    *) echo "FAIL $1: 输出里没有「$3」"; echo "$out"; exit 1 ;;
  esac
  echo "ok $1"
}

expect ok.md 0 ""
expect zero-yes.md 1 "五项计数全是 0"
expect work-no.md 1 "五项计数合计 9"
set +e
out=$(python3 "$ROOT/scripts/VERIFY/check_convergence.py" --part merge "$W/same-view.md" 2>&1)
got=$?
set -e
if [ "$got" != 1 ] || ! printf '%s\n' "$out" | grep -q "三个视角逐字相同"; then
  echo "FAIL same-view.md: exit=${got}，期望 1（perspective-merge 比对）"
  echo "$out"
  exit 1
fi
echo "ok same-view.md"
expect unchecked.md 1 "还有 1 项没勾"
expect word-count.md 1 "不是数字"
rm -rf "$W"

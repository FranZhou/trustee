#!/bin/sh
# `.trustee/` 根下只有约定的东西：state.json、README.md、阶段目录、archive/、.snapshots/。
# 这条用例守的是「产物必须在一处」——上一轮的一整套旧工件混在运行目录里，
# 同名文件两份，改错版本就是整轮返工。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
LC="$ROOT/scripts/control/loopctl.py"
W=work; rm -rf "$W"; mkdir -p "$W"
cd "$W"
printf '# 需求\n用户要能导出报表。\n' > req.md
python3 "$LC" init feature > /dev/null 2>&1 || { echo "init 失败"; exit 1; }

# 造一个「上一轮留下的整套产物」——这正是 agent 以前会自己发明的形状
mkdir -p .trustee/_previous_run_v2/L0 .trustee/_previous_run_v2/L1
printf '# old charter\n' > .trustee/_previous_run_v2/L0/charter.md
printf '# old spec\n'    > .trustee/_previous_run_v2/L1/spec.md

out=$(python3 "$LC" status)
echo "$out" | grep -q "2 个非本轮文件" || { echo "没有把旧工件报成 stray"; echo "$out"; exit 1; }
echo "$out" | grep -q "archive" || { echo "stray 提示里没给归档命令"; echo "$out"; exit 1; }

# 归档：进固定位置，仍在 .trustee 一处
python3 "$LC" archive _previous_run_v2 > arch.log 2>&1 || { cat arch.log; exit 1; }
test -f .trustee/archive/previous_run_v2/L0/charter.md || {
  echo "归档后文件没进 archive/previous_run_v2/"; cat arch.log; exit 1; }
test ! -d .trustee/_previous_run_v2 || { echo "旧目录还留着"; exit 1; }

# 归档不算散落，status 必须干净
out=$(python3 "$LC" status)
echo "$out" | grep -q "stray" && { echo "归档后仍报 stray"; echo "$out"; exit 1; }

# 拒绝：搬层目录 / 搬层/阶段目录 / 搬状态 / 越界 / 重名
# 两级布局下 `L0/` 与 `L0/CHARTER/` 都是"本轮工件容器"，只拒前者会放过后者。
mkdir -p .trustee/CHARTER
printf '# raw\n' > .trustee/CHARTER/raw.md
set +e
python3 "$LC" archive CHARTER > r0.log 2>&1; [ $? -ne 0 ] || { echo "搬阶段目录没被拒"; exit 1; }
grep -q "阶段目录" r0.log || { echo "阶段目录拒绝理由不对"; cat r0.log; exit 1; }
python3 "$LC" archive CHARTER/raw.md > r1.log 2>&1; [ $? -ne 0 ] || { echo "搬阶段内本轮工件没被拒"; exit 1; }
grep -q "阶段目录" r1.log || { echo "拒绝理由不对"; cat r1.log; exit 1; }
python3 "$LC" archive state.json > r2.log 2>&1; [ $? -ne 0 ] || { echo "搬 state.json 没被拒"; exit 1; }
python3 "$LC" archive ../../etc  > r3.log 2>&1; [ $? -ne 0 ] || { echo "越界没被拒"; exit 1; }
mkdir -p .trustee/_dup
if python3 "$LC" archive _dup --label previous_run_v2 > r4.log 2>&1; then
  echo "重名没被拒"; cat r4.log; exit 1
fi
grep -q "已存在" r4.log || { echo "重名拒绝理由不对"; cat r4.log; exit 1; }
set +e

# 根下白名单：除 state.json / README.md / 层目录 / archive 外，多一样就说明有人又在乱放
rm -rf .trustee/_dup
for f in $(ls -A .trustee); do
  case "$f" in
    state.json|README.md|feedback.md|archive|.snapshots|CHARTER|SPEC|SURVEY|DESIGN|IMPLEMENT|VERIFY|DONE) ;;
    *) echo ".trustee 根下出现了非约定项: $f"; exit 1 ;;
  esac
done

cd ..; rm -rf "$W"
echo "归档位收敛正确（固定去处 + 拒绝路径 + 根白名单）"

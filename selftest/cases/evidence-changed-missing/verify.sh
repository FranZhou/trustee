#!/bin/sh
# SKILL.md 的阶段表写着「改动边界与 changed.txt 双向对账（改了没申报 → 拒）」，而实际有
# 两种情形会悄悄降级：write_changed_list 不在 git 仓库里就什么都不写；check_diff_coverage
# 读不到清单就 [WARN] return。于是「非 git 项目里夹带这条判据整体不存在」——最贵的一条——
# 没有任何文档写过，也没有任何门禁提过。
#
# 修法不是硬要求 git（那会给出一个「必须是 git 仓库」的前置条件），而是把「判据不存在的
# 事实」变成一个必须被写下来的句子：清单缺失时，要么说明它为什么生不出来（写进「改动边界」
# 那一节），要么拒。沉默不算。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
HERE=$(cd "$(dirname "$0")" && pwd)

expect() {                                  # $1 目录 $2 期望 exit $3 期望输出片段
  set +e
  out=$(cd "$1" && python3 "$ROOT/scripts/L4/check_evidence.py" evidence.md spec.md changed.txt 2>&1)
  got=$?
  set -e
  if [ "$got" != "$2" ]; then
    echo "FAIL $(basename "$1")/$4: exit=${got}，期望 $2"
    echo "$out"
    exit 1
  fi
  case "$out" in
    *"$3"*) ;;
    *) echo "FAIL $4: 输出里没有「$3」"; echo "$out"; exit 1 ;;
  esac
  echo "ok $4"
}

# 1) 在 git 仓库里却没有清单：git 在，清单就该在，这是 IMPLEMENT 出口没跑过
#    临时建一个自己的 git 仓，而不是赌测试目录被 git 托管：安装器 staging 会排除 .git，
#    装后目录不带 .git 时这条自检也必须成立。
T=$(mktemp -d)
G="$T/repo"
mkdir -p "$G"
cp "$HERE/evidence.md" "$HERE/spec.md" "$HERE/build.txt" "$HERE/build.txt.meta.json" "$G/"
(cd "$G" && git init -q .)
expect "$G" 1 "项目在 git 仓库里" "in-git"
rm -rf "$T"

# 2) 不在 git 仓库、也不交代：判据整轮不存在，而这句缺口没人看得见
W=$(mktemp -d)/proj
mkdir -p "$W"
cp "$HERE/evidence.md" "$HERE/spec.md" "$HERE/build.txt" "$HERE/build.txt.meta.json" "$W/"
expect "$W" 1 "没有交代" "no-git-undeclared"

# 3) 不在 git 仓库、但写了为什么：放行，并把缺口印出来（不是静默）
python3 - "$W/evidence.md" <<'PY'
import pathlib, sys
p = pathlib.Path(sys.argv[1]); s = p.read_text(encoding="utf-8")
anchor = "- 夹带：无（未触碰受保护边界：密钥 / 生产配置 / CI）"
assert anchor in s
p.write_text(s.replace(anchor, anchor + "\n- 改动清单：不可用（本轮在非 git 工作区交付，没有基线可比）"),
             encoding="utf-8")
PY
expect "$W" 0 "改动清单不可用（已声明）" "no-git-declared"

# 4) 有清单且对得上：本来就能跑，证明上面三条不是靠把文件整体判死
printf 'Sources/BillingCore/Subscription.swift\nSources/BillingCore/CheckoutFlow.swift\nSources/BillingCore/LegacyAdapter.swift\n' > "$W/changed.txt"
expect "$W" 0 "" "with-list"
rm -rf "$(dirname "$W")"

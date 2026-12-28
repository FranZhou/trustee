#!/bin/sh
# 3.0 布局下，非 git 项目也会有 `.trustee/.snapshots/` 基线（IMPLEMENT 出口写 changed.txt）：
# 清单缺失不再能靠一句「不可用」声明带过，缺了就是 IMPLEMENT 出口没跑过。
# 在 git 仓里同理：git 在，清单就该在。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
HERE=$(cd "$(dirname "$0")" && pwd)

expect() {                                  # $1 目录 $2 期望 exit $3 期望输出片段
  set +e
  out=$(cd "$1" && python3 "$ROOT/scripts/VERIFY/check_evidence.py" .trustee/VERIFY/evidence.md .trustee/SPEC/spec.md changed.txt 2>&1)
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

stage() {
  mkdir -p "$1/.trustee/VERIFY" "$1/.trustee/SPEC"
  cp "$HERE/.trustee/VERIFY/evidence.md" "$HERE/.trustee/VERIFY/build.txt" "$HERE/.trustee/VERIFY/build.txt.meta.json" "$1/.trustee/VERIFY/"
  cp "$HERE/.trustee/SPEC/spec.md" "$1/.trustee/SPEC/"
}

# 1) 在 git 仓库里却没有清单：git 在，清单就该在，这是 IMPLEMENT 出口没跑过
T=$(mktemp -d)
G="$T/repo"
stage "$G"
(cd "$G" && git init -q .)
expect "$G" 1 "项目在 git 仓库里" "in-git"
rm -rf "$T"

# 2) 不在 git 仓库、也没有清单：3.0 走文件快照基线，清单缺失同样是出口没跑过
W=$(mktemp -d)/proj
stage "$W"
expect "$W" 1 "项目不在 git 仓" "no-git-missing"

# 3) 在「改动边界」里补一句「不可用」也不能豁免：3.0 布局必须由快照生成清单
python3 - "$W/.trustee/VERIFY/evidence.md" <<'PY'
import pathlib, sys
p = pathlib.Path(sys.argv[1]); s = p.read_text(encoding="utf-8")
anchor = "- 夹带：无（未触碰受保护边界：密钥 / 生产配置 / CI）"
assert anchor in s
p.write_text(s.replace(anchor, anchor + "\n- 改动清单：不可用（本轮在非 git 工作区交付，没有基线可比）"),
             encoding="utf-8")
PY
expect "$W" 1 "项目不在 git 仓" "no-git-declared-still-blocked"

# 4) 有清单且对得上：放行
printf 'Sources/BillingCore/Subscription.swift\nSources/BillingCore/CheckoutFlow.swift\nSources/BillingCore/LegacyAdapter.swift\n' > "$W/changed.txt"
expect "$W" 0 "" "with-list"
rm -rf "$(dirname "$W")"

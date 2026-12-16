#!/bin/sh
# 「本仓库是哪一端」在四个地方各写一次：kickoff 问人得到的「交付端」（intake.md）、
# spec 端表的「本仓库」列、条款账本里的 `他端: <端名>`、链路步骤的「实现方」。
# 前两处曾经谁也不读谁：kickoff 专门停下来问「你是哪一端」，答案写进 intake 之后
# 再没有任何门禁读它，于是端表里写反了也一路放行——那次问人等于白问。
# 台账那两处更隐蔽：`他端: 小程序` 里的小程序在端表里根本不存在，这条就挂在了一个
# 不存在的端上，不会出现在任何一端的清单里，覆盖统计还显示 0 缺口。
# 本脚本钉四件事：两处一致放行；交付端与端表冲突拦；账本端名不存在拦；账本把条款
# 归给本端自己拦。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
HERE=$(cd "$(dirname "$0")" && pwd)
W=$HERE/work
rm -rf "$W"; mkdir -p "$W"

for d in ok intake-mismatch ghost-end self-end; do
  mkdir -p "$W/$d"
  cp "$HERE/spec.md" "$W/$d/spec.md"
  cp -r "$HERE/docs" "$W/$d/docs"
done

cat > "$W/ok/intake.md" <<'EOF'
# 续费报价

## 交付端

服务端

## 需求原文

docs/req.md
EOF
cat > "$W/ok/traceability.md" <<'EOF'
| 条款 | 原文片段 | 去向 | 依据 |
|---|---|---|---|
| CL-01 | 客户端展示续费报价 | 他端: 客户端 | 报价展示在客户端，接口契约见 docs/api-renewal.md |
EOF

cat > "$W/intake-mismatch/intake.md" <<'EOF'
# 续费报价

## 交付端

Web 端

## 需求原文

docs/req.md
EOF

cat > "$W/ghost-end/traceability.md" <<'EOF'
| 条款 | 原文片段 | 去向 | 依据 |
|---|---|---|---|
| CL-01 | 客户端展示续费报价 | 他端: 小程序 | 小程序侧的报价展示，接口契约见 docs/api-renewal.md |
EOF

cat > "$W/self-end/traceability.md" <<'EOF'
| 条款 | 原文片段 | 去向 | 依据 |
|---|---|---|---|
| CL-01 | 计算续费报价与折扣 | 他端: 服务端 | 报价计算由本端负责，字段见 docs/api-renewal.md |
EOF

expect() {                                  # $1 场景 $2 期望 exit $3 期望输出片段
  set +e
  out=$(cd "$W/$1" && python3 "$ROOT/scripts/L1/check_spec.py" spec.md 2>&1)
  got=$?
  set -e
  if [ "$got" != "$2" ]; then
    echo "FAIL $1: exit=$got，期望 $2"; echo "$out"; exit 1
  fi
  if [ -n "$3" ]; then
    case "$out" in
      *"$3"*) ;;
      *) echo "FAIL $1: 输出里没有「$3」"; echo "$out"; exit 1 ;;
    esac
  fi
  echo "ok $1"
}

expect ok 0 ""
expect intake-mismatch 1 "交付端"
expect ghost-end 1 "端表里没有这个端"
expect self-end 1 "本仓库这一端"
rm -rf "$W"

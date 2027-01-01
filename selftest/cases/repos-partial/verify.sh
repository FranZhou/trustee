#!/bin/sh
# 多仓工作区里「本轮只动一端」：工作区有 server/ 与 app/，但 SPEC 里 app 那片是
# 本轮沿用。交付仓由「本轮改动」的链片机械推导，只有 server——
#   - 基线只跑/只要求 server 的日志，不因为目录里有 app/ 就多要一份；
#   - 但仓名不能退化成 `.`：日志/证据仍按端仓命名（baseline_tests.server.txt、
#     build@server），否则和 app 仓的产物撞在同一组裸文件名上；
#   - 被触及 Contract Edge（CT-01）的另一侧虽在本轮沿用片，证据仍须给消费侧结果。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
seed_handoffs() { python3 "$ROOT/scripts/dev/selftest.py" --seed-handoffs "$d" >/dev/null; }
mkdir -p server app
cat > server/calc.py <<'PY'
def add(a, b):
    return a + b
PY
cat > server/test_calc.py <<'PY'
import unittest
from calc import add

class CalcTest(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(1, 2), 3)
PY
cat > app/view.py <<'PY'
def render(x):
    return str(x)
PY
cat > app/test_view.py <<'PY'
import unittest
from view import render

class ViewTest(unittest.TestCase):
    def test_render(self):
        self.assertEqual(render(1), "1")
PY
for r in server app; do
  printf '__pycache__/\n*.pyc\n' > "$r/.gitignore"
  git init -q "$r"
  git -C "$r" config user.email t@t
  git -C "$r" config user.name t
  git -C "$r" add -A
  git -C "$r" commit -qm "init $r"
done

mkdir -p .trustee/CHARTER .trustee/SPEC .trustee/SURVEY .trustee/DESIGN
cat > .trustee/CHARTER/commands.md <<'EOF_MD'
# RUN 命令契约 — 只改 server 的多仓工作区

## 仓库：server/

- test：`python3 -m unittest discover -v -p 'test_*.py'`
EOF_MD
cat > .trustee/SPEC/spec.md <<'EOF_MD'
# SPEC — 多仓工作区只改一端

## 链路分片（SL）

| ID | 链片 | 端/仓库 | 交付物 | 本轮状态 | 依据/代价 |
|---|---|---|---|---|---|
| SL-01 | 服务端计算 | 服务端 @ server/ | 计算结果 | 本轮改动 | 本轮只改计算 |
| SL-02 | 客户端展示 | 客户端 @ app/ | 展示结果 | 本轮沿用 | 现有页面直接展示新值，本轮不改 |

## Contract Edge（CT）

| ID | 生产片 | 消费片 | 交互形态 | 契约源 | 兼容/版本 | 验证方式 |
|---|---|---|---|---|---|---|
| CT-01 | SL-01 | SL-02 | 返回字段 | server/calc.py | 字段只增不删 | 两侧单测 |

## 端到端验收（E2E）

| ID | 用户可观察结果 | 涉及片/边 | 验证方式 | 覆盖 TF |
|---|---|---|---|---|
| E2E-01 | 用户看到计算结果 | SL-01、CT-01、SL-02 | 两侧单测 | TF-01 |

### RS-01 — 合计算对
- 链片：SL-01
EOF_MD
cat > .trustee/SURVEY/reality-audit.md <<'EOF_MD'
# REALITY AUDIT — 多仓只改一端

## 基线快照

- 分支 / commit：server 仓 main、app 仓 main
- 全量测试命令：python3 -m unittest discover -v -p 'test_*.py'（server 端仓）
- 基线日志：baseline_tests.server.txt（1 个 case）
- 基线结果：1 passed, 0 failed
- 基线构建：PASS

## 勘察范围

- 本轮改动片：SL-01 → 目录 `src/` 与相关测试（夹具）；`本轮沿用` 只查接口面，`另一轮` / `不做` 不盘
- 排除：无（夹具）

## 现有能力地图

| 能力 | 代码叫法/别名 | 位置 | 现状语义 | 判定 |
|---|---|---|---|---|
| 服务端加法 | `add` | server/calc.py:1 | 接收两个数返回它们的和，无失败分支 | 可复用 |

## 需求现状盘查

| 需求 | 需求点 | 结论 | 依据 |
|---|---|---|---|
| RS-01 | 计算入口 | 可复用 | server/calc.py:1 `add()` 与 test_add 锁定语义 |

## C-01 — 计算入口

- parent：RS-01
- 对应设计单元：DS-01
- 需求侧：RS-01 合计算对
- 现状侧：server/calc.py:1 `add()` 已是加法入口
- 勘察证据：`grep -rn "needle" server` 命中 0 处；阅读实现确认入口位置
- 变更分类：复用
- 判定依据：入口语义一致
- 现状语义：调用方请求合计 → 从现有入口 `add()` 进入 → 返回两数之和；无失败分支
- 行为证据：基线测试 test_add 覆盖该入口；`grep -rn "needle" server` 命中 0 处确认无其他实现
- 意图判定：有意（依据：test_add 锁定该入口语义，直接复用不改口径）
- 复用位置：server/calc.py:1 — 语义吻合理由：同一入口
- 账本依据：H-01
EOF_MD

python3 - <<'PY'
from pathlib import Path
base = Path(".trustee/SURVEY")
ev = base / "evidence"
ev.mkdir(parents=True, exist_ok=True)
cats = ["符号实现", "契约实现", "扩展/混入", "状态传播", "隐式通知", "持久化",
        "构建边界", "现有测试", "配置与开关", "跨进程契约与序列化",
        "任务与调度", "权限与安全边界", "可观测性与运维资产"]
rows = []
for i, cat in enumerate(cats, 1):
    (ev / f"q-{i:02d}.txt").write_text("# no hits\n", encoding="utf-8")
    rows.append(f"| Q-{i:02d} | 检查与「{cat}」相关的现状 | `grep -rn \"needle\" .` "
                f"| `evidence/q-{i:02d}.txt` | 0 | {cat} |")
ledger = """# SURVEY LEDGER — 多仓只改一端

## 检索记录

| Q | 假设 | 检索方式 | 原始输出 | 命中数 | 覆盖类别 |
|---|---|---|---|---|---|
""" + "\n".join(rows) + """

## 候选命中

| H | 位置 | 来源 | 处置 | 依据/落点 |
|---|---|---|---|---|
| H-01 | `server/calc.py:1` | Q-01 | 改 | C-01 |

## 行为证据

| C | 锚点 | 说明 |
|---|---|---|
| C-01 | test_add | 基线日志中的用例，固定该变更项涉及的现状行为 |

## 独立挑战

- 挑战者：新上下文子代理（独立审查）
- 独立性：独立 — 载体：夹具-新上下文
- 挑战方式：抽查 Q-01 原始输出并重跑 `grep -rn "needle" .`
- 抽查条目：Q-01、H-01、C-01
- 结论：抽查一致，原始输出与命中数对得上
- 缺口与回写：无 — 抽查未发现缺口
"""
(base / "survey-ledger.md").write_text(ledger, encoding="utf-8")
PY

export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/CHARTER:$ROOT/scripts/SPEC:$ROOT/scripts/SURVEY:$ROOT/scripts/DESIGN:$ROOT/scripts/VERIFY:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"
fail=0
say() { echo "[FAIL] $*"; fail=1; }

python3 "$ROOT/scripts/control/loopctl.py" init feat >/dev/null
advance_to() {
  python3 - "$1" <<'PY'
import sys
from pathlib import Path
import loopctl, paths
target = sys.argv[1]
s = loopctl.load()
stages = list(paths.STAGES)
for st in stages[:stages.index(target)]:
    for sid in loopctl.stage_slot_instances(st):
        if loopctl.slot_ok(s, sid):
            continue
        name = loopctl.expand_slot_id(sid)
        fp = paths.resolve(name, Path.cwd())
        if not fp.exists():
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_text("# fixture placeholder\n", encoding="utf-8")
        rec = {"result": "pass", "at": loopctl.now(), "note": "夹具预置"}
        if sid != "baseline_tests.txt":
            rec["sha"] = loopctl.fingerprint(fp)
        loopctl.store_slot_record(s, sid, rec)
if target == "IMPLEMENT":
    pol = loopctl.policy_of(s)
    if not pol.get("implement_base"):
        pol["implement_base"] = dict(pol.get("survey_base") or {})
loopctl.save(s)
PY
}
seed_handoffs
advance_to SURVEY

out=$(python3 "$ROOT/scripts/control/loopctl.py" gate SURVEY pass --run-checks 2>&1) || rc=$?
echo "$out" | grep -q "执行 test-log（SURVEY · server）" || say "未跑 server 基线：$out"
echo "$out" | grep -q "SURVEY · app" && say "app 本轮沿用却被要求跑基线：$out"
echo "$out" | grep -q "SURVEY 门禁通过" || say "SURVEY 未通过：$out"
[ -f .trustee/SURVEY/baseline_tests.server.txt ] || say "缺 baseline_tests.server.txt"
[ -f .trustee/SURVEY/baseline_tests.app.txt ] && say "不该为沿用的 app 生成基线日志"

python3 - <<'PY' || fail=1
import json, sys
s = json.load(open(".trustee/state.json", encoding="utf-8"))
bl = ((s.get("slots") or {}).get("baseline_tests.txt") or {}).get("repos") or {}
if set(bl) != {"server"}:
    print("[FAIL] baseline_tests.txt 应只记 server:", bl); sys.exit(1)
sb = (s.get("policy") or {}).get("survey_base") or {}
if set(sb) != {"server"} or len(sb.get("server", "")) != 40:
    print("[FAIL] survey_base 应只记 server 的 40 位 sha:", sb); sys.exit(1)
PY

# 设计声明按端仓内路径写（calc.py），对账要归到 server/calc.py
cat > .trustee/DESIGN/workorders.md <<'EOF_MD'
## DS-01 — 计算

### 既有符号（本片改动）

| 符号 | 动作 | 文件 | 调用方数 | 为什么改 |
|---|---|---|---|---|
| `add` | 改语义 | `calc.py` | 1 | 调整计算 |
EOF_MD

seed_handoffs
advance_to IMPLEMENT
printf '\n# changed\n' >> server/calc.py
seed_handoffs
out=$(python3 "$ROOT/scripts/control/loopctl.py" gate IMPLEMENT pass --run-checks 2>&1) || rc=$?
echo "$out" | grep -q "current_tests.server.txt" || say "没生成 server 当前日志：$out"
echo "$out" | grep -q "改动清单 1 个文件" || say "改动清单数不对：$out"
echo "$out" | grep -q "等 2 个仓" && say "不该把沿用的 app 算进交付仓：$out"
echo "$out" | grep -q "IMPLEMENT 门禁通过" || say "IMPLEMENT 未通过：$out"
grep -qx "server/calc.py" .trustee/VERIFY/changed.txt || say "changed.txt 缺 server/calc.py"
grep -qx "calc.py" .trustee/VERIFY/changed.txt && say "changed.txt 不该出现无前缀的 calc.py"

# 证据包：按端仓命名仍是 build@server（不是裸 build），Contract Edge 两侧都给结果
for r in server; do
  printf 'build ok (%s)\n' "$r" > ".trustee/VERIFY/build.$r.txt"
  printf '{"tool":"selftest","slot":"build","exit":0}\n' > ".trustee/VERIFY/build.$r.txt.meta.json"
done
cat > .trustee/VERIFY/evidence.md <<'EOF_MD'
# EVIDENCE — 多仓只改一端

- 独立性：独立 — 载体：夹具-新上下文

## 逐条验收证据

| 需求 ID | Acceptance Criteria 摘要 | 证据 | 结果 | 可复现命令 |
|---|---|---|---|---|
| RS-01 | 合计要算对 | test_add 通过 | PASS | `python3 -m unittest discover -v` |

## 失败样例验证

- 样例 1：错误输入 → 实际结果：断言失败（按预期失败）

## 必要检查

- [x] build@server：PASS（build.server.txt）
- [x] test：1 passed, 0 failed
- [x] lint/format@server：不适用（样例未接 lint）

## Contract Edge 验证

| Contract Edge | 生产侧结果 | 消费侧结果 | 证据 | 结论 |
|---|---|---|---|---|
| CT-01 | PASS | PASS | 生产侧：server/test_calc.py 的 test_add；消费侧：app/test_view.py 的 test_render（沿用既有用例） | PASS |

## 端到端验收

| 端到端 | 用户可观察结果 | 结果 | 证据 |
|---|---|---|---|
| E2E-01 | 用户看到计算结果 | PASS | server test_add 与 app test_render 走查记录 |

## 改动边界

| 切片 | 源码 | 工程与锁文件 | 生成物 | 本片自检 |
|---|---|---|---|---|
| DS-01 | `server/calc.py`（改） | 无 | 无 | build PASS；test 1/1 |

- 越界：无
- 夹带：无

## 回归裁决

- 结果：通过（受保护行为零回归，无新增失败）

## 残余风险

- 无

## 门禁

- [x] `check_evidence.py` 通过
EOF_MD
out=$(python3 "$ROOT/scripts/VERIFY/check_evidence.py" .trustee/VERIFY/evidence.md \
      .trustee/SPEC/spec.md .trustee/VERIFY/changed.txt 2>&1) && rc=0 || rc=$?
[ "$rc" = 0 ] || say "只改一端的多仓证据包应放行，实得 exit=${rc}：$out"

# 写成裸 build：多仓下未限定端仓的行不落到任何仓上 → 必须拦（否则会盖掉「app 没验」这类缺行）
sed 's/- \[x\] build@server：PASS（build.server.txt）/- [x] build：PASS（build.server.txt）/' \
  .trustee/VERIFY/evidence.md > .trustee/VERIFY/ev-flat.md
out=$(python3 "$ROOT/scripts/VERIFY/check_evidence.py" .trustee/VERIFY/ev-flat.md \
      .trustee/SPEC/spec.md 2>&1) && rc=0 || rc=$?
[ "$rc" = 1 ] || say "多仓证据写裸 build 应被拦，实得 exit=$rc"
echo "$out" | grep -q "build@server" || say "缺行诊断没给出按端仓写法：$out"

[ "$fail" = 0 ] && echo "[OK] 多仓只改一端：只要求该仓日志/证据，仓名不退化，契约另一侧仍验"
exit "$fail"

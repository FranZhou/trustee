#!/bin/sh
# 多仓 --test-log 的归属规则：
#   - 显式 `<仓>=<路径>` 优先（与参数顺序无关），乱序两条也能各归各仓；
#   - 没写标签时认来源戳里的 repo（runtests --repo 盖的章）；
#   - 同一端仓给两份日志要报错，不能后一份悄悄覆盖前一份；
#   - 标签/来源戳/数量都对不上时不猜，直接说看不出属于哪个端仓；
#   - 只给一个仓的日志记 pass：即便带了来源戳也必须报「还缺端仓」。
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
  git init -q "$r"
  git -C "$r" config user.email t@t
  git -C "$r" config user.name t
  git -C "$r" add -A
  git -C "$r" commit -qm "init $r"
done

mkdir -p .trustee/CHARTER .trustee/SPEC .trustee/SURVEY
cat > .trustee/CHARTER/commands.md <<'EOF_MD'
# RUN 命令契约 — 多仓

## 仓库：server/

- test：`python3 -m unittest discover -v -p 'test_*.py'`

## 仓库：app/

- test：`python3 -m unittest discover -v -p 'test_*.py'`
EOF_MD
cat > .trustee/SPEC/spec.md <<'EOF_MD'
# SPEC — 多仓日志归属

## 链路分片（SL）

| ID | 链片 | 端/仓库 | 交付物 | 本轮状态 | 依据/代价 |
|---|---|---|---|---|---|
| SL-01 | 服务端计算 | 服务端 @ server/ | calc | 本轮改动 | 本轮改 |
| SL-02 | 客户端展示 | 客户端 @ app/ | view | 本轮改动 | 本轮改 |

## Contract Edge（CT）

| ID | 生产片 | 消费片 | 交互形态 | 契约源 | 兼容/版本 | 验证方式 |
|---|---|---|---|---|---|---|
| CT-01 | SL-01 | SL-02 | 结果值 | server/calc.py | 字段不变 | 两侧单测 |

## 端到端验收（E2E）

| ID | 用户可观察结果 | 涉及片/边 | 验证方式 | 覆盖 TF |
|---|---|---|---|---|
| E2E-01 | 用户看到结果 | SL-01、CT-01、SL-02 | 单测 | TF-01 |

### RS-01 — 合计算对
- 链片：SL-01

### RS-02 — 展示结果
- 链片：SL-02
EOF_MD
cat > .trustee/SURVEY/reality-audit.md <<'EOF_MD'
# REALITY AUDIT — 多仓日志归属

## 基线快照

- 分支 / commit：各端仓 main
- 全量测试命令：python3 -m unittest discover -v -p 'test_*.py'（各端仓）
- 基线日志：baseline_tests.server.txt（1 个 case）、baseline_tests.app.txt（1 个 case）
- 基线结果：2 passed, 0 failed
- 基线构建：PASS

## 勘察范围

- 本轮改动片：SL-01 → 目录 `src/` 与相关测试（夹具）；`本轮沿用` 只查接口面，`另一轮` / `不做` 不盘
- 排除：无（夹具）

## 现有能力地图

| 能力 | 代码叫法/别名 | 位置 | 现状语义 | 判定 |
|---|---|---|---|---|
| 服务端加法 | `add` | server/calc.py:1 | 接收两个数返回它们的和，无失败分支 | 可复用 |
| 客户端展示 | `render` | app/view.py:1 | 把传入值转成字符串用于展示 | 可复用 |

## 需求现状盘查

| 需求 | 需求点 | 结论 | 依据 |
|---|---|---|---|
| RS-01 | 计算入口 | 可复用 | server/calc.py:1 `add()` 与 test_add 锁定语义 |
| RS-02 | 展示结果 | 可复用 | app/view.py:1 `render()` 与 test_render 锁定语义 |

## C-01 — 计算入口

- parent：RS-01
- 对应设计单元：DS-01
- 需求侧：RS-01 合计要算对
- 现状侧：server/calc.py:1 `add()` 已有加法入口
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
ledger = """# SURVEY LEDGER — 多仓日志归属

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

export PYTHONPATH="$ROOT/scripts:$ROOT/scripts/L0:$ROOT/scripts/L1:$ROOT/scripts/L2:$ROOT/scripts/L3:$ROOT/scripts/L4:$ROOT/scripts/AS-IS:$ROOT/scripts/crosscut:$ROOT/scripts/control:$ROOT/scripts/dev:$ROOT/scripts/meta"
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
python3 "$ROOT/scripts/control/loopctl.py" gate SURVEY pass --run-checks >/dev/null

# ---- 单元：归属规则 ----
python3 - <<'PY' || fail=1
import json, pathlib, tempfile, sys
from typing import Optional
import loopctl

def meta_file(d: pathlib.Path, name: str, repo: Optional[str]) -> str:
    p = d / name
    p.write_text("ok\n", encoding="utf-8")
    if repo:
        (d / (name + ".meta.json")).write_text(
            json.dumps({"repo": repo}), encoding="utf-8")
    return str(p)

with tempfile.TemporaryDirectory() as td:
    t = pathlib.Path(td)
    a = meta_file(t, "a.txt", None)
    b = meta_file(t, "b.txt", None)
    # 1) 显式标签优先，乱序也对得上
    got, err = loopctl.distribute_logs([f"app={a}", f"server={b}"], ["app", "server"])
    if err or got != {"app": a, "server": b}:
        print("[FAIL] 标签乱序未按仓归位:", got, err); sys.exit(1)
    # 2) 无标签但有来源戳：按戳里的 repo 归位（与参数顺序无关）
    ma = meta_file(t, "ma.txt", "server")
    mb = meta_file(t, "mb.txt", "app")
    got, err = loopctl.distribute_logs([mb, ma], ["app", "server"])
    if err or got != {"app": mb, "server": ma}:
        print("[FAIL] 来源戳未按 repo 归位:", got, err); sys.exit(1)
    # 3) 同仓两份：报错，不静默覆盖
    got, err = loopctl.distribute_logs([f"server={b}", f"server={ma}"], ["app", "server"])
    if got or "多份" not in err:
        print("[FAIL] 同仓两份应报错:", got, err); sys.exit(1)
    # 4) 无标签无戳且数量对不上：不猜
    got, err = loopctl.distribute_logs([a, b, ma], ["app", "server"])
    if got or "看不出属于哪个端仓" not in err:
        print("[FAIL] 无法归属时应报错:", got, err); sys.exit(1)
print("[OK] distribute_logs：标签>来源戳>不猜，同仓重复拒")
PY

# ---- 集成：乱序显式映射能记 pass ----
mkdir -p .trustee/DESIGN
cat > .trustee/DESIGN/workorders.md <<'EOF_MD'
## DS-01 — 多仓日志归属（夹具）

- 依赖：无
EOF_MD

seed_handoffs
advance_to IMPLEMENT
printf '\n# changed\n' >> server/calc.py
printf '\n# changed\n' >> app/view.py
mkdir -p .trustee/VERIFY
python3 "$ROOT/scripts/dev/runtests.py" --root . --repo server --slot test-log \
  --out .trustee/VERIFY/current_tests.server.txt >/dev/null 2>&1
python3 "$ROOT/scripts/dev/runtests.py" --root . --repo app --slot test-log \
  --out .trustee/VERIFY/current_tests.app.txt >/dev/null 2>&1

seed_handoffs
out=$(python3 "$ROOT/scripts/control/loopctl.py" gate IMPLEMENT pass \
  --test-log "app=.trustee/VERIFY/current_tests.app.txt" \
  --test-log "server=.trustee/VERIFY/current_tests.server.txt" 2>&1) || rc=$?
echo "$out" | grep -q "IMPLEMENT 门禁通过" || say "乱序显式映射应通过：$out"
python3 - <<'PY' || fail=1
import loopctl, sys
recs = loopctl.log_records(loopctl.load(), "current_log")
if set(recs) != {"server", "app"}:
    print("[FAIL] current_log 未按仓记:", recs); sys.exit(1)
PY

# ---- 只给一个仓（带来源戳）：还缺端仓 app ----
# 清掉上一次记 pass 留下的 current_log，否则缺的 app 会从上次登记回退（那是另一种合法路径）
python3 "$ROOT/scripts/control/loopctl.py" rework IMPLEMENT --reason "缺仓补测" >/dev/null
seed_handoffs
out=$(python3 "$ROOT/scripts/control/loopctl.py" gate IMPLEMENT pass \
  --test-log .trustee/VERIFY/current_tests.server.txt 2>&1) && rc=0 || rc=$?
[ "$rc" = 1 ] || say "只给一个仓的日志应被拦，实得 exit=$rc"
echo "$out" | grep -q "还缺端仓: app" || say "缺端口径不对：$out"

# ---- 同仓两份：拒绝 ----
seed_handoffs
out=$(python3 "$ROOT/scripts/control/loopctl.py" gate IMPLEMENT pass \
  --test-log "server=.trustee/VERIFY/current_tests.server.txt" \
  --test-log "server=.trustee/VERIFY/current_tests.app.txt" 2>&1) && rc=0 || rc=$?
[ "$rc" = 1 ] || say "同仓两份日志应被拦，实得 exit=$rc"
echo "$out" | grep -q "端仓 server 给了多份" || say "同仓重复提示不对：$out"

[ "$fail" = 0 ] && echo "[OK] 多仓日志归属：标签优先/来源戳次之/同仓重复拒/缺仓拦"
exit "$fail"

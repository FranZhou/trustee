#!/bin/sh
# 审查外部输入的两处噪音——在 calcure 实跑里被审查者迫着写「误报及理由」才绕过去：
#   1. 功能命名的测试（`test_ics_event_description.py`）覆盖了包，但包入口
#      `calcure/__main__.py` 折叠成单段包名后被判「无测试」；
#   2. workorders 声明 `Class.__init__` 时，点号字面 grep 为 0，退到 `__init__`
#      数成全仓的类，恒报「申报少 N 处」。
#   3. 非 Python 源码（`src/intervals.js`）的模块名是单段词，测试按相对路径
#      require 它；旧判定只认 Python 点分包名，会把它也标成「无测试」。
# 这条用例钉住：这些都不再误报，并且真正的测试缺口与调用方缺口仍然会报。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"

fail=0
step() {
  want=$1; why=$2; shift 2
  set +e
  "$@" > out.log 2>&1
  got=$?
  set -e
  if [ "$got" != "$want" ]; then
    echo "[FAIL] $why：期望 exit $want，实得 $got"
    cat out.log
    fail=1
  fi
}

step 0 "建仓库" git init -q -b main .
git config user.email t@t
git config user.name t
mkdir -p calcure tests .trustee/L2/DESIGN docs/evidence
printf 'VERSION = "1"\n' > calcure/__init__.py
printf '<html>v1</html>\n' > index.html
printf 'body {}\n' > styles.css
mkdir -p src test
printf 'function core() { return 1; }\nmodule.exports = { core };\n' > src/intervals.js
printf "const { core } = require('../src/intervals.js');\nconst t = require('node:test');\nt('core', () => { if (core() !== 1) throw new Error('x'); });\n" > test/merge.test.js
printf 'from calcure.main import main\nmain()\n' > calcure/__main__.py
cat > calcure/main.py <<'PY'
from calcure.data import OtherThing, UserRepeatedEvent

def main():
    OtherThing()
    return UserRepeatedEvent()
PY
cat > calcure/data.py <<'PY'
class Event:
    def __init__(self):
        self.title = ""

class UserRepeatedEvent(Event):
    def __init__(self):
        self.count = 0

class OtherThing:
    def __init__(self):
        self.x = 1
PY
cat > calcure/tui.py <<'PY'
class Tui:
    def __init__(self):
        self.view = None

class EventView:
    pass
PY
cat > tests/test_ics_event_description.py <<'PY'
from calcure.data import UserRepeatedEvent

def test_ics_event_description():
    e = UserRepeatedEvent()
    assert e.count == 0
PY
cat > calcure/status.py <<'PY'
class Status:
    def __init__(self):
        self.ready = True
PY
cat > tests/test_status.py <<'PY'
from calcure.status import Status

def test_status():
    assert Status().ready
PY
cat > pyproject.toml <<'TOML'
[project]
name = "calcure"
classifiers = ["Development Status :: 5 - Production/Stable"]
TOML
step 0 "首个提交" git add -A
step 0 "首个提交" git commit -qm base

step 0 "切分支" git checkout -q -b feat
printf 'VERSION = "2"\n' > calcure/__init__.py
printf 'x' > docs/evidence/shot.png
printf '<html>v2</html>\n' > index.html
printf 'body { color: red; }\n' > styles.css
printf 'function core() { return 2; }\nmodule.exports = { core };\n' > src/intervals.js
printf 'function stray() { return 0; }\nmodule.exports = { stray };\n' > src/stray.js
cat > calcure/__main__.py <<'PY'
from calcure.main import main
raise SystemExit(main())
PY
cat > calcure/data.py <<'PY'
class Event:
    def __init__(self):
        self.title = ""

class UserRepeatedEvent(Event):
    def __init__(self):
        self.count = 1

class OtherThing:
    def __init__(self):
        self.x = 1
PY
cat > calcure/stray.py <<'PY'
class Stray:
    def __init__(self):
        pass
PY
cat > calcure/status.py <<'PY'
class Status:
    def __init__(self):
        self.ready = False
PY
cat > .trustee/L2/DESIGN/workorders.md <<'MD'
# WORK ORDERS — 重复事件统计

## DS-01 — 重复事件计数单元

### 新增符号（对外形态）

| 符号 | 形态 | 文件 | 可见性 | 调用方数 | 不做的话谁会疼 |
|---|---|---|---|---|---|
| `UserRepeatedEvent.__init__` | 构造 | `calcure/data.py` | internal | 2 | 没有唯一计数入口，重复事件会按次重复计 |
| `OtherThing.__init__` | 构造 | `calcure/data.py` | internal | 0 | 设计低估了调用方，写完才会发现还有别处在构造 |
| `Status.__init__` | 构造 | `calcure/status.py` | internal | 1 | 泛用类名的归属名探针不该把配置里的同名词算成调用点 |
| `Event.__init__` | 构造 | `calcure/data.py` | internal | 1 | 子类名与同前缀类名里的 Event 不算成 Event 的出现 |
| `UserRepeatedEvent.__rich_console__` | 协议方法 | `calcure/data.py` | internal | 1 | 协议钩子由框架隐式调用，grep 数不到调用点 |
| `shot.png` | file | `docs/evidence/shot.png` | artifact | 1 | 空态需要截图佐证 |
| `index.html` | file | `index.html` | internal | 1 | 页面挂载点需要调整 |

### 既有符号（本片改动）

- 无既有符号改动
MD
step 0 "本轮提交" git add -A
step 0 "本轮提交" git commit -qm "feat: 本轮改动"
BASE=$(git rev-parse main)
step 0 "生成审查输入" python3 - "$ROOT" "$BASE" <<'PY'
import sys
root, base = sys.argv[1], sys.argv[2]
sys.path[:0] = [f"{root}/scripts"] + [f"{root}/scripts/{d}" for d in
                ("control", "L0", "L1", "L2", "L3", "L4", "AS-IS", "crosscut", "dev", "meta")]
import loopctl
loopctl.write_review_input({"implement_base": base})
PY
OUT=.trustee/L4/VERIFY/review-input.md

# 1. 包入口不再被判测试缺口
if grep -q 'calcure/__main__.py` | 未找到' "$OUT"; then
  echo "[FAIL] 包入口 __main__.py 仍被判无测试"; fail=1
fi
for okf in calcure/__init__.py calcure/__main__.py calcure/data.py; do
  if grep -q "$okf\` | 未找到" "$OUT"; then
    echo "[FAIL] 有测试覆盖的改动文件 $okf 仍被判无测试"; fail=1
  fi
done
# 2. `Class.__init__` 按归属名数，不再退到 __init__ 数成全仓的类
if grep -q 'UserRepeatedEvent.__init__.*申报少' "$OUT"; then
  echo "[FAIL] dunder 点号符号仍误报「申报少 N 处」"; fail=1
fi
if ! grep -q '| `UserRepeatedEvent.__init__` | 2 | 3 | UserRepeatedEvent（归属名） | — |' "$OUT"; then
  echo "[FAIL] dunder 点号符号没有按归属名给出可核对的数"; fail=1
fi
# 2a. 归属名按整词数：Event 只数独立的 Event，不把 UserRepeatedEvent / EventView 算进来
if grep -q 'Event\.__init__.*申报少' "$OUT"; then
  echo "[FAIL] 归属名仍按子串匹配，把子类名算成 Event 的出现"; fail=1
fi
if ! grep -q '| `Event.__init__` | 1 | 1 | Event（归属名） | — |' "$OUT"; then
  echo "[FAIL] 归属名整词计数不对（应只命中定义文件 data.py）"; fail=1
fi
# 2b. 非构造 dunder（协议钩子）不按文本计调用方，不报「申报少 N 处」
if grep -q 'UserRepeatedEvent.__rich_console__.*申报少' "$OUT"; then
  echo "[FAIL] 协议 dunder 仍误报「申报少 N 处」"; fail=1
fi
if ! grep -q '| `UserRepeatedEvent.__rich_console__` | 1 | — | — | — |' "$OUT"; then
  echo "[FAIL] 协议 dunder 没有标成不计数"; fail=1
fi
# 2c. 归属名探针不把配置文件的同名词算成调用方（rich 实测：pyproject 的 Status 分类器）
if grep -q 'Status.__init__.*申报少' "$OUT"; then
  echo "[FAIL] 归属名探针把 pyproject 配置里同名词算成了调用点"; fail=1
fi
if ! grep -q '| `Status.__init__` | 1 | 2 | Status（归属名） | — |' "$OUT"; then
  echo "[FAIL] 归属名探针没有只在源码里数 Status"; fail=1
fi
# 3. 真正的风险仍然会报：没有调用点的声明 + 真没测试的源码文件
if ! grep -q 'OtherThing.__init__.*申报少' "$OUT"; then
  echo "[FAIL] 真正没有调用点的声明没被标出来"; fail=1
fi
if ! grep -q 'calcure/stray.py` | 未找到' "$OUT"; then
  echo "[FAIL] 真正没测试的源码文件没被标出来"; fail=1
fi
if grep -q 'src/intervals.js` | 未找到' "$OUT"; then
  echo "[FAIL] 被测试 require 的非 Python 源码仍被判无测试"; fail=1
fi
if ! grep -q 'src/stray.js` | 未找到' "$OUT"; then
  echo "[FAIL] 真正没测试的非 Python 源码没被标出来"; fail=1
fi

# 4. 证据产物（png）与表现层（html/css）不进「测试缺口」「业务坐标」；文件型符号不按调用方计数
if grep -q 'docs/evidence/shot.png` | 未找到' "$OUT" || grep -q 'docs/evidence/shot.png` | DS-' "$OUT"; then
  echo "[FAIL] 证据产物 png 仍被当成源码文件列进缺口/业务坐标"; fail=1
fi
if grep -q 'index.html` | 未找到' "$OUT" || grep -q 'styles.css` | 未找到' "$OUT"; then
  echo "[FAIL] 表现层文件仍被判测试缺口"; fail=1
fi
if ! grep -q '表现层文件' "$OUT"; then
  echo "[FAIL] 表现层文件没有给出不按单元测试判缺口的说明"; fail=1
fi
if ! grep -q '| `shot.png` | 1 | — | — | — |' "$OUT"; then
  echo "[FAIL] 证据产物符号仍按调用方计数"; fail=1
fi
if ! grep -q '| `index.html` | 1 | — | — | — |' "$OUT"; then
  echo "[FAIL] 文件型符号 index.html 仍按调用方计数"; fail=1
fi
if ! grep -q '改动 9 个源码文件' "$OUT"; then
  echo "[FAIL] 证据产物被算进源码文件数"; fail=1
fi

if [ "$fail" = 0 ]; then
  echo "[OK] 包入口按包 import 认测试 / 非 Python 按文件引用认测试 / dunder 按归属名数调用方 / 配置不算源码 / 真缺口仍报"
fi
exit "$fail"

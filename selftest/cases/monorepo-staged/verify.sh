# 多端交付仓共享同一个 git 根（monorepo 式）时，git 输出的暂存路径是仓根相对，而需求根
# 也是这个仓：再按端仓名补前缀会把 server/x.py 拼成 server/server/x.py，还会把根级
# .trustee/ 产物误判成没申报的文件。staged_files 统一换算成需求根相对路径并去重。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$d"
mkdir -p server web .trustee/SPEC
cat > .trustee/SPEC/spec.md <<'EOF_MD'
# SPEC — monorepo 共仓

## 链路分片（SL）

| ID | 链片 | 端/仓库 | 交付物 | 本轮状态 | 依据/代价 |
|---|---|---|---|---|---|
| SL-01 | 服务端 | 服务端 @ server/ | 接口 | 本轮改动 | 本轮改服务端 |
| SL-02 | 客户端 | 客户端 @ web/ | 页面 | 本轮改动 | 本轮改客户端 |
EOF_MD
printf 'def calc():\n    return 1\n' > server/calc.py
printf 'export const app = 1;\n' > web/app.js
git init -q
git config user.email t@t
git config user.name t
git add -A
git commit -qm init
printf '\n# changed\n' >> server/calc.py
printf '\n// changed\n' >> web/app.js
printf '\n<!-- spec -->\n' >> .trustee/SPEC/spec.md
git add server/calc.py web/app.js .trustee/SPEC/spec.md

PYTHONPATH="$ROOT/scripts:$ROOT/scripts/control" python3 - <<'PY'
import sys
from pathlib import Path
import loopctl, paths

fail = 0

def say(msg):
    global fail
    print(f"[FAIL] {msg}")
    fail = 1

repos = paths.delivery_repos(Path.cwd())
if sorted(repos) != ["server", "web"]:
    say(f"交付仓识别不对：{repos}")
got = loopctl.staged_files()
want = [".trustee/SPEC/spec.md", "server/calc.py", "web/app.js"]
if got != want:
    say(f"staged_files 应为 {want}，实得 {got}")
if any("server/server/" in p or "web/web/" in p for p in got):
    say(f"端仓前缀被重复添加：{got}")
if len(got) != len(set(got)):
    say(f"staged_files 有重复项：{got}")
if fail == 0:
    print("[OK] 共仓多端 staged_files 按需求根归一路径：不重复加端仓前缀、不重复条目")
sys.exit(fail)
PY

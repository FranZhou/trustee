#!/bin/sh
# check_release 的负向回归：每类检查都要真能红，且声明被删/改写时不许静默跳过。
# 每个场景一份干净副本，场景之间不共享状态——否则"后一个拦住"可能只是前一个留下的错。
set -e
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
fail=0

new_copy() {
  d=$(mktemp -d)
  # 整仓复制：check_release 会数发布物、脚本数、模板数、用例集数。少复制一类
  # 文件，基线就会因为"缺少发布物"报错——那是夹具的问题，不是被测行为的问题。
  python3 - "$ROOT" "$d" <<'PY'
import shutil, sys
shutil.copytree(sys.argv[1], sys.argv[2], dirs_exist_ok=True,
                ignore=shutil.ignore_patterns(".git", "__pycache__", ".trustee"))
PY
  echo "$d"
}

run() {
  python3 "$ROOT/scripts/meta/check_release.py" --root "$1" 2>&1
}

VERSION=$(python3 - "$ROOT/SKILL.md" <<'PY'
import re, sys
from pathlib import Path
m = re.search(r"^version:\s*([0-9.]+)", Path(sys.argv[1]).read_text(encoding="utf-8"), re.M)
print(m.group(1) if m else "")
PY
)

expect_hit() {
  # $1=场景名 $2=输出 $3=期望出现的固定片段
  if printf '%s\n' "$2" | grep -F -q -- "$3"; then
    echo "[OK] $1"
  else
    echo "[FAIL] $1 — 期望出现『$3』，实得："
    printf '%s\n' "$2" | head -8
    fail=1
  fi
}

# 1) 基线。干净副本必须全过，否则下面的"拦住了"可能只是副本本身坏了。
d=$(new_copy)
if run "$d" >/dev/null 2>&1; then
  echo "[OK] 干净副本放行"
else
  echo "[FAIL] 干净副本就报错，后续断言不可信："
  run "$d" | head -8
  fail=1
fi
rm -rf "$d"

# 2) 版本不一致。SKILL.md 改版本而 README 徽章没跟：用户按徽章找 CHANGELOG 会翻错段。
d=$(new_copy)
GUARD_VERSION="$VERSION" python3 - "$d/SKILL.md" <<'PY'
import os, sys
from pathlib import Path
p = Path(sys.argv[1]); t = p.read_text(encoding="utf-8")
old = "version: " + os.environ.get("GUARD_VERSION", "")
assert old in t, f"SKILL.md 里找不到 {old!r}"
t = t.replace(old, "version: 0.0.0", 1)
p.write_text(t, encoding="utf-8")
PY
out=$(run "$d" || true)
expect_hit "版本不一致被拦" "$out" "≠ SKILL.md 版本 0.0.0"
rm -rf "$d"

# 3) CHANGELOG 四段缺失。升级读者要的是"我要动什么"，缺小节必须点名。
d=$(new_copy)
python3 - "$d/CHANGELOG.md" <<'PY'
import sys
from pathlib import Path
p = Path(sys.argv[1]); t = p.read_text(encoding="utf-8")
t = t.replace("### 验证", "### 验收记录", 1)
p.write_text(t, encoding="utf-8")
PY
out=$(run "$d" || true)
expect_hit "CHANGELOG 缺段被拦" "$out" "CHANGELOG 的 [$VERSION] 缺「验证」小节"
rm -rf "$d"

# 4) 数字漂移：checks 徽章、脚本数、模板数三处都是人写的，必须从目录读数来判。
d=$(new_copy)
python3 - "$d/README.md" <<'PY'
import re, sys
from pathlib import Path
p = Path(sys.argv[1]); t = p.read_text(encoding="utf-8")
t = re.sub(r"gates-\d+%20checks", "gates-99999%20checks", t, count=1)
t = re.sub(r"\d+ 个脚本", "999 个脚本", t, count=1)
t = re.sub(r"模板在 `assets/`（\d+ 个）", "模板在 `assets/`（999 个）", t, count=1)
p.write_text(t, encoding="utf-8")
PY
out=$(run "$d" || true)
expect_hit "checks 徽章漂移被拦" "$out" "README 徽章写 99999 checks"
expect_hit "脚本数漂移被拦" "$out" "README 的脚本数写 999"
expect_hit "模板数漂移被拦" "$out" "README 门禁段的模板数写 999"
rm -rf "$d"

# 5) 声明被删/改写：原先这些正则找不到时直接跳过，检查静默变成"通过"。
#    扫描锚点本身缺失必须报成问题，而不是放行。
d=$(new_copy)
python3 - "$d/README.md" "$d/SKILL.md" <<'PY'
import re, sys
from pathlib import Path
r = Path(sys.argv[1]); t = r.read_text(encoding="utf-8")
t = re.sub(r"\d+ checks, 0 unexpected", "445 checks passed", t, count=1)
t = re.sub(r"（\d+ 个用例集 / \d+ 条检查）", "（用例若干）", t, count=1)
t = re.sub(r"\d+ 个脚本", "若干脚本", t, count=1)
r.write_text(t, encoding="utf-8")
s = Path(sys.argv[2]); u = s.read_text(encoding="utf-8")
u = re.sub(r"\d+ 条(?:检查|用例)\s*/\s*\d+ 个用例集", "数量略", u, count=1)
s.write_text(u, encoding="utf-8")
PY
out=$(run "$d" || true)
expect_hit "缺示例输出声明被拦" "$out" "README 缺「N checks, 0 unexpected」示例输出"
expect_hit "缺目录树声明被拦" "$out" "README 目录树缺「（N 个用例集 / N 条检查）」声明"
expect_hit "缺 SKILL 计数声明被拦" "$out" "SKILL.md 缺「N 条检查 / N 个用例集」声明"
expect_hit "缺脚本数锚点被拦" "$out" "README 的脚本数找不到扫描锚点"
rm -rf "$d"

# 6) READER_OF 兑现：没声明读者、声明 ai 却不在 STAGE_READS——两种都要红。
d=$(new_copy)
python3 - "$d/scripts/paths.py" "$d/scripts/control/loopctl.py" <<'PY'
import re, sys
from pathlib import Path
p = Path(sys.argv[1]); t = p.read_text(encoding="utf-8")
t = re.sub(r'^    "spec\.md": "machine",.*\n', "", t, count=1, flags=re.M)
p.write_text(t, encoding="utf-8")
l = Path(sys.argv[2]); u = l.read_text(encoding="utf-8")
u = u.replace('"raw.md", "charter.md", "constraints.md", "requirements-checklist.md"',
              '"raw.md", "constraints.md", "requirements-checklist.md"', 1)
l.write_text(u, encoding="utf-8")
PY
out=$(run "$d" || true)
expect_hit "缺读者声明被拦" "$out" "工件 spec.md 没声明读者"
expect_hit "ai 读者不在 STAGE_READS 被拦" "$out" "charter.md 声明读者是 ai，但不在 loopctl.STAGE_READS 里"
rm -rf "$d"

# 7) 层表与说明表覆盖：缺 LAYER_OF 会静默落回 .trustee/<文件名>；缺 PURPOSE_OF 视图缺格。
d=$(new_copy)
python3 - "$d/scripts/paths.py" <<'PY'
import re, sys
from pathlib import Path
p = Path(sys.argv[1]); t = p.read_text(encoding="utf-8")
t = re.sub(r'^    "backcheck\.md": "L0",\n', "", t, count=1, flags=re.M)
t = re.sub(r'^    "lint\.txt": "本轮.*\n', "", t, count=1, flags=re.M)
p.write_text(t, encoding="utf-8")
PY
out=$(run "$d" || true)
expect_hit "缺 LAYER_OF 被拦" "$out" "工件 backcheck.md 没声明层"
expect_hit "缺 PURPOSE_OF 被拦" "$out" "工件 lint.txt 没有一句话说明"
rm -rf "$d"

# 8) 目录白名单：references 下不许随手建未登记的桶。
d=$(new_copy)
mkdir -p "$d/references/other"
out=$(run "$d" || true)
expect_hit "未登记桶被拦" "$out" "references/other/ 不在层目录与登记桶（DIR_GLOSS）里"
rm -rf "$d"

# 9) 门禁表与 paths.GATE_OF 对拍：文档表少写一个脚本，照表做的人就会漏跑那道检查。
d=$(new_copy)
python3 - "$d/references/control/loop-controller.md" <<'PY'
import sys
from pathlib import Path
p = Path(sys.argv[1]); t = p.read_text(encoding="utf-8")
t = t.replace("`check_convergence`（convergence.md）、", "", 1)
p.write_text(t, encoding="utf-8")
PY
out=$(run "$d" || true)
expect_hit "门禁表少脚本被拦" "$out" "loop-controller.md 的 VERIFY 门禁表与 paths.GATE_OF"
expect_hit "门禁表点名缺哪个脚本" "$out" "缺少 check_convergence"
rm -rf "$d"

# 10) 角色卡：卡与 loopctl.MODE_ROLES / paths.ROLE_CARDS 三方对拍。
#     卡缺固定小节 → 派单方拿不到完整契约；角色名在 loopctl 与卡之间漂了 → 该角色没有卡可读。
d=$(new_copy)
python3 - "$d/references/roles/designer.md" <<'INNER'
import sys
from pathlib import Path
p = Path(sys.argv[1]); t = p.read_text(encoding="utf-8")
t = t.replace("## 输出契约", "## 产出说明", 1)
p.write_text(t, encoding="utf-8")
INNER
out=$(run "$d" || true)
expect_hit "角色卡缺小节被拦" "$out" "角色卡 references/roles/designer.md 缺少固定小节：输出契约"
rm -rf "$d"

d=$(new_copy)
python3 - "$d/scripts/control/loopctl.py" <<'INNER'
import sys
from pathlib import Path
p = Path(sys.argv[1]); t = p.read_text(encoding="utf-8")
old = '"SURVEY": "Surveyor + 独立挑战者（新上下文 subagent）"'
assert old in t, "loopctl.MODE_ROLES 的 SURVEY 行变了，本用例的锚点需要同步"
t = t.replace(old, '"SURVEY": "Surveyor + 审查员（新上下文 subagent）"', 1)
p.write_text(t, encoding="utf-8")
INNER
out=$(run "$d" || true)
expect_hit "角色名漂移被拦" "$out" "MODE_ROLES 提到 ['审查员']"
expect_hit "角色卡多出角色被拦" "$out" "ROLE_CARDS 给 SURVEY 登记了 ['独立挑战者']"
rm -rf "$d"

exit $fail

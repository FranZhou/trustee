#!/bin/sh
# 索引守卫的两向回归：表必须能被重新生成（手改要拦），且不能落后于目录（漏登要拦）。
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

# 1) 基线。干净副本必须全过：否则下面两个"拦住了"可能只是副本本身有问题，
#    测试会变成"永远红"，红得没有信息量。
d1=$(new_copy)
if run "$d1" >/dev/null 2>&1; then
  echo "[OK] 干净副本放行"
else
  echo "[FAIL] 干净副本就报错，后续断言不可信："
  run "$d1" | head -5
  fail=1
fi

# 2) 漏登。新增一篇文档但不登记，它不进入任何加载路径。
d2=$(new_copy)
printf '# 孤儿文档\n\n没登记进 CROSS_DOCS。\n' > "$d2/references/orphan-note.md"
out=$(run "$d2" || true)
if echo "$out" | grep -q "没有登记（CROSS_DOCS / GUIDE_OF）"; then
  echo "[OK] 未登记文档被拦"
else
  echo "[FAIL] 未登记文档没被拦："
  echo "$out" | head -5
  fail=1
fi

# 3) 手改。往表 A 里塞一行不存在的阶段，文档与代码就此分叉。
d3=$(new_copy)
python3 - "$d3/references/DOC-MAP.md" <<'PY'
import sys
from pathlib import Path
p = Path(sys.argv[1])
t = p.read_text(encoding="utf-8")
t = t.replace("| AS-IS | **SURVEY**",
              "| 伪造 | **FAKE** | — | — | — | — | — |\n| AS-IS | **SURVEY**", 1)
p.write_text(t, encoding="utf-8")
PY
out=$(run "$d3" || true)
if echo "$out" | grep -q "与 paths.py 不一致"; then
  echo "[OK] 手改表被拦"
else
  echo "[FAIL] 手改表没被拦："
  echo "$out" | head -5
  fail=1
fi

# 4) 脚本位于错误层级。目录就是结构：表里写 L1，文件就必须在 L1/——否则"每层有哪些
#    东西"这张表从第一行起就不可信，而人不会去逐个核对 22 个文件。
d4=$(new_copy)
mv "$d4/scripts/L1/check_spec.py" "$d4/scripts/L4/check_spec.py"
out=$(run "$d4" || true)
if echo "$out" | grep -q "声明 L1，实际在 L4"; then
  echo "[OK] 脚本位于错误层级被拦"
else
  echo "[FAIL] 脚本位于错误层级没被拦："
  echo "$out" | head -5
  fail=1
fi

# 5) 文档位于错误层级。跨层规则被归入单层目录，也是一种"表与实物分离"。
d5=$(new_copy)
mkdir -p "$d5/references/L2"
mv "$d5/references/crosscut/layer-model.md" "$d5/references/L2/layer-model.md"
out=$(run "$d5" || true)
if echo "$out" | grep -q "没有登记（CROSS_DOCS / GUIDE_OF）"; then
  echo "[OK] 文档位于错误层级被拦"
else
  echo "[FAIL] 文档位于错误层级没被拦："
  echo "$out" | head -5
  fail=1
fi

rm -rf "$d1" "$d2" "$d3" "$d4" "$d5"
exit $fail

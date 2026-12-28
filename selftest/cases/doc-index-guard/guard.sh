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
import os, shutil, sys
def _ignore(src, names):
    skip = {".git", "__pycache__"}
    if os.path.abspath(src) == os.path.abspath(sys.argv[1]):
        skip.add(".trustee")  # 只跳仓库根的工作态；夹具里的 .trustee/ 是待测数据
    return [n for n in names if n in skip]
shutil.copytree(sys.argv[1], sys.argv[2], dirs_exist_ok=True, ignore=_ignore)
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
if echo "$out" | grep -q "未被任何索引收录"; then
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
t = t.replace("| **CHARTER** |",
              "| **FAKE** | — | — | — | — | — |\n| **CHARTER** |", 1)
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

# 4) 脚本位于错误桶。目录就是结构：表里写 SPEC，文件就必须在 SPEC/——否则"每个桶有
#    哪些东西"这张表从第一行起就不可信，而人不会去逐个核对 22 个文件。
d4=$(new_copy)
mv "$d4/scripts/SPEC/check_spec.py" "$d4/scripts/VERIFY/check_spec.py"
out=$(run "$d4" || true)
if echo "$out" | grep -q "引用了不存在的路径 scripts/SPEC/check_spec.py" \
   || echo "$out" | grep -q "与登记不一致"; then
  echo "[OK] 脚本位于错误桶被拦"
else
  echo "[FAIL] 脚本位于错误桶没被拦："
  echo "$out" | head -5
  fail=1
fi

# 5) 文档位于错误桶。跨阶段规则被归入单阶段目录，也是一种"表与实物分离"。
d5=$(new_copy)
mkdir -p "$d5/references/DESIGN"
mv "$d5/references/crosscut/layer-model.md" "$d5/references/DESIGN/layer-model.md"
out=$(run "$d5" || true)
if echo "$out" | grep -q "引用了不存在的路径 crosscut/layer-model.md"; then
  echo "[OK] 文档位于错误桶被拦"
else
  echo "[FAIL] 文档位于错误桶没被拦："
  echo "$out" | head -5
  fail=1
fi

rm -rf "$d1" "$d2" "$d3" "$d4" "$d5"
exit $fail

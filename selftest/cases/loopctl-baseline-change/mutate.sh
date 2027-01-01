#!/bin/sh
# 把登记改成一条基线里根本不存在的用例：证明 loopctl 每次都重读验收契约，
# 不会把上一次的豁免额度留成永久后门。
python3 - "$1" <<'PY'
import sys
from pathlib import Path
p = Path(".trustee/DESIGN/gwt.md")
t = p.read_text(encoding="utf-8")
t = t.replace("tests.test_core.TestInterval.test_overlaps_touching_endpoints_count",
              "tests.test_core.TestInterval.test_never_existed")
p.write_text(t, encoding="utf-8")
PY

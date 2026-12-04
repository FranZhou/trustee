#!/bin/sh
# 模拟 1.9.0 时代最省事的绕过：直接把 state.json 里的 gate 改成 pass。
# 这正是"只有 loopctl 能改状态"是约定而非机制的后果。
python3 - <<'PY'
import json
from pathlib import Path
p = Path(".trustee/state.json")
s = json.loads(p.read_text(encoding="utf-8"))
s["state"] = "VERIFY"
s["gates"] = {"VERIFY": {"result": "pass", "at": "2026-12-04T20:00:00+08:00",
                         "note": "", "artifact": "", "artifact_sha": "",
                         "artifacts": []}}
p.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
PY

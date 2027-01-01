#!/bin/sh
# 还原基线后按场景改写账本/审计，供 expect.json 逐条断言失败口径。
set -e
mkdir -p .trustee/SURVEY
cp base/survey-ledger.md .trustee/SURVEY/survey-ledger.md
cp base/reality-audit.md .trustee/SURVEY/reality-audit.md
cp base/baseline_tests.txt .trustee/SURVEY/baseline_tests.txt
python3 - "$1" <<'PY'
import sys
from pathlib import Path

sc = sys.argv[1]
led = Path(".trustee/SURVEY/survey-ledger.md")
aud = Path(".trustee/SURVEY/reality-audit.md")
base = Path(".trustee/SURVEY/baseline_tests.txt")

def sub(path, old, new, count=1):
    t = path.read_text(encoding="utf-8")
    if old not in t:
        raise SystemExit(f"[mutate] 场景 {sc} 未命中：{old!r}")
    path.write_text(t.replace(old, new, count), encoding="utf-8")

if sc == "no-q":
    sub(led, "## 检索记录", "## 检索日志")
elif sc == "no-h":
    sub(led, "## 候选命中", "## 候选列表")
elif sc == "no-beh":
    sub(led, "## 行为证据", "## 行为记录")
elif sc == "no-chal":
    sub(led, "## 独立挑战", "## 挑战记录")
elif sc == "raw-missing":
    sub(led, "`evidence/q-03.txt`", "`evidence/nope.txt`")
elif sc == "count-wrong":
    sub(led, "| `evidence/q-01.txt` | 2 |", "| `evidence/q-01.txt` | 1 |")
elif sc == "cat-missing":
    t = "\n".join(ln for ln in led.read_text(encoding="utf-8").splitlines()
                  if not ln.startswith("| Q-13 |"))
    led.write_text(t + "\n", encoding="utf-8")
elif sc == "cat-bad":
    sub(led, "| 0 | 可观测性与运维资产 |", "| 0 | 随便分类 |")
elif sc == "disp-empty":
    sub(led, "| H-04 | `src/app.py:8` | Q-01 | 无关 |", "| H-04 | `src/app.py:8` | Q-01 |  |")
elif sc == "change-no-c":
    sub(led, "| H-01 | `src/app.py:1` | Q-01 | 改 | C-01 |",
        "| H-01 | `src/app.py:1` | Q-01 | 改 | `src/app.py:1` |")
elif sc == "src-missing":
    sub(led, "| H-01 | `src/app.py:1` | Q-01 |", "| H-01 | `src/app.py:1` | Q-99 |")
elif sc == "basis-missing":
    sub(aud, "- 账本依据：H-01\n", "")
elif sc == "basis-mismatch":
    sub(aud, "- 账本依据：H-01", "- 账本依据：H-02")
elif sc == "beh-bad-anchor":
    sub(led, "| C-01 | test_alpha |", "| C-01 | test_nonexistent |")
elif sc == "beh-fail-anchor":
    base.write_text(base.read_text(encoding="utf-8")
                    + "test_broken (tests.test_app.AppTest.test_broken) ... FAIL\n",
                    encoding="utf-8")
    sub(led, "| C-01 | test_alpha |", "| C-01 | test_broken |")
elif sc == "beh-missing":
    t = "\n".join(ln for ln in led.read_text(encoding="utf-8").splitlines()
                 if not ln.startswith("| C-02 |"))
    led.write_text(t + "\n", encoding="utf-8")
elif sc == "chal-sample-bad":
    sub(led, "- 抽查条目：Q-01、H-02、C-01、REG-01", "- 抽查条目：Q-01、C-99")
elif sc == "chal-method-flat":
    sub(led, "- 挑战方式：抽查 Q-01 原始输出并重跑 `grep -n \"def run\" src/app.py`；抽查探针 `evidence/probe-c02.txt`",
        "- 挑战方式：随便看了看")
elif sc == "chal-writeback-no-anchor":
    sub(led, "- 缺口与回写：无 — 抽查 4 条与重查 1 条均未发现缺口",
        "- 缺口与回写：有缺口后续补")
elif sc == "chal-conclusion-empty":
    sub(led, "- 结论：抽查一致，命中数与原始输出行数对得上", "- 结论：")
elif sc == "ind-missing":
    t = "\n".join(ln for ln in led.read_text(encoding="utf-8").splitlines()
                 if not ln.startswith("- 独立性："))
    led.write_text(t + "\n", encoding="utf-8")
elif sc == "ind-bad":
    sub(led, "- 独立性：独立 — 载体：夹具-新上下文", "- 独立性：独立")
elif sc == "ind-degraded":
    sub(led, "- 独立性：独立 — 载体：夹具-新上下文",
        "- 独立性：降级（同上下文）— 原因：当前环境只能同上下文")
elif sc == "add-recheck-missing":
    sub(aud, "- 行为证据：基线测试 test_alpha",
        "- 变更分类：新增\n- 行为证据：基线测试 test_alpha")
    t = "\n".join(ln for ln in led.read_text(encoding="utf-8").splitlines()
                  if not ln.startswith("- 新增项反证："))
    led.write_text(t + "\n", encoding="utf-8")
elif sc == "add-recheck-uncovered":
    sub(aud, "- 行为证据：基线测试 test_alpha",
        "- 变更分类：新增\n- 行为证据：基线测试 test_alpha")
    sub(aud, "- 行为证据：探针输出",
        "- 变更分类：新增\n- 行为证据：探针输出")
    sub(led, "- 新增项反证：无（本轮无新增项）",
        "- 新增项反证：C-01（换词 `grep -rn \"alpha\" src/` 命中 0 处 → 维持新增）")
elif sc == "add-recheck-no-anchor":
    sub(aud, "- 行为证据：基线测试 test_alpha",
        "- 变更分类：新增\n- 行为证据：基线测试 test_alpha")
    sub(led, "- 新增项反证：无（本轮无新增项）",
        "- 新增项反证：C-01 已经反查过了，确实没有现成的实现")
elif sc == "add-recheck-ok":
    sub(aud, "- 行为证据：基线测试 test_alpha",
        "- 变更分类：新增\n- 行为证据：基线测试 test_alpha")
    sub(led, "- 新增项反证：无（本轮无新增项）",
        "- 新增项反证：C-01（换词 `grep -rn \"alpha\" src/` 命中 0 处；从入口查无现成能力 → 维持新增）")
else:
    raise SystemExit(f"[mutate] 未知场景 {sc}")
PY

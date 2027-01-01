#!/usr/bin/env python3
"""SURVEY 语义字段回归：位置事实之外，行为链、证据与意图必须真的被门禁读取。

锁住的反向变异（每一条都必须被 check_reality.py 拒绝，而不是靠 AI 自觉）：
  - 删掉 / 掏空「现状语义」或去掉 `→` 行为链
  - 删掉「行为证据」或只写「已阅读源码」
  - 「意图判定」写成 `有意` 却不给依据 / 依据不可追溯
  - `不确定` 不给待确认问题
  - 调整项删掉「活跃性」/ 只贴 `开关` 不写条件
  - 正向变体（不确定带问题、开关带条件）必须放行
  - 删掉/写坏「现有能力地图」「需求现状盘查」必须被拦
  - 传 `--spec` 时 spec.md 的每条 RS 都必须有现状结论
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CHECKER = ROOT / "scripts" / "SURVEY" / "check_reality.py"

BASE = """# REALITY AUDIT — 语义字段回归

## 基线快照

- 分支 / commit：abc123
- 全量测试命令：pytest tests/ -q
- 基线日志：baseline_tests.txt（2 个 case）
- 基线结果：2 passed, 0 failed
- 基线构建：PASS

## 勘察范围

- 本轮改动片：SL-01 → 目录 `src/` 与 `tests/`（夹具）
- 本轮沿用片（只查接口面）：无
- 排除项：无（夹具）

## 现有能力地图

| 能力 | 代码叫法/别名 | 位置 | 现状语义 | 判定 |
|---|---|---|---|---|
| 回调处理（夹具） | handle / callback | `src/app.py:1` | 校验签名后写日志并返回确认（夹具） | 可复用 |

## 需求现状盘查

| 需求 | 需求点 | 结论 | 依据 |
|---|---|---|---|
| RS-01 | 回调支持幂等键 | 需开发 | C-01 |

## C-01 — 回调签名调整

- parent：RS-01
- 对应设计单元：DS-01
- 需求侧：RS-01 回调支持幂等键
- 现状侧：src/app.py:1 `handle()` 只按签名验回调
- 勘察证据：`grep -n "def handle" src/app.py` 命中 1 处
- 变更分类：调整
- 判定依据：既有入口可复用但无法判重，属调整
- 现状语义：支付回调 → `handle()` → 验签后写日志并返回确认；重复回调会重复处理（无判重分支）
- 行为证据：基线测试 test_handle 覆盖验签路径；`grep -n "handle" src/app.py` 命中调用点
- 意图判定：有意（依据：test_handle 锁定当前验签语义，保留兼容）
- 活跃性：活跃 — 回调 Happy Path 入口
- 回归契约：REG-01
- 回归验证：基线测试 test_handle 须仍 PASS

### Blast Radius（调整项必填，六层逐层写）

- R1 直接调用方：1 处 — 依据：`grep -n "handle" src/app.py` — 回归点：REG-01
- R2 协议/继承：无 — 依据：无接口实现 — 回归点：不需
- R3 状态/事件：无 — 依据：无订阅 — 回归点：不需
- R4 数据：回调日志表 — 依据：src/app.py:1 写日志 — 回归点：REG-01
- R5 构建/接口：无 public 变化 — 依据：模块内函数 — 回归点：构建
- R6 测试：test_handle — 依据：tests 目录 — 回归点：基线测试须仍 PASS

## Regression Invariant 清单

| REG | 变更项 | 保护的老行为 | 证据钩子 | 证据强度要求 |
|---|---|---|---|---|
| REG-01 | C-01 | 老回调仍按签名验签 | test_handle | auto |

## 改动后核对

- [x] 全量测试命令与基线快照一致
"""

BASELINE = (
    "Test Case '-[AppTests testHandle]' passed (0.001 seconds).\n"
    "Test Case '-[AppTests testOther]' passed (0.002 seconds).\n"
)

# (名称, 替换函数或旧串→新串列表, 期望退出码, 期望输出子串)
CASES = [
    ("正例：四类语义字段齐全放行", [], 0, None),
    ("删掉现状语义被拦", [("- 现状语义：支付回调 → `handle()` → 验签后写日志并返回确认；重复回调会重复处理（无判重分支）\n", "")], 1, "缺『现状语义』"),
    ("现状语义没有行为链箭头被拦", [("支付回调 → `handle()` → 验签后写日志并返回确认", "调用了 handle 函数")], 1, "缺『现状语义』"),
    ("删掉行为证据被拦", [("- 行为证据：基线测试 test_handle 覆盖验签路径；`grep -n \"handle\" src/app.py` 命中调用点\n", "")], 1, "『行为证据』缺可核对锚点"),
    ("行为证据只写已阅读源码被拦", [("基线测试 test_handle 覆盖验签路径；`grep -n \"handle\" src/app.py` 命中调用点", "已阅读源码")], 1, "『行为证据』缺可核对锚点"),
    ("意图判定有意无依据被拦", [("意图判定：有意（依据：test_handle 锁定当前验签语义，保留兼容）", "意图判定：有意（觉得就是这样）")], 1, "必须写『依据"),
    ("意图判定有意依据不可追溯被拦", [("意图判定：有意（依据：test_handle 锁定当前验签语义，保留兼容）", "意图判定：有意（依据：感觉不会有人改）")], 1, "缺可核对锚点"),
    ("意图判定不确定无待确认问题被拦", [("意图判定：有意（依据：test_handle 锁定当前验签语义，保留兼容）", "意图判定：不确定（以后再看）")], 1, "待确认"),
    ("调整项删掉活跃性被拦", [("- 活跃性：活跃 — 回调 Happy Path 入口\n", "")], 1, "缺『活跃性』"),
    ("活跃性开关不写条件被拦", [("活跃性：活跃 — 回调 Happy Path 入口", "活跃性：开关")], 1, "需补条件"),
    ("正例：不确定带待确认问题放行", [("意图判定：有意（依据：test_handle 锁定当前验签语义，保留兼容）", "意图判定：不确定（待确认：是否有旧客户端依赖该签名）"), ("活跃性：活跃 — 回调 Happy Path 入口", "活跃性：开关（默认关闭，仅灰度租户开启）")], 0, None),
    ("删掉现有能力地图被拦", [("""## 现有能力地图

| 能力 | 代码叫法/别名 | 位置 | 现状语义 | 判定 |
|---|---|---|---|---|
| 回调处理（夹具） | handle / callback | `src/app.py:1` | 校验签名后写日志并返回确认（夹具） | 可复用 |

""", "")], 1, "缺少『现有能力地图』"),
    ("能力地图判定非法被拦", [("| 校验签名后写日志并返回确认（夹具） | 可复用 |", "| 校验签名后写日志并返回确认（夹具） | 也许能用 |")], 1, "判定不合法"),
    ("删掉需求现状盘查被拦", [("""## 需求现状盘查

| 需求 | 需求点 | 结论 | 依据 |
|---|---|---|---|
| RS-01 | 回调支持幂等键 | 需开发 | C-01 |

""", "")], 1, "缺少『需求现状盘查』"),
    ("需求盘查结论非法被拦", [("| RS-01 | 回调支持幂等键 | 需开发 | C-01 |", "| RS-01 | 回调支持幂等键 | 待定 | C-01 |")], 1, "结论不合法"),
    ("需求盘查缺依据被拦", [("| RS-01 | 回调支持幂等键 | 需开发 | C-01 |", "| RS-01 | 回调支持幂等键 | 需开发 | 以后再看 |")], 1, "缺可核对依据"),
    ("删掉勘察范围被拦", [("""## 勘察范围

- 本轮改动片：SL-01 → 目录 `src/` 与 `tests/`（夹具）
- 本轮沿用片（只查接口面）：无
- 排除项：无（夹具）

""", "")], 1, "缺少『勘察范围』"),
    ("勘察范围太空被拦", [("""- 本轮改动片：SL-01 → 目录 `src/` 与 `tests/`（夹具）
- 本轮沿用片（只查接口面）：无
- 排除项：无（夹具）""", "- 看情况")], 1, "『勘察范围』太空"),
    ("勘察范围缺锚点被拦", [("- 本轮改动片：SL-01 → 目录 `src/` 与 `tests/`（夹具）", "- 本轮改动片：把整个系统相关的地方都看一遍")], 1, "『勘察范围』缺可核对锚点"),
    ("勘察范围本轮改动片太短被拦", [("- 本轮改动片：SL-01 → 目录 `src/` 与 `tests/`（夹具）", "- 本轮改动片：src/")], 1, "『本轮改动片』写得太空"),
]

SPEC_CASES = [
    ("传 --spec 时未覆盖的 RS 被拦", "### RS-01 — 回调\n\n### RS-02 — 节流\n", 1, "RS-02 未出现在『需求现状盘查』"),
    ("传 --spec 且全部覆盖放行", "### RS-01 — 回调\n", 0, None),
]


def run(doc: str, spec: str | None = None) -> subprocess.CompletedProcess[str]:
    with tempfile.TemporaryDirectory(prefix="trustee-sem-") as td:
        d = Path(td)
        (d / "src").mkdir()
        (d / "src" / "app.py").write_text("def handle(event):\n    return 'ok'\n", encoding="utf-8")
        (d / "baseline_tests.txt").write_text(BASELINE, encoding="utf-8")
        (d / "reality-audit.md").write_text(doc, encoding="utf-8")
        cmd = [sys.executable, str(CHECKER), "reality-audit.md"]
        if spec is not None:
            (d / "spec.md").write_text(spec, encoding="utf-8")
            cmd += ["--spec", "spec.md"]
        return subprocess.run(cmd, cwd=d, text=True, capture_output=True, timeout=60)


def main() -> int:
    failed = 0
    for name, subs, want_rc, want_sub in CASES:
        doc = BASE
        for old, new in subs:
            if old not in doc:
                print(f"[FAIL] {name}: 夹具里找不到待替换片段 {old[:24]!r}")
                failed += 1
                break
            doc = doc.replace(old, new, 1)
        else:
            proc = run(doc)
            out = proc.stdout + proc.stderr
            if proc.returncode != want_rc:
                print(f"[FAIL] {name}: exit={proc.returncode} want={want_rc}\n{out[:300]}")
                failed += 1
            elif want_sub and want_sub not in out:
                print(f"[FAIL] {name}: 输出缺少『{want_sub}』\n{out[:300]}")
                failed += 1
            else:
                print(f"[OK] {name}")
    for name, spec, want_rc, want_sub in SPEC_CASES:
        proc = run(BASE, spec)
        out = proc.stdout + proc.stderr
        if proc.returncode != want_rc:
            print(f"[FAIL] {name}: exit={proc.returncode} want={want_rc}\n{out[:300]}")
            failed += 1
        elif want_sub and want_sub not in out:
            print(f"[FAIL] {name}: 输出缺少『{want_sub}』\n{out[:300]}")
            failed += 1
        else:
            print(f"[OK] {name}")
    if failed:
        print(f"[FAIL] reality-semantics: {failed} 项不符合期望")
        return 1
    print("[OK] reality-semantics：语义字段正向放行、负向偷工减料全部被拦")
    return 0


if __name__ == "__main__":
    sys.exit(main())

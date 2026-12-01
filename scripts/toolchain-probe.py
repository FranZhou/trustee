#!/usr/bin/env python3
"""工具能力探针：CHARTER 阶段探测本机真实可用的验证手段，输出能力矩阵。

AI 不该假设 build/test/simulator 都能跑。本机实证（2026-12-02）：
  - swift build 默认沙箱下失败，需 --disable-sandbox
  - swift test 需 DEVELOPER_DIR 指向 Xcode，CLT 下 XCTest 无法解析
  - iOS 模拟器 runtime 可能 unavailable → UI 走查证据拿不到

用法:
  python3 toolchain-probe.py [--json]

输出各能力的 AVAILABLE / UNAVAILABLE / DEGRADED 及建议命令，供 CHARTER.md 记录。
探针只读，不修改系统设置（用 DEVELOPER_DIR 环境变量，不改 xcode-select）。
"""

from __future__ import annotations
import json
import os
import shutil
import subprocess
import sys

XCODE_DEV = "/Applications/Xcode.app/Contents/Developer"


def run(cmd: list[str], env: dict | None = None, timeout: int = 25) -> tuple[int, str]:
    e = dict(os.environ)
    if env:
        e.update(env)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=e)
        return r.returncode, (r.stdout + r.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as ex:
        return 1, str(ex)


def probe() -> list[dict]:
    results: list[dict] = []

    # Swift 版本
    rc, out = run(["swift", "--version"])
    results.append({
        "capability": "Swift 工具链",
        "status": "AVAILABLE" if rc == 0 else "UNAVAILABLE",
        "detail": out.splitlines()[0] if out else "",
        "command": "swift --version",
    })

    # Xcode developer dir（不修改系统默认，仅报告）
    if os.path.isdir(XCODE_DEV):
        rc, out = run(["xcodebuild", "-version"], env={"DEVELOPER_DIR": XCODE_DEV})
        results.append({
            "capability": "Xcode 完整工具链",
            "status": "AVAILABLE" if rc == 0 else "DEGRADED",
            "detail": " / ".join(out.splitlines()[:2]),
            "command": f"DEVELOPER_DIR={XCODE_DEV} xcodebuild -version",
            "note": "CLT 默认不含 XCTest；测试须用 DEVELOPER_DIR 指向 Xcode",
        })
    else:
        results.append({
            "capability": "Xcode 完整工具链",
            "status": "UNAVAILABLE",
            "detail": "未找到 /Applications/Xcode.app",
            "command": "",
        })

    # SPM 沙箱
    rc, out = run(["swift", "--version"])  # 占位：沙箱需在项目内测，这里只报告已知约束
    results.append({
        "capability": "SPM 构建沙箱",
        "status": "DEGRADED",
        "detail": "受限环境需 --disable-sandbox（sandbox_apply: Operation not permitted）",
        "command": "swift build --disable-sandbox",
        "note": "在项目根目录实测；若加参数仍失败则标记 UNAVAILABLE",
    })

    # iOS 模拟器
    rc, out = run(
        ["xcrun", "simctl", "list", "devices", "available"],
        env={"DEVELOPER_DIR": XCODE_DEV} if os.path.isdir(XCODE_DEV) else None,
    )
    has_runtime = "SimRuntime" in out and "-- Unavailable" not in out.split("Devices")[-1][:200]
    available_devices = [ln for ln in out.splitlines() if ln.strip().startswith("iPhone")]
    results.append({
        "capability": "iOS 模拟器",
        "status": "AVAILABLE" if available_devices else "UNAVAILABLE",
        "detail": f"可用设备 {len(available_devices)} 台" if available_devices else "runtime unavailable（UI 走查证据不可得）",
        "command": "xcrun simctl list devices available",
        "note": "不可用时，视觉/交互类验收契约 须改写为 Swift 层可断言形式，或登记为不可验证并升级",
    })

    # 常用搜索工具
    for tool in ("rg", "grep"):
        found = shutil.which(tool) is not None
        results.append({
            "capability": f"搜索工具 {tool}",
            "status": "AVAILABLE" if found else "UNAVAILABLE",
            "detail": shutil.which(tool) or "",
            "command": f'{tool} "symbol" Sources/',
        })

    # ---- 可选增强：成熟外部检查工具（不装也能跑，装了门禁更硬）----
    # 采纳理由与替代关系见 references/tooling-map.md
    external = [
        ("vale", "文档词表类检查（INCOSE R7/R8/R9），接管模糊词与逃生条款",
         "vale --config=assets/vale/.vale.ini spec.md"),
        ("muter", "Swift 变异测试：证明断言不是照着实现写的",
         "muter --files-to-mutate Sources/"),
        ("oft", "OpenFastTrace 严格追溯（revision/predated/outdated）",
         "oft trace doc src"),
        ("swiftlint", "Swift 静态检查，L4 辅助门禁",
         "swiftlint lint --quiet"),
    ]
    for tool, purpose, cmd in external:
        found = shutil.which(tool)
        results.append({
            "capability": f"外部工具·{tool}",
            "status": "AVAILABLE" if found else "UNAVAILABLE",
            "detail": purpose + (f"｜{found}" if found
                                 else "｜未安装，降级为脚本自带规则"),
            "command": cmd,
        })

    return results


def main() -> int:
    rows = probe()
    if "--json" in sys.argv:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        print("=== 工具能力矩阵（CHARTER 阶段记录到 AGENTS.md）===")
        for r in rows:
            mark = {"AVAILABLE": "OK ", "DEGRADED": "!! ", "UNAVAILABLE": "XX "}[r["status"]]
            print(f"[{mark}] {r['capability']}: {r['detail']}")
            if r.get("command"):
                print(f"       命令: {r['command']}")
            if r.get("note"):
                print(f"       注意: {r['note']}")
        print("\n提示：本矩阵是本机快照，换机器/换 Xcode 版本须重跑。")
    return 0


if __name__ == "__main__":
    sys.exit(main())

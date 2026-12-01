#!/usr/bin/env python3
"""平台检测：识别项目平台并给出应加载的适配包。

用法: python3 detect_platform.py <项目根目录>
成功输出识别结果（exit=0）；无法识别任何平台输出问题（exit=1）。

设计目标: 适配层的确定性入口。CHARTER 阶段先跑本脚本，
再按输出的适配包路径加载平台包。绝不靠 AI 猜平台。
"""

from __future__ import annotations
import sys
from pathlib import Path

# 识别信号 → (平台名, 适配包相对路径)。顺序即优先级，多命中时全部报告。
ADAPTERS = [
    ("ios", "references/adapters/ios.md", [
        "*.xcodeproj", "*.xcworkspace", "Package.swift",
    ]),
    ("android", "references/adapters/android.md", [
        "build.gradle", "build.gradle.kts", "settings.gradle",
    ]),
    ("web-js", "references/adapters/web.md", [
        "package.json",
    ]),
    ("server-python", "references/adapters/server.md", [
        "pyproject.toml", "requirements.txt",
    ]),
    ("server-go", "references/adapters/server.md", [
        "go.mod",
    ]),
    ("server-rust", "references/adapters/server.md", [
        "Cargo.toml",
    ]),
]


def main() -> int:
    if len(sys.argv) != 2:
        print("用法: python3 detect_platform.py <项目根目录>")
        return 2
    root = Path(sys.argv[1])
    if not root.is_dir():
        print(f"[ERROR] 目录不存在: {root}")
        return 2

    hits: list[tuple[str, str, str]] = []
    for platform, adapter, signals in ADAPTERS:
        for sig in signals:
            matches = list(root.glob(sig))
            if matches:
                hits.append((platform, adapter, sig))
                break

    swift_files = list(root.rglob("*.swift"))
    if swift_files and not any(h[0] == "ios" for h in hits):
        hits.append(("ios", "references/adapters/ios.md", "*.swift(rglob)"))

    if not hits:
        print(f"[PLATFORM CHECK FAILED] {root} — 未识别出任何已支持的平台信号")
        print("  已支持的信号: *.xcodeproj / Package.swift / build.gradle / package.json / pyproject.toml / go.mod / Cargo.toml / *.swift")
        return 1

    for platform, adapter, sig in hits:
        print(f"platform={platform}  signal={sig}  adapter={adapter}")

    primary = hits[0][0]
    if len({h[0] for h in hits}) > 1:
        print(f"注意: 多平台命中，主平台按第一信号判定为 {primary}；"
              f"冲突时在 CHARTER 写明各平台分工。")
    print(f"next: 加载 {hits[0][1]} 并跑 toolchain-probe.py 记录能力矩阵")
    return 0


if __name__ == "__main__":
    sys.exit(main())

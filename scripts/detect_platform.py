#!/usr/bin/env python3
"""平台检测：识别项目平台并给出应加载的适配包。

用法: python3 detect_platform.py <项目根目录> [--json]
成功输出识别结果（exit=0）；无法识别任何平台、或识别到的平台没有适配包（exit=1）。

设计目标: 适配层的确定性入口。CHARTER 阶段先跑本脚本，
再按输出的适配包路径加载平台包。绝不靠 AI 猜平台。

原则：只报告**真实存在**的适配包。检测到平台但适配包缺失时明确失败，
而不是给出一个打开就是 404 的路径——那比"不支持"更糟，因为它看起来可用。
"""

from __future__ import annotations
import json
import sys
from pathlib import Path

# 识别信号 → 平台。顺序即优先级，多命中时全部报告。
# signals 是「工程文件」：有它才能确定构建/测试怎么跑，优先级最高。
# fallback 是「裸源码后缀」：只在完全没有工程文件时才启用。
#   不能把源码后缀并进 signals —— 一个 Go 仓库里带个 tools/gen.py 就会被判成 Python，
#   而 Python 在列表里排在 Go 前面。
PLATFORMS = [
    {"name": "ios", "signals": ["*.xcodeproj", "*.xcworkspace", "Package.swift"], "fallback": "*.swift"},
    # Android 以 AndroidManifest.xml 为准，不以 build.gradle 为准：后者纯 Java 工程也有。
    # rglob 覆盖 app/src/main/AndroidManifest.xml 这种不在根目录的布局。
    {"name": "android", "signals": ["AndroidManifest.xml"], "fallback": "AndroidManifest.xml"},
    # Java 与 Android 共用 build.gradle：unless 让 Android 工程不被误判成纯 Java
    {"name": "java", "signals": ["pom.xml", "build.gradle", "build.gradle.kts", "gradlew", "mvnw"],
     "unless": ["AndroidManifest.xml", "**/AndroidManifest.xml"]},
    {"name": "web-js", "signals": ["package.json"], "fallback": "*.js"},
    # 单文件脚本是最常见的「简单工程」形态：没有 pyproject 也仍然是 Python
    {"name": "python", "signals": ["pyproject.toml", "requirements.txt", "setup.py", "Pipfile"],
     "fallback": "*.py"},
    {"name": "go", "signals": ["go.mod"], "fallback": "*.go"},
    {"name": "rust", "signals": ["Cargo.toml"], "fallback": "*.rs"},
]

ADAPTER_DIR = Path(__file__).resolve().parent.parent / "references" / "adapters"


def adapter_path(platform: str) -> Path:
    return ADAPTER_DIR / f"{platform}.md"


def adapter_rel(platform: str) -> str:
    return f"references/adapters/{platform}.md"


def _hit(p: dict, signal: str, kind: str) -> dict:
    return {
        "platform": p["name"],
        "signal": signal,
        "kind": kind,          # manifest | source
        "adapter": adapter_rel(p["name"]),
        "ready": adapter_path(p["name"]).exists(),
    }


def detect_platforms(root: Path) -> list[dict]:
    """返回 [{platform, signal, kind, adapter, ready}]，按 PLATFORMS 顺序。

    两轮：先找工程文件；一个工程文件都没有时才退到源码后缀。
    这样「有构建系统的项目」不会被顺手放进来的源码文件抢走判定。
    """
    hits: list[dict] = []
    usable = []
    for p in PLATFORMS:
        # unless 命中即跳过：共用同一构建文件的两个平台靠它分开（Android vs 纯 Java）
        if any(list(root.glob(u)) for u in p.get("unless", [])):
            continue
        usable.append(p)

    for p in usable:
        for sig in p["signals"]:
            if list(root.glob(sig)):
                hits.append(_hit(p, sig, "manifest"))
                break
    if hits:
        return hits

    for p in usable:
        fb = p.get("fallback")
        if not fb:
            continue
        if list(root.rglob(fb)):
            hits.append(_hit(p, f"{fb}(源码)", "source"))
    return hits


def main() -> int:
    args = [a for a in sys.argv[1:] if a != "--json"]
    if len(args) != 1:
        print("用法: python3 detect_platform.py <项目根目录> [--json]")
        return 2
    root = Path(args[0])
    if not root.is_dir():
        print(f"[ERROR] 目录不存在: {root}")
        return 2

    hits = detect_platforms(root)

    if "--json" in sys.argv:
        print(json.dumps({"root": str(root), "platforms": hits}, ensure_ascii=False, indent=2))
        return 0 if any(h["ready"] for h in hits) else 1

    if not hits:
        print(f"[PLATFORM CHECK FAILED] {root} — 未识别出任何已支持的平台信号")
        print("  已注册信号: " + " / ".join(
            ", ".join(p["signals"] + ([p["rglob"] + "(rglob)"] if p.get("rglob") else []))
            for p in PLATFORMS
        ))
        print("  若项目平台确实不在列表里，按 references/platform-adapter.md 新增适配包，")
        print("  而不是让 AI 手动选一个最像的平台——猜平台会让整条验证链建立在错误前提上。")
        return 1

    for h in hits:
        state = "ready" if h["ready"] else "MISSING"
        print(f'platform={h["platform"]}  signal={h["signal"]}  adapter={h["adapter"]}  status={state}')

    ready = [h for h in hits if h["ready"]]
    missing = [h for h in hits if not h["ready"]]

    for h in missing:
        print(f'\n[ADAPTER MISSING] {h["platform"]} 已识别，但 {h["adapter"]} 不存在。')
        print("  该平台当前无法走完整验证链（无命令契约 → 无基线日志 → 无批准权闸门）。")
        print("  处理：按 references/platform-adapter.md 的八项契约新增适配包，")
        print("        并在 detect_platform.py 与 toolchain-probe.py 注册探测组。")

    if not ready:
        print("\n[DETECT FAILED] 识别到平台但无一具备适配包，无法继续。")
        return 1

    primary = ready[0]["platform"]
    if len({h["platform"] for h in ready}) > 1:
        print(f"\n注意: 多平台命中，主平台按第一信号判定为 {primary}；"
              f"冲突时在 CHARTER 写明各平台分工。")
    print(f'next: 加载 {ready[0]["adapter"]} 并跑 toolchain-probe.py 记录命令契约')
    return 0


if __name__ == "__main__":
    from cli import guard_help  # --help 不当作输入文件去裁决，见 cli.py
    guard_help(__doc__)
    sys.exit(main())

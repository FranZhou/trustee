#!/usr/bin/env python3
"""发布自检：身份、描述、发布物、旧名残留。

用法: python3 scripts/check_release.py [--root .]

为什么单独一个脚本:
  这类检查不随需求变化，只在发布时关心；混进 check_spec 会让日常门禁变慢变吵。
  但它们又必须自动化——"改名后忘了改某处"是长期维护最常见的事故。

检查:
  1. 发布物齐备：README.md / LICENSE / CHANGELOG.md
  2. README 含 安装 / 上手（一句话启动 或 快速开始）/ 验证 三节
  3. SKILL.md frontmatter：name 与目录名一致；description ≤ 500 字符
  4. 名字跨文件一致：SKILL.md / install.sh / README 标题三处不得互不相同

退出码: 0 = 可发布；1 = 有阻塞项
"""

from __future__ import annotations
import argparse
import re
import sys
from pathlib import Path

SKILL_NAME = "trustee"
DESC_LIMIT = 500
# 三节的实质是"能装上 / 能上手 / 能验证"。上手那节的名字会随版本改（快速开始 → 一句话启动），
# 所以只要求二者之一存在——把检查绑在营销标题上，改一次文案就得改一次门禁。
README_SECTIONS = ["安装", "验证"]
README_ENTRY = ["一句话启动", "快速开始"]
def frontmatter(text: str) -> dict[str, str]:
    m = re.match(r"^---\n(.*?)\n---", text, re.S)
    if not m:
        return {}
    out = {}
    for line in m.group(1).splitlines():
        mm = re.match(r"^([a-z_]+):\s*(.*)$", line)
        if mm:
            out[mm.group(1)] = mm.group(2).strip()
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="发布自检")
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    args = ap.parse_args()
    root = Path(args.root).resolve()
    problems: list[str] = []

    # 1. 发布物
    for name in ("README.md", "LICENSE", "CHANGELOG.md"):
        if not (root / name).exists():
            problems.append(f"缺少发布物 {name}")

    # 2. README 三节
    readme = root / "README.md"
    if readme.exists():
        text = readme.read_text(encoding="utf-8")
        for sec in README_SECTIONS:
            if sec not in text:
                problems.append(f"README 缺少『{sec}』一节 — 访问者 5 分钟内无法判断怎么用")
        if not any(x in text for x in README_ENTRY):
            problems.append("README 缺少上手一节（『" + "』或『".join(README_ENTRY) +
                            "』）— 访问者不知道第一条命令该敲什么")

    # 3. frontmatter
    skill = root / "SKILL.md"
    if skill.exists():
        meta = frontmatter(skill.read_text(encoding="utf-8"))
        name = meta.get("name", "")
        if name != SKILL_NAME:
            problems.append(f"SKILL.md 的 name 是『{name or '空'}』，应为『{SKILL_NAME}』")
        desc = meta.get("description", "")
        if len(desc) > DESC_LIMIT:
            problems.append(
                f"description 长度 {len(desc)} > {DESC_LIMIT} 字符 — "
                "描述是技能匹配的唯一信号，过长会稀释『何时使用』")

    # 4. 名字跨文件一致
    # 改名时最容易漏的不是正文，是这三个地方：脚本常量、文档标题、安装脚本里的名字。
    # 它们互不相同的话，装上去的技能会和一个不存在的名字对不上。
    install = root / "install.sh"
    if install.exists():
        m = re.search(r'^SKILL_NAME="([^"]+)"', install.read_text(encoding="utf-8"), re.M)
        got = m.group(1) if m else ""
        if got != SKILL_NAME:
            problems.append(f"install.sh 的 SKILL_NAME 是『{got or '空'}』，应为『{SKILL_NAME}』")

    if readme.exists():
        first_line = readme.read_text(encoding="utf-8").splitlines()[0].strip()
        if not first_line.startswith(f"# {SKILL_NAME}"):
            problems.append(f"README 标题是『{first_line}』，应以『# {SKILL_NAME}』开头")

    if not problems:
        return 0
    print(f"[RELEASE CHECK FAILED] {len(problems)} 项需修复:")
    for i, p in enumerate(problems, 1):
        print(f"  {i}. {p}")
    return 1


if __name__ == "__main__":
    sys.exit(main())

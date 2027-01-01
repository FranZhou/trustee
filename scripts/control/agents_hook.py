#!/usr/bin/env python3
"""把 trustee 入口写进项目的常驻契约文件（AGENTS.md / CLAUDE.md）。

用法:
  python3 agents_hook.py inject [文件] --skill-root <技能根>
  python3 agents_hook.py remove [文件]
  python3 agents_hook.py check  [文件]

为什么需要它:
  「一句话启动」的前提是 skill 先被加载，而加载靠 description 语义检索——
  检索有上限（description ≤ 500 字符，装不下所有说法），命中不了就静默降级成
  普通编码任务：照样改代码，但没有门禁、没有证据。这比报错更糟，因为没人知道它没生效。
  常驻契约是唯一不依赖检索的通道：AGENTS.md 每次会话都会被读到。

三条设计约束:
  1. 幂等：重复注入替换原块，不叠加。否则跑三次就有三段入口，人开始无视它。
  2. 可撤销：整块由标记包裹，remove 只删自己写的部分，绝不动文件其余内容。
  3. 可校验：块里记录技能根的绝对路径，check 会验证该路径下确有 SKILL.md。
     路径失效（技能被移动/卸载）时明确报错，而不是留一段指向空处的指引。

退出码: 0 = 成功/块存在；1 = 块缺失、路径失效或参数错误。
"""


from __future__ import annotations

import sys
from pathlib import Path

# 脚本按阶段分桶，但仍按裸名互相 import（check_backcheck 用 check_spec 的解析器、
# 探针用 runtests 的契约读取）。把 scripts/ 与其下各阶段桶一起放进 sys.path，
# 于是"谁在哪一层"只影响阅读，不影响 import。
_SCRIPTS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_SCRIPTS / d) if d else str(_SCRIPTS)
                for d in ("", "CHARTER", "SPEC", "SURVEY", "DESIGN", "VERIFY",
                          "crosscut", "control", "dev", "meta")]

import argparse
import re
import sys
from pathlib import Path

BEGIN = "<!-- trustee:begin — 由 install.sh --with-agents 写入；移除：install.sh --uninstall --with-agents -->"
END = "<!-- trustee:end -->"

BLOCK_RE = re.compile(
    re.escape(BEGIN) + r".*?" + re.escape(END) + r"\n?",
    re.S,
)


def render(skill_root: Path) -> str:
    return f"""{BEGIN}
## 整件事交付 → trustee

当用户要求「按需求文档把某个功能整体做完 / 一次交付 / 证明真的做完了」，而不是问一句、改一行、查资料时，
先读 `{skill_root}/SKILL.md`，按其中「一句话启动」协议执行，**不要当普通编码任务直接开工**。

- 启动方式：`/trustee <需求>`（显式）或 `按 trustee 跑` / `交给 trustee` / `照 trustee 来` / `走整套流程`（自然语言）
- 会话中追加任何话，先按 SKILL.md「运行中补充的话」按「改变了什么」归类：需求 / 约束 / 项目规范 / 执行建议 /
  外部能力或信息源（术语·取舍依据落 charter.md 对应节）；禁止关键词硬匹配，一句跨多类拆开落位，拿不准用选择题问
  判为「需求变化」就先跑 `loopctl.py amend`（它会把状态拉回 SPEC），跳过=静默漏需求；提到可用工具/信息源用 `loopctl.py source` 当场登记
- 不适用：单行修补、纯问答、纯调研——机械套用会让门禁变成噪音
- 进入协议后第一句自报当前阶段，让人能区分「在跑协议」和「在普通聊天」
{END}
"""


def read(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def do_inject(path: Path, skill_root: Path) -> int:
    skill_md = skill_root / "SKILL.md"
    if not skill_md.exists():
        print(f"[ERROR] 技能根下没有 SKILL.md：{skill_md}", file=sys.stderr)
        return 1
    text = read(path)
    block = render(skill_root)
    if BLOCK_RE.search(text):
        new = BLOCK_RE.sub(block, text, count=1)
        action = "替换"
    else:
        sep = "" if not text else ("\n" if text.endswith("\n") else "\n\n")
        new = text + sep + block
        action = "写入"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(new, encoding="utf-8")
    print(f"[OK] {action}入口块 → {path}")
    print(f"     技能根 {skill_root}")
    return 0


def do_remove(path: Path) -> int:
    if not path.exists():
        print(f"[SKIP] 文件不存在：{path}")
        return 0
    text = read(path)
    if not BLOCK_RE.search(text):
        print(f"[SKIP] 未找到 trustee 入口块：{path}")
        return 0
    new = BLOCK_RE.sub("", text, count=1).rstrip("\n")
    if new:
        path.write_text(new + "\n", encoding="utf-8")
        print(f"[OK] 已移除入口块，其余内容保留 → {path}")
    else:
        # 整个文件只有我们写的块：删掉它，避免留一个空文件让人猜是谁建的
        path.write_text("", encoding="utf-8")
        print(f"[OK] 已移除入口块，文件已空 → {path}（可自行删除）")
    return 0


def do_check(path: Path) -> int:
    text = read(path)
    m = BLOCK_RE.search(text)
    if not m:
        print(f"[MISS] 无 trustee 入口块：{path}", file=sys.stderr)
        return 1
    ref = re.search(r"`([^`]+)/SKILL\.md`", m.group(0))
    if not ref:
        print("[FAIL] 入口块里没有技能根路径——重新注入", file=sys.stderr)
        return 1
    skill_md = Path(ref.group(1)) / "SKILL.md"
    if not skill_md.exists():
        print(
            f"[FAIL] 入口块指向的技能不存在：{skill_md}\n"
            f"  技能被移动或卸载后，这段指引会把人送到空处。重新执行 install.sh --with-agents 修复。",
            file=sys.stderr,
        )
        return 1
    print(f"[OK] 入口块有效，指向 {skill_md}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="trustee 入口注入/移除/校验")
    ap.add_argument("action", choices=["inject", "remove", "check"])
    ap.add_argument("path", nargs="?", default="AGENTS.md", help="契约文件（默认 AGENTS.md）")
    ap.add_argument("--skill-root", default="", help="技能根（inject 必填）")
    args = ap.parse_args()

    path = Path(args.path).expanduser()
    # 契约文件有两个常见名字：AGENTS.md（通用）与 CLAUDE.md（Claude Code）。
    # 默认写 AGENTS.md，但如果项目只维护 CLAUDE.md，写进去的那段不会被读到——
    # 于是"注入了"和"命中不了"同时成立，这是最难查的一种失败。
    if args.path == "AGENTS.md" and not path.exists() and Path("CLAUDE.md").exists():
        path = Path("CLAUDE.md")
        print(f"[INFO] 未找到 AGENTS.md，改写 CLAUDE.md（该项目只维护后者）")

    if args.action == "inject":
        if not args.skill_root:
            print("[ERROR] inject 需要 --skill-root", file=sys.stderr)
            return 1
        return do_inject(path, Path(args.skill_root).expanduser().resolve())
    if args.action == "remove":
        return do_remove(path)
    return do_check(path)


if __name__ == "__main__":
    sys.exit(main())

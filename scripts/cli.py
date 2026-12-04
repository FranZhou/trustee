#!/usr/bin/env python3
"""门禁脚本共用的 --help 处理。

为什么要有这个文件：本 skill 里一部分门禁脚本用 argparse，另几个手写 argv。
手写的那些原先会把 `--help` 当成待检查的文件名，于是返回的不是用法，而是
**一条门禁裁决**：

    check_granularity.py --help   →  exit 1  "[GRANULARITY CHECK FAILED] 1 项层位错配"
    toolchain-probe.py   --help   →  exit 1  真的跑了一遍探针，还把仓库自己识别成 android

按本 skill 自己的口径，这叫"把工具误用当成工件不合格"：AI 只是想查参数怎么写，
却收到一条"你的文档不合格"，于是可能触发一次根本不该发生的 rework 或 escalate。
同一个 skill 内 CLI 约定不统一，AI 也没法用统一方式自助查用法，只能把每个脚本的
参数背下来——而那正是"靠记忆而不是靠机器"的失效模式。

用法：在手写 argv 的脚本里，`if __name__ == "__main__":` 之后第一句调用
`guard_help(__doc__)`。usage 取自脚本自己的模块 docstring，与文档同源，
不会各写一份再各自漂移。
"""

from __future__ import annotations

import sys

HELP_FLAGS = ("-h", "--help")
# 只截到第一个空行为止：docstring 前半通常是「用法:」+ 参数说明，
# 后半是设计动机——留在源码里给人看，不该灌进一次 --help。
MAX_LINES = 14


def _usage_from_doc(doc: str | None) -> str:
    if not doc:
        return ""
    lines = doc.strip("\n").splitlines()
    # 优先从「用法」那行开始，前面通常是标题或一句话说明
    for i, line in enumerate(lines):
        if line.strip().startswith(("用法", "Usage")):
            block = []
            for l in lines[i:]:
                if not l.strip():
                    break
                block.append(l.rstrip())
            return "\n".join(block)
    return "\n".join(l.rstrip() for l in lines[:MAX_LINES])


def guard_help(doc: str | None = None, usage: str | None = None) -> None:
    """参数里出现 -h / --help 就打印用法并 exit 0，绝不往下当输入文件。"""
    if not any(a in HELP_FLAGS for a in sys.argv[1:]):
        return
    text = usage or _usage_from_doc(doc)
    if not text:
        text = f"用法: python3 {sys.argv[0]} <参数…>"
    print(text)
    raise SystemExit(0)

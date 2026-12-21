#!/usr/bin/env python3
"""语言无关的文本匹配小工具。

语言理解由模型负责——工件正文可以用需求/用户的语言写，脚本不假设它是中文：
  - 中文等无空格文字按子串匹配（本来就没有词边界）；
  - 拉丁字母词按词边界、忽略大小写匹配，避免 `must` 命中 `mustard`。
脚本里的关键词表只是**中英常见说法的近似**，用于确定性的结构门禁与提示；
它不是语言支持的前提，也不是语义裁决（换语言时漏检比误杀更可接受，
提示类检查永远不阻断）。

裸名 import：scripts/ 根目录在 sys.path 里（与其他跨层模块同一约定）。
"""
from __future__ import annotations

import re

_CACHE: dict[str, re.Pattern[str]] = {}
_CJK = re.compile(r"[\u3400-\u9fff]")


def has_cjk(text: str) -> bool:
    return bool(_CJK.search(text or ""))


def _word_pattern(term: str) -> re.Pattern[str]:
    pat = _CACHE.get(term)
    if pat is not None:
        return pat
    body = re.escape(term.strip())
    pre = r"(?<![A-Za-z0-9_])" if term[:1].isalnum() else ""
    post = r"(?![A-Za-z0-9_])" if term[-1:].isalnum() else ""
    pat = re.compile(pre + body + post, re.I)
    _CACHE[term] = pat
    return pat


def term_in(text: str, term: str) -> bool:
    """文本里是否出现这个词。中文按子串，拉丁词按词边界忽略大小写。"""
    if not text or not term:
        return False
    if has_cjk(term):
        return term.lower() in text.lower() if re.search(r"[A-Za-z]", term) else term in text
    return bool(_word_pattern(term).search(text))


def any_term(text: str, terms) -> str:
    """返回 terms 中第一个命中的词；没有则返回空串。"""
    for t in terms:
        if term_in(text, t):
            return t
    return ""


def all_hits(text: str, terms) -> list[str]:
    return [t for t in terms if term_in(text, t)]

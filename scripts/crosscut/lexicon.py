#!/usr/bin/env python3
"""语言无关的文本匹配小工具。

语言理解由模型负责——工件正文可以用需求/用户的语言写，脚本不假设它是中文：
  - 中文等无空格文字按子串匹配（本来就没有词边界）；
  - 拉丁字母词按词边界、忽略大小写匹配，避免 `must` 命中 `mustard`、`can` 命中 `can't`；
  - 英文常见词形（复数 / -ed / -ing，长词 -e / -y 变化）一并近似匹配，
    否则 `errors` / `retrying` 这类最常见的英文写法会被漏掉。
脚本里的关键词表只是**中英常见说法的近似**，用于确定性的结构门禁与提示；
它不是语言支持的前提，也不是语义裁决（换语言时漏检比误杀更可接受，
提示类检查永远不阻断）。

裸名 import：scripts/crosscut 在 sys.path 里（与其他跨层模块同一约定）。
"""
from __future__ import annotations

import re

_CACHE: dict[tuple[str, bool], re.Pattern[str]] = {}
_CJK = re.compile(r"[\u3400-\u9fff]")
# 词边界用的字符类：字母数字下划线与撇号（`can't` 是一个词，`can` 不该命中它）。
_EDGE = r"[A-Za-z0-9_']"


def has_cjk(text: str) -> bool:
    return bool(_CJK.search(text or ""))


def _forms(term: str) -> list[str]:
    """一个拉丁词的匹配式：词本身 + 常见英文词形变化（近似，不追求全部不规则形）。"""
    base = re.escape(term)
    forms = [base]
    if not re.fullmatch(r"[A-Za-z][A-Za-z' -]*[A-Za-z]", term):
        return forms
    low = term.lower()
    last = low[-1]
    if last == "e":
        stem = re.escape(term[:-1])
        forms += [base + r"(?:s|d)", stem + r"(?:ed|ing)"]
    elif last == "y" and low[-2:-1] not in ("a", "e", "i", "o", "u"):
        stem = re.escape(term[:-1])
        forms += [base + r"(?:s|ing)", stem + r"(?:ies|ied)"]
    elif last in "sxz" or low.endswith(("ch", "sh")):
        forms += [base + r"(?:es|ed|ing|s)"]
    else:
        forms += [base + r"(?:s|d|ed|ing)"]
    return list(dict.fromkeys(forms))


def _word_pattern(term: str, inflect: bool) -> re.Pattern[str]:
    key = (term, inflect)
    pat = _CACHE.get(key)
    if pat is not None:
        return pat
    body = "(?:" + "|".join(_forms(term) if inflect else [re.escape(term)]) + ")"
    pre = rf"(?<!{_EDGE})" if term[:1].isalnum() else ""
    post = rf"(?!{_EDGE})" if term[-1:].isalnum() else ""
    pat = re.compile(pre + body + post, re.I)
    _CACHE[key] = pat
    return pat


def term_in(text: str, term: str, *, inflect: bool = True) -> bool:
    """文本里是否出现这个词。中文按子串，拉丁词按词边界忽略大小写。

    `inflect=False` 只认原词（用于命令名等短词，避免 `find` 命中 `finding`）。
    """
    if not text or not term:
        return False
    if has_cjk(term):
        return term.lower() in text.lower() if re.search(r"[A-Za-z]", term) else term in text
    return bool(_word_pattern(term, inflect).search(text))


def any_term(text: str, terms, *, inflect: bool = True) -> str:
    """返回 terms 中第一个命中的词；没有则返回空串。"""
    for t in terms:
        if term_in(text, t, inflect=inflect):
            return t
    return ""


def all_hits(text: str, terms) -> list[str]:
    return [t for t in terms if term_in(text, t)]

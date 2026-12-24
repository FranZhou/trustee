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


# 可核对锚点：回答「依据能不能被复查」——文件:行号、反引号里的命令/符号、稳定 ID、
# commit、测试名、计数/结果数字。语义判断由模型写，脚本只要求它把锚点带出来。
_ANCHOR_RE = re.compile(
    r"(?<![\w/])[\w./-]+\.(?:swift|m|mm|h|py|ts|tsx|js|jsx|mjs|cjs|java|kt|kts|rb|go|rs|cs|"
    r"cpp|cc|c|hpp|php|dart|scala|lua|ex|exs|clj|vue|svelte|md|mdx|rst|json|ya?ml|toml|sh|"
    r"bash|zsh|sql|xml|proto|gradle):\d+"
    r"|`[^`\n]+`"
    r"|\b(?:RQ|RS|DS|AC|REG|BR|SL|CT|E2E|CON|SRC|U|ADR|ACC|CF|CL|C|PR|ISSUE)-\d+[a-z]?\b"
    r"|\b(?:PR|Issue)\s*#?\d+\b"
    r"|#\d{1,6}\b"
    r"|\b[0-9a-f]{7,40}\b"
    r"|\b(?:test|spec|it)_[A-Za-z0-9_]+\b"
    r"|\b[A-Za-z_][A-Za-z0-9_]*Tests?\b"
    r"|\b[A-Za-z_][A-Za-z0-9_]*\([^()\n]{0,40}\)"
    r"|\b\d+(?:\.\d+)?\s*(?:处|条|次|个|行|例|%|percent|passed|failed|passing|failing|"
    r"cases?|tests?|matches?|hits?|occurrences?|lines?|items?|files?)\b"
    r"|\b\d+\s*/\s*\d+\b",
    re.I)


def has_anchor(text: str) -> bool:
    """文本是否带可核对锚点（文件:行号 / 反引号代码 / ID / commit / 测试名 / 计数）。"""
    return bool(_ANCHOR_RE.search(text or ""))


# ── 独立性两级声明：脚本只核对声明格式，不判声明是否属实 ──────────────────
# 写的人与验的人分开是整套方法论的信任根，但工具判不了「你是不是真换了上下文」。
# 所以只做一件事：把诚实的选择摆到明面上——
#   - 独立性：独立 — 载体：<新会话/子代理/模型标识>
#   - 独立性：降级 — 原因：<为什么只能同上下文>
# 降级不阻断流程，但 status / view / next 与交付结论会标「独立性未保证」。
_INDEP_LINE = re.compile(r"^[ \t]*[-*][ \t]*独立性[ \t]*[：:][ \t]*(.*?)[ \t]*$", re.M)
_INDEP_CARRIER = re.compile(r"载体[ \t]*[：:][ \t]*(.+?)(?:[；;。]|$)")
_INDEP_REASON = re.compile(r"原因[ \t]*[：:][ \t]*(.+?)(?:[；;。]|$)")
_INDEP_START = r"^(?:%s)(?=$|[\s—–\-:：;；,，（(])"


def parse_independence(text: str) -> tuple[str, str]:
    """读产物里的 `- 独立性：` 声明 → (level, detail)。

    level: independent | degraded | missing | invalid
    detail: 载体 / 原因 的取值；missing/invalid 时是可直接报给作者的失败原因。
    """
    m = _INDEP_LINE.search(text or "")
    if not m:
        return "missing", ("缺『独立性』声明 — 在产物头部写一行 "
                           "`- 独立性：独立 — 载体：<新会话/子代理标识>`，"
                           "或 `- 独立性：降级 — 原因：<为什么只能同上下文>`")
    val = m.group(1).strip().strip("`").strip()
    if not val:
        return "invalid", ("『独立性』声明为空 — 写「独立 — 载体：…」"
                           "或「降级 — 原因：…」，二选一")
    low = val.lower()
    if re.match(_INDEP_START % "独立|independent", low):
        cm = _INDEP_CARRIER.search(val)
        detail = cm.group(1).strip().strip("`").strip() if cm else ""
        if len(detail) < 2 or "{" in detail or "}" in detail:
            return "invalid", ("独立性写「独立」但没写『载体：』— 写清由哪个新会话 / "
                               "子代理 / 外部上下文执行（如 `载体：新会话 #2`）")
        return "independent", detail
    if re.match(_INDEP_START % "降级|degraded", low):
        rm = _INDEP_REASON.search(val)
        detail = rm.group(1).strip().strip("`").strip() if rm else ""
        if len(detail) < 2 or "{" in detail or "}" in detail:
            return "invalid", ("独立性写「降级」但没写『原因：』— 诚实标注为什么只能"
                               "同上下文（如 `原因：当前环境不支持子代理/新会话`）")
        return "degraded", detail
    return "invalid", ("独立性只能以「独立」或「降级」开头（当前：「"
                       + val[:24] + "」）— 独立：写载体；降级：写原因")


def independence_warning(detail: str) -> str:
    """降级声明的提醒文案（不阻断，但在输出里露出可信度差异）。"""
    return (f"独立性为降级（同上下文）：{detail} — 交付结论可信度低于独立档，"
            "交付时必须如实说明")


# ── 分母来源锚点：Task Flow 与交付面控件从哪来 ─────────────────────────
# 完成度的分母不能由 AI 自己写：TF-xx 每一条流程、交付面每个控件，都要说清出处——
# 原文里哪句、现有路由/页面/接口/角色清单的哪一处、或从哪条需求推导出来。
# 三种写法（脚本只核形式与锚点，不判断推导是否合理，也不要求列全）：
#   原文 — "<原句片段>"              片段须逐字出现在 raw.md（+ 变更记录）
#   现有 <清单> — <文件:行号或符号>   带可核对位置
#   推导 — <依据 + 锚点>             带 RS-xx / 文件:行号 / 符号等锚点
_SOURCE_KINDS = (
    ("原文", r"(?:原文|原句|需求原文|text|quote|verbatim)"),
    ("现有", r"(?:现有|现状|已有|existing|current)"),
    ("推导", r"(?:推导|推断|derived|inferred)"),
)
_SOURCE_SEP = r"^(?:%s)\s*(?:[：:—–\-]\s*|\s+)(.*)$"
_SOURCE_EMPTY = {"", "-", "—", "–", "待补", "tbd", "todo", "…", "...", "n/a", "na"}


def strip_quote(text: str) -> str:
    """去掉引号/反引号包裹，便于比对原句片段。"""
    t = (text or "").strip().strip("`").strip()
    changed = True
    while changed and len(t) >= 2:
        changed = False
        if t[0] in "\"“「'" and t[-1] in "\"”」'":
            t = t[1:-1].strip()
            changed = True
    return t


def norm_source(text: str) -> str:
    """来源比对归一：去掉空白、引号、反引号与强调符号。"""
    return re.sub(r"[\s`*_>「」【】\"“”'']+", "", text or "")


def parse_source(value: str) -> tuple[str, str, str]:
    """解析来源声明 → (kind, body, problem)。

    kind: 原文 / 现有 / 推导；非法或缺失时为空串。
    body: 去掉类型前缀后的内容；problem 非空时是可直接报给作者的原因。
    """
    v = (value or "").strip().strip("`").strip()
    if v.lower() in _SOURCE_EMPTY:
        return "", "", ("缺「来源」— 写清这一项从哪来："
                        "`原文 — \"<原句片段>\"`、"
                        "`现有 <路由/页面/接口/角色清单> — <文件:行号或符号>`、"
                        "或 `推导 — <依据 + 锚点>`")
    for kind, pat in _SOURCE_KINDS:
        m = re.match(_SOURCE_SEP % pat, v, flags=re.I)
        if not m:
            continue
        body = m.group(1).strip()
        if kind == "原文":
            quote = strip_quote(body)
            if len(norm_source(quote)) < 6:
                return "", "", ("「来源」写的是原文，但没给出可核对的原句（至少 6 个字）— "
                                "写成 `原文 — \"<原句片段>\"`，脚本要反查它逐字在 raw.md 里")
            return kind, body, ""
        if kind == "现有":
            if not body or not has_anchor(body):
                return "", "", ("「来源」写的是现有清单，但没带可核对位置 — 写成 "
                                "`现有 <路由/页面/接口/角色清单> — <文件:行号或符号>`")
            return kind, body, ""
        if (not body or not has_anchor(body)
                or len(re.sub(r"\s", "", body)) < 6):
            return "", "", ("「来源」写的是推导，但没写清依据或没带锚点 — 写成 "
                            "`推导 — <依据>（带 RS-xx / 文件:行号 / 符号等可核对锚点）`")
        return kind, body, ""
    return "", v, ("「来源」只能以「原文 / 现有 / 推导」开头（当前：「" + v[:24] + "」）— "
                   "例如 `原文 — \"<原句>\"` / `现有 <清单> — <位置>` / `推导 — <依据 + 锚点>`")


def source_text_problems(kind: str, body: str, raw_norm: str | None,
                         where: str = "") -> list[str]:
    """原文型来源的逐字核对：片段须出现在 raw.md（+ 变更记录）里。

    raw_norm 为 None（当前上下文拿不到原文，如孤立夹具）时只核对形式，不判命中。
    """
    if kind != "原文" or raw_norm is None:
        return []
    quote = strip_quote(body)
    if quote and norm_source(quote) not in raw_norm:
        return [f"{where} 写的是原文来源，但『{quote[:32]}』没有逐字出现在 raw.md — "
                "凭印象转述的句子到这里会露出来"]
    return []

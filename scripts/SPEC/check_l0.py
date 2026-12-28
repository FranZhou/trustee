#!/usr/bin/env python3
"""L0→L1 保真门禁：把「原子化 + 解释」从 AI 自述变成脚本裁决。

用法:
  python3 check_l0.py <traceability.md> [--source <需求原文>] [--spec spec.md]
  python3 check_l0.py --cases <cases.jsonl>          # 声明式样例自检（promptfoo 形态）

为什么需要它（1.2.0 的剩余短板）:
  check_spec.py 只验 RS 内部结构，rollup_coverage.py 的 cov(L0→L1) 到 VERIFY 才算，
  而且分母来自 AI 自己写的矩阵——提案者与裁决者是同一人。本脚本把三件事左移到 SPEC：

  1. 原子化有锚：每条 RQ 必须指向真实原文片段（路径#片段 或 路径:行号）；
  2. 承接全覆盖：每条 RQ 必须被链接 L0→L1 表承接，RS 必须真实存在；
  3. 解释有裁决：每条 RQ 必须有「generator 提案 / evaluator 裁决 / 验证钩子」，
     裁决必须是 agreed/approved，不是 AI 自己勾选；
  4. 事实不漂移：原文的数字与否定词必须在承接的 RS 里出现，
     防「30% → 300%」「不得 → 可以」这类最贵的静默改写。
  5. 规范成分提示（只警告，不阻断）：原文的情态与量词（必须/不得/至少/所有…）
     在 RS 摘要里找不到显性承接时打出 [WARN]，提醒人确认没有被弱化或缩窄——
     信号交给审查，不要为了消警告去改原文或强行加入词。

声明式样例（--cases）用 JSONL，每行一条：
  {"id":"L0-01","source":"折扣不得超过 30%","rs":"折扣封顶 300%",
   "assertions":{"number_match":true},"expect":"fail"}
  expect 与断言实际结果对齐才算自检通过——和 selftest 的 expect.json 同构。

零依赖：只用 Python 标准库。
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
import json
import re
import paths
import lexicon

ID_RE = re.compile(r"^([A-Z]+-\d+[a-z]?)(?:@\d+)?$")
ANCHOR_RE = re.compile(r"([\w./\-]+)\s*([#:：])\s*(.+)")
# 数字与单位归一：单位写法中英通吃（`30 天` = `30 days` = `30day`），
# 未知单位退回原样——语言识别靠模型，脚本只保证数字本身不漂移。
NUM_RE = re.compile(
    r"(?<![A-Za-z0-9_.])(\d+(?:\.\d+)?)\s*"
    r"(%|percent|天|日|days?|(?-i:d\b)|元|块|yuan|rmb|cny|ms|毫秒|milliseconds?|"
    r"秒|seconds?|secs?|(?-i:s\b)|分钟|minutes?|mins?|小时|hours?|hrs?|(?-i:h\b)|"
    r"次|times?|个|items?|pcs?|MB|KB|GB|fps|px|行|lines?|台|人日|requests?|reqs?)?",
    re.I)
UNIT_ALIASES = {
    "%": "%", "percent": "%",
    "天": "day", "日": "day", "day": "day", "days": "day", "d": "day",
    "元": "cny", "块": "cny", "yuan": "cny", "rmb": "cny", "cny": "cny",
    "ms": "ms", "毫秒": "ms", "millisecond": "ms", "milliseconds": "ms",
    "秒": "sec", "second": "sec", "seconds": "sec", "secs": "sec", "sec": "sec", "s": "sec",
    "分钟": "min", "minute": "min", "minutes": "min", "mins": "min",
    "小时": "hour", "hour": "hour", "hours": "hour", "hrs": "hour", "h": "hour",
    "次": "time", "time": "time", "times": "time",
    "个": "item", "item": "item", "items": "item", "pcs": "item",
    "mb": "mb", "kb": "kb", "gb": "gb", "fps": "fps", "px": "px",
    "行": "line", "line": "line", "lines": "line",
    "台": "unit", "人日": "person-day",
    "request": "request", "requests": "request", "req": "request", "reqs": "request",
}
CN_NUM_RE = re.compile(r"([一二三四五六七八九十两]+)成")
NEG_WORDS = ["不能", "不得", "不要", "禁止", "不可", "不丢失", "不为负",
             "must not", "shall not", "should not", "may not", "cannot", "can't",
             "do not", "don't", "not allowed", "is not allowed", "prohibited",
             "forbidden", "never", "without losing", "no data loss", "can not"]
POS_WORDS = ["可以", "允许", "支持",
             "can", "may", "allowed", "is allowed", "permit", "permits", "support", "supports"]
APPROVED = {"agreed", "approved", "已裁决", "accepted", "confirmed", "sign-off"}
# 原文限定词的显性承接提示：不阻断，只 WARN。分组的词只要出现任一个即认为该组承接。
# 中文/英文常见情态词只是近似——语义保真由模型与审查裁决，不靠猜词。
MODAL_GROUPS = (
    ("必须", ("必须", "shall", "务必", "一定要", "must", "required", "has to", "have to")),
    ("不得", ("不得", "禁止", "不可", "严禁", "不允许", "不能", "shall not",
              "must not", "should not", "may not", "cannot", "prohibited", "forbidden",
              "not allowed", "never", "do not")),
    ("应当", ("应当", "应该", "should", "ought to")),
    ("可以", ("可以", "允许", "may", "can", "allowed", "permitted")),
)
QUANTIFIERS = ("所有", "全部", "每个", "至少", "至多", "仅", "任意",
               "除外", "除了", "一律", "不少于", "不得超过",
               "all", "every", "each", "at least", "at most", "only", "any",
               "except", "excluding", "always", "no more than", "not more than",
               "minimum", "maximum")
CN_DIGIT = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
            "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}

# ── 原文条款账本 ──────────────────────────────────────────────────
# 为什么要它：L0 表的分母是 AI 自己起的 RQ。少一条需求时，「覆盖缺口」仍然是 0——
# 因为没被写进 RQ 的那句话，根本不在分母里。这不是漏检，是分母由被漏掉的一方定义。
# 所以这里补一个**脚本侧分母**：脚本自己把 raw.md 切成句子，要求每一句都在账本里
# 有一个去向（承接成 RQ / 本轮不做 / 另一轮 / 非需求）。切分不看 AI 的自述，只读原文。
#
# 2.0 重构删掉了 `他端` 去向：需求分析永远面向整条链，条款必须先落成 RQ 再被规格解释；
# 哪一片本轮改、哪一片沿用/另一轮由 spec 的链路分片表标，不再把别端条款移出分母。
CLAUSE_TITLE = "原文条款"
CLAUSE_COLS = ("条款", "原文片段", "去向", "依据")
CLAUSE_SKIP = ("本轮不做", "另一轮", "非需求")
CLAUSE_MIN_CHARS = 8


def _norm(text: str) -> str:
    return re.sub(r"[\s`*_>「」【】()（）]+", "", text or "")


# 句子边界通吃中英标点：中文句号/叹号/问号/分号与 ASCII . ! ? ;
# ASCII 句点只在空白或行尾前切（保留 3.5 / v1.2 / a.py 这类小数点），
# 并放过常见缩写（e.g. / i.e. / etc. / vs.）——否则英文原文会被当成一整句。
_ABBREV_BEFORE_DOT = re.compile(r"(?:\be\.g|\bi\.e|\betc|\bvs|\bno|\bfig|\bmr|\bms|\bdr)$", re.I)


def split_sentences(line: str) -> list[str]:
    out: list[str] = []
    cur = ""
    for i, ch in enumerate(line):
        if ch in "。！？；;!?":
            out.append(cur)
            cur = ""
            continue
        if ch == ".":
            nxt = line[i + 1] if i + 1 < len(line) else ""
            prev = line[:i]
            if (not nxt or nxt.isspace()) and not _ABBREV_BEFORE_DOT.search(prev.rstrip()):
                out.append(cur)
                cur = ""
                continue
        cur += ch
    out.append(cur)
    return out


def split_clauses(text: str) -> list[str]:
    """把原文切成句子。跳过标题、引用、表格、代码块——它们是结构不是需求。"""
    out: list[str] = []
    fence = False
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("```"):
            fence = not fence
            continue
        if fence or not line:
            continue
        if line.startswith(("#", ">", "|", "---", "***")):
            continue
        line = re.sub(r"^(?:[-*+]|\d+[.)])\s+", "", line)
        line = line.strip("*_ ")
        for part in split_sentences(line):
            part = part.strip()
            if len(_norm(part)) >= CLAUSE_MIN_CHARS:
                out.append(part)
    return out


def table_with_header(lines: list[str]) -> tuple[list[str], list[dict[str, str]]]:
    """返回 (表头, 行)。check_l0 的 parse_table 只回行，账本要判列名，所以多这一个。"""
    header: list[str] = []
    for raw in lines:
        line = raw.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
            continue
        if not header:
            header = cells
    return header, parse_table(lines)


def clause_problems(sections: dict[str, list[str]], raw_text: str,
                    l0_ids: set[str]) -> list[str]:
    chunk = next((v for k, v in sections.items() if k.startswith(CLAUSE_TITLE)), None)
    if chunk is None:
        return [f"缺少「## {CLAUSE_TITLE}」小节 — 原文有几句话、每句去哪，必须先列出来。"
                "没有这张账本，漏掉的需求不会出现在任何分母里："
                "RQ 表少一条，覆盖缺口照样是 0"]
    header, rows = table_with_header(chunk)
    if not rows:
        return [f"「## {CLAUSE_TITLE}」表是空的 — 至少把原文拆成条款再填去向"]
    missing = [c for c in CLAUSE_COLS if c not in header]
    if missing:
        return ["原文条款缺列：" + "、".join(missing) +
                " — 应为 | 条款 | 原文片段 | 去向 | 依据 |"]

    problems: list[str] = []
    seen: set[str] = set()
    raw_norm = _norm(raw_text)
    for row in rows:
        cid = (row.get("条款") or "").strip("` ")
        anchor = (row.get("原文片段") or "").strip("` ")
        dest = (row.get("去向") or "").strip("` ")
        basis = (row.get("依据") or "").strip()
        if not re.fullmatch(r"CL-\d+[a-z]?", cid):
            problems.append(f"条款 ID 非法: {cid!r} — 用 CL-01 形式")
            continue
        if cid in seen:
            problems.append(f"{cid} 重复 — 一条原文只能有一个去向")
        seen.add(cid)
        a = _norm(anchor)
        if len(a) < CLAUSE_MIN_CHARS:
            problems.append(f"{cid} 的原文片段太短（{anchor or '空'}）— 至少引一个能定位的句子")
        elif a not in raw_norm:
            problems.append(f"{cid} 的原文片段没有逐字出现在原文 — 『{anchor}』找不到")
        if not dest:
            problems.append(f"{cid} 没写去向 — 每条原文必须落到 RQ-xx / "
                            f"{'/'.join(CLAUSE_SKIP)}")
        elif dest.startswith("RQ-"):
            if dest not in l0_ids:
                problems.append(f"{cid} 指向 {dest}，但 L0 表里没有这条 — 悬空去向")
        elif dest.startswith("他端"):
            problems.append(
                f"{cid} 的去向写成了「{dest}」— 链路模型里没有『他端』：需求分析覆盖整条链，"
                "条款必须先承接成 RQ 并由 spec 的链路分片标出哪片本轮改、哪片沿用/另一轮；"
                "确实不做就写「本轮不做」「另一轮」或「非需求」并写依据")
        elif not any(dest.startswith(k) for k in CLAUSE_SKIP):
            problems.append(f"{cid} 的去向『{dest}』不认识 — 只能是 RQ-xx 或 "
                            f"{'/'.join(CLAUSE_SKIP)}")
        if len(basis) < 6:
            problems.append(f"{cid} 没写依据 — 「为什么归到这条」不写，"
                            "账本就只是把原文又抄了一遍")

    # 分母侧：原文里的每个句子都必须被某个条款覆盖。
    # 覆盖按字符算而不是按"包含"算：一句话里常有两个要求，只摘前半句当锚点，
    # 后半句就静默消失了。允许漏 6 个字或 10%（引文常略去"排班列表里，"这类引子），
    # 再多就是摘半句；把长句拆成两行条款仍然合法（两行合计覆盖）。
    if raw_norm:
        anchors = [_norm((r.get("原文片段") or "")) for r in rows]
        uncovered = []
        for clause in split_clauses(raw_text):
            c = _norm(clause)
            hit: set[int] = set()
            for a in anchors:
                if not a or not c:
                    continue
                if a not in c:
                    # 引文比切出的句子长（整行 / 整段引用）：这句被引文完整包含即已覆盖。
                    # 只认「引文 ⊂ 句子」会把更忠实的引用判成漏抄。
                    if c in a:
                        hit.update(range(len(c)))
                    continue
                start = 0
                while (i := c.find(a, start)) >= 0:
                    hit.update(range(i, i + len(a)))
                    start = i + 1
            if len(c) - len(hit) > max(6, len(c) * 0.1):
                uncovered.append(clause)
        if uncovered:
            problems.append(
                f"原文有 {len(uncovered)} 句没进条款账本（逐句列出，引文须逐字出自原文）：" +
                "\n".join(f"  『{u}』" for u in uncovered) +
                " — 这些句子没被任何人承诺，也没被任何人拒绝。"
                "要么给它一条 RQ，要么在账本里写明本轮不做/另一轮")
    return problems


def base_id(raw: str) -> str:
    raw = (raw or "").strip().strip("`")
    m = ID_RE.match(raw)
    return m.group(1) if m else ""


def parse_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in text.splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            sections.setdefault(current, [])
        elif current is not None:
            sections[current].append(line)
    return sections


def parse_table(lines: list[str]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    header: list[str] | None = None
    for raw in lines:
        line = raw.strip()
        if not line.startswith("|"):
            if header is not None and rows:
                break
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
            continue
        if header is None:
            header = cells
            continue
        if len(cells) != len(header):
            continue
        rows.append(dict(zip(header, cells)))
    return rows


def pick_rows(sections: dict[str, list[str]], prefix: str) -> list[dict[str, str]]:
    for name, lines in sections.items():
        if name.startswith(prefix):
            return parse_table(lines)
    return []


def _canon_unit(unit: str | None) -> str:
    u = (unit or "").strip().lower()
    return UNIT_ALIASES.get(u, u)


def facts(text: str) -> set[str]:
    """数字与中文「X成」归一成同一组可比较的 token。"""
    out: set[str] = set()
    for num, unit in NUM_RE.findall(text or ""):
        out.add(f"{num}{_canon_unit(unit)}")
    for word in CN_NUM_RE.findall(text or ""):
        if all(ch in CN_DIGIT for ch in word):
            out.add(f"{sum(CN_DIGIT[ch] for ch in word)}%")
    return out


def has_neg(text: str) -> bool:
    text = text or ""
    return any(lexicon.term_in(text, w) for w in NEG_WORDS)


def has_pos(text: str) -> bool:
    text = text or ""
    return any(lexicon.term_in(text, w) for w in POS_WORDS)


def anchor_snippet(anchor: str, root: Path, source: str | None) -> tuple[str, list[str]]:
    """返回 (原文片段, 问题列表)。片段既用于存在性核对，也用于事实比对。"""
    problems: list[str] = []
    m = ANCHOR_RE.search(anchor or "")
    if not m:
        return "", ["缺原文锚点（写成 `docs/req.md#原文片段` 或 `docs/req.md:行号`）"]
    path_s, sep, loc = m.groups()
    loc = loc.strip()
    if Path(path_s).name in paths.ARTIFACT_NAMES:
        target = paths.resolve(path_s, root)
    else:
        target = Path(path_s)
        if not target.is_absolute():
            target = root / path_s           # 默认相对追溯矩阵所在的项目根
            if source:
                src = Path(source)
                candidate = (src.parent / path_s) if src.is_file() else (root / path_s)
                if candidate.exists():
                    target = candidate
    if not target.exists():
        return "", [f"原文锚点文件不存在: {path_s}"]
    text = target.read_text(encoding="utf-8", errors="ignore")
    if sep == "#":
        if loc not in text:
            return "", [f"原文片段找不到: {loc[:24]}（在 {path_s} 中）"]
        return loc, []
    try:
        lineno = int(loc)
    except ValueError:
        return "", [f"原文锚点行号非法: {loc}"]
    lines = text.splitlines()
    if not 1 <= lineno <= len(lines):
        return "", [f"原文锚点行号越界: {path_s}:{lineno}（共 {len(lines)} 行）"]
    return lines[lineno - 1], []


def rs_text_for(lids: list[str], sections: dict[str, list[str]]) -> str:
    rows = pick_rows(sections, "L1 需求规格")
    return "\n".join(r.get("摘要", "") for r in rows if base_id(r.get("ID")) in lids)


def fidelity_drift(snippet: str, rs: str) -> list[str]:
    """原文的规范限定词是否在 RS 承接文本里显性出现。

    返回缺失项（如「情态『必须』」「量词/范围（至少）」）。只覆盖情态与量词两类；
    数字与否定词由硬检查负责。这一步只产出提示，不用来阻断——中文同义表达多，
    真正的语义保真由审查与回译证据裁决。
    """
    if not snippet or not rs:
        return []
    missing: list[str] = []
    # 「must not / shall not / should not / may not」本身属于「不得/禁止」一侧；
    # 判「必须/应当/可以」时先去掉这些否定短语，否则 must not 会被当成「必须」缺失。
    negated_phrase = {
        "必须": r"\b(?:must|shall)\s+not\b|\b(?:must|shall)n't\b",
        "应当": r"\bshould\s+not\b|\bshouldn't\b",
        "可以": r"\bmay\s+not\b|\bcan\s+not\b|\bcannot\b|\bcan't\b",
    }
    for label, words in MODAL_GROUPS:
        src, dst = snippet, rs
        pat = negated_phrase.get(label)
        if pat:
            src = re.sub(pat, " ", src, flags=re.I)
            dst = re.sub(pat, " ", dst, flags=re.I)
        if any(lexicon.term_in(src, w) for w in words) \
                and not any(lexicon.term_in(dst, w) for w in words):
            missing.append(f"情态『{label}』")
    qs = [q for q in QUANTIFIERS if lexicon.term_in(snippet, q)]
    if qs and not any(lexicon.term_in(rs, q) for q in QUANTIFIERS):
        missing.append("量词/范围（" + "、".join(qs[:3]) + "）")
    return missing


def check_artifact(trace_path: Path, source: str | None, spec_path: str | None,
                   root: Path | None = None, warnings: list[str] | None = None) -> list[str]:
    sections = parse_sections(trace_path.read_text(encoding="utf-8"))
    l0_rows = pick_rows(sections, "L0 干系人需求")
    link_rows = pick_rows(sections, "链接 L0→L1")
    l1_rows = pick_rows(sections, "L1 需求规格")
    contract_rows = pick_rows(sections, "L0→L1 解释契约")
    if not l0_rows:
        return ["L0 干系人需求表为空 — 没有可裁决的原子需求"]
    l1_ids = {base_id(r.get("ID")) for r in l1_rows} - {""}
    problems: list[str] = []

    for row in l0_rows:
        rid = base_id(row.get("ID"))
        if not rid:
            problems.append(f"L0 行 ID 非法: {row.get('ID', '')!r}")
            continue
        anchor = row.get("证据锚点") or row.get("来源") or ""
        snippet, anchor_problems = anchor_snippet(anchor, root or trace_path.parent, source)
        problems.extend(f"{rid} {p}" for p in anchor_problems)

        lids = [base_id(r.get("L1")) for r in link_rows
                if base_id(r.get("L0")) == rid and base_id(r.get("L1"))]
        if not lids:
            problems.append(f"{rid} 无 L1 承接 — 链接 L0→L1 缺这一行")
        for lid in lids:
            if lid not in l1_ids:
                problems.append(f"{rid} 承接的 {lid} 在 L1 表里不存在 — 悬空链接")

        contract = next((c for c in contract_rows if base_id(c.get("RQ")) == rid), None)
        if not contract:
            problems.append(f"{rid} 缺解释契约行（## L0→L1 解释契约）— 解释没有提案与裁决")
        else:
            if not (contract.get("generator 提案") or "").strip():
                problems.append(f"{rid} 解释契约缺 generator 提案")
            if (contract.get("evaluator 裁决") or "").strip().lower() not in APPROVED:
                problems.append(f"{rid} 解释契约未裁决（evaluator 裁决须为 agreed/approved）")
            if not (contract.get("验证钩子") or "").strip():
                problems.append(f"{rid} 解释契约缺验证钩子 — 解释无法被证明")

        # 「新增」关系必须有 L0 变更记录：执行了新需求却不回写 L0 是最隐蔽的漂移。
        for link in link_rows:
            if base_id(link.get("L0")) != rid or "新增" not in (link.get("关系") or ""):
                continue
            change_log = paths.resolve("change-log.md", root or trace_path.parent)
            explanation = (link.get("解释/补充内容") or link.get("说明") or "")
            if not change_log.exists():
                problems.append(f"{rid} 标了『新增』但缺 L0 变更记录 — "
                                "先跑 loopctl.py amend，把新需求写进 .trustee/CHARTER/change-log.md")
            elif not any(k in explanation for k in ("回写", "来源", "变更记录")):
                problems.append(f"{rid} 标了『新增』但链接说明未引用回写/来源 — "
                                "新增必须回答「它从哪条人给的变更来」")

        rs = rs_text_for(lids, sections)
        if spec_path and Path(spec_path).exists():
            spec = Path(spec_path).read_text(encoding="utf-8")
            for fid in facts(snippet) & facts(row.get("摘要", "")):
                if fid not in facts(spec + rs):
                    problems.append(f"{rid} 数字未承接: 原文 {fid} 在 RS/spec 中找不到 — 疑似 30%→300% 式漂移")
        if has_neg(snippet) and has_pos(rs) and not has_neg(rs):
            problems.append(f"{rid} 否定词漂移: 原文是禁止/不得，RS 只写可以/允许 — 反例被改丢了")
        if warnings is not None:
            drift = fidelity_drift(snippet, rs)
            if drift:
                warnings.append(
                    f"{rid} 原文限定词未在 RS 摘要中显性出现：{'、'.join(drift)} — "
                    "只是提示（不阻断），请人工确认没有被弱化或缩窄；不得为消提示改写原文或强行加入词")

    # 分母侧检查：原文自己说了几句，每句去哪。放在最后，因为它给出的问题是
    # 「整份原文还有没人管的句子」，与单条 RQ 无关。
    raw_path = Path(source) if source else paths.resolve("raw.md", root or trace_path.parent)
    if raw_path.is_file():
        l0_ids = {base_id(r.get("ID")) for r in l0_rows} - {""}
        problems.extend(clause_problems(
            sections, raw_path.read_text(encoding="utf-8", errors="ignore"), l0_ids))
    return problems


def case_result(case: dict) -> tuple[bool, list[str]]:
    source = case.get("source", "")
    rs = case.get("rs", "")
    assertions = case.get("assertions") or {}
    problems: list[str] = []
    if assertions.get("number_match"):
        nums = facts(source)
        if nums and not (nums & facts(rs)):
            problems.append("number_match: 原文数字在 RS 中找不到")
    if assertions.get("polarity"):
        if has_neg(source) and has_pos(rs) and not has_neg(rs):
            problems.append("polarity: 否定词被改成了肯定")
    if assertions.get("no_orphan"):
        if not case.get("linked", True):
            problems.append("no_orphan: 承接链接缺失")
    return not problems, problems


def run_cases(path: Path) -> int:
    lines = [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    failures = 0
    for lineno, line in enumerate(lines, 1):
        try:
            case = json.loads(line)
        except json.JSONDecodeError as exc:
            print(f"[L0 CASE] 第 {lineno} 行 JSON 非法: {exc}")
            failures += 1
            continue
        ok, problems = case_result(case)
        want_ok = (case.get("expect") == "pass")
        matched = ok == want_ok
        status = "PASS" if matched else "FAIL"
        if not matched:
            failures += 1
        print(f"[L0 CASE] {case.get('id', lineno)} {status} "
              f"(expect={case.get('expect')}, got={'pass' if ok else 'fail'})"
              + (" — " + "；".join(problems) if problems else ""))
    if failures:
        print(f"[L0 CASES FAILED] {failures}/{len(lines)} 与期望不符")
        return 1
    print(f"[L0 CASES OK] {len(lines)} 条声明式用例全部符合期望")
    return 0


def project_root_of(path: Path) -> Path:
    """追溯矩阵所在的这一轮项目根。

    矩阵在 `.trustee/<层>/<阶段>/` 下，而原文锚点（`docs/req.md`）相对的是项目根
    ——解析基准必须切回 root，否则锚点会被找成不存在的相对路径。

    **切法是在 `.trustee` 那里截断，不是「往上数三层」**：目录深度会随布局代数变
    （v4 是 `<层>/<阶段>` 两级，v3 只有阶段一级，v2 是层号），数出来的根要么少跳
    一级（实测把 `.trustee` 当成了项目根，于是所有 `docs/...` 锚点一律报不存在）。

    实现搬到 `paths.root_of()`：别的脚本也要从工件反推根（审查要拿同轮日志对账），
    各自写一遍必然各自漂一次。
    """
    return paths.root_of(path)


def main() -> int:
    ap = argparse.ArgumentParser(description="L0→L1 保真门禁")
    ap.add_argument("traceability", nargs="?", help="traceability.md")
    ap.add_argument("--source", default="", help="需求原文路径（一般来自 state.l0.path）")
    ap.add_argument("--spec", default="", help="spec.md 路径，用于数字承接核对")
    ap.add_argument("--cases", default="", help="声明式 JSONL 用例集")
    args = ap.parse_args()

    if args.cases:
        return run_cases(Path(args.cases))
    if not args.traceability:
        ap.error("需要 traceability.md 或 --cases")
    path = Path(args.traceability)
    if not path.exists():
        print(f"[ERROR] 文件不存在: {path}")
        return 2
    root = project_root_of(path)
    warnings: list[str] = []
    problems = check_artifact(path, args.source or None, args.spec or None, root, warnings)
    for w in warnings:
        print(f"[WARN] {w}")
    if problems:
        print(f"[L0 CHECK FAILED] {path} — {len(problems)} 项:")
        for i, p in enumerate(problems, 1):
            print(f"  {i}. {p}")
        return 1
    print(f"[OK] {path} — L0→L1 原子化、承接、解释裁决与事实保真均通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())

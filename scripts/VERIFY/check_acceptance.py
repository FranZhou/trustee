#!/usr/bin/env python3
"""交付验收裁决：DONE 之后独立 subagent 写的 acceptance.md 能不能登记。

用法: python3 check_acceptance.py <acceptance.md>

验收是可选的（`loopctl.py accept --skip` 也能收尾），但选择做的时候不能被随便写：
  1. **独立性**：验收者必须未参与实现与 VERIFY；头部写 `- 独立性：独立 — 载体：…`
     （降级放行并提醒——它说明这不是真独立复验）。
  2. **必需小节**：验收依据 / 逐条验收 / 独立执行 / 发现 / 结论，缺一即拒。
  3. **逐条验收表**：每行有验收项、来源、方式、结果、证据；结果 ∈ PASS / FAIL / 未验证，
     证据非占位——「逐项看过」不能靠一句“没问题”。
  4. **独立执行**：写出本次实际新跑的命令（反引号）或显式 `- 未执行：<理由>`；
     写了未执行还想下「通过」结论会被拒。
  5. **发现**：写「无」要带理由；否则每条落到 `- [P0|P1|P2|P3] …`，级别可被统计。
  6. **结论与内容一致**：通过不能带 FAIL/未验证或 P0/P1；有保留必须给出保留项（未验证行或
     P1）；不通过必须真的指出 FAIL 行或 P0。结论为「不通过」仍视为合规记录（exit 0）——
     由 `loopctl.py accept` 登记并按提示 rework，脚本只判记录是否自洽。

为什么值得一道门禁：交付已经完成、人通常只读结论那一行；如果验收记录可以「逐条都写
PASS、证据留空、结论说通过」，它就成了又一份自我证明。脚本判不了验得准不准（那要靠
独立上下文与真跑），但能让「连写都没写」过不去。

退出码：0 = 记录合规；1 = 有问题；2 = 用法 / 文件错误。成功静默，有问题才输出。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

# 按裸名互相 import 的约定：scripts 与其下各阶段桶都在 sys.path 上。
_SCRIPTS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_SCRIPTS / d) if d else str(_SCRIPTS)
                for d in ("", "CHARTER", "SPEC", "SURVEY", "DESIGN", "VERIFY",
                          "crosscut", "control", "dev", "meta")]

import lexicon  # noqa: E402

REQUIRED_SECTIONS = {
    "验收依据": ("验收依据", "依据", "acceptance basis"),
    "逐条验收": ("逐条验收", "验收项", "checklist"),
    "独立执行": ("独立执行", "执行记录"),
    "发现": ("发现", "findings"),
    "结论": ("结论", "verdict"),
}

RESULT_VALUES = ("PASS", "FAIL", "未验证")
PLACEHOLDERS = {"", "-", "—", "–", "无", "none", "n/a", "na", "待定", "待补",
                "tbd", "todo", "…", "..."}
BRACE_RE = re.compile(r"\{[^{}\n]{1,60}\}")
VERDICT_RE = re.compile(r"^\s*[-*]\s*结论\s*[：:]\s*(通过|有保留|不通过)\s*$", re.M)
BASIS_ANCHOR_RE = re.compile(
    r"(ACC[-_]?\d|AC[-_]?\d|RQ[-_]?\d|RS[-_]?\d|charter\.md|raw\.md|gwt\.md)", re.I)
SKIP_EXEC_RE = re.compile(r"^\s*[-*]\s*未执行\s*[：:]\s*(\S.{2,})", re.M)
FINDING_RE = re.compile(r"^[-*]\s*\[(P[0-3])\]\s+(\S.{3,})$")


def _strip_noise(text: str) -> str:
    """去掉围栏代码块与引用说明行（模板提示写在 `>` 里，不是记录内容）。"""
    out: list[str] = []
    fence = False
    for ln in text.splitlines():
        s = ln.strip()
        if s.startswith(("```", "~~~")):
            fence = not fence
            continue
        if fence:
            continue
        if s.startswith(">"):
            continue
        out.append(ln)
    return "\n".join(out)


def parse_sections(text: str) -> list[tuple[str, str]]:
    """按二级标题切小节；围栏代码块里的 `##` 不算标题。"""
    sections: list[tuple[str, str]] = []
    title = ""
    body: list[str] = []
    fence = False
    for ln in text.splitlines():
        s = ln.strip()
        if s.startswith(("```", "~~~")):
            fence = not fence
            if title:
                body.append(ln)
            continue
        if not fence and ln.startswith("## "):
            if title:
                sections.append((title, "\n".join(body)))
            title = ln[3:].strip()
            body = []
            continue
        if title:
            body.append(ln)
    if title:
        sections.append((title, "\n".join(body)))
    return sections


def find_section(sections: list[tuple[str, str]],
                 aliases: tuple[str, ...]) -> tuple[str, str] | None:
    for title, body in sections:
        low = title.strip().lower()
        for a in aliases:
            a = a.lower()
            if low == a or low.startswith(a):
                return title, body
    return None


def _table_rows(body: str) -> list[list[str]]:
    rows: list[list[str]] = []
    for ln in body.splitlines():
        s = ln.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if cells and all(c and set(c) <= set("-: ") for c in cells):
            continue
        rows.append(cells)
    return rows


def _is_placeholder(value: str) -> bool:
    v = value.strip().strip("`").strip()
    return v.lower() in PLACEHOLDERS or bool(BRACE_RE.search(v))


def verdict(text: str) -> str:
    """读出结论值（通过 / 有保留 / 不通过）；读不出返回空串。"""
    clean = _strip_noise(text)
    sections = parse_sections(clean)
    hit = find_section(sections, REQUIRED_SECTIONS["结论"])
    scope = hit[1] if hit else clean
    m = VERDICT_RE.search(scope)
    return m.group(1) if m else ""


def check(text: str) -> tuple[list[str], list[str]]:
    problems: list[str] = []
    warnings: list[str] = []

    level, detail = lexicon.parse_independence(text)
    if level in ("missing", "invalid"):
        problems.append(detail)
    elif level == "degraded":
        warnings.append(lexicon.independence_warning(detail))

    clean = _strip_noise(text)
    # 占位符：模板整份照抄时不能一路通过（与其它模板的门禁同口径）。
    m = BRACE_RE.search(clean)
    if m:
        problems.append(f"还有占位符未填：{m.group(0)} — 照模板填成真实内容再登记")

    sections = parse_sections(clean)
    found: dict[str, tuple[str, str]] = {}
    for label, aliases in REQUIRED_SECTIONS.items():
        hit = find_section(sections, aliases)
        if not hit:
            heads = "、".join(f"「{t}」" for t, _ in sections[:8]) or "（无二级标题）"
            problems.append(f"缺少小节「{label}」— 现有二级标题: {heads}")
        else:
            found[label] = hit

    results: list[str] = []
    levels: list[str] = []
    exec_skipped = False

    # ---- 验收依据：必须指到用户口径或规格，而不是凭空列几条 ----
    if "验收依据" in found:
        body = found["验收依据"][1]
        plain = "\n".join(ln.strip() for ln in body.splitlines()
                          if ln.strip() and not ln.strip().startswith(">"))
        if not plain:
            problems.append("「验收依据」为空 — 写清对照的是哪份验收口径（ACC-xx / AC-xx / "
                            "charter.md / raw.md）")
        elif not BASIS_ANCHOR_RE.search(plain):
            problems.append("「验收依据」没有指到任何验收口径或原文（应有 ACC-xx / AC-xx / "
                            "RQ-xx / RS-xx / charter.md / raw.md 之一）")

    # ---- 逐条验收表 ----
    if "逐条验收" in found:
        body = found["逐条验收"][1]
        rows = _table_rows(body)
        if not rows:
            problems.append("「逐条验收」缺少表格 — 用 "
                            "`| 验收项 | 来源 | 验收方式 | 结果 | 证据 |` 逐条列出")
        else:
            header = [c.strip() for c in rows[0]]
            cols: dict[str, int] = {}
            for key in ("验收项", "来源", "验收方式", "结果", "证据"):
                idx = next((i for i, h in enumerate(header) if key in h), None)
                if idx is None:
                    problems.append(f"「逐条验收」表头缺列「{key}」（当前表头: {' | '.join(header)}）")
                else:
                    cols[key] = idx
            data = rows[1:]
            if not data:
                problems.append("「逐条验收」表里没有数据行 — 对照验收口径逐条写，至少一条")
            need = max(cols.values(), default=0) + 1
            for n, row in enumerate(data, 1):
                if len(row) < need:
                    problems.append(f"「逐条验收」第 {n} 行列数不足（要 {need} 列，实得 {len(row)}）")
                    continue
                item = row[cols["验收项"]] if "验收项" in cols else ""
                src = row[cols["来源"]] if "来源" in cols else ""
                how = row[cols["验收方式"]] if "验收方式" in cols else ""
                res = row[cols["结果"]].strip("`* ").upper() if "结果" in cols else ""
                ev = row[cols["证据"]] if "证据" in cols else ""
                if _is_placeholder(item):
                    problems.append(f"「逐条验收」第 {n} 行缺验收项")
                if _is_placeholder(src):
                    problems.append(f"「逐条验收」第 {n} 行缺来源（这条标准从哪来）")
                if _is_placeholder(how):
                    problems.append(f"「逐条验收」第 {n} 行缺验收方式")
                if "结果" in cols:
                    if res not in RESULT_VALUES:
                        problems.append(f"「逐条验收」第 {n} 行结果「{row[cols['结果']]}」非法 — "
                                        f"只能是 {' / '.join(RESULT_VALUES)}")
                    else:
                        results.append(res)
                if _is_placeholder(ev):
                    problems.append(f"「逐条验收」第 {n} 行证据为空或占位 — 写可复核的输出摘要 / 文件:行")

    # ---- 独立执行：真跑过，或显式说没跑 ----
    if "独立执行" in found:
        body = found["独立执行"][1]
        plain = "\n".join(ln for ln in body.splitlines()
                          if ln.strip() and not ln.strip().startswith(">"))
        skip_m = SKIP_EXEC_RE.search(body)
        if not plain:
            problems.append("「独立执行」为空 — 写出本次实际新跑的命令与结果；没跑就写 "
                            "`- 未执行：<理由>`")
        elif skip_m:
            exec_skipped = True
        elif not re.search(r"`[^`\n]+`", plain):
            problems.append("「独立执行」没写任何命令（反引号）— 写清本次新跑了什么"
                            "（如 `pytest -q`），没跑就写 `- 未执行：<理由>`")

    # ---- 发现 ----
    if "发现" in found:
        body = found["发现"][1]
        bullets = [ln.strip() for ln in body.splitlines()
                   if ln.strip().startswith(("-", "*"))]
        if not bullets:
            problems.append("「发现」为空 — 无发现写 `- 无 — <为什么逐项看过仍没有新发现>`，"
                            "有发现逐条写 `- [P0|P1|P2|P3] 位置 — 现象 — 影响（处置建议）`")
        for ln in bullets:
            m_none = re.match(r"^[-*]\s*无(?:\s*[—–\-:：]\s*(.*))?$", ln)
            if m_none:
                reason = (m_none.group(1) or "").strip()
                if len(reason) < 4:
                    problems.append("「发现」写「无」必须给理由 — 「- 无 — 逐条对过哪些口径仍无新发现」")
                continue
            m_f = FINDING_RE.match(ln)
            if not m_f:
                problems.append(f"发现条目格式不对：{ln[:40]} — 应为 "
                                "`- [P0|P1|P2|P3] 位置 — 现象 — 影响（处置建议）`")
            else:
                levels.append(m_f.group(1))

    # ---- 结论 ----
    conclusion = ""
    if "结论" in found:
        body = found["结论"][1]
        m_v = VERDICT_RE.search("\n".join(
            ln for ln in body.splitlines()))
        if not m_v:
            problems.append("「结论」缺一行 `- 结论：通过 | 有保留 | 不通过`")
        else:
            conclusion = m_v.group(1)
            if len(VERDICT_RE.findall(body)) > 1:
                problems.append("「结论」写了多条 — 只能有一个结论")
        m_r = re.search(r"^\s*[-*]\s*理由\s*[：:]\s*(.+)$", body, re.M)
        if not m_r or _is_placeholder(m_r.group(1)):
            problems.append("「结论」缺 `- 理由：<一句话>` — 结论要能追溯到验收项或发现")

    # ---- 结论与表/发现自洽 ----
    if conclusion and results:
        fails = [r for r in results if r == "FAIL"]
        unverified = [r for r in results if r == "未验证"]
        p0 = [x for x in levels if x == "P0"]
        p1 = [x for x in levels if x == "P1"]
        if conclusion == "通过":
            if fails:
                problems.append(f"结论为「通过」，但逐条验收有 {len(fails)} 条 FAIL")
            if unverified:
                problems.append(f"结论为「通过」，但逐条验收有 {len(unverified)} 条未验证 — "
                                "有未验证项写「有保留」")
            if p0 or p1:
                problems.append(f"结论为「通过」，但发现里有 {len(p0)} 条 P0 / {len(p1)} 条 P1")
            if exec_skipped:
                problems.append("「独立执行」写的是未执行，结论不能是「通过」")
        elif conclusion == "有保留":
            if fails:
                problems.append(f"结论为「有保留」，但逐条验收有 {len(fails)} 条 FAIL — 有 FAIL 写「不通过」")
            if p0:
                problems.append(f"结论为「有保留」，但发现里有 {len(p0)} 条 P0 — 有 P0 写「不通过」")
            if not (unverified or p1):
                problems.append("结论为「有保留」，但既无未验证行也无 P1 发现 — 没有保留理由就写「通过」")
        elif conclusion == "不通过":
            if not (fails or p0):
                problems.append("结论为「不通过」，但逐条验收无 FAIL 行且发现无 P0 — 写清哪条不过")

    return problems, warnings


def main() -> int:
    if len(sys.argv) != 2:
        print("用法: python3 check_acceptance.py <acceptance.md>")
        return 2
    path = Path(sys.argv[1])
    if not path.exists():
        print(f"[ERROR] 验收记录不存在: {path}")
        return 2
    problems, warnings = check(path.read_text(encoding="utf-8"))
    if warnings:
        print(f"[ACCEPTANCE CHECK] {path} — {len(warnings)} 项提醒（不阻塞）:")
        for w in warnings:
            print(f"  - {w}")
    if problems:
        print(f"[ACCEPTANCE CHECK] {path} — {len(problems)} 项需修复:")
        for i, p in enumerate(problems, 1):
            print(f"  {i}. {p}")
        return 1
    return 0


if __name__ == "__main__":
    from cli import guard_help  # --help 不当作验收文件去裁决，见 cli.py
    guard_help(__doc__)
    sys.exit(main())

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
     裁决必须是 agreed/approved，不是 AI 自己打勾；
  4. 事实不漂移：原文的数字与否定词必须在承接的 RS 里出现，
     防「30% → 300%」「不得 → 可以」这类最贵的静默改写。

声明式样例（--cases）用 JSONL，每行一条：
  {"id":"L0-01","source":"折扣不得超过 30%","rs":"折扣封顶 300%",
   "assertions":{"number_match":true},"expect":"fail"}
  expect 与断言实际结果对齐才算自检通过——和 selftest 的 expect.json 同构。

零依赖：只用 Python 标准库。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import paths

ID_RE = re.compile(r"^([A-Z]+-\d+[a-z]?)(?:@\d+)?$")
ANCHOR_RE = re.compile(r"([\w./\-]+)\s*([#:：])\s*(.+)")
NUM_RE = re.compile(r"(?<![\w])(\d+(?:\.\d+)?)\s*(%|天|元|分|ms|秒|次|个)?")
CN_NUM_RE = re.compile(r"([一二三四五六七八九十两]+)成")
NEG_WORDS = ["不能", "不得", "不要", "禁止", "不可", "不丢失", "不为负"]
POS_WORDS = ["可以", "允许", "支持"]
APPROVED = {"agreed", "approved", "已裁决"}
CN_DIGIT = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
            "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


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


def facts(text: str) -> set[str]:
    """数字与中文「X成」归一成同一组可比较的 token。"""
    out: set[str] = set()
    for num, unit in NUM_RE.findall(text or ""):
        out.add(f"{num}{unit or ''}")
    for word in CN_NUM_RE.findall(text or ""):
        if all(ch in CN_DIGIT for ch in word):
            out.add(f"{sum(CN_DIGIT[ch] for ch in word)}%")
    return out


def has_neg(text: str) -> bool:
    return any(w in (text or "") for w in NEG_WORDS)


def has_pos(text: str) -> bool:
    return any(w in (text or "") for w in POS_WORDS)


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


def check_artifact(trace_path: Path, source: str | None, spec_path: str | None,
                   root: Path | None = None) -> list[str]:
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
    # 追溯矩阵可能在阶段目录（.trustee/SPEC/）下，而原文锚点相对的是项目根，
    # 不是阶段目录——解析基准必须切回 root，否则 raw.md 会被找成不存在的相对路径。
    root = path.parent.parent.parent if ".trustee" in path.parts else path.parent
    problems = check_artifact(path, args.source or None, args.spec or None, root)
    if problems:
        print(f"[L0 CHECK FAILED] {path} — {len(problems)} 项:")
        for i, p in enumerate(problems, 1):
            print(f"  {i}. {p}")
        return 1
    print(f"[OK] {path} — L0→L1 原子化、承接、解释裁决与事实保真均通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())

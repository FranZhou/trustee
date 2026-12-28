#!/usr/bin/env python3
"""外部能力接入裁决：清点了可用 skill / MCP / 工具吗，取用的信息有出处、有落点吗。

用法: python3 check_sources.py <sources.md> [--root <工作区根>]

为什么需要它：
  - 用户机器上可能装了别的 skill / MCP；它们能补需求、契约、领域规则，
    但如果没有清单与取用记录，「从哪来的」就消失在对话里，下一轮无法复查；
  - 反过来，外部信息只能当输入，不能顶替本轮在仓库上跑出来的证据。
    取用记录把「采用 / 拒绝 + 落点」钉下来，冲突时能回答以谁为准。

只做确定性检查：
  1. 有没有「可用外部能力」清单（或明确写「无可用外部能力」）；
  2. 每条 SRC-xx 的字段完整、编号唯一、类型/可用性在词表内；
  3. 取用记录里的来源必须已登记；「采用」必须有真实存在的落点文件，
     且落点文件里引用了对应的 SRC-xx；
  4. 各产物里引用的 SRC-xx 必须在清单里存在。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_SCRIPTS / d) if d else str(_SCRIPTS)
                for d in ("", "CHARTER", "SPEC", "SURVEY", "DESIGN", "VERIFY",
                          "crosscut", "control", "dev", "meta")]

import paths  # noqa: E402

SRC_TITLE = "可用外部能力"
USE_TITLE = "取用记录"
CONFLICT_TITLE = "冲突与裁决"
SRC_COLS = ("ID", "类型", "名称 / 工具", "能提供什么", "可用性", "取用边界")
USE_COLS = ("ID", "来源", "取到的信息", "落点", "采用/拒绝", "理由")
SRC_TYPES = {"skill", "mcp", "tool", "cli"}
AVAILABILITY = {
    "可用": "可用", "available": "可用", "yes": "可用",
    "不可用": "不可用", "unavailable": "不可用", "no": "不可用",
}
USE_VERDICTS = {
    "采用": "采用", "adopt": "采用", "adopted": "采用",
    "accept": "采用", "accepted": "采用", "use": "采用", "used": "采用",
    "拒绝": "拒绝", "reject": "拒绝", "rejected": "拒绝",
    "decline": "拒绝", "declined": "拒绝", "refuse": "拒绝", "refused": "拒绝",
}
NONE_SRC_RE = re.compile(
    r"^\s*[-*]\s*(?:无可用外部能力|no (?:available )?external (?:capabilit(?:y|ies)|tools?|sources?))[^\n]*$",
    re.M | re.I)
NOT_USED_RE = re.compile(r"^\s*[-*]\s*(?:未取用|not used|unused)[：:]?\s*(.+)$", re.M | re.I)
NO_CONFLICT_RE = re.compile(r"^\s*[-*]\s*(?:无冲突|no conflicts?)[：:]?\s*.{6,}", re.M | re.I)
PLACEHOLDER_RE = re.compile(r"^(\{.*\}|[.…\-—]+|n/?a|待定|待补|tbd|todo|无|未填)\s*$", re.I)


def parse_sections(text: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    cur: str | None = None
    for line in text.splitlines():
        if line.startswith("## "):
            cur = line[3:].strip()
            out.setdefault(cur, [])
        elif cur is not None:
            out[cur].append(line)
    return out


def section_of(sections: dict[str, list[str]], title: str) -> list[str] | None:
    for name, lines in sections.items():
        if title in name:
            return lines
    return None


def parse_table(lines: list[str]) -> tuple[list[str], list[dict[str, str]]]:
    header: list[str] = []
    rows: list[dict[str, str]] = []
    for raw in lines:
        s = raw.strip()
        if not s.startswith("|"):
            if header:
                break
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
            continue
        if not header:
            header = cells
            continue
        rows.append({k: v for k, v in zip(header, cells)})
    return header, rows


def col(header: list[str], *needles: str) -> str | None:
    for h in header:
        if any(n in h.replace(" ", "") for n in needles):
            return h
    return None


def substantive(val: str, min_chars: int = 4) -> bool:
    v = (val or "").strip().strip("`").strip()
    if not v or PLACEHOLDER_RE.match(v):
        return False
    return len(re.sub(r"\s+", "", v)) >= min_chars


def resolve_landing(raw: str, root: Path) -> Path | None:
    v = (raw or "").strip().strip("`").strip()
    if not v or PLACEHOLDER_RE.match(v):
        return None
    p = Path(v)
    cands = [p] if p.is_absolute() else [root / p]
    try:
        cands.append(paths.resolve(v, root))
    except Exception:
        pass
    for c in cands:
        if c.exists():
            return c
    return None


def check(text: str, root: Path) -> list[str]:
    problems: list[str] = []
    sections = parse_sections(text)

    # ---- 1. 可用外部能力 ----
    avail = section_of(sections, SRC_TITLE)
    src_ids: set[str] = set()
    unavailable: set[str] = set()
    if avail is None:
        problems.append(
            f"缺少「## {SRC_TITLE}」小节 — 开工时要清点当前会话可用的 skill / MCP / 工具；"
            "没有可用能力也要写一行「- 无可用外部能力（已核对当前会话的 skill / MCP 列表）」")
    else:
        body = "\n".join(avail)
        none_line = NONE_SRC_RE.search(body)
        header, rows = parse_table(avail)
        if none_line:
            if rows:
                problems.append("「可用外部能力」同时写了「无可用外部能力」和清单表 — 二选一，"
                                "别让读者不知道到底有没有可用能力")
            elif len(re.sub(r"\s+", "", none_line.group(0))) < 14:
                problems.append("「无可用外部能力」要写清已核对什么（例：已核对当前会话的 skill / MCP 列表）")
        elif not rows:
            problems.append("「可用外部能力」既没有清单表，也没有「- 无可用外部能力：…」这一行 — "
                            "沉默无法区分「没清点」和「没有」")
        else:
            missing = [c for c in SRC_COLS if col(header, c.replace(" ", "")) is None]
            if missing:
                problems.append("可用外部能力表缺列：" + "、".join(missing) +
                                " — 应为 | ID | 类型 | 名称 / 工具 | 能提供什么 | 可用性 | 取用边界 |")
            else:
                id_c = col(header, "ID")
                type_c = col(header, "类型")
                name_c = col(header, "名称")
                what_c = col(header, "提供")
                avail_c = col(header, "可用性")
                bound_c = col(header, "边界")
                for row in rows:
                    sid = (row.get(id_c) or "").strip().strip("`")
                    if not re.fullmatch(r"SRC-\d{2,}", sid):
                        problems.append(f"来源 ID 非法: {sid!r} — 用 SRC-01 形式")
                        continue
                    if sid in src_ids:
                        problems.append(f"{sid} 重复登记 — 一个来源一个 ID")
                    src_ids.add(sid)
                    typ = (row.get(type_c) or "").strip()
                    if typ.lower() not in SRC_TYPES:
                        problems.append(f"{sid} 的类型「{typ or '空'}」不在词表内 — "
                                        f"只能是 {'/'.join(sorted(SRC_TYPES))}")
                    if not substantive(row.get(name_c) or "", 2):
                        problems.append(f"{sid} 没写名称 / 工具 — 之后没法核对你到底用了谁")
                    if not substantive(row.get(what_c) or "", 4):
                        problems.append(f"{sid} 没写能提供什么 — 说不出它能补什么，就不该列进来")
                    av_raw = (row.get(avail_c) or "").strip()
                    av = AVAILABILITY.get(av_raw.lower())
                    if av is None:
                        problems.append(f"{sid} 的可用性「{av_raw or '空'}」不合法 — "
                                        "只能是 可用 / 不可用（available / unavailable）")
                    if av == "不可用":
                        unavailable.add(sid)
                    if not substantive(row.get(bound_c) or "", 2):
                        problems.append(f"{sid} 没写取用边界 — 至少写清只读 / 只提建议 / 允许写什么")

    # ---- 2. 取用记录 ----
    uses = section_of(sections, USE_TITLE)
    use_count = 0
    if uses is None:
        problems.append(f"缺少「## {USE_TITLE}」小节 — 没有取用时写 "
                        "`- 未取用：{为什么用不上}`，取用了逐条登记")
    else:
        body = "\n".join(uses)
        none_line = NOT_USED_RE.search(body)
        header, rows = parse_table(uses)
        if rows:
            missing = [c for c in USE_COLS if col(header, c.replace(" ", "")) is None]
            if missing:
                problems.append("取用记录表缺列：" + "、".join(missing) +
                                " — 应为 | ID | 来源 | 取到的信息 | 落点 | 采用/拒绝 | 理由 |")
            else:
                id_c = col(header, "ID")
                src_c = col(header, "来源")
                info_c = col(header, "信息")
                land_c = col(header, "落点")
                use_c = col(header, "采用")
                why_c = col(header, "理由")
                seen_use: set[str] = set()
                for row in rows:
                    uid = (row.get(id_c) or "").strip().strip("`")
                    if not re.fullmatch(r"U-\d{2,}", uid):
                        problems.append(f"取用记录 ID 非法: {uid!r} — 用 U-01 形式")
                        continue
                    if uid in seen_use:
                        problems.append(f"取用记录 {uid} 重复")
                    seen_use.add(uid)
                    use_count += 1
                    src = (row.get(src_c) or "").strip().strip("`")
                    if src not in src_ids:
                        problems.append(f"{uid} 的来源 {src or '（空）'} 不在「可用外部能力」清单里 — "
                                        "没登记来源的取用无法追溯")
                    elif src in unavailable:
                        problems.append(f"{uid} 的来源 {src} 在清单里标了「不可用」却出现了取用记录 — "
                                        "先把它改成可用并写清依据")
                    if not substantive(row.get(info_c) or "", 6):
                        problems.append(f"{uid} 没写清取到了什么信息")
                    if not substantive(row.get(why_c) or "", 4):
                        problems.append(f"{uid} 没写采用或拒绝的理由")
                    verdict_raw = (row.get(use_c) or "").strip()
                    verdict = USE_VERDICTS.get(verdict_raw.lower())
                    if verdict is None:
                        problems.append(f"{uid} 的处置「{verdict_raw or '空'}」不合法 — "
                                        "只能写 采用 / 拒绝（adopt / reject）")
                    landing_raw = (row.get(land_c) or "").strip()
                    if verdict == "采用":
                        landing = resolve_landing(landing_raw, root)
                        if landing is None:
                            problems.append(f"{uid} 采用了外部信息，但落点「{landing_raw or '空'}」"
                                            "对应的文件不存在 — 采用了就要写进产物，不能停在对话里")
                        else:
                            try:
                                body_t = landing.read_text(encoding="utf-8", errors="ignore")
                            except OSError:
                                body_t = ""
                            if src and src not in body_t:
                                problems.append(f"{uid} 的落点 {landing_raw} 里没有提到 {src} — "
                                                f"在落点文件里引用 {src}，读者才能顺着找到出处")
                    elif verdict == "拒绝":
                        if landing_raw and not PLACEHOLDER_RE.match(landing_raw.strip("` ")):
                            if resolve_landing(landing_raw, root) is None:
                                problems.append(f"{uid} 拒绝的落点写了不存在的路径 {landing_raw} — "
                                                "拒绝时落点写「—」或真实文件")
        elif none_line:
            if len(re.sub(r"\s+", "", none_line.group(1))) < 6:
                problems.append("「未取用」要写清为什么这些可用能力这次用不上（至少 6 个字）")
        else:
            problems.append("「取用记录」既没有表，也没有「- 未取用：{理由}」这一行 — "
                            "要么记下用了什么，要么写清为什么没用")

    # ---- 3. 冲突与裁决 ----
    conflict = section_of(sections, CONFLICT_TITLE)
    if conflict is None:
        problems.append(f"缺少「## {CONFLICT_TITLE}」小节 — 外部信息与原文/约束冲突时以谁为准，必须留痕")
    else:
        lines = [ln.strip() for ln in conflict if ln.strip() and not ln.strip().startswith(">")]
        if not lines:
            problems.append("「冲突与裁决」是空的 — 没有冲突也要写「- 无冲突：{理由}」")
        elif not NO_CONFLICT_RE.search("\n".join(lines)):
            # 有冲突记录时，每条要能看出以谁为准
            joined = "\n".join(lines)
            if len(re.findall(r"^\s*[-*]\s+\S", joined, re.M)) == 0 or len(re.sub(r"\s+", "", joined)) < 6:
                problems.append("「冲突与裁决」要有可读的裁决条目，或写「- 无冲突：{理由}」")

    # ---- 4. 全文件里引用的 SRC 必须已登记 ----
    for sid in sorted(set(re.findall(r"\bSRC-\d{2,}\b", text)) - src_ids):
        problems.append(f"文中引用了未登记的来源 {sid} — 先在「可用外部能力」里登记")

    # ---- 5. 其他产物里引用的 SRC 必须存在 ----
    if src_ids or "SRC-" in text:
        for name in ("spec.md", "workorders.md", "gwt.md", "evidence.md",
                     "review.md", "convergence.md", "backcheck.md"):
            try:
                p = paths.resolve(name, root)
            except Exception:
                continue
            if not p.exists():
                continue
            for sid in sorted(set(re.findall(r"\bSRC-\d{2,}\b",
                                              p.read_text(encoding="utf-8", errors="ignore"))) - src_ids):
                problems.append(f"「{p.name}」引用了未登记的外部来源 {sid} — 先在 sources.md 登记")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description="外部能力接入裁决")
    ap.add_argument("sources", nargs="?", help="sources.md")
    ap.add_argument("--root", default="", help="工作区根；默认从 sources.md 反推")
    args = ap.parse_args()
    if not args.sources:
        print("用法: python3 check_sources.py <sources.md> [--root <工作区根>]")
        return 2
    path = Path(args.sources)
    if not path.exists():
        print(f"[ERROR] 文件不存在: {path}")
        return 2
    root = Path(args.root).resolve() if args.root else paths.root_of(path)
    problems = check(path.read_text(encoding="utf-8"), root)
    if not problems:
        return 0
    print(f"[SOURCES CHECK FAILED] {path} — {len(problems)} 项需要修复:")
    for i, p in enumerate(problems, 1):
        print(f"  {i}. {p}")
    return 1


if __name__ == "__main__":
    from cli import guard_help
    guard_help(__doc__)
    sys.exit(main())

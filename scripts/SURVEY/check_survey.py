#!/usr/bin/env python3
"""SURVEY 候选账本门禁：把「现状是怎么找全的」变成可回链、可对账的账本。

用法:
  python3 check_survey.py survey-ledger.md reality-audit.md

reality-audit.md 回答「差距是什么」；survey-ledger.md 回答「凭什么说找全了」。
本脚本只做**机械核对**，不做语义判定，不绑定任何语言、框架或检索工具：
  - 检索记录 Q-xx：字段齐全；覆盖类别是登记集里的 13 类且全部被覆盖
    （八类符号耦合 + 五类跨进程耦合，见 references/SURVEY/codebase-reality.md）；
    原始输出文件真实存在，去掉空行与 `#` 注释后的行数 = 声称命中数。
  - 候选命中 H-xx：来源 Q-xx 存在；处置 100% 非空且只能是 改 / 回归点 / 无关；
    落点可核对（改 → 指向真实 C-xx；回归点 → 指向真实 REG-xx 或 C-xx；无关 → 给依据）。
  - 行为证据：每个 C-xx 至少一条可执行锚点——基线日志里 PASS 的用例名，
    或落盘的非空输出文件（探针 stdout / 测试摘录 / 覆盖报告）。
  - 账本依据：reality-audit.md 的每个 C-xx 都挂到账本条目（指向它的 H-xx 或 Q-xx），
    双向一致；找不到挂点的 C-xx 说明账本搜索没用到结论里。
  - 独立挑战：新上下文反证一轮，挑战者 / 挑战方式 / 抽查条目 / 结论 / 缺口与回写
    全部非空，抽查条目指向真实 ID；有新增项时 `新增项反证` 必须逐个覆盖（换词/换入口反查）。

设计原则:
  - 静默即通过；失败才输出。
  - 平台无关：检索方式写什么工具都行，只要原始输出落盘且计数对得上；
    行为证据只认「测试日志里存在的用例名」或「真实存在的输出文件」，不认出哪个框架。
  - 分母不来自结论自己：命中数来自落盘文件行数，不来自 AI 复述的数字。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# 脚本按阶段分桶，但仍按裸名互相 import（与其他门禁同一约定）。
_SCRIPTS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_SCRIPTS / d) if d else str(_SCRIPTS)
                for d in ("", "CHARTER", "SPEC", "SURVEY", "DESIGN", "VERIFY",
                          "crosscut", "control", "dev", "meta")]

import lexicon  # noqa: E402
import paths  # noqa: E402

try:
    from replay_gate import detect_cases as _detect_cases
except Exception:  # 解析器不可用不应让账本门禁整体失效
    _detect_cases = None

# 与 references/SURVEY/codebase-reality.md 的八类符号耦合 + 五类跨进程耦合逐字一致。
# 这是登记集，不是语义词表：脚本只核对「每一类都被搜过」，不判断搜法对不对。
CATEGORIES = (
    "符号实现",
    "契约实现",
    "扩展/混入",
    "状态传播",
    "隐式通知",
    "持久化",
    "构建边界",
    "现有测试",
    "配置与开关",
    "跨进程契约与序列化",
    "任务与调度",
    "权限与安全边界",
    "可观测性与运维资产",
)

DISPOSITIONS = {
    "改": "改",
    "修改": "改",
    "调整": "改",
    "change": "改",
    "modify": "改",
    "回归点": "回归点",
    "回归": "回归点",
    "regression": "回归点",
    "无关": "无关",
    "irrelevant": "无关",
    "not relevant": "无关",
}

BLANK = {"", "-", "—", "无", "N/A", "n/a", "tbd", "不适用", "none",
         "not applicable", "na", "missing"}
# 落盘输出文件可接受的「数据」后缀：源码/测试文件本身不是行为证据。
OUTPUT_SUFFIXES = {".txt", ".log", ".json", ".jsonl", ".xml", ".csv", ".tap",
                   ".md", ".out", ".html", ".htm", ".sarif"}
# 忽略列表：不是某个测试名，只是通用词。
GENERIC_TOKENS = {"test", "tests", "case", "cases", "baseline", "evidence",
                  "pass", "passed", "fail", "failed", "true", "false"}

Q_RE = re.compile(r"\bQ-\d+\b")
H_RE = re.compile(r"\bH-\d+\b")
C_RE = re.compile(r"\bC-\d+\b")
REG_RE = re.compile(r"\bREG-\d+\b")


def section(text: str, title: str) -> str:
    m = re.search(rf"^#{{2,3}}\s+{re.escape(title)}[^\n]*\n(.*?)(?=^#{{2,3}}\s|\Z)",
                  text, re.M | re.S)
    return m.group(1) if m else ""


def parse_cases(text: str) -> list[tuple[str, str]]:
    parts = re.split(r"^##\s+(C-\d+).*$", text, flags=re.M)
    return [(parts[i], parts[i + 1]) for i in range(1, len(parts), 2)]


def field(body: str, name: str) -> str:
    m = re.search(rf"^-[ \t]*{re.escape(name)}[：:][ \t]*(.*)$", body, re.M)
    return m.group(1).strip() if m else ""


def is_blank(value: str) -> bool:
    return not value or value.strip().lower() in {v.lower() for v in BLANK} or value.strip().startswith("{")


def _split_row(line: str) -> list[str]:
    """按 `|` 切 markdown 表格行：反引号代码段里的 `|`、转义的 `\\|` 都算单元格内容。"""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    cells: list[str] = []
    buf: list[str] = []
    in_code = False
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == "\\" and i + 1 < len(s) and s[i + 1] == "|":
            buf.append("|")
            i += 2
            continue
        if ch == "`":
            in_code = not in_code
            buf.append(ch)
        elif ch == "|" and not in_code:
            cells.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
        i += 1
    cells.append("".join(buf).strip())
    return cells


def read_table(body: str, want_header: list[str]) -> tuple[list[list[str]], list[str]]:
    """从 markdown 小节里读出第一张表 → (数据行, 结构问题)。"""
    problems: list[str] = []
    cells_rows = [_split_row(ln) for ln in body.splitlines()
                  if ln.strip().startswith("|")]
    if not cells_rows:
        return [], ["缺少表格"]
    header = [c.strip() for c in cells_rows[0]]
    # 表头可能带括号补充说明，按前缀匹配即可
    if len(header) < len(want_header) or any(
            want_header[i] not in header[i] for i in range(len(want_header))):
        return [], [f"表头应为 {' | '.join(want_header)}（当前：{' | '.join(header)}）"]
    rows: list[list[str]] = []
    for raw in cells_rows[1:]:
        cells = [c.strip() for c in raw]
        if all(set(c) <= set("-: ") for c in cells):
            continue                      # 分隔行
        rows.append(cells)
    return rows, problems


def resolve_file(rel: str, root: Path, ledger: Path) -> Path | None:
    """解析账本里写的相对路径：先按项目根，再按账本所在目录。"""
    rel = rel.strip().strip("`").strip()
    if not rel or rel.startswith("/") or re.match(r"^[A-Za-z]:[\\/]", rel):
        return None
    p = Path(rel)
    if ".." in p.parts:
        return None
    for base in (root, ledger.parent):
        cand = (base / p)
        if cand.is_file():
            return cand
    return None


def output_lines(path: Path) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []
    return [ln.strip() for ln in text.splitlines()
            if ln.strip() and not ln.strip().startswith("#")]


def _baseline_logs(audit_text: str, audit_path: Path, root: Path) -> tuple[list[str], dict[str, str], list[str]]:
    """返回 (日志原文列表, {case 名: 状态}, 问题列表)。解析口径与 check_reality 一致。"""
    logs: list[str] = []
    case_status: dict[str, str] = {}
    problems: list[str] = []
    base = section(audit_text, "基线快照")
    log_field = field(base, "基线日志") if base else ""
    if not log_field or is_blank(log_field) or re.match(
            r"^(无|不适用|none|n/?a|not applicable)\b", log_field.strip(), re.I):
        return logs, case_status, problems
    for item in re.split(r"[、,，;；]", log_field.strip()):
        m = re.match(r"\s*`?([\w./\\-]+\.\w+)`?\s*", item)
        if not m:
            continue
        name = m.group(1)
        p = Path(name)
        if not p.is_absolute():
            cand = audit_path.parent / p
            if not cand.exists():
                alt = paths.resolve(p.name, root)
                cand = alt if alt.exists() else cand
            p = cand
        if not p.is_file():
            problems.append(f"账本核对行为证据需要基线日志 {name}，但它不存在 — 无法把测试名回译")
            continue
        try:
            txt = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            problems.append(f"基线日志 {name} 读不出来")
            continue
        logs.append(txt)
        if _detect_cases is not None:
            cases, _ = _detect_cases(txt, "auto", None)
            for k, v in cases.items():
                case_status[str(k)] = str(v)
    return logs, case_status, problems


def _anchor_in_logs(anchor: str, case_status: dict[str, str], log_texts: list[str]) -> tuple[bool, str]:
    """锚点能否落回基线日志里的一个 PASS 用例。返回 (ok, 说明)。"""
    anchor = anchor or ""
    # 1) 精确命中：锚点里直接出现完整 case 名（多个命中时任一 PASS 即可）
    not_pass = ""
    for name, status in case_status.items():
        if name and name in anchor:
            if status == "PASS":
                return True, ""
            not_pass = not_pass or f"基线日志里 {name} 的状态是 {status}，不是 PASS"
    if not_pass:
        return False, not_pass
    tokens = re.findall(r"[A-Za-z_][\w.:/\-]*", anchor)
    for tok in tokens:
        if len(tok) < 4 or tok.lower() in GENERIC_TOKENS:
            continue
        for name, status in case_status.items():
            leaf = re.split(r"[.:/\[\]\s]", name)[-1] if name else ""
            if name == tok or name.endswith("." + tok) or name.endswith("::" + tok) \
                    or name.endswith("/" + tok) or name.endswith(" " + tok) \
                    or (leaf and tok == leaf):
                if status == "PASS":
                    return True, ""
                not_pass = not_pass or f"基线日志里 {name} 的状态是 {status}，不是 PASS"
    if not_pass:
        return False, not_pass
    # 2) 日志解析器不识别该格式时的回退处理：反引号片段或长标识在日志原文里出现
    if not case_status:
        probes = re.findall(r"`([^`\n]+)`", anchor)
        probes += [t for t in tokens if len(t) >= 6 and t.lower() not in GENERIC_TOKENS]
        for probe in probes:
            for txt in log_texts:
                if probe and probe in txt:
                    return True, ""
    return False, ""


def _anchor_file(anchor: str, root: Path, ledger: Path) -> Path | None:
    """锚点里能落到磁盘上非空输出文件的路径 → 文件；找到返回 Path，找不到 None。"""
    cands = re.findall(r"`([^`\n]+)`", anchor or "")
    cands += re.findall(r"(?<![\w/])([\w./\-]+\.(?:txt|log|json|jsonl|xml|csv|tap|md|out|html|htm|sarif))\b",
                        anchor or "", re.I)
    for raw in cands:
        raw = raw.strip()
        if not raw or " " in raw:
            continue
        p = Path(raw)
        if p.suffix.lower() not in OUTPUT_SUFFIXES:
            continue
        f = resolve_file(raw, root, ledger)
        if f is None:
            continue
        try:
            txt = f.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if txt.strip():
            return f
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="SURVEY 候选账本门禁：结构、原始输出、100% 处置、行为证据锚点、独立挑战")
    ap.add_argument("ledger", help="survey-ledger.md 路径")
    ap.add_argument("audit", help="reality-audit.md 路径")
    args = ap.parse_args(argv)

    ledger = Path(args.ledger)
    audit_path = Path(args.audit)
    if not ledger.exists():
        print(f"[ERROR] 文件不存在: {ledger}")
        return 2
    if not audit_path.exists():
        print(f"[ERROR] 文件不存在: {audit_path}")
        return 2

    ledger_text = ledger.read_text(encoding="utf-8")
    audit_text = audit_path.read_text(encoding="utf-8")
    root = paths.root_of(ledger)
    problems: list[str] = []

    audit_cases = parse_cases(audit_text)
    c_ids = [cid for cid, _ in audit_cases]
    c_alias = {}
    for cid, body in audit_cases:
        c_alias[cid] = body
    reg_ids = set(REG_RE.findall(audit_text))

    # ---- 检索记录 Q-xx ----
    q_body = section(ledger_text, "检索记录")
    q_ids: set[str] = set()
    covered: set[str] = set()
    if not q_body:
        problems.append("缺少『检索记录』节 — 检索查询记录（Q-xx）没有落点")
    else:
        rows, tprobs = read_table(q_body, ["Q", "假设", "检索方式", "原始输出", "命中数", "覆盖类别"])
        problems.extend(f"检索记录表：{p}" for p in tprobs)
        if not rows:
            problems.append("检索记录表没有任何 Q-xx 行 — 没有检索就没有分母")
        for cells in rows:
            if len(cells) < 6:
                problems.append(f"检索记录行字段不足（需要 6 列）：{' | '.join(cells)}")
                continue
            qid, hyp, method, raw, hits_s, cat = cells[:6]
            if not re.fullmatch(r"Q-\d+", qid):
                problems.append(f"检索记录 ID 非法（应为 Q-xx）：{qid or '空'}")
                continue
            if qid in q_ids:
                problems.append(f"{qid} 重复 — 每个检索记录只能登记一次")
                continue
            q_ids.add(qid)
            if len(hyp) < 4:
                problems.append(f"{qid} 缺『假设』— 写清这次检索想回答什么")
            if len(method) < 3 or not lexicon.has_anchor(method):
                problems.append(
                    f"{qid} 『检索方式』缺可核对锚点 — 写真实用到的工具与操作/查询"
                    "（命令、符号、调用链查询、测试清单等皆可，平台不限），"
                    "并保留可核对的写法（如反引号命令）")
            if not cat:
                problems.append(f"{qid} 缺『覆盖类别』— 13 类耦合逐类搜过，每类至少一条 Q")
            elif cat not in CATEGORIES:
                problems.append(
                    f"{qid} 覆盖类别『{cat}』不在登记集里 — 只能是：{'、'.join(CATEGORIES)}")
            else:
                covered.add(cat)
            if len(hits_s) == 0 or not re.fullmatch(r"\d+", hits_s):
                problems.append(f"{qid} 『命中数』必须是非负整数（当前：{hits_s or '空'}）")
            if not raw:
                problems.append(f"{qid} 缺『原始输出』路径 — 没有落盘输出就无法回链真实检索")
            else:
                out = resolve_file(raw, root, ledger)
                if out is None:
                    problems.append(
                        f"{qid} 原始输出 {raw} 不存在 — 检索输出必须真实落盘"
                        "（相对项目根或账本所在目录）")
                elif re.fullmatch(r"\d+", hits_s):
                    n = len(output_lines(out))
                    if n != int(hits_s):
                        problems.append(
                            f"{qid} 命中数声称 {hits_s}，原始输出实际 {n} 行"
                            "（忽略空行与 # 注释）— 分母必须来自落盘输出，不是复述的数字")
        for cat in CATEGORIES:
            if cat not in covered:
                problems.append(
                    f"检索记录未覆盖类别『{cat}』— 八类符号耦合 + 五类跨进程耦合"
                    "逐类搜过（见 references/SURVEY/codebase-reality.md）")

    # ---- 候选命中 H-xx ----
    h_body = section(ledger_text, "候选命中")
    h_ids: set[str] = set()
    h_rows: dict[str, dict] = {}
    if not h_body:
        problems.append("缺少『候选命中』节 — 候选命中清单（H-xx）没有落点")
    else:
        rows, tprobs = read_table(h_body, ["H", "位置", "来源", "处置", "依据/落点"])
        problems.extend(f"候选命中表：{p}" for p in tprobs)
        for cells in rows:
            if len(cells) < 5:
                problems.append(f"候选命中行字段不足（需要 5 列）：{' | '.join(cells)}")
                continue
            hid, pos, src, disp_raw, link = cells[:5]
            if not re.fullmatch(r"H-\d+", hid):
                problems.append(f"候选命中 ID 非法（应为 H-xx）：{hid or '空'}")
                continue
            if hid in h_ids:
                problems.append(f"{hid} 重复 — 每条候选命中只能登记一次")
                continue
            h_ids.add(hid)
            if not pos or not lexicon.has_anchor(pos):
                problems.append(f"{hid} 『位置』缺可核对锚点 — 写 文件:行号 或具体符号")
            src_ids = Q_RE.findall(src)
            if not src_ids:
                problems.append(f"{hid} 缺『来源』— 必须指向产生它的 Q-xx")
            for q in src_ids:
                if q not in q_ids:
                    problems.append(f"{hid} 的来源 {q} 不在检索记录里 — 候选不能凭空出现")
            disp = DISPOSITIONS.get(disp_raw.strip().lower(), DISPOSITIONS.get(disp_raw.strip(), ""))
            if not disp:
                problems.append(
                    f"{hid} 『处置』为空或非法（当前：{disp_raw or '空'}）— "
                    "每条候选都必须处置，只能是 改 / 回归点 / 无关")
            if not link or not lexicon.has_anchor(link):
                problems.append(
                    f"{hid} 缺『依据/落点』— 处置必须落到可核对的位置"
                    "（改→C-xx；回归点→REG-xx 或 C-xx；无关→带锚点的理由）")
            c_refs: list[str] = []
            if disp == "改":
                c_refs = C_RE.findall(link)
                if not c_refs:
                    problems.append(f"{hid} 处置『改』必须落到 C-xx — 候选没有变更项承接")
                for c in c_refs:
                    if c not in c_ids:
                        problems.append(f"{hid} 处置落点 {c} 在 reality-audit.md 里不存在")
            elif disp == "回归点":
                refs = C_RE.findall(link) + REG_RE.findall(link)
                if not refs:
                    problems.append(f"{hid} 处置『回归点』必须落到 REG-xx 或 C-xx")
                for c in C_RE.findall(link):
                    if c not in c_ids:
                        problems.append(f"{hid} 回归点 {c} 在 reality-audit.md 里不存在")
                for r in REG_RE.findall(link):
                    if r not in reg_ids:
                        problems.append(f"{hid} 回归点 {r} 在 reality-audit.md 的 Regression Invariant 清单里不存在")
            h_rows[hid] = {"disp": disp, "c_refs": c_refs, "link": link, "pos": pos}

    # ---- 行为证据 ----
    beh_body = section(ledger_text, "行为证据")
    beh_seen: set[str] = set()
    beh_attempted: set[str] = set()
    if not beh_body:
        problems.append(
            "缺少『行为证据』节 — 每个 C-xx 至少一条可执行锚点"
            "（基线日志里 PASS 的用例名，或落盘的非空输出文件）")
    else:
        log_texts, case_status, log_probs = _baseline_logs(audit_text, audit_path, root)
        problems.extend(log_probs)
        rows, tprobs = read_table(beh_body, ["C", "锚点", "说明"])
        problems.extend(f"行为证据表：{p}" for p in tprobs)
        for cells in rows:
            if len(cells) < 3:
                problems.append(f"行为证据行字段不足（需要 3 列）：{' | '.join(cells)}")
                continue
            cid, anchor, note = cells[:3]
            if not re.fullmatch(r"C-\d+", cid):
                problems.append(f"行为证据的 C 列非法（应为 C-xx）：{cid or '空'}")
                continue
            if cid not in c_ids:
                problems.append(f"行为证据指向 {cid}，但 reality-audit.md 里没有这个 C")
                continue
            if len(note) < 4:
                problems.append(f"{cid} 的行为证据缺『说明』— 写清它证明了哪段行为")
            beh_attempted.add(cid)
            ok_log, why = _anchor_in_logs(anchor, case_status, log_texts)
            file_hit = None if ok_log else _anchor_file(anchor, root, ledger)
            if not ok_log and file_hit is None:
                detail = f"（{why}）" if why else ""
                problems.append(
                    f"{cid} 的行为证据锚点『{anchor}』无法核对 — 必须是基线日志里 PASS 的"
                    f"用例名，或落盘的非空输出文件（探针 stdout / 测试摘录 / 覆盖报告）{detail}")
            else:
                beh_seen.add(cid)
        for cid in c_ids:
            if cid not in beh_attempted:
                problems.append(
                    f"{cid} 没有可执行的行为证据锚点 — 在『行为证据』表登记基线 PASS 用例名"
                    "或落盘输出文件；只有读码叙述不算事实")

    # ---- 账本依据（reality-audit ↔ ledger 双向对账）----
    c_refs_by_c: dict[str, list[str]] = {}
    for cid, body in audit_cases:
        ref = field(body, "账本依据")
        if is_blank(ref):
            problems.append(
                f"{cid} 缺『账本依据』— 每个 C-xx 必须挂到账本条目（指向它的 H-xx 或 Q-xx），"
                "否则检索记录可以只是形同虚设")
            c_refs_by_c[cid] = []
            continue
        refs = Q_RE.findall(ref) + H_RE.findall(ref)
        if not refs:
            problems.append(f"{cid} 『账本依据』没有指向任何 Q-xx / H-xx — 挂不到账本条目")
        for rid in refs:
            if rid.startswith("Q-") and rid not in q_ids:
                problems.append(f"{cid} 的账本依据 {rid} 不在检索记录里")
            if rid.startswith("H-") and rid not in h_ids:
                problems.append(f"{cid} 的账本依据 {rid} 不在候选命中里")
        c_refs_by_c[cid] = refs
        valid_basis = any(
            (r in q_ids) or
            (r in h_rows and h_rows[r]["disp"] == "改" and cid in h_rows[r]["c_refs"])
            for r in refs)
        if refs and not valid_basis:
            problems.append(
                f"{cid} 的『账本依据』没有落到指向它的 H-xx（处置=改）或 Q-xx — "
                "候选与变更项对不上")

    for hid, info in h_rows.items():
        if info["disp"] != "改":
            continue
        for cid in info["c_refs"]:
            if cid in c_refs_by_c and hid not in c_refs_by_c[cid]:
                problems.append(
                    f"{hid} 的处置落点是 {cid}，但 {cid} 的『账本依据』没有列出 {hid} — "
                    "账本与 reality-audit 双向对账不一致")

    # ---- 新增项反证：每个「新增」都要被换词/换入口反查过 ----
    add_cids: list[str] = []
    parts_c = re.split(r"^##\s+(C-\d+)[^\n]*$", audit_text, flags=re.M)
    for i in range(1, len(parts_c), 2):
        cid, body = parts_c[i], parts_c[i + 1]
        mcls = re.search(r"^[- \t]*变更分类[：:][ \t]*(.*)$", body, re.M)
        cls = (mcls.group(1) if mcls else "").strip().lower()
        if re.search(r"(新增|添加|\badd\b|\badded\b|\bnew\b)", cls) and not re.search(
                r"(复用|调整|reuse|modify|adjust)", cls):
            add_cids.append(cid)

    # ---- 独立挑战 ----
    chal_body = section(ledger_text, "独立挑战")
    degraded_note = ""
    if not chal_body:
        problems.append(
            "缺少『独立挑战』节 — 现状识别必须由新上下文反证一轮（换关键词重查 / 抽查原始输出），"
            "自己证实自己不算核实")
    else:
        challenger = field(chal_body, "挑战者")
        method = field(chal_body, "挑战方式")
        sampled = field(chal_body, "抽查条目")
        conclusion = field(chal_body, "结论")
        writeback = field(chal_body, "缺口与回写")
        if is_blank(challenger) or len(challenger) < 4:
            problems.append("独立挑战缺『挑战者』— 写清由哪个新上下文/独立子代理执行")
        level, detail = lexicon.parse_independence(chal_body)
        if level in ("missing", "invalid"):
            problems.append(f"独立挑战：{detail}")
        elif level == "degraded":
            degraded_note = lexicon.independence_warning(detail)
        if is_blank(method) or len(method) < 4 or not lexicon.has_anchor(method):
            problems.append(
                "独立挑战缺『挑战方式』的可核对锚点 — 写清抽查了哪些原始输出、换了什么"
                "关键词/方式重查（命令或条目 ID）")
        if is_blank(sampled):
            problems.append("独立挑战缺『抽查条目』— 至少列出被抽查的 Q/H/C/REG 条目")
        else:
            known_ids = q_ids | h_ids | set(c_ids) | reg_ids
            refs = (Q_RE.findall(sampled) + H_RE.findall(sampled)
                    + C_RE.findall(sampled) + REG_RE.findall(sampled))
            existing = []
            for rid in refs:
                if rid in known_ids:
                    existing.append(rid)
                else:
                    problems.append(f"独立挑战抽查条目 {rid} 不存在 — 抽查不能指向空条目")
            if len(set(existing)) < 2:
                problems.append(
                    "独立挑战的『抽查条目』至少要有 2 个真实条目（Q/H/C/REG）— "
                    "只抽查一条等于没有反证")
        if is_blank(conclusion) or len(conclusion) < 4:
            problems.append("独立挑战缺『结论』— 写清抽查/重查后确认了什么、推翻了什么")
        if is_blank(writeback) or len(writeback) < 4:
            problems.append(
                "独立挑战缺『缺口与回写』— 没有缺口写『无 — <理由>』；"
                "有缺口写清回写到哪个账本条目或文件")
        elif not re.match(r"^(无|没有|none|no gap|no issue)\b", writeback, re.I) \
                and not lexicon.has_anchor(writeback):
            problems.append(
                "独立挑战的『缺口与回写』缺可核对锚点 — 写清回写到哪个文件或条目（如 Q-03 / C-02）；"
                "确无缺口写『无 — <理由>』")
        if add_cids:
            recheck = field(chal_body, "新增项反证")
            if is_blank(recheck):
                problems.append(
                    "独立挑战缺『新增项反证』— 本轮有新增项 " + "、".join(add_cids)
                    + "：每个新增项都要换关键词/从入口反查一遍『真的没有现成能力吗』，"
                    "写清换了什么词/路径、结果与结论")
            else:
                for cid in add_cids:
                    if cid not in recheck:
                        problems.append(
                            f"独立挑战的『新增项反证』未覆盖 {cid} — 每个新增项都要换词/换入口反证，"
                            "不能只抽查自己挑的条目")
                probe = re.sub(r"\bC-\d+[a-z]?\b", "", recheck)
                if not lexicon.has_anchor(probe):
                    problems.append(
                        "独立挑战的『新增项反证』缺可核对锚点 — 写清换的词/检索命令/入口路径"
                        "与结果（如 `grep -rniE \"coupon|discount|promo\"` 命中 0、或命中某文件:行号）；"
                        "只点 C-xx 编号不算反证")

    if degraded_note:
        print(f"[SURVEY LEDGER] {ledger} — 提醒（不阻塞）：{degraded_note}")
    if not problems:
        return 0
    print(f"[SURVEY LEDGER FAILED] {ledger} — {len(problems)} 项需要修复:")
    for i, p in enumerate(problems, 1):
        print(f"  {i}. {p}")
    return 1


if __name__ == "__main__":
    from cli import guard_help  # --help 不当作输入文件去裁决，见 cli.py
    guard_help(__doc__)
    sys.exit(main())

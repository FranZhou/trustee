#!/usr/bin/env python3
"""分层追溯完成度反推：五层（L0→L1→L2 实施设计→L3 验收契约→L4 实现证据）。

用法: python3 rollup_coverage.py <traceability.md> [reality-audit.md] --units <workorders.md> --gwt <gwt.md>

链接 L1→L2 / L2→L3 由 DESIGN 产物派生：L1→L2 取 workorders.md 每个 DS 块的
parent / 关系，L2→L3 取 gwt.md 每个 AC/REG 块的 parent / 类型——同一事实只在
产物里写一次，不在 traceability.md 再手抄一份。链接 L0→L1 仍写在矩阵里（唯一载体）。

设计目标: 把"完成度推测"从主观感觉变成可复现的数字。
  - 分母一律用上游条目总数，让遗漏无法凭空消失。
  - AI 自报证据权重为 0，堵住自我证明漏洞。
  - 输出覆盖缺口（漏承接）与兑现缺口（未达标）两张清单。
  - 显式报出 cov(L2→L3)：设计单元没配验收契约的缺口。
  - 传 reality-audit.md 时追加第三维"现状闭合"：基线/勘察/回归缺口。

版本失效（对齐 OpenFastTrace 的 predated / outdated）:
  - 条目 ID 可带版本：RS-01@2，省略 @ 视为 @1。同一 base 取最高版本为当前版本。
  - predated：覆盖链接指向的版本低于当前版本 → 该链接视为未重新确认，不计入覆盖。
  - outdated：证据关联的验收契约版本低于当前版本 → 该证据不计分（旧绿不得为新版背书）。
  - 因此"需求改了、旧证据还挂着绿灯"不再可能静默通过。

追溯矩阵缺陷（对齐 OpenFastTrace 的 duplicate / unwanted / transitive defect）:
  - duplicate：同一 ID 同一版本被定义多次，覆盖统计会失真。
  - unwanted：表内 parent 与 workorders.md / gwt.md 块头 parent 不一致 → 挂错上游，追溯会走到错误分支。
  - transitive defect：上游未定稿（未 reviewed）时，其下游证据标"传递缺陷"，不计入完成度。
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

import re
import sys
from pathlib import Path

# BLOCKED = 依赖未就绪，本轮证明不了：0 分，但不是「无效结果」——它是一条
# 如实登记的结论，拒掉它只会把人推回「写 self 或干脆编个 PASS」。
# 它在这里的作用是让完成度掉下来、并在报告里单独列一行，而不是静默消失。
RESULT_COEFF = {"PASS": 1.0, "PARTIAL": 0.5, "FAIL": 0.0, "BLOCKED": 0.0}
NO_REG_RE = re.compile(
    r"回归契约[：:]\s*(?:不适用|n/?a|not applicable)\s*[—\-:：（(]\s*(.{6,})", re.I)
STRENGTH_WEIGHT = {"auto": 1.0, "manual": 0.8, "review": 0.7, "self": 0.0}
# 达线下限：review 级证据（0.7）算达标——视觉/交互类验收的主证据本就是 review/manual，
# 若要求 1.0，等于逼用户把 review 谎报成 auto。而 PARTIAL+auto（0.5）与 self（0）
# 仍判未达标：前者没做完，后者是自报。门槛用"能否作为放行依据"，不用"满分"。
PASS_FLOOR = 0.7
# 评审状态词表：approved/reviewed 都算定稿；draft/proposed/rejected 不算。
RATIFIED_STATUS = {"approved", "reviewed"}

# ID 语法：BASE[@VER]，BASE 形如 RQ-01 / RS-01 / DS-01 / AC-01a / REG-01 / EV-01。
ID_RE = re.compile(r"^([A-Z]+-\d+[a-z]?)(?:@(\d+))?$")


def parse_id(raw: str) -> tuple[str, int]:
    """解析 ID 与版本。返回 (base, ver)；无法解析时 base 为空串。"""
    if not raw:
        return "", 0
    m = ID_RE.match(str(raw).strip().strip("`"))
    if not m:
        return "", 0
    return m.group(1), int(m.group(2) or 1)


def parse_sections(text: str) -> dict[str, list[dict]]:
    """解析 Markdown 中的 ## 分节表格，返回 {节名: [行字典]}。"""
    sections: dict[str, list[dict]] = {}
    current = None
    header: list[str] = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if line.startswith("## "):
            current = line[3:].strip()
            sections[current] = []
            header = []
            continue
        if current is None or not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
            continue
        if not header:
            header = cells
            continue
        if len(cells) != len(header):
            # 静默跳过会让"补了一行"看起来没生效，还会误报孤儿节点
            MALFORMED.append((current, lineno, len(cells), len(header)))
            continue
        sections[current].append(dict(zip(header, cells)))
    return sections


MALFORMED: list[tuple[str, int, int, int]] = []


def pick(rows: dict, *names: str) -> list[dict]:
    """按节名前缀取表，兼容箭头写法。"""
    out = []
    for name in names:
        for key, val in rows.items():
            if key.startswith(name):
                out.extend(val)
    return out


def id_index(rows: list[dict], col: str = "ID") -> tuple[dict[str, int], list[str]]:
    """建立 {base: 当前版本}，并返回同版本重复定义的原始 ID 列表。

    同一 base 出现多个版本是合法的（历史行保留），取最高为当前；
    同 base 同版本出现多次则是复制粘贴错误，会让覆盖统计失真。
    """
    index: dict[str, int] = {}
    dups: list[str] = []
    for r in rows:
        raw = (r.get(col) or "").strip()
        if not raw:
            continue
        base, ver = parse_id(raw)
        if not base:
            continue
        if base in index:
            if index[base] == ver:
                dups.append(raw)
            else:
                index[base] = max(index[base], ver)
        else:
            index[base] = ver
    return index, dups


def pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def score_unit(unit_id: str, evidences: list[dict], problems: list[str]) -> float:
    """单个单元的兑现得分：多条证据取最高；结果冲突报警；自报权重为 0。"""
    vals = []
    results = set()
    for e in evidences:
        res = e.get("结果", "").upper()
        strength = e.get("强度", "self").lower()
        results.add(res)
        if res not in RESULT_COEFF:
            problems.append(f"证据 {e.get('ID', '?')} 结果无效: {res}")
            continue
        if strength not in STRENGTH_WEIGHT:
            problems.append(f"证据 {e.get('ID', '?')} 强度无效: {strength}")
            continue
        vals.append(RESULT_COEFF[res] * STRENGTH_WEIGHT[strength])
    if "PASS" in results and "FAIL" in results:
        problems.append(f"{unit_id} 证据结果冲突（同时存在 PASS 与 FAIL）— 需人工裁定")
    return max(vals) if vals else 0.0


def parse_reality(path: str) -> tuple[list[str], dict]:
    """解析现状审计，检查第二只读锚与回归边界，输出第三维闭合结论。"""
    problems: list[str] = []
    text = Path(path).read_text(encoding="utf-8")
    stats = {"reuse": 0, "add": 0, "modify": 0, "reg_gaps": [], "baseline": False}

    base_ok = bool(re.search(r"^##\s+基线快照", text, re.M)) and bool(
        re.search(r"基线结果[：:]\s*\d+(?:/\d+)?\s*(?:passed|passing|ok|成功|通过)", text, re.I))
    stats["baseline"] = base_ok
    if not base_ok:
        problems.append("现状闭合：基线快照缺失或基线结果无数字 — 无法证明无回归")

    parts = re.split(r"^##\s+(C-\d+).*$", text, flags=re.M)
    for i in range(1, len(parts), 2):
        cid, body = parts[i], parts[i + 1]
        m = re.search(r"变更分类[：:]\s*(复用|新增|调整|reuse|reused|add|new|added|modify|modified|adjust)", body, re.I)
        if not m:
            problems.append(f"现状闭合：{cid} 无变更分类 — 无法判断复用/新增/调整")
            continue
        kind_raw = m.group(1).lower()
        kind = ("复用" if kind_raw in ("复用", "reuse", "reused") else
                "新增" if kind_raw in ("新增", "add", "new", "added") else "调整")
        if kind == "复用":
            stats["reuse"] += 1
        elif kind == "新增":
            stats["add"] += 1
            if not re.search(r"搜索记录[：:]\s*\S", body):
                problems.append(f"现状闭合：{cid} 标新增但无搜索记录 — 疑似重复实现")
        else:
            stats["modify"] += 1
            has_radius = all(f"R{n}" in body for n in range(1, 7))
            has_reg = (bool(re.search(r"回归契约[：:][^\n]*REG-\d+", body))
                       or bool(NO_REG_RE.search(body)))  # 显式豁免须带理由，与 check_reality 同口径
            if not has_radius or not has_reg:
                stats["reg_gaps"].append(cid)

    if stats["reg_gaps"]:
        problems.append(f"现状闭合：回归缺口 {len(stats['reg_gaps'])} 项（{'、'.join(stats['reg_gaps'])}）— 调整项缺 Blast Radius 或回归契约")
    return problems, stats


def resolve_links(link_rows: list[dict], col: str, target: dict[str, int],
                  label: str, direction: str) -> tuple[set[str], list[str], list[str], list[str]]:
    """解析链接行某一列，返回 (有效覆盖的 base, 问题, predated, 版本超前)。

    predated 的链接不计入覆盖：需求升版后，未重新确认的旧链接不能为新版背书。
    """
    covered: set[str] = set()
    problems: list[str] = []
    predated: list[str] = []
    future: list[str] = []
    for r in link_rows:
        raw = (r.get(col) or "").strip()
        if not raw:
            continue
        base, ver = parse_id(raw)
        if not base:
            problems.append(f"{direction} 引用了格式非法的 ID: {raw}")
            continue
        if base not in target:
            problems.append(f"{direction} 引用了不存在的 {label}: {base}")
            continue
        cur = target[base]
        if ver > cur:
            future.append(f"{direction} 的 {raw}（当前仅到 {base}@{cur}）")
        elif ver < cur:
            predated.append(f"{direction} 的 {raw} → 当前 {base}@{cur}")
        else:
            covered.add(base)
    return covered, problems, predated, future


def parents_of(rows: list[dict], child_col: str = "ID", parent_col: str = "parent") -> dict[str, str]:
    """从层表内取 child → parent 的 base 映射。"""
    out: dict[str, str] = {}
    for r in rows:
        base, _ = parse_id((r.get(child_col) or "").strip())
        pbase, _ = parse_id((r.get(parent_col) or "").strip())
        if base:
            out[base] = pbase
    return out


def scan_argv(argv: list[str]) -> tuple[list[str], str, str]:
    """拆出位置参数与 --units / --gwt（链接 L1→L2、L2→L3 由设计产物派生，必须给）。"""
    pos: list[str] = []
    units = gwt = ""
    it = iter(argv)
    for a in it:
        if a == "--units":
            units = next(it, "")
        elif a == "--gwt":
            gwt = next(it, "")
        else:
            pos.append(a)
    return pos, units, gwt


def blocks_of(text: str, pattern: str) -> list[tuple[str, str]]:
    """按 `## <ID>` 切块（与 check_units.parse_units 同口径）。"""
    parts = re.split(pattern, text, flags=re.M)
    return [(parts[i], parts[i + 1]) for i in range(1, len(parts), 2)]


def links_from_workorders(text: str) -> list[dict]:
    """L1→L2 链接由 workorders.md 的 DS 块派生：parent(RS) + 关系。"""
    rows: list[dict] = []
    for uid, body in blocks_of(text, r"^#{2,3}\s+(DS-\d+).*$"):
        m = re.search(r"parent[：:]\s*(RS-\d+(?:@\d+)?)", body)
        if not m:
            continue
        rel = re.search(r"关系[：:]\s*\[(解释|补充|新增)\]", body)
        rows.append({"L1": m.group(1), "L2": uid, "关系": rel.group(1) if rel else ""})
    return rows


def links_from_gwt(text: str) -> list[dict]:
    """L2→L3 链接由 gwt.md 的 AC/REG 块派生：parent(DS) + 类型。"""
    rows: list[dict] = []
    for uid, body in blocks_of(text, r"^#{2,3}\s+((?:AC|REG)-\d+[a-z]?).*$"):
        m = re.search(r"parent[：:]\s*(DS-\d+(?:@\d+)?)", body)
        if not m:
            continue
        mt = re.search(r"类型[：:]\s*([^\n]+)", body)
        rows.append({"L2": m.group(1), "L3": uid, "类型": mt.group(1).strip() if mt else ""})
    return rows


def main() -> int:
    pos, units_path, gwt_path = scan_argv(sys.argv[1:])
    if len(pos) not in (1, 2) or not units_path or not gwt_path:
        print("用法: python3 rollup_coverage.py <traceability.md> [reality-audit.md] "
              "--units <workorders.md> --gwt <gwt.md>")
        return 2
    path = Path(pos[0])
    if not path.exists():
        print(f"[ERROR] 文件不存在: {path}")
        return 2
    for extra in (units_path, gwt_path):
        if not Path(extra).exists():
            print(f"[ERROR] 文件不存在: {extra}（链接 L1→L2 / L2→L3 由 DESIGN 产物派生）")
            return 2

    MALFORMED.clear()
    sections = parse_sections(path.read_text(encoding="utf-8"))
    problems: list[str] = []
    predated: list[str] = []
    outdated: list[str] = []
    future_refs: list[str] = []

    for sec, lineno, got, want in MALFORMED:
        problems.append(
            f"『{sec}』第 {lineno} 行列数 {got} ≠ 表头 {want} — 该行已被忽略，"
            "补齐或删除，否则它引用的条目会被判成孤儿")

    # ---- 五条追溯层的表 ----
    l0 = pick(sections, "L0 干系人需求")
    l1 = pick(sections, "L1 需求规格")
    l2 = pick(sections, "L2 实施设计")
    l3 = pick(sections, "L3 验收契约")
    evidence = pick(sections, "L4 实现证据")
    link01 = pick(sections, "链接 L0→L1")
    link12 = links_from_workorders(Path(units_path).read_text(encoding="utf-8"))
    link23 = links_from_gwt(Path(gwt_path).read_text(encoding="utf-8"))
    ref_col = next((k for k in evidence[0] if k.startswith("关联")), "关联AC") if evidence else "关联AC"
    work_label, unit_label = "L2 实施设计", "L3 验收契约"

    # ---- 每层当前版本 ----
    l0_idx, l0_dup = id_index(l0)
    l1_idx, l1_dup = id_index(l1)
    l2_idx, l2_dup = id_index(l2)
    l3_idx, l3_dup = id_index(l3)
    l0_ids, l1_ids, l2_ids, l3_ids = set(l0_idx), set(l1_idx), set(l2_idx), set(l3_idx)

    for label, coll in [("L0", l0_ids), ("L1", l1_ids), (work_label, l2_ids)]:
        if not coll:
            problems.append(f"{label} 追溯层为空 — 追溯矩阵不完整")
    if not l3_ids:
        problems.append("L3 验收契约追溯层为空 — 设计单元没有验收契约，无法证明完成")

    # ---- duplicate：同 ID 同版本重复定义 ----
    for label, dups in [("L0", l0_dup), ("L1", l1_dup), ("L2", l2_dup), ("L3", l3_dup)]:
        if dups:
            problems.append(f"{label} 存在重复定义: {', '.join(sorted(set(dups)))} — "
                            "同一 ID 同版本只能定义一次，重复会让覆盖统计与得分失真")

    # ---- 覆盖率：分母为上游条目总数；predated 链接不计入 ----
    # 每组链接行的左右两侧都要解析：上侧决定覆盖，下侧同样可能指向旧版本。
    covered_l0, p1, pred1, fut1 = resolve_links(link01, "L0", l0_idx, "L0 条目", "链接 L0→L1")
    covered_l1, p2, pred2, fut2 = resolve_links(link12, "L1", l1_idx, "需求规格条目", "链接 L1→L2")
    problems += p1 + p2
    predated += pred1 + pred2
    future_refs += fut1 + fut2

    # 子节点侧的版本与存在性（不贡献覆盖，只做新鲜度与悬空校验）
    _, q1, pred1b, fut1b = resolve_links(link01, "L1", l1_idx, "需求规格条目", "链接 L0→L1")
    _, q2, pred2b, fut2b = resolve_links(link12, "L2", l2_idx, "设计单元", "链接 L1→L2")
    problems += q1 + q2
    predated += pred1b + pred2b
    future_refs += fut1b + fut2b

    covered_l2, p3, pred3, fut3 = resolve_links(link23, "L2", l2_idx, "设计单元", "链接 L2→L3")
    _, p3b, pred3b, fut3b = resolve_links(link23, "L3", l3_idx, "验收契约", "链接 L2→L3")
    problems += p3 + p3b
    predated += pred3 + pred3b
    future_refs += fut3 + fut3b

    cov01 = len(covered_l0 & l0_ids) / len(l0_ids) if l0_ids else 0.0
    cov12 = len(covered_l1 & l1_ids) / len(l1_ids) if l1_ids else 0.0
    cov23 = len(covered_l2 & l2_ids) / len(l2_ids) if l2_ids else 0.0

    gap01 = sorted(l0_ids - covered_l0)
    gap12 = sorted(l1_ids - covered_l1)
    gap23 = sorted(l2_ids - covered_l2)

    # ---- 反向追溯：孤儿节点（有定义，但没有任何上游来源） ----
    orphan_l1 = sorted(l1_ids - {parse_id(r.get("L1", ""))[0] for r in link01 if r.get("L1")})
    orphan_l2 = sorted(l2_ids - {parse_id(r.get("L2", ""))[0] for r in link12 if r.get("L2")})
    orphan_l3 = sorted(l3_ids - {parse_id(r.get("L3", ""))[0] for r in link23 if r.get("L3")})
    for label, orphans in [("L1 需求规格", orphan_l1), ("L2 实施设计", orphan_l2),
                           ("L3 验收契约", orphan_l3)]:
        if orphans:
            problems.append(f"{label} 存在孤儿节点: {', '.join(orphans)} — "
                            "没有上游来源即为范围蔓延，须补 parent 或删除")

    # ---- unwanted：表内 parent 与 workorders.md / gwt.md 块头 parent 不一致（挂错上游） ----
    ds_parent = parents_of(l2)
    ac_parent = parents_of(l3)
    for child, pbase in ds_parent.items():
        linked = {parse_id(r.get("L1", ""))[0] for r in link12
                  if parse_id(r.get("L2", ""))[0] == child and r.get("L1")}
        if pbase and linked and pbase not in linked:
            problems.append(f"{child} 表内 parent={pbase} 与 workorders.md 的 parent 不符"
                            f"（workorders 为 {', '.join(sorted(linked))}）— 挂错上游，追溯会走到错误分支")
    for child, pbase in ac_parent.items():
        linked = {parse_id(r.get("L2", ""))[0] for r in link23
                  if parse_id(r.get("L3", ""))[0] == child and r.get("L2")}
        if pbase and linked and pbase not in linked:
            problems.append(f"{child} 表内 parent={pbase} 与 gwt.md 的 parent 不符"
                            f"（gwt 为 {', '.join(sorted(linked))}）— 挂错上游，追溯会走到错误分支")

    # ---- 证据归属：版本过时的证据不计分 ----
    target_idx = l3_idx
    target_ids = set(target_idx)
    by_unit: dict[str, list[dict]] = {}
    for e in evidence:
        ref = (e.get(ref_col) or "").strip()
        if not ref:
            problems.append(f"证据 {e.get('ID', '?')} 缺少 {ref_col} 字段 — 无法归属验证单元")
            continue
        base, ver = parse_id(ref)
        if not base or base not in target_idx:
            problems.append(f"证据 {e.get('ID', '?')} 关联了不存在的 {unit_label}: {ref}")
            continue
        cur = target_idx[base]
        if ver > cur:
            future_refs.append(f"证据 {e.get('ID', '?')} 指向 {ref}（当前仅到 {base}@{cur}）")
        elif ver < cur:
            outdated.append(f"{e.get('ID', '?')} 关联 {ref} → 当前 {base}@{cur}")
        else:
            by_unit.setdefault(base, []).append(e)

    # ---- transitive defect：上游未定稿，下游证据不得计入 ----
    # L1 表缺「评审」列时无评审信息可用，不据此判未定稿。
    has_review_col = any("评审" in r for r in l1)
    ratified = {parse_id(r.get("ID", ""))[0]: (r.get("评审", "").strip().lower() in RATIFIED_STATUS)
                for r in l1 if r.get("ID")}
    if not has_review_col:
        ratified = {k: True for k in ratified}
    defect_ds = {d for d, p in ds_parent.items() if p in ratified and not ratified[p]}
    defect_targets = {a for a, p in ac_parent.items() if p in defect_ds}
    defect_targets &= target_ids

    # ---- 最深验证单元的兑现得分 ----
    scores = {}
    for uid in target_ids:
        if uid in defect_targets:
            scores[uid] = 0.0
            continue
        scores[uid] = score_unit(uid, by_unit.get(uid, []), problems)
    scored = sum(1 for v in scores.values() if v > 0)
    cov_unit = scored / len(target_ids) if target_ids else 0.0
    positive = [v for v in scores.values() if v > 0]
    ful_unit = sum(positive) / len(positive) if positive else 0.0
    deepest_completion = sum(scores.values()) / len(target_ids) if target_ids else 0.0

    # ---- 自下而上反推 ----
    completion = {}
    completion["L3"] = deepest_completion
    completion["L2"] = completion["L3"] * cov23
    completion["L1"] = completion["L2"] * cov12
    completion["L0"] = completion["L1"] * cov01

    unsigned = sorted(r["ID"] for r in l1 if r.get("评审", "").strip().lower() not in RATIFIED_STATUS)

    # ---- 报告 ----
    print("=" * 60)
    print("五层追溯完成度报告（有证据支撑的下界估计）")
    print("=" * 60)
    print(f"节点数: L0={len(l0_ids)}  L1={len(l1_ids)}  设计单元L2={len(l2_ids)}"
          f"  验收契约L3={len(l3_ids)}  证据={len(evidence)}")
    print()
    print("[覆盖率] 分母为上游条目总数，遗漏不会消失")
    print(f"  cov(L0→L1) = {pct(cov01)}   [{len(l0_ids) - len(gap01)}/{len(l0_ids)}]")
    print(f"  cov(L1→L2) = {pct(cov12)}   [{len(l1_ids) - len(gap12)}/{len(l1_ids)}]")
    print(f"  cov(L2→L3) = {pct(cov23)}   [{len(l2_ids) - len(gap23)}/{len(l2_ids)}]  ← 设计单元是否配了验收契约")
    print(f"  cov({unit_label}→证据) = {pct(cov_unit)}   [{scored}/{len(target_ids)}]")
    print()
    print("[兑现率] 按证据强度加权，自报不计入")
    print(f"  ful({unit_label}→证据) = {pct(ful_unit)}")
    print()
    print("[按追溯层反推]")
    print(f"  L3 验收契约兑现度 = {pct(completion['L3'])}")
    print(f"  L2 实施设计 完成度   = {pct(completion['L2'])}  (= L3 × cov23)")
    print(f"  L1 完成度     = {pct(completion['L1'])}  (= L2 × cov12)")
    print(f"  L0 完成度估计 = {pct(completion['L0'])}  (= L1 × cov01)")
    print()
    print("[覆盖缺口] 上游未被承接 — 文档阶段遗漏")
    print(f"  L0→L1: {', '.join(gap01) if gap01 else '无'}")
    print(f"  L1→L2: {', '.join(gap12) if gap12 else '无'}")
    print(f"  L2→L3: {', '.join(gap23) if gap23 else '无'}（设计单元没配验收契约 — 这类缺口过去是隐形的）")
    print()
    print("[孤儿节点] 有定义但无上游来源 — 反向追溯，抓范围蔓延")
    print(f"  L1: {', '.join(orphan_l1) if orphan_l1 else '无'}")
    print(f"  L2: {', '.join(orphan_l2) if orphan_l2 else '无'}")
    print(f"  L3: {', '.join(orphan_l3) if orphan_l3 else '无'}")
    print()
    print("[版本新鲜度] 升版后旧覆盖/旧证据必须重新确认，不再为当前版本背书")
    print(f"  predated（链接指向旧版）: {', '.join(predated) if predated else '无'}")
    print(f"  outdated（证据关联旧版）: {', '.join(outdated) if outdated else '无'}")
    print(f"  指向超前版本: {', '.join(future_refs) if future_refs else '无'}")
    print()
    print("[传递缺陷] 上游未定稿，下游证据不计入完成度")
    print(f"  受污染的验收契约/单元: {', '.join(sorted(defect_targets)) if defect_targets else '无'}")
    print()
    print("[兑现缺口] 已承接但未达标")
    gap_unit = sorted(uid for uid, v in scores.items() if v < PASS_FLOOR)
    print(f"  {unit_label}: {', '.join(gap_unit) if gap_unit else '无'}")

    blocked_units = sorted({parse_id((e.get(ref_col) or "").strip())[0] for e in evidence
                            if (e.get("结果") or "").strip().upper() == "BLOCKED"} - {""})
    if blocked_units:
        print()
        print("[未验证] 依赖未就绪，本轮不计入通过（交付说明必须逐条列出）")
        print(f"  {', '.join(blocked_units)}")

    if len(pos) == 2:
        r_problems, r_stats = parse_reality(pos[1])
        problems.extend(r_problems)
        total_changes = r_stats["reuse"] + r_stats["add"] + r_stats["modify"]
        closed = total_changes - len(r_stats["reg_gaps"])
        print()
        print("[现状闭合] 第二只读锚：代码现状与回归边界")
        print(f"  基线快照: {'有' if r_stats['baseline'] else '缺失'}")
        print(f"  变更分类: 复用 {r_stats['reuse']} / 新增 {r_stats['add']} / 调整 {r_stats['modify']}")
        print(f"  现状闭合度 = {pct(closed / total_changes) if total_changes else '0.0%'}  ({closed}/{total_changes})")
        print(f"  回归缺口: {', '.join(r_stats['reg_gaps']) if r_stats['reg_gaps'] else '无'}")

    if unsigned:
        print()
        print(f"[未评审] L1 尚未 reviewed: {', '.join(unsigned)}")

    # 版本失效属于阻断项：旧绿为新版背书正是要堵的洞
    for item in predated:
        problems.append(f"predated：{item} — 需求已升版但覆盖仍指向旧版，须重新确认并更新链接")
    for item in outdated:
        problems.append(f"outdated：{item} — 证据针对旧版验收，不构成对当前版本的证明，须重跑并更新证据")
    for item in future_refs:
        problems.append(f"版本超前：{item} — 引用了尚未定义的版本")
    for uid in sorted(defect_targets):
        problems.append(f"传递缺陷：{uid} 的上游需求未 reviewed — 该单元证据不计入完成度")

    if problems:
        print()
        print(f"[数据问题] {len(problems)} 项:")
        for i, p in enumerate(problems, 1):
            print(f"  {i}. {p}")

    blocking = bool(gap01 or gap12 or gap23 or problems)
    print()
    if blocking:
        print("G3 门禁: 不放行 — 需求闭合或现状闭合未达成，补齐覆盖/回归缺口并修正数据问题")
    else:
        print("G3 门禁: 需求闭合 + 现状闭合通过（行为闭合仍须 review.md 与 backcheck.md 裁决）")
    return 1 if blocking else 0


if __name__ == "__main__":
    from cli import guard_help  # --help 不当作输入文件去裁决，见 cli.py
    guard_help(__doc__)
    sys.exit(main())

#!/usr/bin/env python3
"""检查 L2 实施设计与 L3 验收契约 的可执行性。

用法:
  python3 check_units.py workorders.md [traceability.md]
  python3 check_units.py gwt.md [traceability.md]

设计目标: 把"人工 review 规格拆得对不对、细节够不够"自动化。
  - 设计单元（DS-xx）：结构/组织信息——parent、规模、依赖、改动边界、验收指针。
  - 验收契约（AC-xxa/b/c + REG-xx 回归不变式）：验证信息——Given/When/Then、类型、parent、失败样例。
  - 传 traceability.md 时校验关系标记（解释/补充/新增）与新增的回写来源。
  - 依赖（横向追溯）：引用的 DS 必须存在，且依赖图无环。
  - ID 前缀双读：DS|W|U|T、AC|G，兼容旧项目。
"""


from __future__ import annotations
import sys
from pathlib import Path

# 脚本按层分了目录，但仍按裸名互相 import（check_backcheck 用 check_spec 的解析器、
# 探针用 runtests 的契约读取）。把 scripts/ 与其下各层目录一起放进 sys.path，
# 于是"谁在哪一层"只影响阅读，不影响 import。
_SCRIPTS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_SCRIPTS / d) if d else str(_SCRIPTS)
                for d in ("", "L0", "L1", "L2", "L3", "L4", "AS-IS",
                          "crosscut", "control", "dev", "meta")]

import re
import sys
from pathlib import Path

BOUNDARY_WORDS = ["边界", "异常", "失败", "超时", "重复", "并发", "空", "权限", "重试", "回滚"]
SCALE_LIMIT = 200
RELATIONS = {"解释", "补充", "新增"}
BLANK = {"", "-", "—", "无", "N/A", "tbd"}
# 维度旧名 → 正式名（迁移期双读）
DIM_ALIAS = {"VISUAL": "VISUAL", "DESIGN": "VISUAL", "DATA": "DATA",
             "DOMAIN": "DOMAIN", "LOGIC": "DOMAIN",
             "INTERACTION": "INTERACTION", "UI": "INTERACTION",
             "INTERFACE": "INTERFACE"}


def find_cycles(graph: dict[str, list[str]]) -> list[list[str]]:
    """返回依赖图中的环（DFS 三色标记）。"""
    WHITE, GRAY, BLACK = 0, 1, 2
    color = {node: WHITE for node in graph}
    stack: list[str] = []
    cycles: list[list[str]] = []

    def dfs(node: str) -> None:
        color[node] = GRAY
        stack.append(node)
        for nxt in graph.get(node, []):
            if nxt not in color:
                continue
            if color[nxt] == GRAY:
                cycles.append(stack[stack.index(nxt):] + [nxt])
            elif color[nxt] == WHITE:
                dfs(nxt)
        stack.pop()
        color[node] = BLACK

    for node in list(graph):
        if color[node] == WHITE:
            dfs(node)
    return cycles


def parse_units(text: str, pattern: str) -> list[tuple[str, str]]:
    parts = re.split(pattern, text, flags=re.M)
    return [(parts[i], parts[i + 1]) for i in range(1, len(parts), 2)]


def check_relations(tr: str, problems: list[str], link_section: str, src_col: str,
                    require_relation: bool = True) -> None:
    """校验链接表的关系标记；L2→L3 是一对多的验收展开，只校验双方 ID 存在。"""
    section = re.search(rf"##\s*{link_section}\s*\n(.*?)(?=\n##|\Z)", tr, re.S)
    if not section:
        problems.append(f"追溯矩阵缺少 {link_section} 链接表 — 无法验证『每层是上层的解释与补充』")
        return
    rows = []
    for line in section.group(1).splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
            continue
        rows.append(cells)
    header = rows[0] if rows else []
    rel_idx = next((i for i, c in enumerate(header) if c == "关系"), None)
    src_idx = next((i for i, c in enumerate(header) if src_col in c or "回写" in c), None)
    if not require_relation:
        return
    if rel_idx is None:
        problems.append(f"{link_section} 链接表缺少『关系』列 — 必须标 解释/补充/新增")
        return
    for cells in rows[1:]:
        child = cells[1] if len(cells) > 1 else "?"
        rel = cells[rel_idx] if rel_idx < len(cells) else ""
        if rel not in RELATIONS:
            problems.append(f"{child} 关系标记为『{rel or '空'}』— 必须是 解释/补充/新增 之一")
        elif rel == "新增":
            source = cells[src_idx] if src_idx is not None and src_idx < len(cells) else ""
            if not source or source.lower() in BLANK or source.startswith("{"):
                problems.append(f"{child} 标为『新增』但未注明回写来源 — 视为需求漂移，必须回写上层")


def main() -> int:
    if len(sys.argv) < 2:
        print("用法: python3 check_units.py <workorders.md|gwt.md> [traceability.md]")
        return 2
    path = Path(sys.argv[1])
    if not path.exists():
        print(f"[ERROR] 文件不存在: {path}")
        return 2

    text = path.read_text(encoding="utf-8")
    problems: list[str] = []
    name = path.name.lower()

    is_gwt = "gwt" in name
    # REG-xx（回归不变式）必须单独成块。漏掉它，REG 段会并进前一个 AC 块：
    # 该 AC 会凭空继承 REG 的维度标签与字段（误报），而 REG 自己的必填项
    # （变更项 / 证据强度要求）从不被逐条校验（漏报），且多个 REG 只有一个能被检查到。
    pattern = (r"^#{2,3}\s+((?:AC|G|REG)-\d+[a-z]?).*$" if is_gwt
               else r"^#{2,3}\s+((?:DS|W|U|T)-\d+).*$")
    blocks = parse_units(text, pattern)
    if not blocks:
        hint = "『## AC-01a』" if is_gwt else "『## DS-01』"
        problems.append(f"未发现 {hint} 格式的单元 — 检查文档命名")

    unit_ids = {uid for uid, _ in blocks}
    dep_graph: dict[str, list[str]] = {}

    for uid, body in blocks:
        if is_gwt:
            # L3 验收契约：Given/When/Then + parent + 类型 + 证据钩子
            for marker in ["Given", "When", "Then"]:
                if marker not in body:
                    problems.append(f"{uid} 缺少 {marker} 要素 — 无法验证")
            if not re.search(r"parent[：:]\s*(?:DS|W)-\d+", body):
                problems.append(f"{uid} 缺少 parent（DS-xx）— 无法反推到设计单元")
            if not re.search(r"对应需求[：:]\s*(?:RS|N|R)-\d+", body):
                problems.append(f"{uid} 缺少对应需求（RS-xx）— 无法回溯到 L1")
            if not any(k in body for k in ["主路径", "边界", "异常", "回归不变式"]):
                problems.append(f"{uid} 未标注类型（主路径/边界/异常/回归不变式）")
            if "证据钩子" not in body:
                problems.append(f"{uid} 未写证据钩子 — VERIFY 阶段无法绑定证据")
            # 变更维度标签：合法值（正式名 + 旧名）× 证据兼容
            raw_dims = re.findall(r"D-(VISUAL|DATA|DOMAIN|INTERACTION|INTERFACE|DESIGN|LOGIC|UI)", body)
            dims = {DIM_ALIAS[d] for d in raw_dims}
            m_dim = re.search(r"维度[：:]\s*(.+)", body)
            if m_dim and not raw_dims:
                bad = re.findall(r"D-[A-Z]+", m_dim.group(1))
                if bad:
                    problems.append(
                        f"{uid} 维度标签非法: {', '.join(bad)} — "
                        "必须是 D-VISUAL/D-DATA/D-DOMAIN/D-INTERACTION/D-INTERFACE")
            if dims & {"VISUAL", "INTERACTION"}:
                visual_evidence = any(k in body for k in
                                      ["走查", "snapshot", "快照", "截图", "UI 测试", "XCUITest", "review"])
                if not visual_evidence:
                    problems.append(
                        f"{uid} 标了视觉/交互维度但证据钩子只有 auto 类 — "
                        "视觉/交互还原必须有走查/snapshot/review 类证据")
            if "DATA" in dims:
                if not any(k in body for k in ["存量", "迁移", "兼容", "旧数据", "旧版本"]):
                    problems.append(f"{uid} 标了 D-DATA 但无存量/迁移样例 — 只测新数据不测存量是数据改动最大风险")
            if "回归不变式" in body:
                if not re.search(r"变更项[：:]\s*C-\d+", body):
                    problems.append(f"{uid} 回归不变式缺变更项（C-xx）— 无法追溯到影响半径")
                if not re.search(r"证据强度要求[：:]\s*(auto|review)", body):
                    problems.append(f"{uid} 回归不变式证据强度必须是 auto/review — self 不能证明无回归")
                # 基线变更登记：规格与基线真的冲突时，唯一合法出口。
                # 这里只校验"写法带理由"，不允许留空或多行模糊；
                # 具体是哪几条由 loopctl 读出后传给 replay_gate --allow-changed。
                for m in re.finditer(r"基线变更[：:]\s*(.+)", body):
                    line = m.group(1).strip()
                    if not re.match(r"[\w.:/\-]+\s*[—\-：:]\s*.{6,}", line):
                        problems.append(
                            f"{uid} 基线变更登记格式不对（{line}）— 必须是"
                            "『用例名 — 为什么按新规则应当改变（决策人/依据）』，"
                            "没有理由的豁免会在一次复述中变成永久漏洞")
        else:
            # L2 实施设计：parent + 关系 + 规模 + 依赖 + 改动边界 + 验收指针
            if not re.search(r"parent[：:]\s*(?:RS|N|R)-\d+", body):
                problems.append(f"{uid} 缺少 parent（RS-xx）— 无法反推到需求规格")
            if not re.search(r"关系[：:]\s*\[(解释|补充|新增)\]", body):
                problems.append(f"{uid} 缺少关系标记 [解释]/[补充]/[新增] — 无法判断是否需求漂移")
            m = re.search(r"规模[：:]\s*(\d+)", body)
            if m and int(m.group(1)) > SCALE_LIMIT:
                problems.append(f"{uid} 规模 {m.group(1)} 行 > {SCALE_LIMIT} — 请拆单")
            if "依赖" not in body:
                problems.append(f"{uid} 未写依赖 — 无法判断能否并行")
            else:
                deps = re.findall(r"(?:DS|W|U|T)-\d+", body.split("依赖", 1)[-1].split("\n")[0])
                dep_graph[uid] = [d for d in deps if d != uid]
            if "改动边界" not in body or "不能动" not in body:
                problems.append(f"{uid} 改动边界缺『不能动』的模块 — 无法界定范围")
            if "接口契约" not in body:
                problems.append(f"{uid} 未写接口契约 — AI 实现时会自行设计")
            if "验收契约指针" not in body:
                problems.append(f"{uid} 未指向验收契约 — 设计单元无法被验证；应只列 AC-xx ID")
            elif not re.search(r"(?:REG|AC|G)-\d+[a-z]?", body.split("验收契约指针")[-1]):
                problems.append(f"{uid} 验收契约指针为空 — 每个设计单元至少配一条验收契约")
            # 设计单元的现状来源：五层格式（带『现状勘察』段）必须有 C-xx，
            # 否则设计是凭记忆写的。旧格式无该段时不判，避免存量文档全量误报。
            if "现状勘察" in body and not re.search(r"关联变更项[：:]\s*C-\d+", body):
                problems.append(f"{uid} 未引用变更项（C-xx）— 设计没有现状来源，属凭空设计")

    # 横向追溯：依赖必须指向存在的单元，且不得成环
    if not is_gwt:
        for uid, deps in dep_graph.items():
            for dep in deps:
                if dep not in unit_ids:
                    problems.append(f"{uid} 依赖了不存在的设计单元 {dep} — 横向追溯断裂")
        for cycle in find_cycles(dep_graph):
            problems.append(f"设计单元依赖成环: {' → '.join(cycle)} — 无法排期与并行")

    # 验收契约文档的失败样例表
    if is_gwt and "失败样例" not in text:
        problems.append("验收契约文档缺少失败样例表 — 测试会只认正确路径")

    # 对照追溯矩阵
    if len(sys.argv) >= 3:
        tp = Path(sys.argv[2])
        if tp.exists():
            tr = tp.read_text(encoding="utf-8")
            tr_ids = set(re.findall(r"\b(?:REG|AC|DS|G|W|U|T)-\d+[a-z]?\b", tr))
            for uid, _ in blocks:
                if uid not in tr_ids:
                    problems.append(f"{uid} 未出现在追溯矩阵中 — 完成度反推会漏算")
            if is_gwt:
                check_relations(tr, problems, "链接 L2→L3", "类型", require_relation=False)
            else:
                check_relations(tr, problems, "链接 L1→L2", "来源")

    if not problems:
        return 0
    label = "验收契约" if is_gwt else "设计单元"
    print(f"[{'AC' if is_gwt else 'DS'} CHECK FAILED] {path} — {len(problems)} 项需要修复:")
    for i, p in enumerate(problems, 1):
        print(f"  {i}. {p}")
    return 1


if __name__ == "__main__":
    from cli import guard_help  # --help 不当作输入文件去裁决，见 cli.py
    guard_help(__doc__)
    sys.exit(main())

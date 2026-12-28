#!/usr/bin/env python3
"""SURVEY 阶段门禁：检查代码现状勘察是否扎实、无幻觉复用/静默重复/越界破坏。

用法:
  python3 check_reality.py reality-audit.md [gwt.md] [--spec spec.md]

检查:
  - 勘察范围：本轮改动片 → 端仓/目录/入口 + 排除项与理由（带锚点）；大仓不圈范围会失控
  - 基线快照：commit / 全量测试命令 / 基线日志 / 基线结果 / 构建状态
  - 基线日志必须真实存在、逐 case 可解析、case 数与声称数字一致
    （它是 VERIFY 阶段 replay_gate.py 的唯一输入，缺了就无回归裁决可言）
  - 现有能力地图：先列已有什么能力 / 代码里实际叫什么 / 位置 / 判定（已实现·可复用·需调整·无关）
  - 需求现状盘查：每条 RS 一行结论（已实现 / 可复用 / 需开发）+ 依据；C-xx 的 parent 必须被覆盖
    （传 --spec 时，spec 里每条 RS 也必须被覆盖 —— 没有结论就不能开工）
  - 每个 C-xx：parent、需求侧、现状侧（文件:行号）、勘察证据、变更分类
  - 语义字段：现状语义（触发 → 入口/调用方 → 行为与副作用）、行为证据（测试/日志/探针）、
    意图判定（有意/遗留/不确定/缺失，其中有意/遗留须给依据，有意还须可追溯）
  - REUSE：必须有具体复用位置；ADD：必须有搜索记录；MODIFY：必须有 Blast Radius 六层 + 回归契约 + 活跃性
  - 传 gwt.md 时交叉校验：每个 REG 在 GWT 中存在，且强度要求非 self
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
try:
    from replay_gate import detect_cases as _detect_cases
except Exception:  # 解析器不可用不应让 SURVEY 门禁整体失效
    _detect_cases = None
import paths  # noqa: E402  — 裸文件名要按布局代际解析，不能只在文档旁边找
import lexicon  # noqa: E402

BLANK = {"", "-", "—", "无", "N/A", "n/a", "tbd", "不适用", "none", "not applicable", "na", "missing"}
# 『不适用』只有在给出理由时才成立：显式豁免 ≠ 留空
NOT_APPLICABLE_RE = re.compile(
    r"^(?:不适用|n/?a|not applicable|none)\s*[—\-:：（(]\s*(.{6,})", re.I)
CLASSIFICATIONS = {
    "复用": "REUSE", "reuse": "REUSE", "reused": "REUSE", "existing": "REUSE",
    "新增": "ADD", "add": "ADD", "added": "ADD", "new": "ADD",
    "调整": "MODIFY", "modify": "MODIFY", "modified": "MODIFY", "adjust": "MODIFY",
    "change": "MODIFY", "changed": "MODIFY",
}
RADIUS_LAYERS = ["R1", "R2", "R3", "R4", "R5", "R6"]
# 证据类字段的判据不再是「出现哪个工具/话题词」（语义由模型识别）：
# 只要求模型把结论写成可核对的锚点——文件:行号、反引号里的命令/符号、测试名、
# 稳定 ID、commit 或计数（见 lexicon.has_anchor），锚点会被 verify_evidence 回译核对。


def command_like(text: str) -> bool:
    """是不是一条真实的全量测试命令，而不是泛词（`跑测试`）或占位符（`{...}`）。

    不按长度卡：`npm test`、`pytest` 都是合法命令。
    """
    s = text.strip().strip("`").strip()
    if len(s) < 3 or "{" in s or "}" in s:
        return False
    if re.fullmatch(
            r"(?:跑|运行|执行|做)?(?:一下|一次|全部|全量|所有)?(?:全部|全量|所有)?"
            r"(?:测试|单测|集成测试|单元测试|tests?|unit\s+tests?|test\s+suite)",
            s, re.I):
        return False
    return bool(re.search(r"[A-Za-z0-9_./-]", s))
# 语义字段：位置事实不等于行为语义。「在哪个文件、命中几处」只证明符号存在，
# 证明不了「现在实际怎么工作、为什么这么写、动它会不会是故意的」。这组字段
# 把现状勘察从位置盘点推进到行为链、可回溯证据与意图判断。
SEMANTIC_ARROW = ("→", "->", "=>", "⇒", "➔", "⟶")
INTENT_KINDS = ("有意", "遗留", "不确定", "缺失")
INTENT_ALIASES = {
    "有意": ("intentional", "deliberate", "by design", "intended"),
    "遗留": ("legacy", "historical", "carried over", "inherited"),
    "不确定": ("uncertain", "unclear", "unsure", "unknown"),
    "缺失": ("missing", "absent", "none"),
}
LIVENESS_KINDS = ("活跃", "开关", "疑似死代码")
LIVENESS_ALIASES = {
    "活跃": ("active", "live", "in use", "enabled", "reachable"),
    "开关": ("flag", "feature flag", "toggle", "switch", "gated", "conditional"),
    "疑似死代码": ("dead code", "likely dead", "suspected dead", "unused", "not referenced"),
}
# 可定位的"源文件"：代码与文档同等对待——方法论/配置仓库的变更对象就是 md 与 py
LOC_RE = re.compile(
    r"[\w/.-]+\.(?:swift|m|mm|h|py|ts|tsx|js|jsx|mjs|cjs|java|kt|kts|rb|go|rs|"
    r"md|mdx|rst|json|ya?ml|toml|sh|bash|zsh|sql|cs|cpp|cc|c|hpp|php|dart|scala|"
    r"lua|ex|exs|clj|hs|pl|r|vue|svelte|html|css|scss|less|proto|tf|gradle|xml):\d+")


def section(text: str, title: str) -> str:
    m = re.search(rf"^#{{2,3}}\s+{re.escape(title)}[^\n]*\n(.*?)(?=^#{{2,3}}\s|\Z)", text, re.M | re.S)
    return m.group(1) if m else ""


def section_any(text: str, titles: tuple[str, ...]) -> str:
    """按别名依次找小节：新英文标题优先，旧中文标题继续可读。"""
    for title in titles:
        chunk = section(text, title)
        if chunk:
            return chunk
    return ""


def parse_cases(text: str) -> list[tuple[str, str]]:
    parts = re.split(r"^##\s+(C-\d+).*$", text, flags=re.M)
    return [(parts[i], parts[i + 1]) for i in range(1, len(parts), 2)]


def field(body: str, name: str) -> str:
    m = re.search(rf"^-[ \t]*{re.escape(name)}[：:][ \t]*(.*)$", body, re.M)
    return m.group(1).strip() if m else ""


def is_blank(value: str) -> bool:
    return not value or value.lower() in {v.lower() for v in BLANK} or value.startswith("{")


def md_rows(chunk: str) -> tuple[list[str], list[list[str]]]:
    """读第一个 markdown 表格，返回 (表头, 数据行)。"""
    header: list[str] = []
    rows: list[list[str]] = []
    for line in chunk.splitlines():
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip().strip("`").strip() for c in s.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in cells):
            continue
        if not header:
            header = cells
            continue
        rows.append(cells)
    return header, rows


def _col(header: list[str], *names: str) -> int:
    for i, h in enumerate(header):
        if any(n in h for n in names):
            return i
    return -1


def check_scope(text: str, problems: list[str]) -> None:
    """`## 勘察范围`：先圈范围再搜（大仓全仓扫会让 13 类检索、H 处置与回译都失控）。"""
    sec = section(text, "勘察范围")
    if not sec:
        problems.append("缺少『勘察范围』— 写清本轮改动片（SL）→ 端仓/目录/入口、"
                        "`本轮沿用` 只查接口面、`本轮另一轮/不做` 不盘，以及排除项与理由（带锚点）")
        return
    body = sec.strip()
    if len(re.sub(r"\s", "", body)) < 15:
        problems.append("『勘察范围』太空 — 写清本轮改动片对应的端仓/目录/入口 + 排除项与理由")
        return
    if not lexicon.has_anchor(body):
        problems.append("『勘察范围』缺可核对锚点 — 至少指明片 ID（SL-xx）或目录/文件:行号/符号")
    m = re.search(r"^\s*-[ \t]*本轮改动片[：:][ \t]*(.+)$", body, re.M)
    if m and len(m.group(1).strip()) < 8:
        problems.append("『勘察范围』的『本轮改动片』写得太空 — 写 SL-xx → 端仓/目录/入口")


def check_capability_map(text: str, problems: list[str]) -> None:
    """`## 现有能力地图`：先盘点已有能力再谈差距（否则只按需求词搜，永远漏掉别名的既有能力）。"""
    sec = section(text, "现有能力地图")
    if not sec:
        problems.append("缺少『现有能力地图』— 先盘点项目已有什么能力、代码里实际叫什么、"
                        "哪些已实现/可复用/需调整（再按 RS 做盘查）；绿地项目写 "
                        "`- 无现有能力：<检索依据 + 锚点>`")
        return
    header, rows = md_rows(sec)
    if not rows:
        m = re.search(r"^\s*-[ \t]*无现有能力[：:][ \t]*(.+)$", sec, re.M)
        if m and len(m.group(1).strip()) >= 10 and lexicon.has_anchor(m.group(1)):
            return
        problems.append("『现有能力地图』为空 — 至少列一条现有能力（能力 / 代码叫法 / 位置 / "
                        "现状语义 / 判定），绿地项目写 `- 无现有能力：<检索依据 + 锚点>`（不能留空）")
        return
    if not header:
        problems.append("『现有能力地图』缺表头 — 列为：能力 | 代码叫法/别名 | 位置 | 现状语义 | 判定")
        return
    i_name = _col(header, "能力")
    i_alias = _col(header, "叫法", "别名", "alias")
    i_loc = _col(header, "位置", "location")
    i_sem = _col(header, "现状语义", "语义")
    i_verdict = _col(header, "判定", "结论")
    if min(i_name, i_alias, i_loc, i_sem, i_verdict) < 0:
        problems.append("『现有能力地图』列不全 — 需要：能力 | 代码叫法/别名 | 位置 | 现状语义 | 判定")
        return
    max_i = max(i_name, i_alias, i_loc, i_sem, i_verdict)
    for n, row in enumerate(rows, 1):
        cells = row + [""] * (max_i + 1 - len(row))
        name = cells[i_name].strip()
        loc = cells[i_loc].strip()
        sem = cells[i_sem].strip()
        verdict = cells[i_verdict].strip()
        if len(name) < 2:
            problems.append(f"现有能力地图第 {n} 行缺能力名")
            continue
        if not lexicon.has_anchor(loc):
            problems.append(f"现有能力地图「{name}」缺可核对位置（文件:行号 / 符号 / commit 等）")
        if len(sem) < 8:
            problems.append(f"现有能力地图「{name}」缺现状语义（它现在实际做什么，不能只写名字）")
        if not any(verdict.startswith(v) for v in ("已实现", "可复用", "需调整", "无关")):
            problems.append(f"现有能力地图「{name}」判定不合法（{verdict or '空'}）— "
                            "只能是 已实现 / 可复用 / 需调整 / 无关")


def check_requirement_survey(text: str, cases: list[tuple[str, str]],
                             spec_text: str | None, problems: list[str]) -> None:
    """`## 需求现状盘查`：把「哪些已实现 / 可继续用 / 要开发」显式写出来，别让下游靠猜。"""
    sec = section(text, "需求现状盘查")
    if not sec:
        problems.append("缺少『需求现状盘查』— 逐条 RS 写清 已实现 / 可复用 / 需开发 与依据，"
                        "否则需求里已实现的部分会被当成新需求重做")
        return
    header, rows = md_rows(sec)
    if not rows:
        problems.append("『需求现状盘查』为空 — 每条 RS 至少一行：需求 | 需求点 | 结论 | 依据")
        return
    i_rs = _col(header, "需求")
    i_pt = _col(header, "需求点", "要点")
    i_concl = _col(header, "结论", "判定")
    i_basis = _col(header, "依据", "证据")
    if min(i_rs, i_pt, i_concl, i_basis) < 0:
        problems.append("『需求现状盘查』列不全 — 需要：需求 | 需求点 | 结论 | 依据")
        return
    max_i = max(i_rs, i_pt, i_concl, i_basis)
    covered: set[str] = set()
    for n, row in enumerate(rows, 1):
        cells = row + [""] * (max_i + 1 - len(row))
        rid = cells[i_rs].strip().strip("`")
        m = re.search(r"\b((?:RS|R)-\d+)\b", rid)
        point = cells[i_pt].strip()
        concl = cells[i_concl].strip()
        basis = cells[i_basis].strip()
        if not m:
            problems.append(f"需求现状盘查第 {n} 行『需求』不是 RS-xx：{rid or '空'}")
            continue
        rid = m.group(1)
        covered.add(rid)
        if len(point) < 2:
            problems.append(f"需求现状盘查 {rid} 缺需求点")
        if not any(concl.startswith(v) for v in ("已实现", "可复用", "需开发")):
            problems.append(f"需求现状盘查 {rid} 结论不合法（{concl or '空'}）— "
                            "只能是 已实现 / 可复用 / 需开发")
        if len(basis) < 4 or not lexicon.has_anchor(basis):
            problems.append(f"需求现状盘查 {rid} 缺可核对依据（C-xx / 文件:行号 / 命令 / 测试名）")
    for cid, body in cases:
        par = re.search(r"parent[：:]\s*((?:RS|R)-\d+)", body)
        if par and par.group(1) not in covered:
            problems.append(f"{cid} 的 parent {par.group(1)} 未出现在『需求现状盘查』— "
                            "变更项挂了需求，但需求层的已实现/可复用/需开发结论缺席")
    if spec_text:
        rs_spec = set(re.findall(r"^###\s*((?:RS|R)-\d+)", spec_text, re.M))
        for rid in sorted(rs_spec - covered):
            problems.append(f"spec.md 的 {rid} 未出现在『需求现状盘查』— "
                            "每条需求都要有 已实现 / 可复用 / 需开发 的结论与依据")


def main() -> int:
    argv = sys.argv[1:]
    spec_path: Path | None = None
    if "--spec" in argv:
        i = argv.index("--spec")
        if i + 1 >= len(argv):
            print("[ERROR] --spec 缺路径")
            return 2
        spec_path = Path(argv[i + 1])
        del argv[i:i + 2]
    if not argv:
        print("用法: python3 check_reality.py reality-audit.md [gwt.md] [--spec spec.md]")
        return 2
    path = Path(argv[0])
    gwt_path = Path(argv[1]) if len(argv) >= 2 else None
    if not path.exists():
        print(f"[ERROR] 文件不存在: {path}")
        return 2

    text = path.read_text(encoding="utf-8")
    spec_text = None
    if spec_path is not None:
        if not spec_path.exists():
            print(f"[ERROR] spec 文件不存在: {spec_path}")
            return 2
        spec_text = spec_path.read_text(encoding="utf-8")
    problems: list[str] = []

    # ---- 基线快照 ----
    base = section(text, "基线快照")
    if not base:
        problems.append("缺少『基线快照』— 没有基线就无法证明无回归")
    else:
        commit = field(base, "分支 / commit") or field(base, "分支/commit")
        if is_blank(commit):
            problems.append("基线快照缺 commit — 基线必须可复现")
        command = field(base, "全量测试命令")
        if is_blank(command) or not command_like(command):
            problems.append("基线快照缺真实的全量测试命令 — 写可复制的命令，不能只写『跑测试』或占位符")
        result = field(base, "基线结果")
        if not re.search(r"\d+\s*(?:passed|passing|tests?\s*passed|ok|成功|通过)", result, re.I):
            problems.append("基线快照缺基线结果数字（如 128 passed, 0 failed）")
        build = field(base, "基线构建")
        if not re.search(r"\b(PASS|FAIL)\b", build, re.I):
            problems.append("基线快照缺构建状态（PASS/FAIL）")

        # 基线日志：批准权闸门的输入。只验汇总数字等于放行"无逐 case 证据"。
        # 多仓按端仓各一条日志，写成 `baseline_tests.server.txt（3 个 case）、
        # baseline_tests.app.txt（2 个 case）`；每条都要存在、可解析且条数对得上。
        log_field = field(base, "基线日志")
        if is_blank(log_field):
            problems.append("基线快照缺『基线日志』— 没有逐 case 日志，VERIFY 的回归裁决无从执行")
        elif re.match(r"^(无|不适用|none|n/?a|not applicable)\b", log_field, re.I):
            if not re.search(r"^(无|不适用|none|n/?a|not applicable)\s*[—\-:：（(]\s*(.{6,})",
                             log_field, re.I):
                problems.append("『基线日志』声明无测试但未给理由 — 显式豁免 ≠ 留空")
        else:
            # 只认每一项开头的文件名：括注里常写来源（`取自 tests/test_core.py`），
            # 拿全文找文件名会把说明里的路径当成第二份日志。
            log_items: list[tuple[str, str | None]] = []
            for item in re.split(r"[、,，;；]", log_field.strip()):
                m = re.match(
                    r"\s*`?([\w./\\-]+\.\w+)`?\s*"
                    r"(?:[（(]\s*(\d+)\s*(?:个)?\s*cases?\s*[）)])?", item)
                if m:
                    log_items.append((m.group(1), m.group(2)))
            if not log_items:
                problems.append(f"『基线日志』格式不对（{log_field}）— 应为 `文件名（N 个 case）`")
            root_doc = paths.root_of(path)
            for log_name, n_claim in log_items:
                log_path = Path(log_name)
                if not log_path.is_absolute():
                    # 文档里写的是裸文件名：老项目在文档旁边，v4 在 .trustee/SURVEY/，v3 在 .trustee/SURVEY/。
                    cand = path.parent / log_path
                    if not cand.exists():
                        # 回退按**本轮项目根**解析，不按 cwd；多仓日志文件名带仓键，
                        # 统一解析不了，直接在同一阶段目录里找。
                        alt = paths.resolve(log_path.name, root_doc)
                        cand = alt if alt.exists() else cand
                    log_path = cand
                if not log_path.exists():
                    problems.append(f"基线日志 {log_name} 不存在 — 声称的基线必须有文件，不能只在文档里写数字")
                    continue
                if _detect_cases is None:
                    continue
                text_log = log_path.read_text(encoding="utf-8", errors="ignore")
                cases_found, fmt = _detect_cases(text_log, "auto", None)
                if not cases_found:
                    problems.append(
                        f"基线日志 {log_name} 解析不出任何 case — 需要逐 case 状态行"
                        "（九种格式见 replay_gate.py，或用 --pattern 自定义）")
                elif n_claim:
                    # 口径必须写死，否则用户会拿框架自己的汇总数字来对（jest 的
                    # "8 total" 含 skipped 与 todo），对不上就以为是门禁算错了，
                    # 然后去改文档里的数字凑上——正是"改期望而不是改产物"。
                    n_claimed = int(n_claim)
                    n_pass = sum(1 for v in cases_found.values() if v == "PASS")
                    if n_claimed != n_pass:
                        other = len(cases_found) - n_pass
                        problems.append(
                            f"基线日志 {log_name} case 数与声称不符：文档写 {n_claimed} 个，"
                            f"日志里通过的只有 {n_pass} 个（解析到 {len(cases_found)} 条，"
                            f"另有 {other} 条跳过/待办/失败不计入；格式 {fmt}）。"
                            "N 的口径是『可执行且已通过』，不是测试框架的 total。")

    # ---- 勘察范围 / 现有能力地图 / 需求现状盘查 ----
    check_scope(text, problems)
    check_capability_map(text, problems)
    cases = parse_cases(text)
    check_requirement_survey(text, cases, spec_text, problems)

    # ---- 变更项 ----
    if not cases:
        problems.append("未发现『## C-xx』变更项 — SURVEY 未做任何差距分析")

    reg_refs: set[str] = set()
    for cid, body in cases:
        if not re.search(r"parent[：:]\s*(?:RS|N|R)-\d+", body):
            problems.append(f"{cid} 缺 parent（RS-xx）— 无法回溯到需求")
        if is_blank(field(body, "需求侧")):
            problems.append(f"{cid} 缺需求侧 — 不知道由哪条需求触发")
        location = field(body, "现状侧")
        evidence = field(body, "勘察证据")
        if is_blank(evidence) or len(evidence) < 15 or not lexicon.has_anchor(evidence):
            problems.append(
                f"{cid} 『勘察证据』缺可核对锚点 — 写清检索方式（命令/工具/路径）与结果，"
                "并带上 文件:行号 / 反引号命令 / 命中数 / 测试名 之一；"
                "只有「读源码确认过」这类叙述不算证据")

        classification = field(body, "变更分类")
        kind = next((v for k, v in CLASSIFICATIONS.items()
                     if lexicon.term_in(classification, k)), None)
        if kind is None:
            problems.append(f"{cid} 变更分类必须是 复用/新增/调整 之一（当前：{classification or '空'}）")
            continue
        if is_blank(field(body, "判定依据")):
            problems.append(f"{cid} 缺判定依据 — 分类不能只凭直觉")

        # ---- 语义字段（位置事实之外） ----
        semantic = field(body, "现状语义")
        if is_blank(semantic) or len(semantic) < 12 or not any(a in semantic for a in SEMANTIC_ARROW):
            problems.append(
                f"{cid} 缺『现状语义』— 写清 触发条件 → 入口/调用方 → 可观察行为与副作用（含失败分支）；"
                "写成带箭头的链，而不是再抄一遍位置")
        behavior = field(body, "行为证据")
        if is_blank(behavior) or not lexicon.has_anchor(behavior):
            problems.append(
                f"{cid} 『行为证据』缺可核对锚点 — 写测试名 / 运行日志 / 探针输出 / "
                "commit / 文件:行号 之一；只有命名或注释只算线索，不算事实")
        intent = field(body, "意图判定")
        kind_intent = next(
            (k for k in INTENT_KINDS
             if intent.strip().lower().startswith(k)
             or any(intent.strip().lower().startswith(a) for a in INTENT_ALIASES[k])), None)
        if is_blank(intent) or kind_intent is None:
            problems.append(
                f"{cid} 『意图判定』必须以 有意 / 遗留 / 不确定 / 缺失 之一开头"
                "（英文可写 intentional / legacy / uncertain / missing）— "
                "写清这段现状是刻意设计还是历史遗留")
        elif kind_intent == "不确定":
            if not re.search(r"(?:待确认|to confirm|pending confirmation|needs confirmation|"
                             r"confirm)\s*[：:]\s*\S{4,}", intent, re.I):
                problems.append(
                    f"{cid} 意图判定『不确定』必须写『待确认：具体问题』— 影响大就升级给人")
        elif kind_intent in ("有意", "遗留"):
            m_basis = re.search(r"(?:依据|basis|because|reason|evidence)\s*[：:]\s*(.+)$",
                                intent, re.I)
            basis = m_basis.group(1).strip() if m_basis else ""
            if len(basis) < 2:
                problems.append(
                    f"{cid} 意图判定『{kind_intent}』必须写『依据：…』— 不能凭感觉断言")
            elif not lexicon.has_anchor(basis):
                problems.append(
                    f"{cid} 意图判定『{kind_intent}』的依据缺可核对锚点 — "
                    "写 commit / PR / ADR / issue / 测试名 / 文件:行号；"
                    "只是猜测就写『不确定（待确认：…）』")
        elif kind_intent == "缺失" and kind != "ADD":
            problems.append(f"{cid} 意图判定『缺失』只用于新增项 — 现状已有却标缺失会掩盖真实行为")

        # 定位要求按分类区分：新增项的现状就是"不存在"，硬要行号只会逼出编造。
        # 但"不存在"必须写成可核对的断言，并靠『搜索记录』自我证明。
        if kind == "ADD":
            if not re.search(r"不存在|无此文件|未找到|no such|not found|does not exist|"
                             r"doesn.t exist|absent|missing|nonexistent", location, re.I):
                problems.append(f"{cid} 新增项的现状侧须写明『不存在』的对象 — "
                                "未声明缺失就无法证明是新增")
        elif not LOC_RE.search(location):
            problems.append(f"{cid} 现状侧缺『文件:行号』定位 — 疑似凭记忆描述代码")

        if kind == "REUSE":
            reuse = field(body, "复用位置")
            if not LOC_RE.search(reuse):
                problems.append(f"{cid} 标为复用但没有具体复用位置 — 疑似幻觉复用")
        elif kind == "ADD":
            search = field(body, "搜索记录")
            if is_blank(search) or len(search) < 12 or not lexicon.has_anchor(search):
                problems.append(
                    f"{cid} 『搜索记录』缺可核对锚点 — 写清搜过什么、带了命令/路径/命中数"
                    "之一，否则视为没搜过（疑似静默重复实现）")
            # 新增字段/模型最典型的漏项是「写了存储与接口，忘了查询过滤」。
            # 对这类变更强制交出查询路径勘察，缺了就停在 SURVEY，不靠人记得问。
            if re.search(r"字段|数据模型|迁移|查询|过滤|权限范围", body):
                query_path = field(body, "查询路径")
                if is_blank(query_path) or len(query_path) < 12:
                    problems.append(
                        f"{cid} 新增涉及字段/查询但缺『查询路径』勘察 — "
                        "必须写清哪些查询/读取点受影响，若不确定则升级给人确认")
        else:  # MODIFY
            radius = section_any(body, ("Blast Radius", "影响半径")) or body
            for layer in RADIUS_LAYERS:
                line = next((ln for ln in radius.splitlines() if re.match(rf"^-\s*{layer}\b", ln.strip())), None)
                if not line:
                    problems.append(f"{cid} Blast Radius 缺 {layer} 层 — 调整项必须逐层排查")
                    continue
                if "依据" not in line or is_blank(line.split("依据")[-1].strip("：: ")):
                    problems.append(f"{cid} Blast Radius {layer} 缺依据 — 写『无』也要给证据")
                if "回归点" not in line:
                    problems.append(f"{cid} Blast Radius {layer} 缺回归点 — 影响必须导出验证")
            reg_field = field(body, "回归契约")
            found = re.findall(r"REG-\d+", reg_field)
            if not found:
                # 显式豁免：纯命名/文档类调整没有运行期行为可回归。
                # 但豁免必须写明理由——留空等于没声明，仍拒。
                if not NOT_APPLICABLE_RE.match(reg_field.strip()):
                    problems.append(
                        f"{cid} 调整项缺回归契约（REG-xx）— 无法证明没破坏老行为；"
                        "确无行为面时须写『不适用 — <理由>』")
            reg_refs.update(found)
            reg_verify = field(body, "回归验证")
            if is_blank(reg_verify) and not NOT_APPLICABLE_RE.match(reg_verify.strip()):
                problems.append(f"{cid} 缺回归验证说明 — 需写基线测试或新增回归测试")
            # 改之前先确认这段代码现在真的在跑：开关/环境/死代码决定回归面大小。
            # 只凭 grep 说「无引用=死代码」不可靠（反射、字符串、动态派发、配置驱动）。
            liveness = field(body, "活跃性")
            live_kind = next(
                (k for k in LIVENESS_KINDS
                 if liveness.strip().lower().startswith(k)
                 or any(liveness.strip().lower().startswith(a) for a in LIVENESS_ALIASES[k])), None)
            if is_blank(liveness) or live_kind is None:
                problems.append(
                    f"{cid} 调整项缺『活跃性』— 写 活跃 / 开关（条件）/ 疑似死代码（为何不能仅凭 grep 断言）")
            elif live_kind in ("开关", "疑似死代码") and len(liveness) < len(live_kind) + 4:
                problems.append(
                    f"{cid} 活跃性『{live_kind}』需补条件或判断理由 — 不能只贴标签")

    # ---- 与验收契约交叉校验 REG ----
    if gwt_path is not None:
        gp = gwt_path
        if gp.exists():
            gwt = gp.read_text(encoding="utf-8")
            gwt_regs = parse_gwt_regs(gwt)
            for rid in sorted(reg_refs):
                if rid not in gwt_regs:
                    problems.append(f"{rid} 在 reality-audit 中引用，但 gwt.md 无此 Regression Invariant")
                else:
                    cid_for_reg = gwt_regs[rid]
                    citing = [cid for cid, body in cases if rid in field(body, "回归契约")]
                    for cid in citing:
                        if cid != cid_for_reg:
                            problems.append(f"{rid} 在 gwt.md 挂 {cid_for_reg}，但 reality-audit 的 {cid} 也引用了它 — 交叉引用不一致")
            for rid in sorted(gwt_regs):
                reg_body = gwt_regs_body(gwt, rid)
                if rid.startswith("REG-") and not re.search(
                    r"类型[：:]\s*(?:Regression Invariant|回归不变式)", reg_body):
                    problems.append(f"{rid} 未标为『Regression Invariant』类型")
                strength = field(reg_body, "证据强度要求")
                if "auto" not in strength and "review" not in strength:
                    problems.append(f"{rid} 证据强度要求必须是 auto/review — self 不能证明无回归")
                if "self" in strength and "不计" not in strength:
                    problems.append(f"{rid} 把 self 当作可接受证据 — 自报不能证明无回归")

    if not problems:
        return 0
    print(f"[REALITY CHECK FAILED] {path} — {len(problems)} 项需要修复:")
    for i, p in enumerate(problems, 1):
        print(f"  {i}. {p}")
    return 1


def parse_gwt_regs(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    parts = re.split(r"^##\s+(REG-\d+).*$", text, flags=re.M)
    for i in range(1, len(parts), 2):
        m = re.search(r"变更项[：:]\s*(C-\d+)", parts[i + 1])
        out[parts[i]] = m.group(1) if m else "?"
    return out


def gwt_regs_body(text: str, rid: str) -> str:
    m = re.search(rf"^##\s+{re.escape(rid)}[^\n]*\n(.*?)(?=^##\s|\Z)", text, re.M | re.S)
    return m.group(1) if m else ""


if __name__ == "__main__":
    from cli import guard_help  # --help 不当作输入文件去裁决，见 cli.py
    guard_help(__doc__)
    sys.exit(main())

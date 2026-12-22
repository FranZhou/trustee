#!/usr/bin/env python3
"""SURVEY 阶段门禁：检查代码现状勘察是否扎实、无幻觉复用/静默重复/越界破坏。

用法:
  python3 check_reality.py reality-audit.md [gwt.md]

检查:
  - 基线快照：commit / 全量测试命令 / 基线日志 / 基线结果 / 构建状态
  - 基线日志必须真实存在、逐 case 可解析、case 数与声称数字一致
    （它是 VERIFY 阶段 replay_gate.py 的唯一输入，缺了就无回归裁决可言）
  - 每个 C-xx：parent、需求侧、现状侧（文件:行号）、勘察证据、变更分类
  - 语义字段：现状语义（触发 → 入口/调用方 → 行为与副作用）、行为证据（测试/日志/探针）、
    意图判定（有意/遗留/不确定/缺失，其中有意/遗留须给依据，有意还须可追溯）
  - REUSE：必须有具体复用位置；ADD：必须有搜索记录；MODIFY：必须有影响半径六层 + 回归契约 + 活跃性
  - 传 gwt.md 时交叉校验：每个 REG 在 GWT 中存在，且强度要求非 self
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
# 勘察证据要「可复现」：写清用了什么可复核的检索方式（命令或工具/方法）与结果。
# 具体工具随项目/环境：LSP、IDE find-references、grep/rg、codegraph、MCP、测试命令都算。
CMD_HINTS = ["rg", "grep", "git grep", "git log", "git blame", "ripgrep", "find",
             "findstr", "ag", "ack", "LSP", "find-references", "find usages",
             "IDE", "codegraph", "symbol", "symbols", "reference", "references",
             "call site", "call sites", "sourcegraph", "tree-sitter", "ctags", "cscope",
             "符号索引", "MCP", "xcodebuild", "swift test", "swift build",
             "sed", "awk", "python3", "python", "ls", "pytest",
             "npm", "npx", "pnpm", "yarn", "node", "deno", "cargo", "go test",
             "go build", "mvn", "gradle", "dotnet", "jest", "vitest", "xcodebuild",
             "搜索", "检索", "调用点", "引用"]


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
BEHAVIOR_HINTS = ("测试", "test", "日志", "log", "探针", "probe", "commit",
                  "运行", "复现", "PR", "ADR", "issue", "评审", "记录",
                  "coverage", "trace", "reproduce", "output", "assert", "run",
                  "benchmark", "snapshot", "history", "review", "record")
INTENT_KINDS = ("有意", "遗留", "不确定", "缺失")
INTENT_ALIASES = {
    "有意": ("intentional", "deliberate", "by design", "intended"),
    "遗留": ("legacy", "historical", "carried over", "inherited"),
    "不确定": ("uncertain", "unclear", "unsure", "unknown"),
    "缺失": ("missing", "absent", "none"),
}
INTENT_TRACE_HINTS = ("commit", "PR", "ADR", "issue", "测试", "test",
                      "文档", "doc", "docs", "设计", "design", "评审", "review",
                      "记录", "record", "history", "changelog", "ticket", "spec")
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


def parse_cases(text: str) -> list[tuple[str, str]]:
    parts = re.split(r"^##\s+(C-\d+).*$", text, flags=re.M)
    return [(parts[i], parts[i + 1]) for i in range(1, len(parts), 2)]


def field(body: str, name: str) -> str:
    m = re.search(rf"^-\s*{re.escape(name)}[：:]\s*(.*)$", body, re.M)
    return m.group(1).strip() if m else ""


def is_blank(value: str) -> bool:
    return not value or value.lower() in {v.lower() for v in BLANK} or value.startswith("{")


def main() -> int:
    if len(sys.argv) < 2:
        print("用法: python3 check_reality.py reality-audit.md [gwt.md]")
        return 2
    path = Path(sys.argv[1])
    if not path.exists():
        print(f"[ERROR] 文件不存在: {path}")
        return 2

    text = path.read_text(encoding="utf-8")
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
                    # 文档里写的是裸文件名：老项目在文档旁边，v4 在 .trustee/AS-IS/SURVEY/，v3 在 .trustee/SURVEY/。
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

    # ---- 变更项 ----
    cases = parse_cases(text)
    if not cases:
        problems.append("未发现『## C-xx』变更项 — SURVEY 未做任何差距分析")

    reg_refs: set[str] = set()
    for cid, body in cases:
        if not re.search(r"parent[：:]\s*(?:RS|N|R)-\d+", body):
            problems.append(f"{cid} 缺 parent（RS-xx）— 无法回溯到需求")
        if not re.search(r"对应设计单元[：:]\s*(?:DS|W)-\d+", body):
            problems.append(f"{cid} 缺对应设计单元（DS-xx）— 设计阶段无法引用")
        if is_blank(field(body, "需求侧")):
            problems.append(f"{cid} 缺需求侧 — 不知道由哪条需求触发")
        location = field(body, "现状侧")
        evidence = field(body, "勘察证据")
        if is_blank(evidence) or len(evidence) < 15 \
                or not lexicon.any_term(evidence, CMD_HINTS, inflect=False):
            problems.append(f"{cid} 勘察证据不可复现 — 须写检索方式（搜索/LSP/IDE 等命令或方法）与命中摘要")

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
        low_behavior = behavior.lower()
        if is_blank(behavior) or not any(h.lower() in low_behavior for h in BEHAVIOR_HINTS):
            problems.append(
                f"{cid} 缺『行为证据』— 写测试名 / 运行日志 / 探针输出 / commit 等可回溯证据；"
                "只有命名或注释只算线索，不算事实")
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
            if not re.search(r"(?:依据|basis|because|reason|evidence)\s*[：:]\s*\S{2,}",
                             intent, re.I):
                problems.append(
                    f"{cid} 意图判定『{kind_intent}』必须写『依据：…』— 不能凭感觉断言")
            elif kind_intent == "有意" and not any(h.lower() in intent.lower()
                                                   for h in INTENT_TRACE_HINTS):
                problems.append(
                    f"{cid} 意图判定『有意』的依据需可追溯（commit / PR / ADR / issue / 测试 / 设计记录）"
                    "— 只是猜测就写『不确定（待确认：…）』")
        elif kind_intent == "缺失" and kind != "ADD":
            problems.append(f"{cid} 意图判定『缺失』只用于新增项 — 现状已有却标缺失会掩盖真实行为")

        # 定位要求按分类区分：新增项的现状就是"不存在"，硬要行号只会逼出编造。
        # 但"不存在"必须写成可核对的断言，并靠『搜索记录』自证。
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
            if is_blank(search) or len(search) < 12 \
                    or not lexicon.any_term(search, CMD_HINTS, inflect=False):
                problems.append(f"{cid} 标为新增但没有搜索记录 — 疑似静默重复实现")
            # 新增字段/模型最典型的漏项是「写了存储与接口，忘了查询过滤」。
            # 对这类变更强制交出查询路径勘察，缺了就停在 SURVEY，不靠人记得问。
            if re.search(r"字段|数据模型|迁移|查询|过滤|权限范围", body):
                query_path = field(body, "查询路径")
                if is_blank(query_path) or len(query_path) < 12:
                    problems.append(
                        f"{cid} 新增涉及字段/查询但缺『查询路径』勘察 — "
                        "必须写清哪些查询/读取点受影响，若不确定则升级给人确认")
        else:  # MODIFY
            radius = section(body, "影响半径") or body
            for layer in RADIUS_LAYERS:
                line = next((ln for ln in radius.splitlines() if re.match(rf"^-\s*{layer}\b", ln.strip())), None)
                if not line:
                    problems.append(f"{cid} 影响半径缺 {layer} 层 — 调整项必须逐层排查")
                    continue
                if "依据" not in line or is_blank(line.split("依据")[-1].strip("：: ")):
                    problems.append(f"{cid} 影响半径 {layer} 缺依据 — 写『无』也要给证据")
                if "回归点" not in line:
                    problems.append(f"{cid} 影响半径 {layer} 缺回归点 — 影响必须导出验证")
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
    if len(sys.argv) >= 3:
        gp = Path(sys.argv[2])
        if gp.exists():
            gwt = gp.read_text(encoding="utf-8")
            gwt_regs = parse_gwt_regs(gwt)
            for rid in sorted(reg_refs):
                if rid not in gwt_regs:
                    problems.append(f"{rid} 在 reality-audit 中引用，但 gwt.md 无此回归不变式")
                else:
                    cid_for_reg = gwt_regs[rid]
                    citing = [cid for cid, body in cases if rid in field(body, "回归契约")]
                    for cid in citing:
                        if cid != cid_for_reg:
                            problems.append(f"{rid} 在 gwt.md 挂 {cid_for_reg}，但 reality-audit 的 {cid} 也引用了它 — 交叉引用不一致")
            for rid in sorted(gwt_regs):
                reg_body = gwt_regs_body(gwt, rid)
                if rid.startswith("REG-") and not re.search(r"类型[：:]\s*回归不变式", reg_body):
                    problems.append(f"{rid} 未标为『回归不变式』类型")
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

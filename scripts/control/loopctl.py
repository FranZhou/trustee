#!/usr/bin/env python3
"""持久化 loop 控制器：把状态、尝试次数、门禁结果外置到磁盘。

用法:
  python3 loopctl.py init <feature> [--root .]
  python3 loopctl.py status [--json]
  python3 loopctl.py next
  python3 loopctl.py brief <角色键> [--unit DS-xx]      # 生成派单 brief，卡顺序与前置槽位
  python3 loopctl.py gate <槽位|阶段> [pass|fail] [--note TEXT] [--run-checks] [--dry-run]
  python3 loopctl.py escalate "问题" --reversible --option "做法A|代价" [--default A] [--window 4h]
  python3 loopctl.py escalate "问题" --one-way --option "做法A|代价" --option "做法B|代价" [--recommend 1]
  python3 loopctl.py veto <Q-01> --choose B [--reason "..."]      # 推翻可逆项的默认值
  python3 loopctl.py confirm <Q-01>                                 # 提前确认，不等窗口
  python3 loopctl.py answer <序号> [--rule "沉淀规则"]
  python3 loopctl.py rework <阶段|槽位> --reason TEXT
  python3 loopctl.py reset

为什么需要它:
  SDD 工具链把状态留在对话里，上下文一断就得靠人复述，loop 无法跨会话持续。
  本脚本把状态外置成 JSON：任何新会话第一件事跑 `next`，就知道该做什么、卡在哪、还差几次。

设计约束:
  - 门禁只认脚本结果，不认自然语言（AI 自述"通过了"不改变状态）。
  - 同一状态连续失败 3 次 → BLOCKED，必须人工选择题，禁止无限自愈。
  - 所有变更 append-only 记录 history，事后可追责。
"""

from __future__ import annotations
import argparse
import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

# 脚本装在哪、项目根在哪是两件事：安装后脚本在 <技能根>/scripts/，而 cwd 是用户项目。
# 输出里写 "python3 scripts/x.py"，用户会在自己项目里找一个不存在的文件。
SCRIPTS_DIR = Path(__file__).resolve().parents[1]
# 脚本按阶段分桶，import 仍按裸名，见 scripts/CHARTER/toolchain-probe.py 同一段注释。
sys.path[:0] = [str(SCRIPTS_DIR / d) if d else str(SCRIPTS_DIR)
                for d in ("", "CHARTER", "SPEC", "SURVEY", "DESIGN", "VERIFY",
                          "crosscut", "control", "dev", "meta", "model")]
import paths  # noqa: E402
import lexicon  # noqa: E402

# 状态文件与工件同根（.trustee/state.json），不再有第二个 .trustee/。
# 路径一律向 paths.py 取；要换项目根用 set_root()，不要从外部裸改本常量。
STATE_FILE = paths.state_file()


def set_root(root) -> None:
    """状态路径跟随项目根（kickoff --root 用）。"""
    global STATE_FILE
    STATE_FILE = paths.state_file(Path(root))


def state_path() -> Path:
    return STATE_FILE


def state_read_path() -> Path:
    """读取位：v4 优先，旧代 `.ai-workflow/state.json` 可读；写入仍只落 STATE_FILE。"""
    return paths.state_read_file(run_root())

STATES = ["CHARTER", "SPEC", "SURVEY", "DESIGN", "IMPLEMENT", "VERIFY", "DONE", "BLOCKED"]
FORWARD = {
    "CHARTER": "SPEC",
    "SPEC": "SURVEY",
    "SURVEY": "DESIGN",
    "DESIGN": "IMPLEMENT",
    "IMPLEMENT": "VERIFY",
    "VERIFY": "DONE",
}
# 返工目标与「上一阶段」由 slots.STAGE_TABLE 与阶段序派生（paths.REWORK_TARGETS /
# paths.back_to）：阶段序中除 CHARTER（立项锚，没有上游可回）外都可发起返工，
# 可作目标的只有表里 reworkable 的阶段（VERIFY / DONE / CHARTER 的例外理由写在表里）。
# DONE 也在可发起范围：验收结论不通过时按归桶 rework 打开回退回合重跑。

# 执行模式：同一个角色由谁承担。它决定「独立性」怎么算，是 state 里的封印字段。
#   multi  各角色由独立 subagent 身份承担：互不可见输入、互相交叉比对，发现问题上报；
#          独立角色产物必须声明「独立 — 载体：<subagent 标识>」。
#   single 用户不想多花 agent 时指定：单个 agent 依次承担全部角色；独立角色产物如实
#          声明「降级 — 原因：单 agent 模式」，不再把降级当作未保证告警。
MODES = ("multi", "single")
DEFAULT_MODE = "single"
MODE_LABEL = {
    "multi": "多身份 subagent（各角色独立上下文，互相比对）",
    "single": "单 agent（同一 agent 依次承担全部角色，独立性按降级）",
}
# 启动时还要问的一项：DONE 之后要不要让未参与实现的独立 subagent 再做一次验收。
# 和模式一样不预设推荐；没得选时取保守侧（不做）。值写进 state.policy.acceptance。
ACCEPTANCE_PLANS = ("yes", "no")
DEFAULT_ACCEPTANCE_PLAN = "no"
ACCEPTANCE_PLAN_LABEL = {
    "yes": "要独立验收（DONE 后由未参与实现的 subagent 验收，或回退重跑）",
    "no": "不做独立验收（DONE 后记为跳过，不阻塞交付）",
}
MODE_ROLES = {
    "CHARTER": "主 Agent",
    "SPEC": "Perspective Writer ×3（互不可见） + Spec Writer",
    "SURVEY": "Surveyor + 独立挑战者（新上下文 subagent）",
    "DESIGN": "Designer",
    "IMPLEMENT": "Coder + 代码审查者（逐单元新上下文）",
    "VERIFY": "Reviewer + Verifier + 回看者（各自独立上下文）",
    "DONE": "独立验收者（可选，未参与实现的 subagent）",
}

# ── 角色交接：并入槽位产物末尾的 `## 交接` 四节 ─────────────────────
# 交接单不再是独立目录，而是 `handoff=True` 槽位产物的一部分：
#   ## 交接
#   ### 产出与落点 / ### 关键发现 / ### 未决与风险 / ### 对下游的约束
# 视角槽位（SPEC-perspective-*.md）以 `## 理解条目` 表本身作为交接体。
# 下游角色先读前置槽位产物（brief 的顺序闸），再开工。
HANDOFF_HEADING = "交接"
HANDOFF_SECTIONS = ("产出与落点", "关键发现", "未决与风险", "对下游的约束")
TASK_SPECS = {
    "perspective-a": {
        "stage": "SPEC", "title": "Perspective Writer（A 功能视角）",
        "card": "references/roles/perspective-writer.md",
        "inputs": ["raw.md", "charter.md", "constraints.md"],
        "slot": "SPEC-perspective-a.md",
        "forbidden": "其余两份视角产物、项目代码库、spec.md 及下游产物",
        "outputs": "SPEC-perspective-a.md（含 `## 理解条目` 表）",
        "validators": "交回后由 Spec Writer 归一；gate SPEC 核视角产物",
    },
    "perspective-b": {
        "stage": "SPEC", "title": "Perspective Writer（B 场景视角）",
        "card": "references/roles/perspective-writer.md",
        "inputs": ["raw.md", "charter.md", "constraints.md"],
        "slot": "SPEC-perspective-b.md",
        "forbidden": "其余两份视角产物、项目代码库、spec.md 及下游产物",
        "outputs": "SPEC-perspective-b.md（含 `## 理解条目` 表）",
        "validators": "交回后由 Spec Writer 归一；gate SPEC 核视角产物",
    },
    "perspective-c": {
        "stage": "SPEC", "title": "Perspective Writer（C 约束反例视角）",
        "card": "references/roles/perspective-writer.md",
        "inputs": ["raw.md", "charter.md", "constraints.md"],
        "slot": "SPEC-perspective-c.md",
        "forbidden": "其余两份视角产物、项目代码库、spec.md 及下游产物",
        "outputs": "SPEC-perspective-c.md（含 `## 理解条目` 表）",
        "validators": "交回后由 Spec Writer 归一；gate SPEC 核视角产物",
    },
    "spec-writer": {
        "stage": "SPEC", "title": "Spec Writer",
        "card": "references/roles/spec-writer.md",
        "inputs": ["raw.md", "charter.md", "constraints.md"],
        "prereq": ["perspective-a", "perspective-b", "perspective-c"],
        "slot": "spec.md",
        "forbidden": "项目代码库、实现推理与下游产物（evidence/review/backcheck）",
        "outputs": "perspective-merge.md、spec.md（末尾 `## 交接`）、traceability.md",
        "validators": "check_spec.py spec.md · check_granularity.py spec.md · check_l0.py traceability.md · check_convergence.py perspective-merge.md --part merge",
    },
    "surveyor": {
        "stage": "SURVEY", "title": "Surveyor",
        "card": "references/roles/surveyor.md",
        "inputs": ["spec.md", "raw.md", "charter.md", "constraints.md", "commands.md", "sources.md"],
        "slot": "reality-audit.md",
        "forbidden": "无强制禁读产物；不得以注释/命名/未运行推断作结论，旧版现实审计只作线索",
        "outputs": "reality-audit.md（含 `## 交接`）、survey-ledger.md、逐仓基线日志",
        "validators": "check_reality.py reality-audit.md --spec spec.md · check_survey.py survey-ledger.md reality-audit.md · verify_evidence.py reality-audit.md . --test-log <基线日志>",
    },
    "challenger": {
        "stage": "SURVEY", "title": "独立挑战者",
        "card": "references/roles/challenger.md",
        "inputs": ["spec.md", "reality-audit.md", "survey-ledger.md"],
        "prereq": ["surveyor"],
        "slot": "survey-ledger.md",
        "forbidden": "主勘察的推理过程、对话上下文、草稿；只认落盘产物与可执行证据",
        "outputs": "survey-ledger.md 的 `## 独立挑战` 节（含 `新增项反证`）与 `## 交接`",
        "validators": "check_survey.py survey-ledger.md reality-audit.md",
    },
    "designer": {
        "stage": "DESIGN", "title": "Designer",
        "card": "references/roles/designer.md",
        "inputs": ["spec.md", "perspective-merge.md", "reality-audit.md", "traceability.md", "constraints.md"],
        "slot": "workorders.md",
        "forbidden": "下游 evidence/review 结论；缺现状字段不得在设计里补事实",
        "outputs": "workorders.md（每个 DS 含 `- 复用检查：` 与 `## 交接`）、gwt.md",
        "validators": "check_units.py workorders.md traceability.md · check_units.py gwt.md traceability.md · check_reality.py reality-audit.md gwt.md · check_granularity.py",
    },
    "coder": {
        "stage": "IMPLEMENT", "title": "Coder（单设计单元）",
        "card": "references/roles/coder.md",
        "inputs": ["workorders.md", "gwt.md", "spec.md", "reality-audit.md", "commands.md", "constraints.md"],
        "prereq": ["designer"],
        "slot": "IMPLEMENT-<unit>.md",
        "unit": True,
        "forbidden": "其他设计单元的实现推理与改动；review.md / evidence.md 的历史自评结论",
        "outputs": "当前 DS-xx 改动边界内的源码与测试、IMPLEMENT-<DS>.md（改动边界 + 证据片段 + `## 代码审查` + `## 交接`）",
        "validators": "commands.md 的 build/test；commands.md 的 lint；loopctl.py gate IMPLEMENT pass --dry-run 预检",
    },
    "code-reviewer": {
        "stage": "IMPLEMENT", "title": "代码审查者（单设计单元）",
        "card": "references/roles/code-reviewer.md",
        "inputs": ["workorders.md", "commands.md"],
        "prereq_unit": ["coder"],
        "slot": "IMPLEMENT-<unit>.md",
        "unit": True,
        "forbidden": "spec.md / gwt.md / raw.md 等契约文档（契约合规归 VERIFY 的 Reviewer）；"
                     "其他单元的实现推理；与 Coder 同上下文",
        "outputs": "IMPLEMENT-<DS>.md 的 `## 代码审查` 节（独立性声明 + 发现表 + 复核行）",
        "validators": "loopctl.py gate IMPLEMENT-DS-xx.md pass --dry-run（核 `## 代码审查` 节）",
    },
    "reviewer": {
        "stage": "VERIFY", "title": "Reviewer",
        "card": "references/roles/reviewer.md",
        "inputs": ["raw.md", "spec.md", "gwt.md", "constraints.md", "review-input.md"],
        "slot": "review.md",
        "forbidden": "实现者推理、evidence.md 自评、上一轮 review 结论、convergence/backcheck 结论",
        "outputs": "review.md（含 `## 交接`）",
        "validators": "check_review.py review.md",
    },
    "verifier": {
        "stage": "VERIFY", "title": "Verifier",
        "card": "references/roles/verifier.md",
        "inputs": ["spec.md", "gwt.md", "constraints.md", "raw.md", "commands.md", "changed.txt", "review-input.md"],
        "slot": "evidence.md",
        "forbidden": "实现过程与实现者自评、上一轮 evidence 结论、review/backcheck 结论",
        "outputs": "evidence.md（含 `## 交接`）、current_tests.txt / build.txt / lint.txt（脚本生成）、traceability.md 的 `## L4 实现证据`",
        "validators": "check_evidence.py evidence.md spec.md changed.txt · verify_evidence.py · rollup_coverage.py",
    },
    "backchecker": {
        "stage": "VERIFY", "title": "回看者",
        "card": "references/roles/backchecker.md",
        "inputs": ["raw.md", "traceability.md", "charter.md"],
        "slot": "backcheck.md",
        "forbidden": "spec.md、gwt.md、workorders.md、review/evidence/convergence 结论与实现推理",
        "outputs": "backcheck.md（含 `## 交接`）",
        "validators": "check_backcheck.py backcheck.md traceability.md spec.md",
    },
    "acceptor": {
        "stage": "DONE", "title": "独立验收者",
        "card": "references/roles/acceptor.md",
        "inputs": ["charter.md", "spec.md"],
        "slot": "acceptance.md",
        "forbidden": "实现过程与实现者推理；对照 charter/spec 与交付物自行重跑",
        "outputs": "acceptance.md（含 `## 交接`）",
        "validators": "check_acceptance.py acceptance.md",
    },
}
TASK_ORDER = tuple(TASK_SPECS)


def stage_tasks(stage: str) -> list[str]:
    return [k for k in TASK_ORDER if TASK_SPECS[k]["stage"] == stage]


def expand_slot_id(slot_id: str, unit: str | None = None) -> str:
    if "<unit>" in slot_id or "<DS>" in slot_id:
        return slot_id.replace("<unit>", unit or "<unit>").replace("<DS>", unit or "<DS>")
    return slot_id


def role_slot_id(key: str, unit: str | None = None) -> str:
    return expand_slot_id(TASK_SPECS[key]["slot"], unit)


def role_slot_rel(key: str, unit: str | None = None) -> str:
    return paths.display(role_slot_id(key, unit), run_root())


def role_slot_path(key: str, unit: str | None = None) -> Path:
    return paths.resolve(role_slot_id(key, unit), run_root())


def workorder_units() -> dict[str, str]:
    """读 workorders.md 的 DS-xx 块（id → 正文）；读不到返回空 dict。"""
    p = paths.resolve("workorders.md")
    if not p.exists():
        return {}
    text = p.read_text(encoding="utf-8", errors="ignore")
    parts = re.split(r"^##\s+(DS-\d+)[^\n]*$", text, flags=re.M)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts), 2)}


def workorder_deps(uid: str, units: dict[str, str]) -> list[str]:
    body = units.get(uid) or ""
    m = re.search(r"^-[ \t]*依赖[：:][ \t]*(.*)$", body, re.M)
    if not m:
        return []
    return [d for d in re.findall(r"DS-\d+", m.group(1)) if d != uid]


def _last_unit_start(state: dict) -> str | None:
    for h in reversed(state.get("history") or []):
        if h.get("event") == "unit-start" and h.get("unit"):
            return h["unit"]
    return None


def ordered_units(units: dict[str, str] | None = None) -> list[str]:
    """设计单元按依赖拓扑排序（同层保持 workorders.md 顺序）。

    next / brief 给出的「下一单元」必须是依赖都已完成的那一个：只按文档顺序打印，
    依赖未满足的靠前单元会让 brief 被拒，只能回头人工找可做的。
    """
    units = units if units is not None else workorder_units()
    order = list(units)
    deps = {u: [d for d in workorder_deps(u, units) if d in units] for u in order}
    done: list[str] = []
    pending = list(order)
    while pending:
        for i, u in enumerate(pending):
            if all(d in done for d in deps[u]):
                done.append(u)
                pending.pop(i)
                break
        else:                       # 环（check_units 应已拦）→ 保持原序兜底
            done.extend(pending)
            break
    return done


def units_progress(state: dict) -> tuple[list[str], list[str], str | None]:
    """设计单元进度：(计划, 已完成, 当前)。

    计划以 workorders.md 为准并按依赖排序；已完成 = 对应 `IMPLEMENT-<DS>.md`
    槽位产物落盘且交接四节合规；当前 = 最近一次 `brief coder --unit` 派出的未完成单元。
    """
    plan = ordered_units()
    done = [uid for uid in plan
            if not _slot_handoff_problems(expand_slot_id("IMPLEMENT-<DS>.md", uid))]
    cur = _last_unit_start(state)
    if cur and (cur not in plan or cur in done):
        cur = None
    return plan, done, cur


def _slot_text_problems(text: str, label: str, perspective: bool) -> list[str]:
    probs: list[str] = []
    if not text.strip():
        return [f"{label} 为空 — 写清内容与 `## 交接` 四节：{' / '.join(HANDOFF_SECTIONS)}"]
    if perspective:
        if not re.search(r"^#{2,3}\s+理解条目", text, re.M) or not re.search(
                r"^\|\s*P-\d+", text, re.M):
            probs.append(f"{label} 缺 `## 理解条目` 表（至少一行 `| P-xx | … |`）— "
                         "Spec Writer 要直接读三份条目归一，不能由主 Agent 转述")
        return probs
    if not re.search(rf"^#{{2,3}}\s+{re.escape(HANDOFF_HEADING)}\s*$", text, re.M):
        probs.append(f"{label} 缺少 `## {HANDOFF_HEADING}` 节 — 产物末尾固定写四节"
                     f"({' / '.join(HANDOFF_SECTIONS)})")
        return probs
    for sec in HANDOFF_SECTIONS:
        if not re.search(rf"^#{{2,3}}\s+{re.escape(sec)}", text, re.M):
            probs.append(f"{label} 的 `## {HANDOFF_HEADING}` 缺少『{sec}』节")
    return probs


def _slot_handoff_problems(slot_id: str) -> list[str]:
    """槽位产物是否带合规的交接体：`## 交接` 四节（视角槽位看 `## 理解条目`）。"""
    d = paths.slot_def(slot_id)
    if not d or not d.get("handoff"):
        return []
    p = paths.resolve(slot_id, run_root())
    label = paths.display(slot_id, run_root())
    if not p.exists():
        return [f"缺少槽位产物 {label} — 先产出资再交回"
                + ("（视角槽位必含 `## 理解条目` 表）" if slot_id.startswith("SPEC-perspective-") else
                   f"，产物末尾写 `## 交接` 四节：{' / '.join(HANDOFF_SECTIONS)}")]
    try:
        txt = p.read_text(encoding="utf-8", errors="ignore")
    except OSError as e:
        return [f"{label} 读取失败：{e}"]
    return _slot_text_problems(txt, label, slot_id.startswith("SPEC-perspective-"))


# ── IMPLEMENT 单元代码审查：IMPLEMENT-<DS>.md 的 `## 代码审查` 节 ──────
# 代码质量本身脚本判不了；脚本只判「这一层真的发生过、发现没有被无声放过」：
# 独立性声明 → 发现表（或无实质发现 + 理由）→ 每条 Q 有处置 → 复核通过。
# 审查者是单元出口的独立上下文（`brief code-reviewer --unit DS-xx`），只读代码、
# 不看契约；预算 1 审 + 1 修 + 只复核原发现，新发现落未决、不进循环。
CODE_REVIEW_HEADING = "代码审查"
CR_DISCOVER_HEADINGS = ("发现", "审查发现")
CR_DISPOSE_HEADINGS = ("处置", "处理")
CR_QID_RE = re.compile(r"Q-\d+")
CR_FILE_LINE_RE = re.compile(r"[\w./\\\-]*\w:\d+")
CR_LEVELS = ("P0", "P1", "P2")
CR_ACTIONS = ("已修", "已改", "不修", "关掉")
CR_ACTIONS_EN = ("fixed", "closed", "waived", "wontfix", "won't fix")
CR_BLANK = {"", "-", "—", "–", "无", "none", "n/a", "na", "tbd", "todo", "…", "..."}


def _unit_slot_id(unit: str) -> str:
    return expand_slot_id(paths.UNIT_SLOT_ID, unit)


def _cr_section(text: str) -> str | None:
    """取 `## 代码审查` 节正文（到下一个二级标题或文末）；没有返回 None。"""
    m = re.search(rf"^##\s+{CODE_REVIEW_HEADING}\s*$", text, re.M)
    if not m:
        return None
    rest = text[m.end():]
    nxt = re.search(r"^##\s+", rest, re.M)
    return rest[: nxt.start()] if nxt else rest


def _cr_subsection(sec: str, aliases: tuple[str, ...]) -> str | None:
    """代码审查节里的三级小节（`### 发现` / `### 处置`）；缺标题返回 None。"""
    out: list[str] = []
    found = keep = False
    for ln in sec.splitlines():
        m = re.match(r"^#{3,4}\s+(.+?)\s*$", ln)
        if m:
            keep = any(m.group(1).startswith(a) for a in aliases)
            if keep:
                found = True
            continue
        if keep:
            out.append(ln)
    return "\n".join(out) if found else None


def _cr_rows(body: str) -> list[list[str]]:
    rows: list[list[str]] = []
    for ln in body.splitlines():
        s = ln.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if cells and all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        rows.append(cells)
    return rows


def _cr_text_ok(s: str, min_chars: int = 6) -> bool:
    core = re.sub(r"[\s`*_]", "", s or "").lower()
    return core not in CR_BLANK and len(core) >= min_chars


def _cr_action_ok(action: str) -> bool:
    a = (action or "").strip().strip("`")
    return a.startswith(CR_ACTIONS) or a.lower().startswith(CR_ACTIONS_EN)


def _cr_findings(sec: str) -> tuple[str | None, list[list[str]], bool, str]:
    """`### 发现` → (小节正文, Q-xx 行, 是否声明无发现, 无发现理由)。"""
    body = _cr_subsection(sec, CR_DISCOVER_HEADINGS)
    rows: list[list[str]] = []
    if body:
        rows = [r for r in _cr_rows(body) if r and CR_QID_RE.fullmatch(r[0].strip("`"))]
    declared, reason = False, ""
    for ln in (body or "").splitlines():
        s = ln.strip()
        if s.startswith(("-", "*")) and "无实质发现" in s:
            declared = True
            parts = re.split(r"无实质发现\s*[—–\-:：]?", s, maxsplit=1)
            reason = parts[1].strip() if len(parts) > 1 else ""
            break
    return body, rows, declared, reason


def _cr_dispositions(sec: str) -> dict[str, tuple[str, str]]:
    body = _cr_subsection(sec, CR_DISPOSE_HEADINGS) or ""
    out: dict[str, tuple[str, str]] = {}
    for cells in _cr_rows(body):
        key = cells[0].strip("`").strip() if cells else ""
        if not CR_QID_RE.fullmatch(key):
            continue
        out[key] = (cells[1].strip() if len(cells) > 1 else "",
                    cells[2].strip() if len(cells) > 2 else "")
    return out


def _cr_recheck(sec: str) -> str:
    m = re.search(r"^-\s*复核\s*[：:]\s*(.+)$", sec, re.M)
    return m.group(1).strip() if m else ""


def code_review_phase(unit: str) -> str:
    """单元代码审查进度：missing（无审查节）/ fix（待处置或发现待修）/
    recheck（处置齐、待复核）/ closed（无发现 或 复核通过）。"""
    p = paths.resolve(_unit_slot_id(unit), run_root())
    if not p.exists():
        return "missing"
    sec = _cr_section(p.read_text(encoding="utf-8", errors="ignore"))
    if sec is None:
        return "missing"
    body, rows, declared_none, reason = _cr_findings(sec)
    if body is None:
        return "fix"
    if not rows:
        return "closed" if (declared_none and _cr_text_ok(reason)) else "fix"
    disp = _cr_dispositions(sec)
    for r in rows:
        got = disp.get(r[0].strip("`"))
        if not got or not _cr_action_ok(got[0]) or not _cr_text_ok(got[1]):
            return "fix"
    rc = _cr_recheck(sec)
    if rc and "未闭环" not in rc and "通过" in rc:
        return "closed"
    return "recheck"


def _cr_open_finding_lines(unit: str) -> list[str]:
    """待返修时打印给 Coder 的发现行（`## 代码审查` 里的 Q-xx 行）。"""
    p = paths.resolve(_unit_slot_id(unit), run_root())
    if not p.exists():
        return []
    sec = _cr_section(p.read_text(encoding="utf-8", errors="ignore")) or ""
    body, _, _, _ = _cr_findings(sec)
    out: list[str] = []
    for ln in (body or "").splitlines():
        s = ln.strip()
        if s.startswith("|") and CR_QID_RE.match(s.strip("|").strip().split("|")[0].strip("`").strip()):
            out.append(s)
    return out


def code_review_problems(slot_id: str) -> list[str]:
    """`gate coder_unit` 的结构核查：代码审查这一层有没有发生、发现有没有被接住。

    判不了代码质量本身——判的是：独立性声明、发现（表或无发现理由）、每条 Q 有处置
    （已修 / 不修：理由 / 关掉：理由；P0/P1 不许「不修」）、复核通过。
    """
    p = paths.resolve(slot_id, run_root())
    label = paths.display(slot_id, run_root())
    unit = paths.unit_id_of(slot_id) or "<DS>"
    if not p.exists():
        return []                       # 缺文件由 handoff 检查报
    text = p.read_text(encoding="utf-8", errors="ignore")
    sec = _cr_section(text)
    if sec is None:
        return [f"{label} 缺少 `## {CODE_REVIEW_HEADING}` 节 — 单元记录写完先派代码审查者"
                f"（loopctl.py brief code-reviewer --unit {unit}），发现处置并复核通过后才允许 gate"]
    probs: list[str] = []
    level, detail = lexicon.parse_independence(sec)
    if level in ("missing", "invalid"):
        probs.append(f"{label} 的 `## {CODE_REVIEW_HEADING}` 节：{detail}")
    body, rows, declared_none, reason = _cr_findings(sec)
    if body is None:
        probs.append(f"{label} 的 `## {CODE_REVIEW_HEADING}` 缺 `### 发现` 节 — 写 "
                     "`| Q-1 | 文件:行 | 级别 | 现象与依据 |` 表，无发现写 `- 无实质发现 — <理由>`")
        return probs
    if not rows:
        if declared_none:
            if not _cr_text_ok(reason):
                probs.append(f"{label} 写了「无实质发现」但没给理由 — 写出为什么这个 diff 没有质量问题")
            return probs
        probs.append(f"{label} 的 `### 发现` 既没有 Q-xx 表格行，也没有写 `- 无实质发现 — <理由>` — "
                     "空着不等于审过了")
        return probs
    seen: dict[str, str] = {}
    for cells in rows:
        qid = cells[0].strip("`")
        seen[qid] = cells[2].strip("`") if len(cells) > 2 else ""
        if len(cells) < 4:
            probs.append(f"{label} 的 {qid} 列不全 — 需要 `| ID | 位置 | 级别 | 现象与依据 |`")
            continue
        loc, lvl, why = cells[1], cells[2].strip("`"), cells[3]
        if not CR_FILE_LINE_RE.search(loc):
            probs.append(f"{qid} 必须落到 `文件:行`（当前：{loc or '空'}）— 落不到行的意见无法处置")
        if lvl not in CR_LEVELS:
            probs.append(f"{qid} 的级别「{lvl}」不合法 — 只能是 P0 / P1 / P2（P3 不单列）")
        if not _cr_text_ok(why):
            probs.append(f"{qid} 只有编号没有现象与依据 — 写清问题是什么、怎么看出来的")
    disp = _cr_dispositions(sec)
    for qid, lvl in seen.items():
        got = disp.get(qid)
        if not got:
            probs.append(f"{qid} 在 `### 处置` 里没有对应行 — 报了问题没人接，门禁不放行"
                         "（已修 / 不修：理由 / 关掉：理由）")
            continue
        action, basis = got
        if not _cr_action_ok(action):
            probs.append(f"{qid} 的处置「{action}」不成形 — 只认 已修 / 已改 / 不修：理由 / 关掉：理由")
        if lvl in ("P0", "P1") and action.strip(" `").startswith("不修"):
            probs.append(f"{qid} 是 {lvl} 却写「不修」— P0/P1 要么已修，要么「关掉」并说明原判为什么不成立")
        if not _cr_text_ok(basis):
            probs.append(f"{qid} 的处置没有依据 — 改在哪（文件:行），或为什么不修 / 为什么原判不成立")
    rc = _cr_recheck(sec)
    if not rc:
        probs.append(f"{label} 的代码审查还没复核 — 修完由代码审查者只复核原发现并写 "
                     "`- 复核：通过 — …`（1 审 + 1 修 + 1 复核，不再开新一批发现）")
    elif "未闭环" in rc or "通过" not in rc:
        probs.append(f"{label} 的代码审查复核未通过（{rc}）— 未闭环条目修完再复核")
    return probs


def check_handoffs(target: str, state: dict) -> list[str]:
    """阶段内所有 handoff=True 槽位的交接体检查（逐槽位，不再有 .trustee/handoff/）。"""
    reasons: list[str] = []
    for s in paths.slots_of_stage(target):
        if not s.get("handoff"):
            continue
        if s["block"] == "per_unit":
            for uid in workorder_units():
                reasons.extend(_slot_handoff_problems(expand_slot_id(s["id"], uid)))
        else:
            reasons.extend(_slot_handoff_problems(s["id"]))
    return reasons


# ── 执行策略（policy）：模式与交付验收选择 ──────────────────────────
def policy_of(state: dict | None) -> dict:
    st = state if isinstance(state, dict) else {}
    pol = st.get("policy")
    if not isinstance(pol, dict):
        pol = {}
    pol.setdefault("mode", DEFAULT_MODE)
    pol.setdefault("acceptance", DEFAULT_ACCEPTANCE_PLAN)
    st["policy"] = pol
    return pol


def chosen_mode(state: dict | None) -> str | None:
    pol = policy_of(state)
    m = pol.get("mode")
    return m if m in MODES else None


def current_mode(state: dict | None) -> str:
    return chosen_mode(state) or DEFAULT_MODE


def acceptance_plan(state: dict | None) -> str:
    v = policy_of(state).get("acceptance")
    return v if v in ACCEPTANCE_PLANS else DEFAULT_ACCEPTANCE_PLAN


MAX_ATTEMPTS = 3
# 「pass 被拦下」也计入同一套失败预算，否则三次上限在最常见的路径上是死的：
# next 指挥的是 `gate X pass --run-checks`，检查不过只会打一行 [DENY]，state 一个
# 字节都不动。AI 于是可以「改一点再试」无限循环——正是 skill 承诺禁止的自愈。
#
# 阈值比 MAX_ATTEMPTS 高：改代码→测试→再改是 TDD 的正常节奏，3 次远不够。
# 5 次还没过基本可以断定是原地打转，而不是在逼近答案。
MAX_DENY = 5
# 整轮止损：阶段间来回绕时，每次 rework 都会把目标阶段及下游的连败计数清零，于是每个阶段都
# 不超限、整体可以烧很久。这里再给一个「上次人介入后 AI 自驱回退」的总上限——
# 到顶不再自愈，停下来给未完成交付的真实失败面（卡在哪 / 哪条没过 / 已试什么）。
MAX_REWORKS = 6

# 「要不要问人」的判据不是「AI 有多不确定」，而是「改错了收不收得回来」。
# 可回滚的决策由 AI 定默认值继续跑，人只在窗口内反对时才介入——没人反对不等于
# 没人知道：决定留在 state 与人轨视图里，交付时一并列出。人不在也不该卡死。
VETO_WINDOW_H = 24

# ── 槽位：状态的唯一记账单位 ─────────────────────────────────────────
# state.json v4：
#   policy  {mode, acceptance, survey_base}
#   slots   {<槽位 id>: {result, at, note, sha, provenance, sections, repos, units}}
#   attempts / deny 仍按阶段计（预算是阶段的；阶段只是槽位分组）
# 当前阶段不存：由「第一个还有必过槽位未通过的阶段」派生（不变式 I3）。
# 产物一改，sha 与放行记录不符即视为该槽位未通过 → 阶段自然退回。
STAGES_PURE = tuple(paths.STAGES)          # CHARTER .. DONE


def split_unit_slot(slot_id: str) -> tuple[str, str | None]:
    if paths.is_unit_slot(slot_id):
        return paths.UNIT_SLOT_ID, paths.unit_id_of(slot_id)
    return slot_id, None


def slot_record(state: dict, slot_id: str) -> dict:
    """槽位记录；逐单元槽位（IMPLEMENT-DS-01.md）取 units[DS-01]。"""
    key, unit = split_unit_slot(slot_id)
    rec = (state.get("slots") or {}).get(key)
    if not isinstance(rec, dict):
        return {}
    return ((rec.get("units") or {}).get(unit) or {}) if unit else rec


def store_slot_record(state: dict, slot_id: str, rec: dict) -> None:
    key, unit = split_unit_slot(slot_id)
    slots = state.setdefault("slots", {})
    if unit:
        slots.setdefault(key, {}).setdefault("units", {})[unit] = rec
    else:
        cur = slots.get(key)
        if isinstance(cur, dict):
            cur.update(rec)
        else:
            slots[key] = dict(rec)


def _ledger_section_lines(text: str, part: str) -> list[list[str]]:
    """把共享账本里属于 part 的小节各自切成行块。

    小节之间的空行与下一节标题都不属于上一节：下游按约定追加 `## L3` / `## L4`
    时，前一节的哈希不应跟着变——否则「追加一节」会把已放行的上游判成被修改。
    """
    titles = paths.LEDGER_PARTS.get(part, ())
    chunks: list[list[str]] = []
    cur: list[str] | None = None
    for ln in text.splitlines():
        if ln.startswith("## "):
            if cur is not None:
                chunks.append(cur)
            head = ln[3:].strip()
            cur = [ln] if any(head.startswith(t) for t in titles) else None
            continue
        if cur is not None:
            cur.append(ln)
    if cur is not None:
        chunks.append(cur)
    return chunks


def ledger_section_present(text: str, part: str) -> bool:
    """账本里有没有属于 part 的小节标题（有标题但内容空也另算，由裁决器管）。"""
    return bool(_ledger_section_lines(text, part))


def ledger_section_sha(text: str, part: str) -> str:
    """共享账本按节取 sha：节组 → 归属阶段（RS=SPEC / DS+AC=DESIGN / EV=VERIFY）。

    每节只取标题与正文，剥掉节尾空行；节与节之间互不影响。
    """
    lines: list[str] = []
    for chunk in _ledger_section_lines(text, part):
        while chunk and not chunk[-1].strip():
            chunk = chunk[:-1]
        lines.extend(chunk)
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()[:16]


def slot_stale(state: dict, slot_id: str) -> str:
    """该槽位记过 pass 之后产物又被改过？返回失效原因，否则空串。"""
    rec = slot_record(state, slot_id)
    if not rec or rec.get("result") != "pass":
        return ""
    root = run_root()
    name = expand_slot_id(slot_id)
    d = paths.slot_def(slot_id) or {}
    if d.get("block") == "per_repo":
        for repo, r in (rec.get("repos") or {}).items():
            fp = (r or {}).get("path") or ""
            if not fp or not Path(fp).exists():
                return f"日志不存在: {fp or repo}"
            if r.get("sha") and fingerprint(Path(fp)) != r["sha"]:
                return f"日志在放行后被修改: {_rel_display(fp, root)}"
        return ""
    p = paths.resolve(name, root)
    shown = paths.display(name, root)
    if not p.exists():
        return f"产物已不存在: {shown}"
    if d.get("shared_ledger"):
        # 共享账本一份文件被三个阶段的写者按节追加：只能按「本节」判，
        # 拿整文件 sha 会把下游追加 L2/L3/L4 记成上游被改。
        secs = rec.get("sections") or {}
        if not secs:
            # 手工/夹具预置的旧式记录没有分节账：退回整文件指纹口径
            want = rec.get("sha") or ""
            if want and fingerprint(p) != want:
                return f"产物在放行后被修改: {shown}（放行时 {want}，现在 {fingerprint(p)}）"
            return ""
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return f"产物读取失败: {shown}"
        stage = paths.stage_for(slot_id) or ""
        for part in [k for k, v in LEDGER_STAGE_OF.items() if v == stage]:
            if not ledger_section_present(text, part):
                return f"账本 {shown} 缺少「{part}」节"
            if not secs.get(part):
                return f"账本 {shown} 的「{part}」节没有放行记录"
            if ledger_section_sha(text, part) != secs[part]:
                return f"账本 {shown} 的「{part}」节在放行后被修改"
        return ""
    want = rec.get("sha") or ""
    if want and fingerprint(p) != want:
        return f"产物在放行后被修改: {shown}（放行时 {want}，现在 {fingerprint(p)}）"
    return ""


def _slot_pass_changed(prev: dict, now: dict, d: dict) -> bool:
    """这次放行的槽位内容相对上次放行是否真的变了（决定要不要作废下游）。"""
    if (prev or {}).get("result") != "pass":
        return True
    if d.get("shared_ledger"):
        return (prev.get("sections") or {}) != (now.get("sections") or {})
    if d.get("block") == "per_repo":
        def shas(r: dict) -> dict:
            return {k: (v or {}).get("sha") for k, v in (r.get("repos") or {}).items()}
        return shas(prev) != shas(now)
    return (prev.get("sha") or "") != (now.get("sha") or "")


def _rel_display(path: str, root: Path) -> str:
    try:
        return str(Path(path).resolve().relative_to(root.resolve()))
    except ValueError:
        return path


def slot_ok(state: dict, slot_id: str) -> bool:
    rec = slot_record(state, slot_id)
    return bool(rec) and rec.get("result") == "pass" and not slot_stale(state, slot_id)


def stage_slot_instances(stage: str) -> list[str]:
    """该阶段必须通过的槽位实例：有真实裁决器的必过槽位（逐单元按 DS-xx 展开）。"""
    out: list[str] = []
    for d in paths.stage_gate_slots(stage):
        if d.get("block") == "per_unit":
            units = list(workorder_units())
            out.extend(expand_slot_id(d["id"], u) for u in units)
            if not units:                # 还没设计单元：算未完成（IMPLEMENT 不可跳过）
                out.append(d["id"])
        else:
            out.append(d["id"])
    return out


def pending_slots(state: dict, stage: str | None = None) -> list[str]:
    stages = [stage] if stage else list(STAGES_PURE[:-1])
    out: list[str] = []
    for st in stages:
        out.extend(s for s in stage_slot_instances(st) if not slot_ok(state, s))
    return out


def current_stage(state: dict) -> str:
    """当前阶段派生：BLOCKED（有待答升级）→ 第一个还有必过槽位未通过的阶段 → DONE。

    共享账本里属于某阶段的小节缺失/被改过，也算该阶段未完成——它本来就由该阶段
    的写者负责（RS=SPEC / DS+AC=DESIGN / EV=VERIFY）。
    """
    if state.get("escalation"):
        return "BLOCKED"
    for st in STAGES_PURE[:-1]:
        if pending_slots(state, st) or ledger_pending(state, st):
            return st
    return "DONE"


# 未通过槽位（fail / 过期的汇总）统一从记录读——单槽位查询用这个。
def slot_verdict(state: dict, slot_id: str) -> str:
    rec = slot_record(state, slot_id)
    if not rec:
        return "未记录"
    if rec.get("result") == "pass":
        return "失效" if slot_stale(state, slot_id) else "已通过"
    if rec.get("result") == "fail":
        return "未通过"
    return "未记录"


def gate_hint(slot_or_stage: str) -> str:
    """给出「记这次门禁」的确切命令：`gate <槽位|阶段> pass`（--run-checks 仅日志槽位）。"""
    log = ""
    d = paths.slot_def(slot_or_stage)
    if d and d.get("gate") == "log_provenance":
        log = " --run-checks"
    return f"loopctl.py gate {slot_or_stage} pass{log}"


VIEW_BANNER = "本页由 loopctl 在每次状态变更时重写"
DONE_HINT = ("交付完成；可选（policy）：让独立 subagent 按 references/VERIFY/acceptance-card.md 再做一次工作验收"
             f"（loopctl.py gate acceptance.md pass，或直接结束）")


def acceptance_text(state: dict) -> str:
    """交付验收一行话（DONE 后的可选步骤）：status / view / next 共用同一份措辞。"""
    acc = state.get("acceptance") or {}
    if not acc:
        if current_stage(state) == "DONE":
            return ("未做（可选：loopctl.py gate acceptance.md pass "
                    "或 loopctl.py accept --skip）")
        return "—（DONE 后可选）"
    if acc.get("result") == "skipped":
        return f"已跳过 — {acc.get('note', '')}"
    line = f"{acc.get('conclusion') or acc.get('result')}（{acc.get('artifact', '')} @{acc.get('sha', '')}）"
    stale = acceptance_stale(state)
    if stale:
        line += f" — 失效：{stale}"
    return line


def acceptance_stale(state: dict) -> str:
    """验收记录登记之后又被改过/不在磁盘上了？返回失效原因，否则空串。"""
    acc = state.get("acceptance") or {}
    if not acc or acc.get("result") in (None, "skipped"):
        return ""
    art = acc.get("artifact") or ""
    if not art:
        return ""
    p = Path(art) if Path(art).is_absolute() else run_root() / art
    if not p.exists():
        return f"验收记录 {art} 已不存在"
    try:
        cur = fingerprint(p)
    except OSError:
        return ""
    if acc.get("sha") and acc.get("sha") != cur:
        return f"验收记录 {art} 在登记后被改过（sha 变化）"
    return ""


def run_root() -> Path:
    """这次运行的项目根：state.json 所在目录的上一级。

    不能用 Path.cwd()：`kickoff --root` 可以在别处启动，那时 cwd 不是项目根。
    视图跟着状态走，才不会写到另一个目录里去。
    """
    return STATE_FILE.parent.parent


READER_LABEL = {"human": "人", "machine": "机器", "ai": "AI"}


def existing_artifacts() -> list[str]:
    """说明书：目录里有什么、谁该读、这份到底在讲什么。

    用户打开 `.trustee/` 看到一组文件，真正要回答的只有三句：「这份谁看」「它在
    哪个阶段」「不要行不行」。所以用一张表答完，**不另开一份附录**——两份清单迟早走散，
    而走散之后要维护的就是两份都不是真的。

    还没产出的槽位照样占两格（「现在」空着、说明照写），理由是这张表本身就是回答
    「后面还会多出什么」的地方：不提前摆出来，每多一份文件都是一次意外。占位还让
    表保持稳定——落盘只是把空格填上，读的人不用回头重读一遍。
    """
    root = run_root()
    lines = [
        "| 谁读 | 阶段 | 槽位 | 落点 | 现在 | 这份在讲什么 |",
        "|---|---|---|---|---|---|",
        f"| 人 | 全阶段 | `{paths.HUMAN_DOC}` | `{paths.TRUSTEE_DIR}/{paths.HUMAN_DOC}` | 有 "
        "| 就是你正在读的这一页：现在在哪、在等你什么。它是 `state.json` 的视图，删掉会自动重建 |",
        f"| 机器 | 全阶段 | `{paths.STATE_NAME}` | `{paths.TRUSTEE_DIR}/{paths.STATE_NAME}` | 有 "
        "| loop 的唯一状态源。只有 `loopctl.py` 能改，手改会被链校验发现 |",
        f"| 人 | 全阶段 | `{paths.FEEDBACK_NAME}` | `{paths.TRUSTEE_DIR}/{paths.FEEDBACK_NAME}` "
        f"| {'有' if paths.resolve(paths.FEEDBACK_NAME, root).exists() else '—'} "
        f"| {paths.purpose_for(paths.FEEDBACK_NAME)} |",
    ]
    for r in paths.artifact_rows(root=root):
        if r["name"] == paths.HUMAN_DOC:
            continue
        has = "有" if paths.resolve(r["name"], root).exists() else "—"
        lines.append(
            f"| {READER_LABEL.get(r['reader'], r['reader'])} | {r['stage']} | `{r['name']}` "
            f"| `{r['where']}{r['name']}` | {has} "
            f"| {paths.purpose_for(r['name']) or '—'} |")
    return lines


def rules_block(state: dict) -> list[str]:
    """人当场定下的规范，在「现在在哪」下面列出来。

    它属于「现在在哪」而不是第四节的目录说明：这些条目决定下一步怎么落笔，
    排在阶段信息后面才读得到。没有就整块不出现，不留「暂无」。
    """
    rules = state.get("rules") or []
    if not rules:
        return []
    return [
        "",
        f"**已定 {len(rules)} 条规矩**（落笔前让开，不必再问）：",
        "",
        *[f"- `{s}` {x}" for s, x in (rule_view(r) for r in rules)],
        "",
    ]


def _legal_paths(root: Path) -> set[str]:
    """本轮允许出现在 `.trustee/` 里的相对路径。

    合法路径集合由槽位表算出（`paths.target()` 现算）：布局再变也不用改这里。
    """
    base = root / paths.TRUSTEE_DIR
    legal: set[str] = {paths.STATE_NAME, paths.HUMAN_DOC, paths.FEEDBACK_NAME}
    for d in paths.SLOTS:
        ids = [d["id"]]
        if d.get("block") == "per_unit":
            ids = [expand_slot_id(d["id"], u) for u in workorder_units()] or [d["id"]]
        for sid in ids:
            rel = paths.target(sid, root).relative_to(base).as_posix()
            legal.add(rel)
            legal.add(rel + ".meta.json")      # runtests 写的来源戳 sidecar
    return legal


def _legal_evidence_prefixes(root: Path) -> tuple[str, ...]:
    """账本原始输出的合法落点前缀：各阶段目录下的 `evidence/`。"""
    base = root / paths.TRUSTEE_DIR
    out = {"evidence/"}
    for stage in paths.STAGES:
        out.add(f"{stage}/evidence/")
    return tuple(sorted(out))


# 只在特定条件下才产出的工件：没有就不建，`next` 不把它说成「缺」。
OPTIONAL_READS = frozenset({"constraints.md", "requirements-checklist.md"})
# runtests.py 落盘的日志及其来源戳：早于所属槽位门禁生成是正常顺序（验证者写证据时要引用）
STAMPED_LOG_RE = re.compile(
    r"(?:^|/)(?:build|lint|current_tests|baseline_tests)(?:\.[^/]+)?\.txt(?:\.meta\.json)?$")


def stray_files(root: Path | None = None) -> list[str]:
    """`.trustee/` 里不属于本轮的文件。

    以前这里没有答案，于是 agent 会自己发明一个 `_previous_run_v2/` 把上一轮的
    工件挪进去——十二个文件就这么混进了运行目录，人打开 `.trustee/` 看到三十份，
    分不清哪些是这一轮的。归档不是罪，"归档了但没人知道它不是本轮"才是。

    所以现在给了一个**固定归档位** `archive/<label>/`：它不是散落文件，是唯一
    合法的"上一轮存放处"。剩下的乱放才会被点名。

    判定只看结构，不看内容：不在 `_legal_paths()` 里、也不在 `archive/` 下的，
    就是散落文件。
    """
    base = (root or run_root()) / paths.TRUSTEE_DIR
    if not base.is_dir():
        return []
    legal = _legal_paths(root or run_root())
    ev_prefixes = _legal_evidence_prefixes(root or run_root())
    out: list[str] = []
    for p in sorted(base.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(base).as_posix()
        if rel.split("/")[0] == paths.ARCHIVE_DIR:
            continue
        if rel.split("/")[0] == SNAP_DIRNAME:
            continue                      # 非 git 项目基线快照：机器缓存不是工件
        if rel.startswith(ev_prefixes):
            continue                      # 账本检索原始输出（evidence/ 子目录）
        if STAMPED_LOG_RE.search(rel):
            continue                      # 带来源戳的运行日志：验证者要先用，产物随后才裁决
        if rel in legal:
            continue
        out.append(rel)
    return out


def stray_block() -> list[str]:
    """视图里的「不是本轮的文件」。空的时候整块不出现，不留一句"暂无"。"""
    strays = stray_files()
    if not strays:
        return []
    head = strays[:8]
    more = len(strays) - len(head)
    return [
        "",
        "### 不是本轮的文件",
        "",
        f"> 下面这些不参与任何门禁（上一轮的整套产物、临时备份、手放的笔记）。"
        f"统一收进 `{paths.TRUSTEE_DIR}/{paths.ARCHIVE_DIR}/`——"
        "同一个文件名出现两份时，改错版本会让整轮返工。",
        "",
        *[f"- `{s}`" for s in head],
        *([f"- …另有 {more} 个"] if more > 0 else []),
        "",
        "```",
        "python3 scripts/control/loopctl.py archive <上面某个路径>",
        "```",
    ]


def rule_view(r: dict) -> tuple[str, str]:
    """一条已沉淀规矩的 (scope, text)。

    两种来源字段不同：`loopctl rule` 写 scope/text；`loopctl answer --rule` 写
    question/choice/rule（当时没有 scope）。渲染必须两边都认——只认 text 时，
    人工回答沉淀的规矩在 next / 视图里显示成空串（`· [general] `）。
    """
    scope = (r.get("scope") or "general").strip() or "general"
    text = (r.get("text") or r.get("rule") or r.get("choice") or "").strip()
    return scope, text


def render_view(state: dict) -> str:
    """把状态渲染成人看的一页。

    1.3.0 之前这一页只在 kickoff 那一刻写一次，之后永远停在第一天：里面写着
    「累计 3 次失败升级」这种早已改掉的规则，而它恰好是文档承诺「用户只需要看」
    的唯一文件。快照会撒谎，视图不会——所以这里没有一行是手写的进度，全部从
    state 现算；门禁名从 paths.GATE_OF 来，阈值从本模块常量来。
    """
    cur = current_stage(state)
    a = state.get("attempts", {}).get(cur, 0)
    d = state.get("deny", {}).get(cur, 0)
    active = cur not in ("BLOCKED", "DONE")
    missing = pending_slots(state, cur) if active else []
    ledger_gap = ledger_pending(state, cur) if active else []
    passed = ([s for s in stage_slot_instances(cur) if slot_ok(state, s)]
              if active else [])
    if cur == "BLOCKED":
        esc0 = state.get("escalation") or {}
        nxt = ("整轮止损：按未完成交付收尾或人工接手（见下）"
               if (esc0.get("kind") == "budget")
               else "已升级：等人答 `loopctl.py answer <序号>`，别继续自愈")
    elif cur == "DONE":
        nxt = acceptance_text(state) if state.get("acceptance") else DONE_HINT
    elif not missing and not ledger_gap:
        nxt = f"`{gate_hint(cur)}`"
    elif not missing and ledger_gap:
        nxt = (f"共享账本 `traceability.md` 的「{'、'.join(ledger_gap)}」节待重记："
               f"`{gate_hint(cur)}`")
    elif passed:
        nxt = f"补齐未通过的槽位：`{gate_hint(cur)}`"
    else:
        # 「还没写」和「写了没裁决」是两件事：前者要它去写，后者只要补记一次门禁。
        gaps = [n for n in missing
                if not paths.resolve(expand_slot_id(n), run_root()).exists()]
        nxt = (f"先写 {'、'.join(gaps)}，然后 `{gate_hint(cur)}`" if gaps
               else f"`{gate_hint(cur)}`")
    arts = "、".join(passed) or "—"

    ind = independence_notes(state)
    mode = current_mode(state)
    plan = acceptance_plan(state)
    if ind:
        ind_text = "⚠ 未保证：" + "；".join(ind)
    elif mode == "single":
        ind_text = "单 agent 模式（用户指定）：独立性按降级处理"
    else:
        ind_text = "—（尚未产出，或均为独立声明）"
    rows = [
        f"| 阶段 | **{cur}**（{' → '.join(STAGES_PURE[:-1])}） |",
        f"| 执行模式 | {mode} — {MODE_LABEL[mode]} |",
        f"| 本阶段槽位 | 必过 {len(stage_slot_instances(cur)) if active else 0} 个，通过 {len(passed)} 个 |",
        f"| 连续未通过 | gate fail {a}/{MAX_ATTEMPTS} · 记 pass 被拦 {d}/{MAX_DENY} |",
        f"| 整轮回退 | {len(self_reworks(state))}/{MAX_REWORKS}（AI 自驱，上次人介入后） |",
        f"| 度量 | {metrics_line(state)} |",
        f"| 独立性 | {ind_text} |",
        f"| 交付验收 | {acceptance_text(state)}（启动选择：独立验收={plan}） |",
        f"| 已通过槽位 | {arts} |",
        f"| 下一步 | {nxt} |",
    ]

    # 可逆决策不打断人，但必须看得见：这一块就是「否决窗口」在人轨上的入口。
    pend = open_pendings(state)
    if pend:
        pend_block = [
            "## 一·五、在等你否决的默认值（不阻塞）",
            "",
            "| ID | 问题 | 当前默认 | 否决截止 |",
            "|---|---|---|---|",
        ]
        for p in pend:
            pend_block.append(
                f"| {p['id']} | {p['question']} | {_opt_text(p, p['default'])} | {p['deadline']} |")
        pend_block += [
            "",
            "超时自动采纳默认值。要改：`loopctl.py veto <ID> --choose <字母>` —— "
            "会回到提出它的那个阶段重做，该阶段及之后的门禁全部作废。",
            "",
        ]
    else:
        pend_block = []

    esc_cur = state.get("escalation") or {}
    if cur == "BLOCKED" and esc_cur.get("kind") == "budget":
        unf_block = ["## 一·六、未完成交付（整轮止损）", "", "```text",
                     *_unfinished_lines(state), "```", ""]
    else:
        unf_block = []

    charter = state.get("charter") or {}
    if charter:
        blocks = [
            "## 二、我读到了什么",
            "",
            "| 项 | 内容 |",
            "|---|---|",
            f"| 需求原文 | `{charter.get('source', '—')}`（{charter.get('chars', 0)} 字） |",
        ]
        for k, label in (("goal", "目标"), ("accept", "验收口径"), ("scope", "范围边界"),
                         ("known", "已知现状"), ("redline", "授权红线"), ("cmd", "命令约束")):
            blocks.append(f"| {label} | {charter.get(k) or '—'} |")
        blocks += [
            f"| 不做清单 | {charter.get('not_do', 0)} 条 |",
            f"| 约束 | {charter.get('constraints', 0)} 条 |",
            "",
            "理解有偏差现在纠正最便宜：改 `intake.md` 重跑 `kickoff.py --force`。",
        ]
    else:
        blocks = [
            "## 二、我读到了什么",
            "",
            "这次运行不是从 `kickoff.py` 起步的，没有「我理解对了吗」的确认表。",
            "需求原文见 `.trustee/CHARTER/raw.md`（若存在）；若它也不在，说明这次运行",
            "没有可追溯的需求来源——回到 kickoff 补一步，比在这里猜便宜。",
        ]

    text = "\n".join([
        f"# TRUSTEE — {state.get('feature', '')}",
        "",
        f"> {VIEW_BANNER}，**不要手改**：它是 `state.json` 的视图，删掉会自动重建。",
        "",
        "## 一、现在在哪",
        "",
        "| 项 | 值 |",
        "|---|---|",
        *rows,
        "",
        *pend_block,
        *unf_block,
        *rules_block(state),
        *blocks,
        "",
        "## 三、什么时候会打断你，什么时候只记一笔",
        "",
        "| 触发 | 你会看到 | 你要做的 |",
        "|---|---|---|",
        "| 不可逆取舍：迁移 / 对外契约 / 删数据 / 计费 / 法务口径 | 选项 A/B + 各自代价 + 推荐项 | 由人选择 |",
        "| 意图冲突：原文里有互相矛盾的表述 | 冲突片段 + 两种理解的后果 | 二选一或改写原文 |",
        f"| 同阶段连败（gate fail {MAX_ATTEMPTS} 次，或记 pass 被拦 {MAX_DENY} 次） | 失败条目 + 已试修复 + 根因假设 | 判断方向，避免其继续盲目尝试 |",
        "| 触及授权红线 | 具体操作 + 影响范围 | 授权或否决 |",
        "",
        "除此之外不来找你。**没有「请确认一下」这种无效确认**——需要确认的只有上面四类。",
        "",
        "**可回滚的取舍不进这张表**：AI 定默认值直接往下走，只留一次否决窗口（见上）。"
        "默认值不是暗箱——它记在 `state.json` 里，交付时逐条列给你，推翻一次回到那个阶段重做。",
        "",
        "## 四、目录里有什么，谁该读",
        "",
        "> **人只看本页**；**机器** = 脚本读它内容并据此拒绝；**AI** = 下一阶段落笔前先读。"
        "「阶段」列就是槽位所属阶段：按槽位表分组，找文件先看阶段。",
        "",
        *existing_artifacts(),
        "",
        "「现在」空着的那几行是还没产出的，不是漏了：轮到它的时候会自动填上，"
        "换行不会变，所以这一页可以一直开着看。",
        "",
        f"目录约定 `{paths.TRUSTEE_DIR}/<阶段>/<工件>`：先看阶段，再看槽位表；"
        "`references/ARTIFACT-MAP.md` 按读者与阶段列全 33 个槽位。",
        "",
        f"**本轮产物只写 `{paths.TRUSTEE_DIR}/`，没有第二处。** `AGENTS.md` 是**你自己**"
        "维护的文件：本 skill 只在 `install.sh --with-agents` 被显式要求时往它首尾写一段"
        "入口标记（`--uninstall` 原样撤销）——那是安装钩子，不是本轮产物。",
        "",
        f"命令契约分两级：`PROJECT` 在 `AGENTS.md` 的「命令契约」段（项目自己维护，"
        f"本 skill 只读不写），`RUN` 在 `{paths.display(paths.COMMANDS_NAME, run_root())}`"
        "（本次开发的取值）。读取逐槽位合并，`RUN` 优先。"
        "`RUN` 覆盖了 `PROJECT` 的槽位必须在 `commands.md` 的「与 PROJECT 的偏离」里登记，"
        "没登记的偏离 CHARTER 不放行。",
        *stray_block(),
        "",
    ])
    # 几块是可选拼进来的（有才出现），各自都带前导空行，拼完会出现连续三个换行。
    # 在这种「可选块拼接」的页面上逐处判断该不该加空行必然出错，统一收一次口：
    # 连续空行压成一个，结尾补一个换行。
    while "\n\n\n" in text:
        text = text.replace("\n\n\n", "\n\n")
    return text if text.endswith("\n") else text + "\n"


def write_view(state: dict) -> None:
    """视图写失败不该让门禁崩：state 已经落盘，这一页只是它的投影。"""
    try:
        (STATE_FILE.parent / "README.md").write_text(render_view(state), encoding="utf-8")
    except OSError as exc:  # noqa: BLE001
        print(f"[WARN] 人轨入口没写成：{exc}")


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


# ── 可逆决策：默认值 + 否决窗口 ────────────────────────────────────
# 记录形状（state["pendings"] 里的一项）：
#   {id, question, options, default, state, at, window_h, deadline, status, how,
#    resolved_at, chosen?, note?}
# status: open → adopted（超时或交付）/ confirmed（人提前确认）/ vetoed（人推翻）

def parse_window(text: str | None) -> float:
    """`--window 4h` / `30m` / `3d` / `0`。裸数字按小时。"""
    if not text:
        return VETO_WINDOW_H
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([hmd]?)\s*", text)
    if not m:
        raise ValueError(f"看不懂的窗口「{text}」；写 30m / 4h / 3d / 0")
    return float(m.group(1)) * {"": 1.0, "h": 1.0, "m": 1 / 60, "d": 24.0}[m.group(2)]


def _pending_by_id(state: dict, pid: str) -> dict | None:
    for p in state.get("pendings") or []:
        if p.get("id", "").upper() == (pid or "").upper():
            return p
    return None


def _opt_of(pending: dict, label: str) -> dict | None:
    for o in pending.get("options") or []:
        if o.get("label", "").upper() == (label or "").upper():
            return o
    return None


def _opt_text(pending: dict, label: str) -> str:
    o = _opt_of(pending, label)
    return f"{label}. {o['text']}" if o else label


def open_pendings(state: dict) -> list[dict]:
    return [p for p in (state.get("pendings") or []) if p.get("status") == "open"]


def _next_pending_id(state: dict) -> str:
    nums = [int(p["id"][2:]) for p in state.get("pendings") or []
            if re.fullmatch(r"Q-\d+", p.get("id", ""))]
    return f"Q-{max(nums) + 1 if nums else 1:02d}"


def resolve_expired(state: dict) -> list[dict]:
    """窗口过了就采纳默认值。这是「超时自动通过」的判定点——不做后台任务，
    任何一个子命令进来时结算，所以进程退出、换会话、隔天继续都不会留下死等。"""
    out = []
    for p in open_pendings(state):
        try:
            due = datetime.fromisoformat(p["deadline"])
        except (KeyError, ValueError):
            continue
        if datetime.now().astimezone() >= due:
            p["status"], p["how"] = "adopted", "timeout"
            p["resolved_at"] = now()
            log(state, "veto-expired", id=p["id"], adopted=p["default"])
            out.append(p)
    return out


def sweep(state: dict) -> list[dict]:
    done = resolve_expired(state)
    for p in done:
        print(f"[EXPIRED] {p['id']} 的否决窗口已过 → 按默认「{_opt_text(p, p['default'])}」继续；"
              f"要改: loopctl.py veto {p['id']} --choose <字母>")
    return done


def load_loop() -> dict:
    """状态机子命令的统一入口：读完顺带结算过期的否决窗口。"""
    state = load()
    if sweep(state):
        save(state)
    return state


def load(verify: bool = True) -> dict:
    src = state_read_path()
    if not src.exists():
        sys.exit("[ERROR] 未找到 .trustee/state.json（旧代布局的 .ai-workflow/state.json 也没有）\n"
                 "        — 有需求文档就跑 kickoff.py（推荐），没有文档才用 loopctl.py init <feature>")
    state = json.loads(src.read_text(encoding="utf-8"))
    if not verify:
        return state
    CHAIN_NOTES.clear()
    problems, _ = verify_chain(state)
    for note in CHAIN_NOTES:
        print(f"[NOTE] {note}")
    if problems:
        # 手改的 pass 一概不认：门禁结论必须以 loopctl 自己写下的记录为准。
        print("[ERROR] 状态文件与自身记录不一致 —— 它在 loopctl 之外被改过：")
        for p in problems:
            print(f"        {p}")
        print("        这正是『把 pass 写进 JSON 就能过闸门』的那条路，1.3.0 起封掉。")
        print("        确需重来：loopctl.py reset（历史会重写，但会留下 reset 事件）")
        sys.exit(1)
    return state


def save(state: dict) -> None:
    state["updated_at"] = now()
    seal(state)
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    prune_snapshots(state)
    # 人轨那一页跟着状态走。挂在 save 上而不是各个子命令里，是因为「忘了刷新」
    # 这种事只要留一个入口就会发生——此前的 README 就停在 kickoff 那一刻。
    write_view(state)


def log(state: dict, event: str, **extra) -> None:
    entry = {"at": now(), "event": event, "stage": current_stage(state), **extra}
    state.setdefault("history", []).append(entry)


# 共享账本按节归属阶段：哪一节归哪个阶段记 sha
LEDGER_STAGE_OF = {"RS": "SPEC", "DS+AC": "DESIGN", "EV": "VERIFY"}
# 共享账本小节待重记时，借道本阶段的哪个产物槽位触发阶段级裁决
LEDGER_REFRESH_SLOT = {"SPEC": "traceability.md", "DESIGN": "gwt.md", "VERIFY": "evidence.md"}


def ledger_gate_reasons(stage: str, state: dict) -> list[str]:
    """本阶段拥有的共享账本小节必须存在：缺节不能靠记一个空哈希放行。"""
    parts = [k for k, v in LEDGER_STAGE_OF.items() if v == stage]
    if not parts:
        return []
    p = paths.resolve("traceability.md", run_root())
    if not p.exists():
        return []                       # 缺文件由槽位自己的产物检查报
    try:
        text = p.read_text(encoding="utf-8", errors="ignore")
    except OSError as ex:
        return [f"traceability.md 读取失败: {ex}"]
    missing = [part for part in parts if not ledger_section_present(text, part)]
    if not missing:
        return []
    titles = "、".join(t for part in missing for t in paths.LEDGER_PARTS.get(part, ()))
    return [f"traceability.md 缺少本阶段的共享账本节: {'、'.join(missing)}"
            f"（应含小节: {titles}）— 先补齐内容再记 {stage} 门禁"]


def ledger_pending(state: dict, stage: str) -> list[str]:
    """共享账本里属于 stage 的小节：未记、缺失或与放行时不一致的节。

    逐节判而不是逐文件判：下游追加自己的节不碰上游节，就不会把上游阶段打回。
    """
    parts = [k for k, v in LEDGER_STAGE_OF.items() if v == stage]
    if not parts:
        return []
    p = paths.resolve("traceability.md", run_root())
    if not p.exists():
        return []                       # 文件本身不存在由 SPEC 槽位报缺产物
    try:
        text = p.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return list(parts)
    rec = (state.get("slots") or {}).get("traceability.md") or {}
    if rec.get("result") != "pass":
        return []                       # 账本还没放行：由 SPEC 槽位本身报待过
    secs = rec.get("sections") or {}
    if not secs:
        return []                       # 手工/夹具预置的旧式记录没有分节账，整文件指纹由 slot_stale 核
    out: list[str] = []
    for part in parts:
        if not ledger_section_present(text, part):
            out.append(part)
        elif not secs.get(part) or secs.get(part) != ledger_section_sha(text, part):
            out.append(part)
    return out


def record_ledger_sections(state: dict, stage: str) -> None:
    """阶段通过时给共享账本里属于该阶段的节记 sha（逐节独立记账）。"""
    parts = [k for k, v in LEDGER_STAGE_OF.items() if v == stage]
    if not parts:
        return
    p = paths.resolve("traceability.md", run_root())
    if not p.exists():
        return
    try:
        text = p.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return
    slots = state.setdefault("slots", {})
    rec = slots.get("traceability.md")
    if not isinstance(rec, dict):
        rec = slots["traceability.md"] = {}
    sections = rec.setdefault("sections", {})
    for part in parts:
        if not ledger_section_present(text, part):
            continue                    # 缺节不记空哈希；阶段门禁会先拦住
        sections[part] = ledger_section_sha(text, part)


def invalidate_from(state: dict, target: str) -> list[str]:
    """作废 target 阶段及其下游阶段的槽位放行，返回被作废的槽位/节列表。

    一次 pass 是对当时那一版上游的裁决；上游一改，下游每条 pass 都在替它没见过的
    版本背书。共享账本只作废 target 及其下游拥有那些节，保留上游各节。
    连败计数一并清零（旧上游上的失败不该算在新一轮头上）。
    """
    if target not in STAGES_PURE:
        return []
    start = STAGES_PURE.index(target)
    dropped: list[str] = []
    slots = state.get("slots") or {}
    for st in STAGES_PURE[start:]:
        for d in paths.slots_of_stage(st):
            sid = d["id"]
            rec = slots.get(sid)
            if not isinstance(rec, dict):
                continue
            if d.get("shared_ledger"):
                secs = rec.get("sections") or {}
                for part in list(secs):
                    if STAGES_PURE.index(LEDGER_STAGE_OF.get(part, "SPEC")) >= start:
                        secs.pop(part)
                        dropped.append(f"{sid}#{part}")
                if not rec.get("sections"):
                    slots.pop(sid, None)
                    dropped.append(sid)
                continue
            if d.get("block") == "per_unit":
                for u in list(rec.get("units") or {}):
                    dropped.append(expand_slot_id(sid, u))
                slots.pop(sid, None)
                continue
            slots.pop(sid, None)
            dropped.append(sid)
    for st in STAGES_PURE[start:]:
        state.setdefault("attempts", {})[st] = 0
        state.setdefault("deny", {}).pop(st, None)
    return dropped


def invalidate_slot(state: dict, slot_id: str) -> list[str]:
    """作废单个槽位及其下游阶段的放行（同阶段其它槽位保留）。"""
    d = paths.slot_def(slot_id) or {}
    stage = paths.stage_for(slot_id) or ""
    dropped: list[str] = []
    if not stage:
        return dropped
    slots = state.setdefault("slots", {})
    is_unit = paths.is_unit_slot(slot_id)
    key = paths.UNIT_SLOT_ID if is_unit else slot_id
    unit = paths.unit_id_of(slot_id) if is_unit else None
    rec = slots.get(key)
    if isinstance(rec, dict):
        if is_unit:
            if (rec.get("units") or {}).pop(unit, None) is not None:
                dropped.append(slot_id)
            if not rec.get("units"):
                slots.pop(key, None)
        elif d.get("shared_ledger"):
            for part in [k for k, v in LEDGER_STAGE_OF.items() if v == stage]:
                if (rec.get("sections") or {}).pop(part, None) is not None:
                    dropped.append(f"{key}#{part}")
            if not rec.get("sections"):
                slots.pop(key, None)
        else:
            slots.pop(key, None)
            dropped.append(slot_id)
    for st in STAGES_PURE[STAGES_PURE.index(stage) + 1:]:
        for sd in paths.slots_of_stage(st):
            if sd["id"] in slots:
                slots.pop(sd["id"], None)
                dropped.append(sd["id"])
    state.setdefault("attempts", {})[stage] = 0
    (state.get("deny") or {}).pop(stage, None)
    return dropped


def fingerprint(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_head(directory: Path | None = None) -> str:
    """给定目录（默认 cwd）的 HEAD。不是 git 仓库就返回空——git 是加速器，不是前提。"""
    try:
        p = subprocess.run(["git", "-C", str(directory or Path.cwd()), "rev-parse", "HEAD"],
                           capture_output=True, text=True)
    except Exception:
        return ""
    return p.stdout.strip() if p.returncode == 0 else ""


# ── 多仓工作区：交付仓由 SPEC 的链路分片派生，基线/日志按仓记 ───────────
def repos_now(root: Path | None = None) -> list[str]:
    """本轮交付仓（本轮改动链片的端仓）；单仓/无 spec 退回 ["."]。"""
    return paths.delivery_repos(root or Path.cwd())


def repo_bases(state: dict, field: str) -> dict[str, str]:
    """执行策略里的按仓基线 → {repo: sha}。"""
    v = policy_of(state).get(field)
    if isinstance(v, dict):
        return {paths.norm_repo(k): str(x) for k, x in v.items() if x}
    if isinstance(v, str) and v:
        return {".": v}
    return {}


def store_bases(state: dict, field: str, bases: dict[str, str]) -> None:
    """写回基线：单仓存字符串，多仓存 {repo: sha}。"""
    bases = {paths.norm_repo(k): v for k, v in bases.items() if v}
    policy_of(state)[field] = bases.get(".", "") if set(bases) <= {"."} else bases


LOG_SLOT_OF_FIELD = {"baseline_log": "baseline_tests.txt", "current_log": "current_tests.txt"}


def log_records(state: dict, field: str) -> dict[str, dict]:
    """日志槽位登记的按仓记录 → {repo: {path, sha}}。"""
    key = LOG_SLOT_OF_FIELD.get(field, field)
    rec = (state.get("slots") or {}).get(key) or {}
    repos = rec.get("repos") or {}
    return {paths.norm_repo(k): v for k, v in repos.items() if isinstance(v, dict)}


def store_log_records(state: dict, field: str, records: dict[str, dict]) -> None:
    records = {paths.norm_repo(k): v for k, v in records.items() if v}
    key = LOG_SLOT_OF_FIELD.get(field, field)
    slots = state.setdefault("slots", {})
    rec = slots.get(key)
    if not isinstance(rec, dict):
        rec = slots[key] = {}
    rec["repos"] = records


def log_meta_repo(log_path: str) -> str | None:
    """日志来源戳里登记了它属于哪个端仓吗；老日志/手写日志没有就是 None。"""
    try:
        meta = json.loads(Path(str(log_path) + META_SUFFIX).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    repo = meta.get("repo")
    return paths.norm_repo(repo) if isinstance(repo, str) and repo else None


def distribute_logs(raw_list: list[str], repos: list[str]) -> tuple[dict[str, str], str]:
    """把 --test-log（可重复，可写 `仓库=路径`）按端仓归位 → ({repo: path}, 错误)。"""
    items: list[tuple[str | None, str]] = []
    for raw in raw_list:
        repo, path = None, raw
        if "=" in raw:
            left, right = raw.split("=", 1)
            cand = paths.norm_repo(left)
            if left.strip() and right.strip() and (
                    cand in repos or (Path.cwd() / cand).is_dir()):
                repo, path = cand, right
        items.append((repo, path))
    out: dict[str, str] = {}
    for idx, (repo, path) in enumerate(items):
        p = Path(path)
        if not p.exists():
            p = paths.resolve(path)
        p_str = str(p) if p.exists() else str(Path(p).resolve())
        if repo is None:
            repo = log_meta_repo(p_str)
        if repo is None:
            if len(items) == 1 and len(repos) == 1:
                repo = repos[0]
            elif len(items) == len(repos):
                repo = repos[idx]
            else:
                return {}, (
                    f"日志 {path} 看不出属于哪个端仓 — 多仓时写 `<仓>=<路径>`，"
                    "或让它由 runtests 生成（来源戳里带 repo）")
        if repo in out:
            return {}, f"端仓 {repo} 给了多份 --test-log"
        out[repo] = p_str
    return out, ""


def merge_provenance(per: dict[str, dict]) -> dict:
    """单仓保持平铺（老状态格式）；多仓收进 repos，并在顶层汇总 verified。"""
    per = {paths.norm_repo(k): v for k, v in per.items() if v}
    if len(per) == 1:
        return next(iter(per.values()))
    out = {"verified": all(bool(v.get("verified")) for v in per.values()), "repos": per}
    if not out["verified"]:
        out["source"] = next((v.get("source", "") for v in per.values()
                              if not v.get("verified")), "")
    return out


# 客户端 / 技能自己的家目录。它们出现在项目里只有一种原因：有人把 skill 装在了
# 项目内（`install.sh --project`）。里面是几千个别人维护的文件，与本轮需求无关，
# 既不该被算成改动，也不该被要求写进设计声明。
AGENT_HOME_DIRS = {".workbuddy", ".claude", ".codex", ".cursor", ".agents"}

# ── 版本管理无关的基线：git 是加速器，快照是保底 ───────────────────────
# 使用者用什么版本管理工具（git / hg / jj / svn）或什么都不用，都不该成为
# 跑流程的前提。改动清单、基线标识、回看「当时那一版」这三件事统一成
# 「基线标识」：git 仓里是 commit sha；其他项目是 `snap-<12位>` 文件快照
# （清单 + 文本副本，存 `.trustee/.snapshots/`）。git 专属能力（暂存区检查、
# 已推送历史改写检测、历史热点/同期改动）只在 git 仓里生效，其余自动跳过。
SNAP_PREFIX = "snap-"
SNAP_DIRNAME = ".snapshots"
# 快照只复制回译核验会扫的文件后缀（与 verify_evidence.EXTS 同一口径）。
SNAP_TEXT_EXTS = {".swift", ".m", ".h", ".mm", ".py", ".ts", ".tsx", ".js", ".jsx",
                  ".java", ".kt", ".rb", ".go", ".rs", ".md", ".mdx", ".rst", ".json",
                  ".yml", ".yaml", ".toml", ".sh", ".sql"}
# 不参与快照与改动比对的目录：VCS 元数据、缓存、构建产物、依赖目录。
VCS_SKIP_DIRS = {".git", ".hg", ".svn", "__pycache__", "node_modules", ".venv", "venv",
                 ".mypy_cache", ".pytest_cache", ".tox", "dist", "build", ".build",
                 "DerivedData", ".next", ".nuxt", ".cache", ".gradle", "Pods", "target"}


_ROOT_ARTIFACT_NAMES = set(paths.STAGE_OF) | {paths.FEEDBACK_NAME}


def _walk_files(directory: Path) -> list[str]:
    """目录下普通文件的相对路径（跳过 VCS 元数据、缓存/构建/依赖目录、`.trustee/`
    与技能自己的家目录）。快照、改动比对、非 git 搜索共用这一份口径。"""
    d = Path(directory)
    out: list[str] = []
    for cur, dirs, files in os.walk(d):
        rel = Path(cur).relative_to(d)
        parts = rel.parts
        dirs[:] = sorted(
            x for x in dirs if x not in VCS_SKIP_DIRS
            and not (not parts and (x == paths.TRUSTEE_DIR or x in AGENT_HOME_DIRS))
        )
        for name in sorted(files):
            if name in (".git", ".hg", ".DS_Store"):
                continue
            if not parts:
                # 老布局（v1）的工件直接落在项目根：它们不是"本轮改动"，与 `.trustee/`
                # 下的工件同口径排除（否则 `changed.txt` / 测试日志会被算成源码改动）。
                base_name = name[:-len(".meta.json")] if name.endswith(".meta.json") else name
                if base_name in _ROOT_ARTIFACT_NAMES:
                    continue
            p = Path(cur) / name
            if p.is_symlink() or not p.is_file():
                continue
            out.append((rel / name).as_posix())
    return out


# 文件内容的 sha256 缓存（按 resolved path 记 size/mtime_ns）：非 git 项目的
# 改动比对一次会走多遍（出口 changed_files_all、审查输入、快照），大仓里每遍
# 全量 sha256 会把一次门禁拖到几秒；stat 没变的文件直接复用摘要。
# 进程内缓存——一次 loopctl 调用里源码不会变；stat 变化（size/mtime_ns）即失效，
# 同进程的测试夹具改完文件也不会读到旧值。
_HASH_CACHE: dict[str, tuple[int, int, str]] = {}
_MANIFEST_CACHE: dict[str, tuple[tuple[tuple[str, int, int], ...], dict[str, str]]] = {}
_TEXT_CACHE: dict[str, tuple[int, int, str]] = {}
_TEXT_CACHE_MAX = 2 * 1024 * 1024      # 超过 2MB 的文本不进内存缓存，避免大文件撑爆


def _file_stat(path: Path) -> tuple[int, int] | None:
    try:
        st = path.stat()
    except OSError:
        return None
    return st.st_size, st.st_mtime_ns


def _read_text_cached(path: Path) -> str | None:
    """读文本（utf-8，坏字节忽略），按 (size, mtime_ns) 缓存。返回 None 表示不可读。"""
    st = _file_stat(path)
    if st is None:
        return None
    key = os.path.abspath(str(path))
    hit = _TEXT_CACHE.get(key)
    if hit and hit[0] == st[0] and hit[1] == st[1]:
        return hit[2]
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    if st[0] <= _TEXT_CACHE_MAX:
        _TEXT_CACHE[key] = (st[0], st[1], text)
    return text


def vcs_manifest(directory: Path) -> dict[str, str]:
    """目录下普通文件 → sha256 清单（改动比对的分母）。

    目录内容未变（逐文件 size/mtime_ns 相同）直接复用上次结果；变了的文件只重算
    它自己。非 git 项目每轮出口要反复拿这份清单，大仓不再每次全量重算。
    """
    d = Path(directory)
    stats: list[tuple[str, int, int]] = []
    for rel in _walk_files(d):
        st = _file_stat(d / rel)
        if st is not None:
            stats.append((rel, st[0], st[1]))
    sig = tuple(stats)
    dkey = str(d.resolve())
    hit = _MANIFEST_CACHE.get(dkey)
    if hit and hit[0] == sig:
        return dict(hit[1])
    out: dict[str, str] = {}
    for rel, size, mtime in stats:
        fkey = dkey + "\0" + rel
        cached = _HASH_CACHE.get(fkey)
        if cached and cached[0] == size and cached[1] == mtime:
            out[rel] = cached[2]
            continue
        try:
            digest = sha256_file(d / rel)
        except OSError:
            continue
        _HASH_CACHE[fkey] = (size, mtime, digest)
        out[rel] = digest
    _MANIFEST_CACHE[dkey] = (sig, out)
    return dict(out)


def _snapshot_root_dir() -> Path:
    return run_root() / paths.TRUSTEE_DIR / SNAP_DIRNAME


def snapshot_manifest(base: str) -> dict[str, str] | None:
    if not str(base).startswith(SNAP_PREFIX):
        return None
    p = _snapshot_root_dir() / f"{base}.manifest.json"
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    files = data.get("files") if isinstance(data, dict) else None
    return files if isinstance(files, dict) else None


def snapshot_text(base: str, rel: str) -> str | None:
    if not str(base).startswith(SNAP_PREFIX):
        return None
    try:
        return (_snapshot_root_dir() / base / rel).read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None


def snapshot_ensure(repo: str, directory: Path | None = None,
                    root: Path | None = None) -> str:
    """给非 git 的交付仓拍一份基线快照，返回 `snap-<12位>` 标识（幂等）。

    清单用于改动清单（新增 / 修改 / 删除与 git diff 同口径）；文本副本让
    `verify_evidence --at <snap-id>` 能回到基线那一刻的源码。快照住
    `.trustee/.snapshots/`，不进改动清单、不算散落文件、不参与门禁工件表。
    """
    root = root or run_root()
    repo = paths.norm_repo(repo)
    d = directory or paths.repo_dir(root, repo)
    manifest = vcs_manifest(d)
    digest = hashlib.sha256(
        (repo + "\n" + json.dumps(manifest, ensure_ascii=False, sort_keys=True)).encode("utf-8")
    ).hexdigest()[:12]
    sid = SNAP_PREFIX + digest
    base = root / paths.TRUSTEE_DIR / SNAP_DIRNAME
    base.mkdir(parents=True, exist_ok=True)
    mf = base / f"{sid}.manifest.json"
    content = base / sid
    if not mf.exists():
        mf.write_text(json.dumps({"repo": repo, "files": manifest}, ensure_ascii=False,
                                 sort_keys=True), encoding="utf-8")
    if not content.is_dir():
        tmp = base / f".{sid}.tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True, exist_ok=True)
        made: set[str] = set()
        for rel in manifest:
            if Path(rel).suffix.lower() not in SNAP_TEXT_EXTS:
                continue
            try:
                dst = tmp / rel
                parent = os.path.dirname(rel)
                # 每个文件都 mkdir 是几千次多余系统调用（沙箱/网络盘上很贵）；只建新目录。
                if parent and parent not in made:
                    (tmp / parent).mkdir(parents=True, exist_ok=True)
                    made.add(parent)
                dst.write_bytes((d / rel).read_bytes())
            except OSError:
                continue
        try:
            tmp.rename(content)
        except OSError:
            shutil.rmtree(tmp, ignore_errors=True)
    return sid


def _legacy_root_layout() -> bool:
    """老布局（v1）把工件直接放在项目根。这类项目不建快照，保持旧的「无基线」口径：
    根下的 `changed.txt` 等是手写夹具/历史产物，不能被快照比对改写成另一份。"""
    root = run_root()
    for name in ("spec.md", "reality-audit.md", "workorders.md"):
        p = paths.resolve(name, root)
        if p.exists() and p.parent == root:
            return True
    return False


def vcs_base(repo: str, directory: Path | None = None) -> str:
    """交付仓的基线标识：git 仓取 HEAD；其他项目取文件快照号。

    老布局（工件在项目根）不做快照：它沿用「清单不可用需声明」的旧口径。
    """
    if paths.norm_repo(repo) == "." and _legacy_root_layout():
        return ""
    d = directory or paths.repo_dir(Path.cwd(), repo)
    head = git_head(d)
    if head:
        return head
    return snapshot_ensure(repo, d)


def prune_snapshots(state: dict) -> None:
    """删掉不再被 state 引用的快照，只保留 survey_base / implement_base 指向的。"""
    keep: set[str] = set()
    for field in ("survey_base", "implement_base"):
        keep |= {v for v in repo_bases(state, field).values() if str(v).startswith(SNAP_PREFIX)}
    base = _snapshot_root_dir()
    if not base.is_dir():
        return
    for p in list(base.iterdir()):
        name = p.name
        sid = name[:-len(".manifest.json")] if name.endswith(".manifest.json") else name
        if sid.startswith(SNAP_PREFIX) and sid not in keep:
            try:
                if p.is_dir():
                    shutil.rmtree(p)
                else:
                    p.unlink()
            except OSError:
                pass


def _base_label(base: str) -> str:
    """基线标识的短标签：git sha 取 7 位，快照号保留全串以便肉眼区分。"""
    s = str(base)
    return s if s.startswith(SNAP_PREFIX) else s[:7]


def _is_git_repo(directory: Path) -> bool:
    try:
        p = subprocess.run(["git", "-C", str(directory), "rev-parse", "--show-toplevel"],
                           capture_output=True, text=True, timeout=10)
    except Exception:
        return False
    return p.returncode == 0


def changed_files(base: str, directory: Path | None = None, prefix: str = "") -> list[str]:
    """从 base 到现在改过的文件（含未跟踪/新增/删除），路径相对需求根。

    directory 是端仓目录（默认 cwd）；路径相对该目录，多仓时前面加 \"<repo>/\"
    前缀。基线有两种：git 仓里 base 是 commit sha（`git diff` + 未跟踪文件）；
    其他项目 base 是快照号（比对文件清单：新增 / 修改 / 删除都算）。
    """
    if not base:
        return []
    cwd = directory or Path.cwd()
    if str(base).startswith(SNAP_PREFIX):
        manifest = snapshot_manifest(base)
        if manifest is None:
            return []
        cur = vcs_manifest(cwd)
        return [prefix + rel for rel in sorted(set(manifest) | set(cur))
                if manifest.get(rel) != cur.get(rel)]
    try:
        top = subprocess.run(["git", "-C", str(cwd), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True)
        if top.returncode != 0:
            return []
        repo = Path(top.stdout.strip())
        diff = subprocess.run(["git", "-C", str(cwd), "diff", "--name-only", base, "--"],
                              capture_output=True, text=True)
        unt = subprocess.run(["git", "-C", str(cwd), "ls-files", "--others",
                              "--exclude-standard"], capture_output=True, text=True)
    except Exception:
        return []
    raw = [ln.strip() for ln in diff.stdout.splitlines() if ln.strip()]
    raw += [ln.strip() for ln in unt.stdout.splitlines() if ln.strip()]
    try:
        rel = cwd.resolve().relative_to(repo)
    except Exception:
        rel = Path(".")
    out = []
    for name in raw:
        try:
            p = Path(name).relative_to(rel).as_posix()
        except Exception:
            continue                    # 不在本项目目录里，不算这一轮
        if p == paths.TRUSTEE_DIR or p.startswith(paths.TRUSTEE_DIR + "/"):
            continue                    # 门禁自己的产物不是"这一轮的改动"
        if p.split("/", 1)[0] in AGENT_HOME_DIRS:
            continue                    # 技能/客户端自己的家目录（install --project）
        out.append(prefix + p)
    return sorted(set(out))


def changed_files_all(bases: dict[str, str], root: Path | None = None) -> list[str]:
    """本轮所有交付仓的改动并集，路径以需求根为基准（带 <repo>/ 前缀）。"""
    root = root or Path.cwd()
    out: list[str] = []
    for r in sorted(bases):
        base = bases.get(r) or ""
        if not base:
            continue
        prefix = "" if r == "." else r.rstrip("/") + "/"
        out += changed_files(base, paths.repo_dir(root, r), prefix)
    return sorted(set(out))


def _group_by_repo(files: list[str], repos: list[str]) -> dict[str, list[str]]:
    """需求根相对路径 → {端仓: [仓内相对路径]}（与 repo 前缀精确对齐）。"""
    out: dict[str, list[str]] = {}
    for f in files:
        best = "."
        for r in repos:
            if r == ".":
                continue
            rr = r.rstrip("/")
            if f == rr or f.startswith(rr + "/"):
                if best == "." or len(rr) > len(best.rstrip("/")):
                    best = r
        rel = f if best == "." else f[len(best.rstrip("/")) + 1:]
        out.setdefault(best, []).append(rel)
    return out


def write_changed_list(state: dict, write: bool = True) -> None:
    """IMPLEMENT 出口把「这一轮到底改了哪些文件」算成一份带来源戳的清单。

    evidence 的「改动边界」是作者写的表，它只能证明"他说改了这些"。覆盖度的分母
    一旦由被审者提供，就恒等于 100%——所以这里另立一本账（git 仓用 `git diff`，
    非 git 项目用文件快照比对），两本对不上，差集就是夹带或谎报。
    """
    repos = repos_now()
    bases = repo_bases(state, "implement_base")
    if not any(bases.values()):
        bases = {r: vcs_base(r) for r in repos}
        bases = {r: v for r, v in bases.items() if v}
        if bases:
            store_bases(state, "implement_base", bases)
    files = changed_files_all(bases)
    if not bases:
        print("[WARN] 这一段没有可用基线（既不在 git 仓库里，也无法建立文件快照），"
              "改动清单没有生成 — 边界表无法对账（不是失败，但覆盖率只能靠自述）")
        return
    out = paths.resolve("changed.txt")
    first = next(iter(bases.values()), "")
    snap_based = [r for r, b in bases.items() if str(b).startswith(SNAP_PREFIX)]
    git_based = [r for r, b in bases.items() if not str(b).startswith(SNAP_PREFIX)]
    if snap_based and not git_based:
        method, cmd_text = "snapshot", "逐仓文件快照比对（新增 / 修改 / 删除）"
    elif snap_based and git_based:
        method, cmd_text = "mixed", "逐仓 git diff / 文件快照比对"
    else:
        method, cmd_text = "git", "逐仓 git diff --name-only <base> --（另含未跟踪文件）"
    content = "\n".join(files) + ("\n" if files else "")
    meta = {"cmd": cmd_text, "method": method,
            "exit": 0, "base": first, "bases": bases, "count": len(files),
            "log_sha": hashlib.sha256(content.encode("utf-8")).hexdigest(),
            "finished_at": now()}
    if write:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(content, encoding="utf-8")
        Path(str(out) + META_SUFFIX).write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[OK] 改动清单 {len(files)} 个文件 → {paths.display('changed.txt')}"
              f"（base {_base_label(first)}" + (f" 等 {len(bases)} 个仓" if len(bases) > 1 else "") + "）")
    else:
        print(f"[DRY-RUN] 改动清单（预检只算不落盘）：{len(files)} 个文件"
              f"（base {_base_label(first)}"
              + (f" 等 {len(bases)} 个仓" if len(bases) > 1 else "") + "）")
    for name in files[:5]:
        print(f"       {name}")
    if len(files) > 5:
        print(f"       … 另 {len(files) - 5} 个")
    print("       evidence 的「改动边界」要覆盖到这些文件；对不上的会在 VERIFY 被拒。")


# ── 设计声明 vs 实际改动：设计期的那本账也该对一次 ───────────────────
# 1.5.0 只在 VERIFY 对账，对的是 evidence 边界表——那时代码已经写完。设计说"这一片
# 只动 Tracker"，落地却顺带重构了 LegacyAdapter，等 VERIFY 才发现，返工成本已经发生。
# 这里把同一套对账提前到 IMPLEMENT 出口，比的是 workorders 的「新增/既有符号」两张表
# 里写下的文件，与 git 现算的改动清单。
#
# 为什么只比**源码**：测试、文档、工程文件本来就少不得，它们不在设计声明里是正常的。
# 把那些算进来，误报会多到让人直接加 --note 绕过——一个总被绕过的门禁等于没有。
TEST_PATH_RE = re.compile(
    r"(?:^|/)(?:tests?|specs?|__tests__)(?:/|$)|Tests?\.(?:swift|kt|java|cs)$|"
    r"(?:^|/)test_[^/]+\.py$|_test\.(?:go|py|rs|cc|cpp)$|\.(?:test|spec)\.[jt]sx?$", re.I)
DOC_PATH_RE = re.compile(r"\.(?:md|rst|txt)$", re.I)

# 符号探针只数源码：文档、配置与数据文件里的同名词不是调用点。rich 实测：
# `Status.__init__` 退到归属名 `Status`，命中 pyproject.toml 的
# "Development Status :: 5" 分类器，把 3 处构造调用报成「申报少 2 处」。
SYMBOL_NONSOURCE_RE = re.compile(
    r"\.(?:md|markdown|rst|txt|toml|ya?ml|json|json5|ini|cfg|conf|lock|xml|html?|"
    r"css|scss|sass|less|svg|png|jpe?g|gif|webp|ico|pdf|csv|tsv)$", re.I)


def _declared_repo_path(name: str, repos: list[str] | None = None) -> str:
    """workorders 里声明的文件路径 → 需求根相对路径（与 changed.txt 同口径）。

    统一口径是需求根相对（`server/src/a.py`），但设计时人常按端仓内路径写
    （`src/a.py`）——端仓各自独立时那是那里的真实路径。只有当该路径在**恰好
    一个**端仓里存在时才补上端仓前缀；两个仓都有同名文件时不猜，原样返回，
    让它按不一致报出来（猜错会把另一仓的改动算成「已声明」）。
    """
    if repos is None:
        repos = repos_now()
    repos = [r for r in repos if r != "."]
    if not repos:
        return name
    for r in repos:
        if name == r or name.startswith(r + "/"):
            return name
    hits = [r for r in repos if (paths.repo_dir(Path.cwd(), r) / name).exists()]
    if len(hits) == 1:
        return f"{hits[0]}/{name}"
    return name


def design_declared_files() -> set[str]:
    """workorders 两张符号表里声明的文件。读不出就返回空集（旧格式，降级处理）。"""
    try:
        wo = paths.resolve("workorders.md")
        if not wo.exists():
            return set()
        from check_units import declared_symbols
        rows = declared_symbols(wo.read_text(encoding="utf-8"))
    except Exception:
        return set()
    out: set[str] = set()
    repos = repos_now()
    for row in rows:
        name = (row.get("file") or "").strip().replace("\\", "/")
        while name.startswith("./"):
            name = name[2:]
        # 符号表里写 `path/to/x.py:456` 是正常写法（要指到具体定义处），但比对的对象
        # 是「文件」：带着行号去比，`declared` 里永远没有这个文件，于是同一次改动
        # 既报「改了没声明」又报「声明了没动」，两条都是假的。行号在这里没有意义。
        name = re.sub(r":\d+(?:-\d+)?$", "", name)
        if name:
            out.add(_declared_repo_path(name, repos))
    return out


def check_design_scope(state: dict) -> tuple[list[str], list[str]]:
    """返回 (必须拦下的问题, 只看一眼的提示)。判定单位是源码文件，方向两边都要看。"""
    bases = repo_bases(state, "implement_base")
    if not any(bases.values()):
        return [], []
    declared = design_declared_files()
    changed = changed_files_all(bases)
    if not declared:
        if changed:
            return [], ["workorders 没有声明任何文件（两张符号表都是「无」），"
                        "设计侧对账跳过 — 只有 evidence 边界表一本账"]
        return [], []
    src = [f for f in changed if _is_source(f)]
    smuggled = sorted(set(src) - declared)
    # 「声明了但没动」要拿**完整**改动清单去比：测试 / 文档 / 工程文件不在源码对账里，
    # 但它们真改了就不是闲置——只拿 src 去减，会让纯测试的设计单元每次都被误报。
    idle = sorted(declared - set(changed))
    reasons, notes = [], []
    if smuggled:
        shown = "、".join(smuggled[:6]) + ("…" if len(smuggled) > 6 else "")
        reasons.append(
            f"改了 {len(smuggled)} 个设计没声明的源码文件：{shown} — "
            "要么回 workorders 补一条『既有符号』（动作 + 调用方数 + 为什么改），"
            "要么把这部分从本轮剔出去。设计漏判到代码写完才发现，比现在补一行贵得多")
    if idle:
        shown = "、".join(idle[:6]) + ("…" if len(idle) > 6 else "")
        notes.append(f"设计声明了但本轮没动：{shown} — 计划变了就改设计，别只改代码")
    return reasons, notes


# ── 提交阶段：暂存区才是「即将成为历史」的那一份 ─────────────────────
# diff 只证明工作区改过什么；git add 之后、commit 之前的那一刻，才决定哪些行
# 会进入历史。现场是五轮纠正才把 .trustee/、runs/、.gitignore 和非需求文件从
# 提交里摘出去——因为设计声明的对账只看源码，这些文件正好从那条缝里漏过去。
#
# 判据只有一条，但它对每类文件都成立：**暂存内容必须已经申报过**。
#   · .trustee/ 产物被 add：它是本轮产物，不是代码；被 .gitignore 命中还 add，
#     说明是 -f 强加的——没有哪种理由需要这么做，直接拒；
#   · 无关文件被带进来：申报一行就够（写进改动边界或 rule），不申报就是夹带；
#   · 同一个文件的非需求片段：机器判不了，归 review 的 diff 逐行看。
def workorders_scope_files() -> set[str]:
    """workorders 声明过的全部文件：两张符号表的「文件」列 + 改动边界点到的路径。

    不合并成一份清单就会漏：符号表记的是"新增/改动的符号在哪个文件"，改动边界记的
    是"这一片允许碰哪些模块"。提交时两类都算申报过。
    """
    out = design_declared_files()
    try:
        wo = paths.resolve("workorders.md")
        if wo.exists():
            text = wo.read_text(encoding="utf-8")
        else:
            text = ""
    except Exception:
        text = ""
    if not text:
        return out
    # 改动边界 / 测试分层：每个 DS 各有一节，要全部扫。只用 re.search 取第一处
    # 会漏掉 DS-02 之后的改动边界与测试文件（rich 实测：docs/source/markdown.rst
    # 与 tests/test_markdown.py 都被判成「没申报」）；模板明确把测试文件写在
    # 「测试分层」里，那一节同样算申报。
    repos = repos_now()
    for m in re.finditer(
        r"(?ms)^#{2,4}\s*(?:改动边界|测试分层).*?(?=^#{2,4}\s|\Z)", text
    ):
        for line in m.group(0).splitlines():
            for tok in re.findall(r"[A-Za-z0-9_./-]+\.[A-Za-z0-9]{1,6}\b", line):
                out.add(_declared_repo_path(tok.lstrip("./"), repos))
    return out


def _repo_for_path(path: str) -> tuple[str, str]:
    """需求根相对路径 → (端仓, 仓内相对路径)；不属于任何非根仓就归 "."。"""
    p = path.replace("\\", "/")
    best = "."
    for r in repos_now():
        if r == ".":
            continue
        rr = r.rstrip("/")
        if p == rr or p.startswith(rr + "/"):
            if best == "." or len(rr) > len(best.rstrip("/")):
                best = r
    if best == ".":
        return ".", p
    return best, p[len(best.rstrip("/")):].lstrip("/")


def staged_files() -> list[str]:
    """所有 git 交付仓暂存区里待提交的文件（需求根相对，多仓带前缀）。空 = 还没 add。

    端仓是同一个 git 仓的子目录（monorepo 式多仓）时，git 给出的是仓根相对路径：
    不能机械地再加 `<repo>/` 前缀——那会把 `server/x.py` 变成 `server/server/x.py`，
    还会把根级 `.trustee/` 产物判成没申报的 stray。统一换算成需求根相对路径并去重。
    """
    cwd = Path.cwd().resolve()
    out: list[str] = []
    seen: set[str] = set()
    for r in repos_now():
        d = paths.repo_dir(Path.cwd(), r)
        if not _is_git_repo(d):
            continue
        top = _git(["rev-parse", "--show-toplevel"], d).strip()
        if not top:
            continue
        top_path = Path(top).resolve()
        for line in _git(["diff", "--cached", "--name-only"], d).splitlines():
            name = line.strip().replace("\\", "/")
            if not name:
                continue
            try:
                rel = (top_path / name).resolve().relative_to(cwd).as_posix()
            except ValueError:
                continue               # 仓在需求根之外的文件不算本次交付
            if rel in seen:
                continue
            seen.add(rel)
            out.append(rel)
    return out


def _git_ignored(path: str) -> bool:
    """这个文件被所在端仓的 .gitignore 命中吗。命中还被 add，就是 -f 强加的。

    必须带 `--no-index`：默认的 `check-ignore` 会跳过已经在索引里的文件，
    而这里问的恰恰是「已经 add 了、但规则说它不该在」——不给这个参数，
    判据对目标场景恒为假。
    """
    repo, rel = _repo_for_path(path)
    d = paths.repo_dir(Path.cwd(), repo)
    try:
        p = subprocess.run(["git", "-C", str(d), "check-ignore", "--no-index", "-q", rel],
                           capture_output=True, text=True, timeout=10)
    except Exception:
        return False
    return p.returncode == 0


def check_commit_scope(state: dict | None = None) -> tuple[list[str], list[str]]:
    """返回 (必须拦下的问题, 提示)。看的是暂存区，不是工作区。"""
    # 暂存区是 git 的概念：不用 git 的项目（hg / jj / svn / 普通目录）没有这一层，
    # 整道检查不适用，也不该拿「暂存区为空」去警告一个根本没有暂存区的项目。
    if not any(_is_git_repo(paths.repo_dir(Path.cwd(), r)) for r in repos_now()):
        return [], []
    staged = staged_files()
    if not staged:
        # 空暂存区放行是对的（还没到提交那一步），但**不能说成"查过了"**。实测现场：
        # 全程没 `git add`，十几次门禁一路全绿，而这正是最需要看一眼的情形——
        # 一个只核空集的检查永远为真，它给出的绿灯是假绿。
        # 所以不拦，但把「此刻没有可核对象」说出来，并且只在真有改动时说。
        notes: list[str] = []
        if workorders_scope_files() or changed_files_all(_bases_for_scope(state)):
            notes.append("暂存区为空（还没 `git add`）— 这道检查此刻没有可核对象。"
                         "要交付就把本轮改动 add 进来再记门禁，否则「暂存区 ⊆ 申报」"
                         "一直是空集恒真")
        return [], notes
    declared = workorders_scope_files()
    problems: list[str] = []
    notes: list[str] = []

    def covered(p: str) -> bool:
        return any(p == d or p.endswith("/" + d) or d.endswith("/" + p)
                   or Path(p).name == Path(d).name for d in declared)

    out_root = ".trustee/"
    artifacts = [p for p in staged if p.startswith(out_root)]
    # 技能自己的家目录：装进项目就有几千个文件，它们不是这一轮的交付物，
    # 与 design_declared_files 的口径一致——那边不认它们，这边也不该要求申报。
    homes = [p for p in staged if p.split("/", 1)[0] in AGENT_HOME_DIRS]
    ignored = [p for p in staged if p not in artifacts and p not in homes and _git_ignored(p)]
    stray = [p for p in staged if p not in artifacts and p not in homes
             and p not in ignored and not covered(p)]

    def show(items: list[str]) -> str:
        return "、".join(items[:6]) + ("…" if len(items) > 6 else "")

    if artifacts:
        problems.append(f"{len(artifacts)} 个 .trustee/ 下的产物在暂存区里（{show(artifacts)}）— "
                        "产物是本轮的中间物，不是交付代码。撤出来（`git restore --staged`），"
                        "需要忽略就把 `.trustee/` 交给项目自己的 .gitignore 决定")
    if ignored:
        problems.append(f"{len(ignored)} 个被 .gitignore 命中的文件仍被 add（{show(ignored)}）— "
                        "忽略规则已经说了它不该进历史；能加进来只有 -f，没有哪种理由需要这么做")
    if stray:
        problems.append(f"{len(stray)} 个文件进了暂存区但设计里没申报（{show(stray)}）— "
                        "申报一行就够：写进对应 DS 的改动边界（或落到 rule）；"
                        "不申报的改动等于没人知道它为什么在这一轮里")
    if homes:
        notes.append(f"{len(homes)} 个客户端/技能家目录下的文件在暂存区（{show(homes)}）— "
                     "安装产物不是交付物；要不要入库由项目自己决定，验收不认它")
    if staged and not declared:
        notes.append("workorders 没有可解析的声明（符号表与改动边界都空）— "
                     "提交范围只能靠 evidence 边界表一本账")
    return problems, notes


def _bases_for_scope(state: dict | None = None) -> dict[str, str]:
    """这一轮改动清单的起点：IMPLEMENT 记过的按仓 base，没有就用各仓当前基线。"""
    try:
        bases = repo_bases(state or load(), "implement_base")
        if any(bases.values()):
            return bases
        return {r: vcs_base(r) or "" for r in repos_now()}
    except Exception:
        return {}


def git_history_rewrite() -> str:
    """已推送的历史被改写了吗；返回被甩开的上游名，没问题时返回空串。

    判据不需要 reflog：上游分支必须是 HEAD 的祖先。rebase、amend 已推送的提交、
    force push 之后，原来的上游就不在 HEAD 的历史里了——这是可判的事实。
    默认红线是「不改写已推送的历史」，因为它是本 skill 唯一无法自动回滚的操作；
    用户明确同意后，用 `loopctl.py rule "<理由>" --scope git` 记下来，这句判据才放行。
    """
    for r in repos_now():
        d = paths.repo_dir(Path.cwd(), r)
        up = _git(["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"], d).strip()
        if not up or up == "HEAD":
            continue
        try:
            p = subprocess.run(["git", "-C", str(d), "merge-base", "--is-ancestor", up, "HEAD"],
                               capture_output=True, text=True, timeout=20)
        except Exception:
            continue
        if p.returncode == 1:
            return up if r == "." else f"{r} 的 {up}"
    return ""


def git_redline_allowed(state: dict) -> bool:
    """用户是否已把这条红线写下来（`rule --scope git`）。不写就不放行。"""
    return any((r or {}).get("scope") == "git" for r in state.get("rules", []))


# ── 审查外部输入：让审查者手里有实现者之外的东西 ─────────────────────
# 1.5.0 把结论分成「跑过」与「只读过」，挡住的是"没写"；挡不住"看漏"。看漏的原因
# 不在审查者的态度，在**输入**：他手上只有实现者给的 diff、需求和自述，三者都来自
# 同一个人。这三样东西实现者不会主动给，但机器能现算：
#   1. 改动文件有没有对应测试 —— 没有测试覆盖的改动，回归全靠运气；
#   2. 这些文件历史上被改过几次、修过几次 —— 热点文件该看得更细；
#   3. 设计声明的调用方数与实际出现次数 —— 差得多说明设计阶段就没查。
# 它们不解题，只把"审查者手里有没有外部信息"从感受变成可核对的事实。
def _git(args: list[str], directory: Path | None = None) -> str:
    try:
        p = subprocess.run(["git", "-C", str(directory or Path.cwd()), *args],
                           capture_output=True, text=True, timeout=20)
    except Exception:
        return ""
    return p.stdout if p.returncode == 0 else ""


# 证据产物（截图/录屏/快照/PDF）不是源码：它们出现在改动清单里是为了让审查者知道
# 有哪些证据，但不能算「源码文件」去判测试缺口/调用方/规模行数——那全是噪音。
ARTIFACT_RE = re.compile(
    r"\.(?:png|jpe?g|gif|webp|bmp|ico|pdf|mov|mp4|webm|m4v|snap)$", re.I)
# 表现层（标记/样式）文件：通常由端到端/界面验收覆盖，不按单元测试缺口判。
PRESENTATION_RE = re.compile(r"\.(?:html?|css|scss|sass|less|styl)$", re.I)
# 文件路径/文件名当成「符号」写进符号表时（如 `index.html`、`empty-state.png`）不按
# 调用方计数：它不是代码符号。
FILE_SYM_RE = re.compile(
    r"\.(?:png|jpe?g|gif|webp|svg|pdf|html?|css|scss|sass|less|"
    r"js|jsx|mjs|cjs|ts|tsx|py|swift|m|mm|kt|java|go|rs|rb|cs|cpp|c|h|"
    r"md|json|ya?ml|toml|sh|sql|txt)$", re.I)


def _is_source(name: str) -> bool:
    try:
        from check_evidence import ENGINEERING_RE, GENERATED_RE
    except Exception:
        ENGINEERING_RE = GENERATED_RE = re.compile(r"$^")
    return not (TEST_PATH_RE.search(name) or DOC_PATH_RE.search(name)
                or ENGINEERING_RE.search(name) or GENERATED_RE.search(name)
                or ARTIFACT_RE.search(name))


def _text_diff_counts(old: str, new: str) -> tuple[int, int]:
    """(增, 删) 行数：两次文本的逐行差分（非 git 项目的 churn 用近似）。"""
    import difflib                                          # noqa: PLC0415
    a, b = old.splitlines(), new.splitlines()
    added = removed = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b).get_opcodes():
        if tag in ("insert", "replace"):
            added += j2 - j1
        if tag in ("delete", "replace"):
            removed += i2 - i1
    return added, removed


def source_churn(base, src: list[str]) -> tuple[int, int]:
    """(增, 删) 行数，只算源码。git 仓走 numstat；快照基线走文本差分；
    都没有（未跟踪/无基线文本）的整份算新增。

    base 可以是单个 sha / 快照号（单仓）或 {repo: base}（state 里的按仓基线）。
    """
    bases = base if isinstance(base, dict) else ({".": base} if base else {})
    repos = sorted(bases) or ["."]
    groups = _group_by_repo(src, repos)
    added = removed = 0
    seen: set[tuple[str, str]] = set()
    for repo, rels in groups.items():
        b = bases.get(repo) or (bases.get(".") if len(bases) == 1 else "") or ""
        d = paths.repo_dir(Path.cwd(), repo)
        relset = set(rels)
        if str(b).startswith(SNAP_PREFIX):
            for rel in rels:
                p = d / rel
                try:
                    new = p.read_text(encoding="utf-8", errors="ignore") if p.exists() else None
                except OSError:
                    new = None
                old = snapshot_text(b, rel)
                if old is None and new is None:
                    continue
                a, r = _text_diff_counts(old or "", new or "")
                seen.add((repo, rel))
                added += a
                removed += r
        elif b:
            for line in _git(["diff", "--numstat", b, "--"], d).splitlines():
                parts = line.split("\t")
                if len(parts) != 3:
                    continue
                a, r, path = parts
                if path not in relset:
                    continue
                seen.add((repo, path))
                added += int(a) if a.isdigit() else 0
                removed += int(r) if r.isdigit() else 0
        for rel in rels:
            if (repo, rel) in seen:
                continue
            p = d / rel
            if not p.exists():
                continue
            try:
                added += len(p.read_text(encoding="utf-8", errors="ignore").splitlines())
            except Exception:
                pass
    return added, removed


# 「定义式」：类型与函数声明。只认定义，不认引用——同一个名字被引用多次是正常的，
# 定义出现在两处才是第二份实现。语言无关的近似：认关键字，不认语义。
_DEF_KINDS = ("class|struct|enum|protocol|trait|interface|actor|record|"
              "func|def|function|fn|typealias|type")


def _def_pattern(ident: str) -> str:
    """POSIX ERE（git grep 的内置引擎），不用 \\b——BSD 与 GNU 的支持不一样。"""
    return (r"(^|[^[:alnum:]_])(" + _DEF_KINDS + r")[[:space:]]+"
            + re.escape(ident) + r"([^[:alnum:]_]|$)")


def _definition_hits(ident: str) -> list[tuple[str, str]]:
    """全仓（含未跟踪的新文件）该标识符的定义式出现，返回 (文件, 行号)。

    `--untracked` 不能省：本轮新增的文件还没进索引，少了它，「同一次改动里造了
    两份」就查不到——而那正是最常见的一种。非 git 项目遍历文件做同样的正则匹配。
    """
    hits: list[tuple[str, str]] = []
    py_rx = re.compile(r"(^|[^A-Za-z0-9_])(" + _DEF_KINDS + r")\s+"
                       + re.escape(ident) + r"([^A-Za-z0-9_]|$)")
    for repo in repos_now():
        d = paths.repo_dir(Path.cwd(), repo)
        prefix = "" if repo == "." else repo.rstrip("/") + "/"
        if _is_git_repo(d):
            for ln in _git(["grep", "-n", "-I", "--untracked", "-E",
                            _def_pattern(ident)], d).splitlines():
                parts = ln.split(":", 2)
                if len(parts) < 2:
                    continue
                f, n = prefix + parts[0], parts[1]
                if _is_source(f) and n.isdigit():
                    hits.append((f, n))
        else:
            for rel in _walk_files(d):
                f = prefix + rel
                if not _is_source(f):
                    continue
                text = _read_text_cached(d / rel)
                if text is None:
                    continue
                for i, line in enumerate(text.splitlines(), 1):
                    if py_rx.search(line):
                        hits.append((f, str(i)))
    return hits


def declared_owners(text: str) -> list[tuple[str, str]]:
    """`片内结构 → 归属与触达` 里声明为「唯一」的符号。

    只取「唯一 / 独占」所在的那一小句：同一句里往往还提到另一层的名字
    （`Service` 只调 `store.perform`），那个是调用方不是持有者，抓进来只会误报。
    """
    out: list[tuple[str, str]] = []
    from check_units import INNER_SECTION, parse_units, subsection      # noqa: PLC0415
    owner_re = re.compile(
        r"唯一|独占|\b(?:sole(?:ly)?|unique(?:ly)?|exclusive(?:ly)?|owns?|owner)\b", re.I)
    for uid, body in parse_units(text, r"^#{2,3}\s+(DS-\d+).*$"):
        sec = subsection(body, INNER_SECTION)
        if not sec:
            continue
        for line in sec.splitlines():
            if not owner_re.search(line):
                continue
            for clause in re.split(r"[，,；;。]", line):
                if not owner_re.search(clause):
                    continue
                for ident in re.findall(r"`([A-Za-z_][\w]*)`", clause):
                    out.append((ident, uid))
    return out


def duplicates_against_repo(text: str, declared: list[dict]) -> list[tuple[str, str, str]]:
    """(符号, 声明位置, 另有定义处)：本轮新加的东西，仓库里是不是已经有了。

    这一条覆盖的是「跨层重复」里机器能判的那一半：**新增的那一份在 diff 里，
    已有的那一份在 diff 外**——只看 diff 的审查者结构上就看不见它。判据不靠
    猜语言，只查定义式；是不是真的该复用，仍由审查判断。
    """
    files_of: dict[str, set[str]] = {}
    for d in declared:
        files_of.setdefault(d["uid"], set()).add(Path(d["file"]).name)
    out: list[tuple[str, str, str]] = []
    seen: set[str] = set()

    def take(name: str, where: str, hit: tuple[str, str]) -> None:
        seen.add(name)
        out.append((name, where, f"{hit[0]}:{hit[1]}"))

    # 新增符号：申报文件之外还有同名定义 → 可能是重复实现。
    for d in declared:
        if d["kind"] != "new":
            continue
        m = re.match(r"[A-Za-z_][\w]*", d["sym"])
        if not m or m.group(0) in seen:
            continue
        name = m.group(0)
        skip = set(files_of.get(d["uid"], set())) | {Path(d["file"]).name}
        hits = [h for h in _definition_hits(name) if Path(h[0]).name not in skip]
        if hits:
            take(name, Path(d["file"]).name, hits[0])

    # 声称「唯一持有」的符号：全仓定义应当恰好一处。多于一处即是第二份。
    for ident, uid in declared_owners(text):
        if ident in seen:
            continue
        hits = _definition_hits(ident)
        if len(hits) > 1:
            take(ident, uid, hits[0])
    return out


def structural_spread(src: list[str]) -> list[tuple[str, str, str]]:
    """本轮改动里，同类「结构原语」出现在哪些文件/行：(关注点, 文件, 行号)。

    这一项补的是审查的结构盲区：审查者手里只有 diff 与本轮契约。"两个类都在管队列"
    在 diff 里只是两行 `= DispatchQueue(...)`，在结构上却是同一件事有了两个持有者；
    只看 diff 读不出这件事，因为连"一共有几个持有者"这个分母都不在视野里。

    口径是文本匹配，不是语义分析：命中不等于越界——两处各有理由（一个管落盘、
    一个管内存）也是常见答案。所以它只进 ⚠ 项由审查处置，不做硬判。
    """
    patterns: dict[str, tuple[str, ...]] = {
        "并发控制": (r"DispatchQueue\s*\(", r"OperationQueue\s*\(", r"NSLock\s*\(",
                r"os_unfair_lock", r"@MainActor", r"\bactor\s+[A-Z]", r"\bMutex\s*\(",
                r"threading\.Lock", r"\bsynchronized\b", r"Semaphore\s*\("),
        "事务": (r"\btransaction\b", r"beginTransaction", r"\bTransaction\s*\("),
        "呈现": (r"UIAlertController", r"\.alert\s*\(", r"\bpresent\s*\(", r"showDialog",
               r"AlertDialog", r"\bsheet\s*\(", r"Modal\s*\("),
        "缓存与可变状态": (r"\bNSCache\b", r"lru_cache", r"@Published", r"\bstatic\s+var\b"),
    }
    out: list[tuple[str, str, str]] = []
    for f in src:
        p = Path(f)
        if not p.exists() or p.is_dir():
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for i, line in enumerate(text.splitlines(), 1):
            for concern, pats in patterns.items():
                if any(re.search(pat, line) for pat in pats):
                    out.append((concern, f, str(i)))
    return out


def constraint_rows() -> list[tuple[str, str, str]]:
    """读 constraints.md 的 C-xx 行：编号、约束、登记时间。

    旧格式（没有编号的三列）不返回——那时没有 ID 可追，强行补号会把
    「谁在什么时候说的」改写成「脚本猜的」。老项目继续可读，只是不受这条判据管。
    """
    p = paths.resolve("constraints.md")
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\|\s*(C-\d{2,})\s*\|([^|]*)\|([^|]*)\|", line)
        if m:
            out.append((m.group(1), m.group(3).strip(), m.group(2).strip()))
    return out


def _module_name(f: str) -> str:
    """源码文件的点分模块名：`src/calcure/data.py` → `calcure.data`。

    只按文件名判，feature 命名的测试（`tests/test_ics_event_description.py` 覆盖
    `data.py`）永远对不上，于是「三个源码文件都没有测试」全量误报——而实测里
    那份测试把三个文件全盖住了。按 import 名判才对得上真实的依赖关系。
    """
    p = Path(f).with_suffix("")
    parts = [x for x in p.parts if x not in ("src", "lib", "app")]
    if parts and parts[-1] in ("__init__", "__main__"):
        parts = parts[:-1]
    return ".".join(parts)


def _has_test(f: str, test_stems: list[str], test_files: set[str]) -> bool:
    """这个文件有没有测试覆盖：按文件名命中，或按 import 名在测试里被引用。"""
    stem = Path(f).stem
    if any(stem in s or s.startswith(stem) for s in test_stems):
        return True
    # 非 Python 源码没有点分模块名可判：`src/intervals.js` 的模块名就是单段
    # `intervals`，测试按相对路径 require/import（`require('../src/intervals.js')`）。
    # 按文件名在测试里找字面引用，并要求文件名边界，避免 `utils` 这类短名在注释里
    # 偶然出现就当成有测试。
    if Path(f).suffix != ".py":
        name = Path(f).name
        pats = ["-e", name] + (["-e", stem] if stem != name else [])
        hits = _grep_l_args(["-F", *pats])
        rx = re.compile(
            rf"(?<![\w.-])(?:{re.escape(name)}|{re.escape(stem)})(?![\w.-])"
        )
        for h in hits:
            if not h.strip() or Path(h).as_posix() not in test_files:
                continue
            try:
                text = Path(h).read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if rx.search(text):
                return True
        return False
    mod = _module_name(f)
    # 单段名（`data.py` 之于无包项目）在测试里是通用词，按它判会把「没测试」
    # 一律判成「有测试」——那比误报更糟，所以只认带包前缀的点分名。
    # 例外：包入口（`pkg/__main__.py` / `pkg/__init__.py`）折叠后只剩包名，
    # 它由包名的 import 覆盖——calcure 实测：功能命名的测试覆盖了包，`__main__.py`
    # 仍被整条标成「无测试」。
    if "." not in mod:
        if (stem in ("__main__", "__init__") and "/" in f and mod
                and re.match(r"^[A-Za-z_]\w*$", mod)):
            hits = _grep_l_args(["-F", "-e", f"from {mod}", "-e", f"import {mod}"])
            return any(Path(h).as_posix() in test_files for h in hits if h.strip())
        return False
    hits = _grep_l_args(["-F", mod])
    return any(Path(h).as_posix() in test_files for h in hits if h.strip())


DUNDER_RE = re.compile(r"^__\w+__$")


def _symbol_probe(sym: str) -> tuple[list[str], str]:
    """声明符号在实际源码里按文本 grep 的口径，返回 (命中文件, 口径说明)。

    点号符号（`Class.method`）在源码里通常不连写，字面 grep 恒为 0；普通方法退到
    末段成员名再数。但 `Class.__init__` 这类 dunder 成员名每个类都有，退到它会数成
    「全仓的类」——恒报「申报少 N 处」。dunder 退到归属名：构造/调用处写的是类名，
    口径列写明数的是哪个词。

    整词匹配（`grep -w`）：标识符按整词数，`UserEvent` / `EventView` 里的 `Event`
    不是 `Event` 的出现——calcure 实测子串匹配把 `Event.__init__` 的 4 处申报数成
    13 个文件、报「申报少 9 处」。`Event icons` 这类字符串常量仍是同词命中，
    这是文本口径的边界（只用于看数量级）。
    """
    ident = re.match(r"[A-Za-z_][\w.]*", sym)
    probe = ident.group(0) if ident else ""
    if not probe:
        return [], "—"
    hits = _grep_l_word(probe)
    hits = [h for h in hits if h.strip() and not SYMBOL_NONSOURCE_RE.search(h)
            and not h.startswith(".trustee/")]
    if hits or "." not in probe:
        return hits, probe
    owner, member = probe.rsplit(".", 1)
    if DUNDER_RE.match(member):
        if member in ("__init__", "__new__"):
            # 构造处写的是类名；这才是「调用方」能按文本数出来的 dunder。
            probe = owner.rsplit(".", 1)[-1]
            how = f"{probe}（归属名）"
        else:
            # 其它 dunder 是协议钩子（`__rich_console__` 由 console 调、`__str__`
            # 由 str() 调）：grep 数到的是各处定义，不是调用点，按它判「申报少 N 处」
            # 是伪数字（rich 实测：Markdown.__rich_console__ 申报 1 被数成 7）。
            return [], "—"
    else:
        probe = member
        how = probe
    hits = _grep_l_word(probe) if probe else []
    hits = [h for h in hits if h.strip() and not SYMBOL_NONSOURCE_RE.search(h)
            and not h.startswith(".trustee/")]
    return hits, how


def _fs_grep(directory: Path, patterns: list[str], fixed: bool,
             word: bool = False) -> list[str]:
    """非 git 项目的 `grep -l`：遍历文件找包含任一模式的文本文件。

    `word=True` 对应 `grep -w`：标识符边界为 `[A-Za-z0-9_]`，与 git grep -w 同口径。
    """
    pats = [p for p in patterns if p]
    if not pats:
        return []
    if fixed and word:
        rxs = [re.compile(r"(?<![0-9A-Za-z_])" + re.escape(p) + r"(?![0-9A-Za-z_])")
               for p in pats]
    elif fixed:
        rxs = []
    else:
        rxs = [re.compile(p) for p in pats]
    hits: list[str] = []
    d = Path(directory)
    for rel in _walk_files(d):
        text = _read_text_cached(d / rel)
        if text is None:
            continue
        if rxs:
            if any(rx.search(text) for rx in rxs):
                hits.append(rel)
        elif any(p in text for p in pats):
            hits.append(rel)
    return hits


def _grep_l_args(extra: list[str]) -> list[str]:
    """全仓 grep -l（多仓逐仓跑，命中路径以需求根为基准）。

    git 仓走 `git grep --untracked`（未提交的新文件也算「实际出现」，否则 IMPLEMENT
    刚写的新测试会被数成 0）；非 git 项目没有索引，退化成本地遍历文件（口径相同：
    只报命中的文件路径）。
    """
    fixed = "-F" in extra
    word = "-w" in extra
    patterns: list[str] = []
    i = 0
    while i < len(extra):
        a = extra[i]
        if a == "-e" and i + 1 < len(extra):
            patterns.append(extra[i + 1])
            i += 2
        elif a.startswith("-"):
            i += 1
        else:
            patterns.append(a)
            i += 1
    out: list[str] = []
    for repo in repos_now():
        d = paths.repo_dir(Path.cwd(), repo)
        prefix = "" if repo == "." else repo.rstrip("/") + "/"
        if _is_git_repo(d):
            hits = [h for h in _git(["grep", "-l", "--untracked", *extra], d).splitlines()
                    if h.strip() and not re.search(r"(^|/)\.trustee/", h)]
        else:
            hits = _fs_grep(d, patterns, fixed, word)
        out += [prefix + h for h in hits]
    return out


def _grep_l(probe: str) -> list[str]:
    return _grep_l_args(["-F", probe])


def _grep_l_word(probe: str) -> list[str]:
    """整词 grep（与 git grep -w 同义）：`UserEvent` 不算 `Event` 的出现。"""
    return _grep_l_args(["-w", "-e", probe])


# ── 业务坐标与全局现状：审查者要的两类视角 ──────────────────────────────
# 只看「diff vs 契约」的审查会漏两件事，而且都是结构性的，不是态度问题：
#   ① 业务视角：这段 diff 是需求里的哪一条。没有这个坐标，审查者只能判「这段代码
#      自己写对没有」，判不了「它是不是这件事该有的样子」。
#   ② 全局视角：这个改动点在整仓里被谁用、同期别人动过同一批文件没有。两个 PR
#      各自绿、合起来错，任一 PR 的 diff 里都看不出来。
# 这两类都由脚本现算成输入，不写进判据——算得出来的是坐标，不是结论。
AC_HEAD_RE = re.compile(r"^##\s+(AC-\d+[a-z]?)\b", re.M)
AC_PARENT_RE = re.compile(r"parent[：:]\s*(DS-\d+)")
AC_REQ_RE = re.compile(r"对应需求[：:]\s*([^\n]+)")
TF_HEAD_RE = re.compile(r"^###\s+(TF-\d+)\b", re.M)
TF_COVER_RE = re.compile(r"覆盖[：:]\s*([^\n]+)")


def _norm_path(raw: str) -> str:
    """工件的「文件」列常带行号或反引号；比对前统一成纯路径。"""
    return raw.strip().strip("`").split(":")[0].strip()


def business_coords(files: list[str]) -> list[tuple[str, str, str, str, str]]:
    """每个改动文件在需求链条上的坐标：(文件, DS, AC, RS, TF)。缺哪级就留空。"""
    gwt = paths.resolve("gwt.md")
    wo = paths.resolve("workorders.md")
    spec = paths.resolve("spec.md")
    ds_files: dict[str, set[str]] = {}
    if wo.exists():
        try:
            from check_units import declared_symbols
            for row in declared_symbols(wo.read_text(encoding="utf-8")):
                f = _norm_path(row.get("file") or "")
                if f:
                    ds_files.setdefault(row.get("uid", ""), set()).add(f)
        except Exception:
            ds_files = {}
    ac_map: dict[str, list[tuple[str, str]]] = {}      # DS -> [(AC, RS)]
    if gwt.exists():
        text = gwt.read_text(encoding="utf-8", errors="ignore")
        heads = list(AC_HEAD_RE.finditer(text))
        for i, m in enumerate(heads):
            body = text[m.end():heads[i + 1].start() if i + 1 < len(heads) else len(text)]
            pm, rm = AC_PARENT_RE.search(body), AC_REQ_RE.search(body)
            if not pm or not rm:
                continue
            ds = pm.group(1)
            rs = "、".join(re.findall(r"(?:RS|RQ)-\d+", rm.group(1))) or rm.group(1).strip()
            ac_map.setdefault(ds, []).append((m.group(1), rs))
    rs_tflow: dict[str, str] = {}
    if spec.exists():
        text = spec.read_text(encoding="utf-8", errors="ignore")
        heads = list(TF_HEAD_RE.finditer(text))
        for i, m in enumerate(heads):
            body = text[m.end():heads[i + 1].start() if i + 1 < len(heads) else len(text)]
            cov = TF_COVER_RE.search(body)
            if not cov:
                continue
            for rs in re.findall(r"RS-\d+", cov.group(1)):
                rs_tflow.setdefault(rs, m.group(1))
    out = []
    for f in files:
        ds_hit = next((ds for ds, paths_ in ds_files.items()
                       if f in paths_ or any(f.endswith(p) or p.endswith(f) for p in paths_)), "")
        acs = ac_map.get(ds_hit, [])
        ac = "、".join(a for a, _ in acs)
        rs = "、".join(sorted({r for _, r in acs}))
        js = "、".join(sorted({rs_tflow[r] for r in re.findall(r"RS-\d+", rs)
                               if r in rs_tflow}))
        out.append((f, ds_hit, ac, rs, js))
    return out


def trunk_ref(directory: Path | None = None) -> str:
    for name in ("origin/main", "main", "origin/master", "master"):
        if _git(["rev-parse", "--verify", "--quiet", name + "^{commit}"], directory).strip():
            return name
    return ""


def parallel_changes(files: list[str]) -> list[tuple[str, str, list[str]]]:
    """主干上有、本轮还没有的提交里，动过同一批文件的那些：[(短 sha, subject, 命中的文件)]。

    范围用 `HEAD..trunk` 而不是 `base..trunk`：base 是「开工那一刻」，而本轮自己的提交
    也在 base 之后——按 base 算，本轮每一次提交都会被列成「别人同期改的同一批文件」，
    等于把唯一的判据变成恒真的噪音。
    """
    out: list[tuple[str, str, list[str]]] = []
    for repo, rels in _group_by_repo(files, repos_now()).items():
        d = paths.repo_dir(Path.cwd(), repo)
        prefix = "" if repo == "." else repo.rstrip("/") + "/"
        trunk = trunk_ref(d)
        if not trunk or not rels:
            continue
        raw = _git(["log", "--name-only", "--pretty=format:%x01%h\t%s",
                    f"HEAD..{trunk}", "--"] + rels, d)
        for chunk in raw.split("\x01"):
            lines = [ln for ln in chunk.splitlines() if ln.strip()]
            if not lines:
                continue
            head = lines[0].split("\t", 1)
            if len(head) < 2:
                continue
            out.append((head[0], head[1], [prefix + x for x in lines[1:]]))
    return out


def inbound_counts(files: list[str]) -> dict[str, int]:
    """按文件名主干数「有多少文件提到它」。口径粗糙，只用来发现数量级。"""
    counts: dict[str, int] = {}
    for f in files:
        stem = Path(f).stem
        if len(stem) < 3:
            counts[f] = -1
            continue
        hits = _grep_l_args(["-F", stem])
        counts[f] = max(len(set(hits)) - 1, 0)
    return counts


# 测试文件里「改松了」的信号。匹配不是判定，只是坐标：摆到审查者眼前，由他决定要不要逐行读。
ASSERT_LINE_RE = re.compile(
    r"(?i)(?:\bassert\w*\b|XCTAssert\w*|assert_eq|assert_ne|assertEqual|assertThat|"
    r"\bexpect\s*\(|\brequire\s*\(|pytest\.raises|toThrow|\.to\s*\.(?:be|equal))")
SKIP_MARK_RE = re.compile(
    r"(?i)(?:@(?:pytest\.mark\.|unittest\.)?skip(?:If|Unless)?\b|pytest\.skip|@Disabled\b|"
    r"\.skip\s*\(|\.only\s*\(|skip\s*=\s*True|\bxfail\b|XCTSkip|XCTExpectFailure|"
    r"\bxit\s*\(|\bxdescribe\s*\(|\bt\.Skip\s*\()")


def _has_skip_mark(line: str) -> bool:
    """这行新增代码里真的加了一处跳过/仅跑标记（注释里提到的不算）。"""
    for m in SKIP_MARK_RE.finditer(line):
        prefix = line[:m.start()]
        if any(tok in prefix for tok in ("#", "//", "/*")):
            continue
        return True
    return False


TEST_DEF_RE = re.compile(
    r"(?i)^\s*(?:async\s+)?(?:def\s+test_\w+|func\s+[Tt]est\w+|(?:it|test)\s*\(|"
    r"@Test\b|public\s+void\s+test\w+\s*\()")


def test_changes(base, files: list[str]) -> list[dict]:
    """本轮动过的测试文件：它和源码一样在 diff 里，却不在「改动规模」与符号表的分母里。

    replay_gate 能抓「基线用例消失或变 FAIL」，抓不住「断言被改松 / 写死期望 / 加 skip」——
    那几种在日志里仍是全绿。这一节只给坐标：改了哪些测试、增删多少行、有没有删掉含断言
    的行或测试定义、有没有加上 skip/only 标记。判不判由审查者定。
    """
    bases = base if isinstance(base, dict) else ({".": base} if base else {})
    tfs = [f for f in files if TEST_PATH_RE.search(f)]
    if not tfs:
        return []
    repos = sorted(bases) or ["."]
    rows: list[dict] = []
    for repo, rels in _group_by_repo(tfs, repos).items():
        d = paths.repo_dir(Path.cwd(), repo)
        prefix = "" if repo == "." else repo.rstrip("/") + "/"
        b = bases.get(repo) or (bases.get(".") if len(bases) == 1 else "") or ""
        snap_mode = str(b).startswith(SNAP_PREFIX)
        tracked = ({ln.strip() for ln in _git(["ls-files"], d).splitlines() if ln.strip()}
                   if _is_git_repo(d) else set(_walk_files(d)))
        base_manifest = (snapshot_manifest(b) or {}) if snap_mode else {}
        for rel in rels:
            f = prefix + rel
            adds = dels = 0
            removed_asserts = removed_defs = added_skips = 0
            if snap_mode:
                # 非 git 项目：基线是快照副本，逐行差分得到增删与断言/skip 信号。
                old = snapshot_text(b, rel)
                p_cur = d / rel
                new = None
                if p_cur.exists():
                    try:
                        new = p_cur.read_text(encoding="utf-8", errors="ignore")
                    except OSError:
                        new = None
                if not p_cur.exists():
                    status = "删除"
                    dels = len(old.splitlines()) if old else 0
                elif rel not in base_manifest:
                    status = "新增"
                    adds = len(new.splitlines()) if new is not None else 0
                else:
                    status = "修改"
                    import difflib                              # noqa: PLC0415
                    a_lines, b_lines = (old or "").splitlines(), (new or "").splitlines()
                    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(
                            None, a_lines, b_lines).get_opcodes():
                        if tag in ("insert", "replace"):
                            adds += j2 - j1
                            for ln in b_lines[j1:j2]:
                                if _has_skip_mark(ln):
                                    added_skips += 1
                        if tag in ("delete", "replace"):
                            dels += i2 - i1
                            for ln in a_lines[i1:i2]:
                                if ASSERT_LINE_RE.search(ln):
                                    removed_asserts += 1
                                if TEST_DEF_RE.search(ln):
                                    removed_defs += 1
            elif not (d / rel).exists():
                status = "删除"
                ns = _git(["diff", "--numstat", b, "--", rel], d).split() if b else []
                if len(ns) >= 2 and ns[1].isdigit():
                    dels = int(ns[1])
            elif rel not in tracked:
                status = "新增"
                try:
                    adds = len((d / rel).read_text(encoding="utf-8", errors="ignore").splitlines())
                except OSError:
                    adds = 0
            else:
                status = "修改"
                ns = _git(["diff", "--numstat", b, "--", rel], d).split() if b else []
                if len(ns) >= 2:
                    adds = int(ns[0]) if ns[0].isdigit() else 0
                    dels = int(ns[1]) if ns[1].isdigit() else 0
                for ln in (_git(["diff", "-U0", b, "--", rel], d).splitlines() if b else []):
                    if ln.startswith(("---", "+++")):
                        continue
                    if ln.startswith("-"):
                        body = ln[1:]
                        if ASSERT_LINE_RE.search(body):
                            removed_asserts += 1
                        if TEST_DEF_RE.search(body):
                            removed_defs += 1
                    elif ln.startswith("+") and _has_skip_mark(ln[1:]):
                        added_skips += 1
            flags = []
            if status == "删除":
                flags.append("⚠ 整个测试文件被删（既有保护面缩小）")
            if removed_asserts:
                flags.append(f"⚠ 删了 {removed_asserts} 行含断言的代码")
            if removed_defs:
                flags.append(f"⚠ 删了 {removed_defs} 个测试定义")
            if added_skips:
                flags.append(f"⚠ 新增 {added_skips} 处 skip/only/xfail 标记")
            rows.append({"file": f, "status": status, "adds": adds, "dels": dels, "flags": flags})
    return rows


def _write_review_input_nonsource(files: list[str]) -> None:
    """没有源码改动（只改了测试 / 文档 / 工程文件）时也要落一份 review-input.md。

    它是 review.md 输入指纹的来源：不生成，返工后的旧审查就没有任何东西能判它过期，
    上一轮的 review.md 可以原样替新一轮的改动背书。改动清单里一个文件都没有时不写。
    """
    rows = [f for f in files if not ARTIFACT_RE.search(f)]
    if not rows:
        return
    lines = ["# 审查外部输入", "",
             "> 脚本现算，不经实现者之手。本轮没有源码改动，只有非源码文件变了。",
             "> 读它不改变结论，但结论里要能看出读过了——`review.md` 的「外部输入」小节逐条处置。",
             "", "## 非源码改动", "",
             "| 文件 | 审查重点 |", "|---|---|"]
    for f in sorted(rows):
        focus = ("⚠ 测试改动没有源码 diff 可对照：审的是测试本身——断言是否够紧、期望值是否独立于被测逻辑"
                 if TEST_PATH_RE.search(f) else
                 "⚠ 文档 / 工程文件改动：核对其内容与需求、契约是否一致")
        lines.append(f"| `{f}` | {focus} |")
    lines += ["", "## 业务坐标", "",
              "| 文件 | 设计单元 | 验收契约 | 需求 | 流程 | 判定 |", "|---|---|---|---|---|---|",
              *[f"| `{f}` | — | — | — | — | ⚠ 非源码改动，按 workorders 的「改动边界」与「测试分层」核对归属 |"
                for f in sorted(rows)]]
    out = paths.resolve("review-input.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[OK] 审查外部输入 → {paths.display('review-input.md')}"
          f"（{sum(1 for ln in lines if '⚠' in ln)} 项需要处置；本轮无源码改动）")


def write_review_input(state: dict, write: bool = True) -> None:
    """IMPLEMENT 出口算一份 `review-input.md`：审查者该看、但实现者不会主动给的东西。"""
    bases = repo_bases(state, "implement_base")
    if not bases:
        b = state.get("implement_base") or ""
        if isinstance(b, str) and b:
            bases = {".": b}
    if not bases:
        return
    files = changed_files_all(bases)
    src = [f for f in files if _is_source(f)]
    if not src:
        if write:
            _write_review_input_nonsource(files)
        return
    base = next(iter(bases.values()), "")
    multi = len(bases) > 1 or set(bases) != {"."}
    tracked: list[str] = []
    for r in sorted(set(bases) | set(repos_now())):
        d = paths.repo_dir(Path.cwd(), r)
        prefix = "" if r == "." else r.rstrip("/") + "/"
        if _is_git_repo(d):
            tracked += [prefix + t for t in _git(["ls-files"], d).splitlines() if t.strip()]
        else:
            tracked += [prefix + t for t in _walk_files(d)]
    test_files = {Path(t).as_posix() for t in tracked if TEST_PATH_RE.search(t)}
    test_stems = [Path(t).stem for t in test_files]
    gaps = [f for f in src if not PRESENTATION_RE.search(f)
            and not _has_test(f, test_stems, test_files)]
    presentation = [f for f in src if PRESENTATION_RE.search(f)]
    hot = []
    for f in src:
        repo, rel = _repo_for_path(f)
        d = paths.repo_dir(Path.cwd(), repo)
        log = _git(["log", "--format=%h", "-n", "300", "--", rel], d).split()
        fixes = _git(["log", "--format=%h", "-n", "300", "-i", "--grep=fix", "--", rel], d).split()
        hot.append((f, len(log), len(fixes)))
    declared = []
    wo_text = ""
    try:
        wo = paths.resolve("workorders.md")
        if wo.exists():
            from check_units import declared_symbols
            wo_text = wo.read_text(encoding="utf-8")
            declared = declared_symbols(wo_text)
    except Exception:
        declared = []
    # 业务坐标：先给「这段 diff 在需求里是哪一条」，再给代码侧的事实。
    # 顺序有讲究——审查者先知道自己在看什么业务，后面的测试缺口与热点才有意义。
    biz_lines: list[str] = []
    coords = business_coords(src)
    if coords:
        biz_lines = ["## 业务坐标", "",
                     "> 口径：文件 → 设计单元（workorders 的落点）→ 验收契约（gwt 的 parent）"
                     "→ 需求 → 流程（spec 的覆盖）。链条靠文档里的 ID 连起来，"
                     "连不上就是连不上。",
                     "> 这一节回答的不是「代码写对没有」，是「它是不是这件事该有的样子」。"
                     "没有归属的文件只有两种可能：夹带，或设计阶段漏了这片。",
                     "", "| 文件 | 设计单元 | 验收契约 | 需求 | 流程 | 判定 |",
                     "|---|---|---|---|---|---|"]
        for f, ds, ac, rs, js in coords:
            flag = ("⚠ 改动没有设计归属：是夹带，还是设计漏了这一片"
                    if not ds else ("⚠ 设计单元没有验收契约：它的行为没人验" if not ac else "—"))
            biz_lines.append(f"| `{f}` | {ds or '—'} | {ac or '—'} | {rs or '—'} "
                             f"| {js or '—'} | {flag} |")

    snap_mode = any(str(b).startswith(SNAP_PREFIX) for b in bases.values())
    base_note = (f"base `{_base_label(base)}`" if not multi else
                 "base " + " / ".join(f"`{r}:{_base_label(s)}`" for r, s in sorted(bases.items())))
    lines = ["# 审查外部输入", "",
             f"> 脚本现算，不经实现者之手。{base_note}，改动 {len(src)} 个源码文件。",
             "> 读它不改变结论，但结论里要能看出读过了——`review.md` 的「外部输入」小节逐条处置。",
             "", *biz_lines, "", "## 改动规模", "",
             "> 依据 SmartBear / Cisco 2,500 次评审实测：单次 200–400 行、60–90 分钟，"
             "缺陷发现率 70–90%；超过 400 行明显下降，读得更快也补不回来。"
             "这是审查能力的上限，不是态度问题。"]
    add, dele = source_churn(base, src)
    churn = add + dele
    if churn > 400:
        scale = (f"- ⚠ 源码 {len(src)} 个文件，+{add} / -{dele} 行（合计 {churn}），"
                 "超过 400 行：一次读完的发现率会掉。拆片，或在「审查输入」里写明本次只审哪一部分")
    elif churn > 200:
        scale = (f"- 源码 {len(src)} 个文件，+{add} / -{dele} 行（合计 {churn}），"
                 "200–400 行之间：单次可逐行读，建议按文件分轮，别一次跳着看")
    else:
        scale = f"- 源码 {len(src)} 个文件，+{add} / -{dele} 行（合计 {churn}），单片可一次逐行读完"
    lines += [scale, "", "## 测试缺口", "",
             "| 源码文件 | 对应测试 | 判定 |", "|---|---|---|"]
    if gaps:
        for f in gaps:
            lines.append(f"| `{f}` | 未找到 | ⚠ 改动没有测试覆盖，回归只能靠人眼 |")
    else:
        lines.append("| （无） | — | 可测代码文件都能找到对应测试 |")
    if presentation:
        lines.append("")
        lines.append("> 表现层文件（" + "、".join(f"`{f}`" for f in presentation[:6]) +
                     (" 等" if len(presentation) > 6 else "") +
                     "）不按单元测试覆盖判缺口：它们通常由端到端/界面验收覆盖，按项目实际验证方式核。")
    tc = test_changes(base, files)
    lines += ["", "## 测试改动", "",
              "> 测试文件不进「改动规模」与符号表，但它也在这一轮 diff 里。replay_gate 只看得见",
              "> 基线用例还在不在，看不见断言有没有被改松：删断言、加 skip、把期望值改小，",
              "> 日志里仍可以是全绿。这一节只给坐标，判不判由审查者定。",
              "", "| 测试文件 | 变化 | 增 / 删行 | 判定 |", "|---|---|---|---|"]
    if tc:
        for r in tc:
            verdict = "；".join(r["flags"]) or "—"
            lines.append(f"| `{r['file']}` | {r['status']} | +{r['adds']} / -{r['dels']} | {verdict} |")
    else:
        lines.append("| （无） | — | — | 本轮 diff 不含测试文件 |")
    lines += ["", "## 历史返工", "",
              "| 文件 | 提交次数 | 其中 fix | 判定 |", "|---|---|---|---|"]
    if snap_mode:
        lines += ["> 项目没有 git 历史（或使用其他版本管理工具）：提交次数与 fix 次数"
                  "不可得，热点列为 —，不据此判定。"]
    for f, n, fx in hot:
        if snap_mode:
            lines.append(f"| `{f}` | — | — | 无版本历史，不判 |")
            continue
        flag = "⚠ 热点：改动频繁，值得逐行读" if n >= 20 or fx >= 3 else "—"
        lines.append(f"| `{f}` | {n} | {fx} | {flag} |")
    if declared:
        lines += ["", "## 声明符号的实际出现", "",
                  "> 口径：按标识符文本全仓搜索（git 仓用 `git grep`，非 git 仓遍历文件；"
                  "只数源码，文档、配置与 `.trustee/` 不算；整词匹配，`UserEvent` 不算 "
                  "`Event` 的一次出现），跨语言不保证全覆盖；只用来发现数量级差异。",
                  "> 点号符号（`Class.method`）在源码里通常不连写，按字面量 grep 恒为 0；"
                  "这类退到末段成员名再数一次；`Class.__init__`/`__new__` 退到归属类名"
                  "（构造处写的是类名）；其余 dunder 是协议钩子，grep 数到的是定义不是"
                  "调用点，标 `—` 不判。文件路径或证据产物（`index.html`、`*.png`）本身"
                  "不是代码符号，不按调用方计数，标 `—`。`口径` 列写明数的是哪个词。",
                  "", "| 符号 | 设计申报 | 实际文件数 | 口径 | 判定 |", "|---|---|---|---|---|"]
        for row in declared[:12]:
            sym = row["sym"]
            declared_file = (row.get("file") or "").strip()
            is_file_sym = bool(FILE_SYM_RE.search(sym)) or bool(ARTIFACT_RE.search(declared_file))
            hits, how = ([], "—") if is_file_sym else _symbol_probe(sym)
            real, want = len(hits), row.get("callers", -1)
            if how == "—":
                how, flag = "—", "—"
            elif want < 0 or not real:
                flag = "—"
            elif real > want + 1:
                flag = f"⚠ 申报少 {real - want} 处：设计阶段没查全调用点"
            else:
                flag = "—"
            real_text = "—" if how == "—" else str(real)
            lines.append(f"| `{sym}` | {want if want >= 0 else '未填'} | {real_text} | "
                         f"{how or '—'} | {flag} |")
    dupes = duplicates_against_repo(wo_text, declared) if wo_text else []
    if dupes:
        lines += ["", "## 已有同名实现", "",
                  "> 口径：只认**定义式**（`class` / `struct` / `func` / `def` / `type` …），"
                  "不认引用；同一名字被引用多处是正常的。命中只说明「别处已经有这个实现」，"
                  "是不是重复、该复用还是该改名，由审查判断，不由脚本判。",
                  "> 这一节存在的原因：新增的那一份在 diff 里，已有的那一份在 diff 外。"
                  "只看 diff 的审查在结构上看不见它。",
                  "", "| 符号 | 声明位置 | 另有定义 | 判定 |", "|---|---|---|---|"]
        for sym, where, hit in dupes[:8]:
            lines.append(f"| `{sym}` | {where} | `{hit}` | ⚠ 别处已有同名实现：确认不是第二份 |")
        if len(dupes) > 8:
            lines += ["", f"> 另有 {len(dupes) - 8} 个同类命中未逐条列出，"
                          "需要时按上表口径自行全仓搜索核。"]
    spread = structural_spread(src)
    grouped: dict[str, list[tuple[str, str, str]]] = {}
    for concern, f, ln in spread:
        grouped.setdefault(concern, []).append((concern, f, ln))
    # 只有一个文件命中的不列：那时本来就没有「分散」，列出来只是噪音。
    multi = {k: v for k, v in grouped.items() if len({f for _, f, _ in v}) >= 2}
    if multi:
        lines += ["", "## 结构原语分散", "",
                  "> 口径：文本匹配，不是语义分析。命中不等于越界——两处各有理由也是常见答案；",
                  "> 但**同一类结构原语散在多个文件里**这件事本身要有人看过。",
                  "> 这一节存在的原因：审查者手里只有 diff 与本轮契约，「两个类都在管队列」",
                  "> 在 diff 里只是两行，在结构上却是同一件事有了两个持有者。",
                  "", "| 关注点 | 文件数 | 位置 | 判定 |", "|---|---|---|---|"]
        for concern, hits in sorted(multi.items()):
            where = "、".join(f"`{f}:{ln}`" for _, f, ln in hits[:4])
            if len(hits) > 4:
                where += f" 等 {len(hits)} 处"
            files_n = len({f for _, f, _ in hits})
            lines.append(f"| {concern} | {files_n} | {where} | "
                         f"⚠ 同一件事散在 {files_n} 个文件：说清谁唯一持有，或谁不做 |")
    # 全局现状：入度 + 同期别人改过同一批文件。
    # 「两个 PR 各自绿、合起来错」在任一 PR 的 diff 里都看不出来——它不在 diff 里，
    # 在 diff 与 diff 之间。脚本能给的只有坐标：谁还被引用、谁同期动过同一批文件。
    inbound = inbound_counts(src)
    par = parallel_changes(src)
    lines += ["", "## 全局现状", "",
              "> 只看 diff 会漏两件事：这段代码在整仓里被谁用，以及同期别人动过同一批文件没有。",
              "> 入度按文件名主干全仓搜索计数（git 仓用 `git grep`，非 git 仓遍历文件），"
              "口径粗糙，只用来看数量级。",
              "", "| 文件 | 被引用 | 判定 |", "|---|---|---|"]
    for f in src:
        n = inbound.get(f, -1)
        lines.append(f"| `{f}` | {'—' if n < 0 else n} | "
                     f"{'⚠ 引用方多：改签名前先看清谁在用' if n >= 5 else '—'} |")
    lines += ["", "### 同期改动（主干上有、本轮还没有的提交，动过同一批文件的）", "",
              "> 这些改动与本轮 diff 从未一起验证过：两边各自的测试都绿，合并后才知道。",
              "> 空表 = 这一批文件在本轮开工后没有别人动过。"]
    if par:
        lines += ["", "| 提交 | 说明 | 命中的文件 |", "|---|---|---|"]
        for sha, subj, touched in par[:8]:
            lines.append(f"| `{sha}` | {subj} | {'、'.join(f'`{x}`' for x in touched[:3])}"
                         f"{' 等' if len(touched) > 3 else ''} | ⚠ 与它同期改同一批文件："
                         "合并后是否仍然成立，要有人确认 |")
    else:
        lines += ["", "| （无） | — | — |"]

    # 用户当次加的约束：实现者不会主动提，需求文档里也没有它。
    # 这里不判「让开了没有」（脚本判不了语义），只保证它出现在审查者眼前，
    # 并且 review.md 的外部输入一节必须逐条交代——和另外五项同一个机制。
    cons = constraint_rows()
    if cons:
        lines += ["", "## 本轮约束（用户当次加的，不是原文里的）", "",
                  "> 来源 `.trustee/CHARTER/constraints.md`。审查必须逐条说明"
                  "实现有没有让开；写「不影响」也要指出凭什么。",
                  "", "| ID | 约束 | 登记时间 | 判定 |", "|---|---|---|---|"]
        for cid, text_, at in cons:
            lines.append(f"| `{cid}` | {text_} | {at} | ⚠ 这条约束在实现里让开了吗 |")
    out = paths.resolve("review-input.md")
    flagged = sum(1 for ln in lines if "⚠" in ln)
    if not write:
        print(f"[DRY-RUN] 审查外部输入（预检只算不落盘）→ 将写 "
              f"{paths.display('review-input.md')}（{flagged} 项需要处置）")
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[OK] 审查外部输入 → {paths.display('review-input.md')}"
          f"（{flagged} 项需要处置）")
    if flagged:
        # 不再逐项列举：每加一类输入就要改这句话一次，而它已经漏过一轮。
        print("       这些是实现者不会主动说的：改动在需求里对应哪一条、没有测试的改动、"
              "测试文件的删改（删断言 / 加 skip）、返工热点、申报少掉的调用方、"
              "别处已有的同名实现、散在多个文件的结构原语、同期别人动过同一批文件、"
              "以及用户当次加的约束。")


# ── 状态封印：让「手改 state.json」留下痕迹 ─────────────────────────
# 1.2.0 及之前，"只有 loopctl 能改状态"是约定不是机制：enter 只读 gates[x].result
# 和产物 sha，这两样都能直接写进 JSON。实测过——手写一份 state.json，两个内容为
# "什么都没验"的产物，就能 enter DONE，status 还显示 gate: pass。
#
# 这里做两件事，成本都很低：
#   1. history 每条带 prev 哈希成链，删/改中间任何一条都会断链；
#   2. 汇总所有可裁决字段的摘要做 seal，改 gates/attempts 而不追加事件就会对不上。
# 它防的是"顺带改"，不是"读完源码再重算"——后者需要密钥，会让 CI 与迁移都变复杂，
# 不在本版范围。文档里明说这个边界，不宣称它是密码学保证。
SEALED_FIELDS = ("version", "feature", "policy", "slots", "attempts", "deny",
                 "escalation", "pendings", "rules", "l0", "acceptance")
# 跨版本核对通过这类"不是问题但要让人知道"的事实，由 load() 打一行 NOTE。
CHAIN_NOTES: list[str] = []


def _canon(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _digest_with(state: dict, fields: tuple[str, ...]) -> str:
    """按给定字段集算摘要（缺字段按 None 计入）——口径必须显式传，不许隐式取当前全集。"""
    return _sha(_canon({k: state.get(k) for k in fields}))


def material_digest(state: dict) -> str:
    return _digest_with(state, SEALED_FIELDS)


def seal(state: dict) -> None:
    """重算哈希链并盖封印。save() 每次都会调用。"""
    prev = ""
    for entry in state.get("history") or []:
        entry.pop("h", None)
        entry["h"] = _sha(prev + _canon(entry))
        prev = entry["h"]
    state["head"] = prev
    state["seal"] = material_digest(state)


def verify_chain(state: dict) -> tuple[list[str], bool]:
    """返回 (问题清单, 是否已封印)。

    没有 seal/head = 1.3.0 之前写的旧文件：只提示，不算失败，
    下次写入时自动建立基线（否则升级当天所有人都会被自己的旧状态拦住）。
    """
    if not state.get("seal") or not state.get("head"):
        return [], False
    problems: list[str] = []
    allowed = set(SEALED_FIELDS) | {"history", "head", "seal", "updated_at",
                                    "charter", "intake"}
    extra = sorted(set(state) - allowed)
    if extra:
        problems.append(f"出现未知字段 {', '.join(extra)} — state 文件在 loopctl 之外被改过")
    prev = ""
    for i, entry in enumerate(state.get("history") or [], 1):
        body = {k: v for k, v in entry.items() if k != "h"}
        if entry.get("h") != _sha(prev + _canon(body)):
            problems.append(f"history 第 {i} 条（{entry.get('event')} @ {entry.get('at')}）"
                            "校验失败 — 该条被改过、插入过或删除过")
        prev = entry.get("h") or ""
    if state.get("head") != prev:
        problems.append("head 与 history 末条不一致 — 结尾的事件被摘掉了")
    if state.get("seal") != material_digest(state):
        problems.append("槽位放行/尝试次数/状态在最后一次事件之后被改动过")
    return problems, True


# ── 测试日志的来源 ───────────────────────────────────────────────────
# 1.2.0 及之前，gate 收到的 --test-log 就是一个文本文件，没有任何东西证明它来自
# 一次真实执行；把基线复制成当前就能过闸门（gate-formats 里那条用例本身就是证据）。
# 1.3.0 起，这些阶段记 pass 必须有 sidecar（runtests.py 产出），否则只能显式降级。
PROVENANCE_STATES = ("SURVEY", "IMPLEMENT", "VERIFY")
META_SUFFIX = ".meta.json"


def provenance_problems(log_path: str) -> list[str]:
    """检查日志旁边有没有可信的来源戳。返回阻塞原因（空 = 通过）。

    来源戳证明「这份日志来自一次真实执行、字节没被改过」，不是「执行全绿」：
    - 基线（SURVEY）本来就可以带既有失败——那是动手前的事实，逼它绿只会逼出删用例；
    - 当前日志（IMPLEMENT/VERIFY）带失败时交给 replay_gate 比基线裁决：基线既有失败
      可以留下并如实登记，新增失败 / 回归照样否决。
    这里只拦一种假日志：exit != 0 却在日志里解析不到任何失败用例——命令本身没跑对，
    或输出不是逐 case 日志，不能拿来当证据。
    """
    p = Path(log_path)
    meta_path = Path(str(p) + META_SUFFIX)
    if not meta_path.exists():
        return [
            f"{log_path} 旁边没有 {meta_path.name} — 这份日志无法证明来自一次真实执行",
            "        用执行器重跑并生成来源戳：",
            f"          loopctl.py gate <槽位|阶段> pass --run-checks（或 runtests.py --out {log_path}）",
            "        确已在 CI 跑过：显式降级 --trust-log --note '日志来源'，"
            "它会长期显示在 status 里",
        ]
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as ex:
        return [f"{meta_path.name} 无法解析: {ex}"]
    problems: list[str] = []
    if meta.get("log_sha") != sha256_file(p):
        problems.append(
            f"{meta_path.name} 记录的 log_sha 与当前日志不一致 — 日志在该次执行之后被改过")
    if meta.get("exit") != 0:
        try:
            from replay_gate import detect_cases
            cases, _ = detect_cases(p.read_text(encoding="utf-8", errors="ignore"), "auto", None)
        except Exception:
            cases = {}
        failed = [n for n, st in cases.items() if st == "FAIL"]
        if not failed:
            problems.append(
                f"该次执行 exit {meta.get('exit')}，但日志里解析不到失败用例 — "
                "命令本身可能没跑对，或输出不是逐 case 日志；这样的日志不能当证据")
    return problems


def gate_stale(state: dict, name: str | None = None) -> str:
    """门禁放行后产物又被改过？返回失效原因，否则空串。

    没有这一步，"门禁 pass"只证明"某个时刻某次运行通过了"，
    而文档在那之后可以被随意修改，旧的绿灯继续为新版本背书。
    """
    gate = gate_of(state, name)
    if not gate or gate.get("result") != "pass":
        return ""
    # 一个状态可能绑定多份产物（DESIGN 同时管 workorders.md 与 gwt.md）。
    # 只记最后一份会让先前那份在放行后被随意改动——旧绿灯继续为它背书。
    recorded = gate.get("artifacts") or []
    if not recorded and gate.get("artifact"):
        recorded = [{"path": gate["artifact"], "sha": gate.get("artifact_sha", "")}]
    for item in recorded:
        art, sha = item.get("path") or "", item.get("sha") or ""
        if not art or not sha:
            continue
        p = Path(art)
        if not p.exists():
            return f"产物已不存在: {art}"
        if fingerprint(p) != sha:
            return f"产物在放行后被修改: {art}（放行时 {sha}，现在 {fingerprint(p)}）"
    return ""


def cmd_init(args) -> int:
    if state_read_path().exists() and not args.force:
        print(f"[SKIP] 已存在 {state_read_path()}；如需重建加 --force")
        return 1
    mode = getattr(args, "mode", None) or DEFAULT_MODE
    plan = getattr(args, "acceptance", None) or DEFAULT_ACCEPTANCE_PLAN
    state = {
        "version": 4,
        "feature": args.feature,
        "policy": {"mode": mode, "acceptance": plan},
        "slots": {},
        "attempts": {},
        "deny": {},
        "escalation": None,
        "rules": [],
        "history": [],
        "acceptance": None,
    }
    log(state, "init", feature=args.feature, mode=mode, acceptance_plan=plan)
    save(state)
    print(f"[OK] 初始化 {args.feature} → CHARTER（mode={mode}，acceptance={plan}）；"
          f"下一步：{gate_hint('CHARTER')}（gate 会自己跑工具链探针）")
    return 0


def cmd_mode(args) -> int:
    """查看或设置工作方式：执行模式（multi / single）与 DONE 后独立验收（yes / no）。"""
    state = load_loop()
    value = (getattr(args, "value", "") or "").strip().lower()
    if value and value not in MODES:
        print(f"[ERROR] 未知执行模式 {args.value}；合法值: {', '.join(MODES)}")
        return 1
    new_plan = getattr(args, "acceptance", None)
    if not value and new_plan is None:
        cur = current_mode(state)
        plan = acceptance_plan(state)
        print(f"mode  : {cur} — {MODE_LABEL[cur]}")
        for m in MODES:
            print(f"  {m}: {MODE_LABEL[m]}{' ←当前' if m == cur else ''}")
        print(f"accept: {plan} — {ACCEPTANCE_PLAN_LABEL[plan]}")
        print("  yes: " + ACCEPTANCE_PLAN_LABEL["yes"])
        print("  no : " + ACCEPTANCE_PLAN_LABEL["no"])
        print("  设置: loopctl.py mode multi|single [--acceptance yes|no] [--note '为什么换']")
        return 0
    note = getattr(args, "note", "") or ""
    old_mode = current_mode(state)
    old_plan = acceptance_plan(state)
    mode_changed = bool(value) and value != old_mode
    plan_changed = new_plan is not None and new_plan != old_plan
    if not mode_changed and not plan_changed:
        msg = f"[OK] 未变化：mode={old_mode}，独立验收={old_plan}"
        if value and value != old_mode:
            msg = f"[OK] 执行模式已是 {value}（{MODE_LABEL[value]}）"
        print(msg)
        return 0
    if mode_changed:
        policy_of(state)["mode"] = value
        log(state, "mode", frm=old_mode, to=value, note=note)
    if plan_changed:
        policy_of(state)["acceptance"] = new_plan
        log(state, "acceptance-plan", frm=old_plan, to=new_plan, note=note)
    save(state)
    if mode_changed:
        print(f"[OK] 执行模式：{old_mode} → {value}（{MODE_LABEL[value]}）")
        if value == "single":
            print("     独立角色产物写「- 独立性：降级 — 原因：单 agent 模式」；"
                  "status / next / view 不再把降级当作告警")
        else:
            print("     各角色改由独立 subagent 身份承担；已有产物若仍是降级声明，"
                  "status / next 会标「独立性未保证」")
    if plan_changed:
        print(f"[OK] 交付独立验收：{old_plan} → {new_plan}（{ACCEPTANCE_PLAN_LABEL[new_plan]}）")
        if current_stage(state) == "DONE" and not state.get("acceptance"):
            print("     DONE 之后按新选择走：要验收就 accept --artifact，不做就 accept --skip")
    return 0


def cmd_brief(args) -> int:
    """按角色生成派单 brief，并卡住「顺序不对 / 前置槽位还没产出」。

    为什么不是主 Agent 手写 brief：输入清单与禁读清单最容易漏，而漏一份输入就是
    漏一条信息；更糟的是阶段内顺序（三视角 → Spec Writer、Surveyor → 挑战者、
    Designer → Coder 单元）只靠对话约定时，模型会提前开工。角色表在脚本里，brief
    由表与槽位表生成；前置槽位产物没落盘就拒绝吐 brief——顺序与输入都不再靠记忆。
    """
    state = load_loop()
    cur = current_stage(state)
    key = args.task
    spec = TASK_SPECS[key]
    if cur == "BLOCKED":
        print("[DENY] 当前处于 BLOCKED，等待人工回答；不能派单")
        print("       先 loopctl.py status 看问题，loopctl.py answer <字母> 回答后再继续")
        return 1
    if spec["stage"] != cur:
        print(f"[DENY] 当前阶段是 {cur}，{key}（{spec['title']}）属于 {spec['stage']} — "
              "顺序不能跳。先完成当前阶段槽位门禁。")
        print(f"       当前阶段角色键：{' / '.join(stage_tasks(cur)) or '—'}")
        return 1

    unit = (getattr(args, "unit", "") or "").strip().upper() or None
    units: dict[str, str] = {}
    if spec.get("unit"):
        units = workorder_units()
        if not unit:
            print(f"[DENY] {key} 必须带 --unit DS-xx（一次只做一个设计单元）")
            print(f"       workorders.md 里的设计单元：{'、'.join(units) or '（解析不到，先检查 DESIGN 产出）'}")
            return 1
        if unit not in units:
            print(f"[DENY] {unit} 不在 workorders.md 的设计单元里：{'、'.join(units) or '（空）'}")
            return 1
        plan, done, _ = units_progress(state)
        if key == "code-reviewer":
            # 代码审查者的前置是 Coder 已写完本单元记录（由下面的 prereq_unit 卡），
            # 所以「单元已写」不能当拒绝条件；只在审查已闭环时拒绝。
            if code_review_phase(unit) == "closed":
                print(f"[DENY] {unit} 的代码审查已闭环（{role_slot_rel(key, unit)}）；"
                      f"下一步：loopctl.py gate {_unit_slot_id(unit)} pass")
                return 1
        elif unit in done:
            fixed = bool(getattr(args, "fix", False)) and key == "coder"
            if fixed and not slot_ok(state, _unit_slot_id(unit)):
                ph = code_review_phase(unit)
                if ph == "fix":
                    pass                # 按代码审查发现返修未放行的单元
                elif ph == "missing":
                    print(f"[DENY] {unit} 还没有 `## 代码审查` 节 — 先派代码审查者："
                          f"loopctl.py brief code-reviewer --unit {unit}")
                    return 1
                elif ph == "recheck":
                    print(f"[DENY] {unit} 的代码审查待复核（处置已齐）— 派代码审查者复核："
                          f"loopctl.py brief code-reviewer --unit {unit}")
                    return 1
                else:
                    print(f"[DENY] {unit} 的代码审查已闭环，无需返修 — 下一步："
                          f"loopctl.py gate {_unit_slot_id(unit)} pass")
                    return 1
            else:
                rest = [u for u in plan if u not in done]
                nxt = f"下一单元：{rest[0]}（loopctl.py brief coder --unit {rest[0]}）" if rest else \
                      "全部单元已通过门禁"
                print(f"[DENY] {unit} 已完成（{role_slot_rel(key, unit)} 已过门禁）；{nxt}")
                return 1

    # 前置槽位：阶段内顺序的项目外化（两种模式同一规则：产物没落盘不派单）。
    plan_units, done_units, _ = units_progress(state) if spec.get("unit") else ([], [], None)
    prereq_slots: list[tuple[str, str, str]] = []      # (label, slot_id, why)
    for pk in spec.get("prereq", []):
        prereq_slots.append((pk, role_slot_id(pk), "前置角色"))
    if spec.get("unit") and unit:
        for dep in workorder_deps(unit, units):
            prereq_slots.append((f"{key}（{dep}）", role_slot_id(key, dep), "上游单元"))
        for pk in spec.get("prereq_unit", []):
            prereq_slots.append((f"{pk} 的本单元记录", role_slot_id(pk, unit), "待审查的本单元产出"))
    missing: list[tuple[str, str]] = []
    prereq_lines: list[str] = []
    for label, sid, why in prereq_slots:
        label_txt = paths.display(sid, run_root())
        probs = _slot_handoff_problems(sid) if (paths.slot_def(sid) or {}).get("handoff") else (
            [] if paths.resolve(sid, run_root()).exists()
            else [f"缺少槽位产物 {label_txt}"])
        if probs:
            missing.append((f"{label}（{why}）", label_txt))
        else:
            prereq_lines.append(f"   · {label_txt}（{label}）")
    if missing:
        print("[DENY] 前置槽位尚未产出合规产物，不能派单（顺序由槽位输入保证）：")
        for label, rel in missing:
            print(f"  - 缺 {label}：{rel}")
        print("       先给前置角色派单、按其角色卡产出并写出产物（含交接节），再回来跑这条 brief")
        return 1

    card = str(paths.SKILL_ROOT / spec["card"])
    slot_id = role_slot_id(key, unit)
    d = paths.slot_def(key if not spec.get("unit") else key) or {}
    print(f"[BRIEF] {key} — {spec['title']}（{cur}{' · ' + unit if unit else ''}）")
    print(f"1 角色卡：{card}")
    print("   — 先读卡、按卡执行；主 Agent 不得口头改写职责")
    print(f"2 本次目标：{cur} · {spec['title']}" + (f" · 只做 {unit}" if unit else ""))
    print("3 输入清单：")
    for n in spec["inputs"]:
        p = paths.resolve(n, run_root())
        sd = paths.slot_def(n) or {}
        mark = "" if p.exists() else ("（可选，未产出）" if sd.get("optional") else " [缺]")
        print(f"   · {paths.display(n, run_root())}{mark}")
    if prereq_lines:
        print("   前置槽位产物（先读，必须逐条承接）：")
        for ln in prereq_lines:
            print(ln)
    print(f"   禁读（独立性）：{spec['forbidden']}")
    print(f"4 产出槽位：{paths.display(slot_id, run_root())}")
    if key == "code-reviewer":
        print(f"   落笔：只在这个文件里追加/更新 `## {CODE_REVIEW_HEADING}` 节（`- 独立性：` / "
              "`### 发现` / 发现有待处置时由 Coder 写 `### 处置`、复核时写 `- 复核：` 行）；"
              "不改其他节、不改源码")
    elif d.get("handoff") or (paths.slot_def(slot_id) or {}).get("handoff"):
        if str(slot_id).startswith("SPEC-perspective-"):
            print("   交接体：产物里的 `## 理解条目` 表（| P-xx | … |），Spec Writer 直接读三份归一")
        else:
            print(f"   交接：产物末尾 `## {HANDOFF_HEADING}` 四节：{' / '.join(HANDOFF_SECTIONS)}")
        print("   — 关键发现 / 未决风险 / 对下游的约束必须写进产物，不能只在对话里说")
    if key == "coder" and getattr(args, "fix", False):
        print("   返修范围：只处理 `## 代码审查` 的发现并写 `### 处置` 行；不越单元边界、不改契约；"
              "修不掉的写「不修：理由」，P0/P1 只能「已修」或「关掉：原判不成立」")
        for ln in _cr_open_finding_lines(unit or ""):
            print(f"     {ln}")
    print(f"   读者与形态：{spec['outputs']}")
    print(f"   校验器：{spec['validators']}")
    print("5 完成判据：按角色卡「完成判据与上报出口」；产物写完并预检后交回，由主 Agent 记槽位门禁"
          f"（{gate_hint(slot_id)}）")
    if spec.get("unit") and unit:
        rest = [u for u in plan_units if u not in done_units and u != unit]
        print(f"   单元进度：已通过 {len(done_units)}/{len(plan_units)}"
              + (f"（{'、'.join(done_units)}）" if done_units else "") + f"；本次 {unit}"
              + (f"；之后 {' → '.join(rest)}" if rest else ""))
        log(state, "unit-start", unit=unit)
        save(state)
    return 0


def cmd_status(args) -> int:
    # status 用不验链的方式读：状态被改坏时，它恰恰是唯一还能说清"坏在哪"的命令。
    state = load(verify=False)
    CHAIN_NOTES.clear()
    chain_problems, _ = verify_chain(state)
    for note in CHAIN_NOTES:
        print(f"[NOTE] {note}")
    if not args.json and not chain_problems and sweep(state):
        # 只有链是好的才落盘结算：链坏了还 save 会把「被改过」这件事顺带修好。
        save(state)
    if args.json:
        print(json.dumps(state, ensure_ascii=False, indent=2))
        return 0
    cur = current_stage(state)
    attempts = (state.get("attempts") or {}).get(cur, 0)
    print(f"feature : {state['feature']}")
    print(f"stage   : {cur}")
    mode = current_mode(state)
    print(f"mode    : {mode}（{MODE_LABEL[mode]}）")
    plan = acceptance_plan(state)
    print(f"plan    : 启动选择 独立验收={plan}（{ACCEPTANCE_PLAN_LABEL[plan]}）")
    if cur not in ("BLOCKED", "DONE"):
        insts = stage_slot_instances(cur)
        ok = [x for x in insts if slot_ok(state, x)]
        pending = [x for x in insts if x not in ok]
        print(f"slots   : 本阶段必过 {len(insts)} 个，通过 {len(ok)}/{len(insts)}"
              + (f"（{'、'.join(ok)}）" if ok else ""))
        for x in pending:
            rec = slot_record(state, x)
            why = ("失效（需重跑门禁）：" + slot_stale(state, x)) if rec.get("result") == "pass" else slot_verdict(state, x)
            print(f"          - {x}：{why}")
            print(f"            修正后: {gate_hint(x)}")
        for part in ledger_pending(state, cur):
            if part == "RS" and "traceability.md" in pending:
                continue
            print(f"          - traceability.md（共享账本「{part}」节）：未登记或已修改")
            print(f"            修正后: {gate_hint(cur)}")
    if cur == "IMPLEMENT":
        up, ud, uc = units_progress(state)
        if up:
            print(f"units   : 设计单元 已完成 {len(ud)}/{len(up)}"
                  + (f"（{'、'.join(ud)}）" if ud else "")
                  + (f"；当前 {uc}" if uc else "")
                  + (f"；未完成 {' → '.join(x for x in up if x not in ud)}"
                     if len(ud) < len(up) else "；全部完成"))
    print(f"attempts: {attempts}/{MAX_ATTEMPTS}")
    denied = (state.get("deny") or {}).get(cur, 0)
    if denied:
        print(f"denied  : {denied}/{MAX_DENY}（记 pass 被门禁拦下的次数）")
    print(f"reworks : {len(self_reworks(state))}/{MAX_REWORKS}（整轮止损：上次人介入后 AI 自驱回退）")
    print(f"metrics : {metrics_line(state)}")
    ind = independence_notes(state)
    if ind:
        print("独立    : 独立性未保证")
        for n in ind:
            print(f"          {n}")
    elif mode == "single":
        print("独立    : 单 agent 模式（用户指定）— 独立性按降级处理，不标未保证")
    unverified: list[str] = []
    for d in paths.SLOTS:
        if d["stage"] not in ("IMPLEMENT", "VERIFY"):
            continue
        recs: list[dict] = []
        rec0 = (state.get("slots") or {}).get(d["id"])
        if isinstance(rec0, dict):
            if d.get("block") == "per_unit":
                recs = [r for r in (rec0.get("units") or {}).values() if isinstance(r, dict)]
            else:
                recs = [rec0]
        for r in recs:
            prov = r.get("provenance")
            if isinstance(prov, dict) and prov.get("verified") is False:
                src_ = prov.get("source") or "未写来源"
                if src_ not in unverified:
                    unverified.append(src_)
    if unverified:
        print(f"日志来源: 未经验证（{'；'.join(unverified)}）— 交付说明里必须如实写明")
    if cur == "DONE" or state.get("acceptance"):
        print(f"accept  : {acceptance_text(state)}")
    problems, sealed = verify_chain(state)
    if problems:
        print("chain   : 校验失败 — 状态文件在 loopctl 之外被改过")
        for p in problems:
            print(f"          {p}")
        print("          手改的 pass 不认；用 loopctl.py reset 重来")
    elif not sealed:
        print("chain   : 未封印（旧文件；下次写入时建立基线）")
    else:
        print(f"chain   : 完好（{len(state.get('history') or [])} 条事件，head {state['head'][:8]}）")
    pend = state.get("pendings") or []
    if cur == "DONE":
        settled = [p for p in pend if p.get("status") == "adopted"]
        if settled:
            print(f"settled : {len(settled)} 项可逆决策按默认值落地（"
                  + "、".join(p.get("id", "?") for p in settled) + "）")
        fb_n = _feedback_count()
        if fb_n:
            print(f"feedback: {fb_n} 条执行建议（{paths.TRUSTEE_DIR}/{paths.FEEDBACK_NAME}）")
    if pend:
        openp = [p for p in pend if p.get("status") == "open"]
        settled = len(pend) - len(openp)
        tail = f"（另有 {settled} 项已结算）" if settled else ""
        print(f"pendings: {len(openp)} 项待否决{tail}")
        for p in openp:
            print(f"  [{p['id']}] {p['question']} → 默认 {p['default']}，截止 {p['deadline']}")
    if state.get("escalation"):
        esc = state["escalation"]
        print(f"escalate: {esc['question']}")
        for i, opt in enumerate(esc["options"]):
            if isinstance(opt, dict):
                print(f"  [{opt['label']}] {opt['text']}")
            else:                                   # 旧 state 兼容
                print(f"  [{_label(i)}] {opt}")
    if state.get("rules"):
        print(f"rules   : {len(state['rules'])} 条已沉淀")
    strays = stray_files()
    if strays:
        print(f"stray   : {len(strays)} 个非本轮文件（view 看清单）— 不参与门禁")
        print(f"          收进归档位: loopctl.py archive <路径>  → {paths.TRUSTEE_DIR}/{paths.ARCHIVE_DIR}/")
    return 0


# 每个槽位由哪个脚本裁决：槽位 id → (必需文件, [命令 argv...])。
# 记 pass 时**必须实际执行**，不能只验文件存在——否则 gate 就成了"AI 说它跑过了"
# 的登记处。只登记有真实校验器的槽位；其余槽位由 run_state_checks 的阶段级检查兜底。
ARTIFACT_CHECKS = {
    "spec.md": (
        ["spec.md"],
        [["check_spec.py", "spec.md"], ["check_granularity.py", "spec.md"]],
    ),
    "perspective-merge.md": (
        ["perspective-merge.md"],
        [["check_convergence.py", "perspective-merge.md", "--part", "merge"]],
    ),
    "reality-audit.md": (
        ["reality-audit.md"],
        [["check_reality.py", "reality-audit.md", "--spec", "spec.md"]],
    ),
    "survey-ledger.md": (
        ["survey-ledger.md", "reality-audit.md"],
        [["check_survey.py", "survey-ledger.md", "reality-audit.md"]],
    ),
    "workorders.md": (
        ["workorders.md", "traceability.md"],
        [["check_units.py", "workorders.md", "traceability.md"],
         ["check_granularity.py", "workorders.md"]],
    ),
    "gwt.md": (
        ["gwt.md", "traceability.md", "workorders.md"],
        [["check_units.py", "gwt.md", "traceability.md"],
         ["check_granularity.py", "gwt.md"],
         # L2/L3 由 workorders / gwt 的块头派生：追溯表缺节、挂错 parent、孤儿、
         # 覆盖缺口在 DESIGN 出口就要拦住，不能拖到 VERIFY 才算。
         ["rollup_coverage.py", "traceability.md",
          "--units", "workorders.md", "--gwt", "gwt.md"]],
    ),
    "evidence.md": (
        ["evidence.md", "spec.md"],
        [["check_evidence.py", "evidence.md", "spec.md", "changed.txt"]],
    ),
    "review.md": (
        ["review.md"],
        [["check_review.py", "review.md"]],
    ),
    "convergence.md": (
        ["convergence.md"],
        [["check_convergence.py", "convergence.md"]],
    ),
    "backcheck.md": (
        ["backcheck.md", "traceability.md", "spec.md", "raw.md"],
        [["check_backcheck.py", "backcheck.md", "traceability.md", "spec.md"]],
    ),
    "acceptance.md": (
        ["acceptance.md"],
        [["check_acceptance.py", "acceptance.md"]],
    ),
    "sources.md": (
        ["sources.md"],
        [["check_sources.py", "sources.md"]],
    ),
    # 以下槽位的裁决由 run_state_checks（阶段级）或专门的 gate 检查承担
    "commands.md": (["commands.md"], []),
    "SPEC-perspective-a.md": (["SPEC-perspective-a.md"], []),
    "SPEC-perspective-b.md": (["SPEC-perspective-b.md"], []),
    "SPEC-perspective-c.md": (["SPEC-perspective-c.md"], []),
    "traceability.md": (["traceability.md"], []),
    "baseline_tests.txt": (["baseline_tests.txt"], []),
    "current_tests.txt": (["current_tests.txt"], []),
    "IMPLEMENT-<DS>.md": (["IMPLEMENT-<DS>.md"], []),
}


def _slot_files(slot_id: str) -> list[Path]:
    """槽位产物的实际落盘路径（逐仓槽位按仓展开）。"""
    name = expand_slot_id(slot_id)
    d = paths.slot_def(slot_id) or {}
    root = run_root()
    if d.get("block") == "per_repo":
        return [paths.repo_target(name, r, root) for r in repos_now(root)]
    return [paths.resolve(name, root)]


def _slot_display(slot_id: str) -> str:
    root = run_root()
    return "、".join(str(p.relative_to(root)) if p.is_relative_to(root) else str(p)
                    for p in _slot_files(slot_id))


def run_artifact_checks(slot_id: str, state: dict | None = None) -> list[str]:
    """跑槽位对应的校验器。返回阻塞原因列表（空 = 全部通过）。"""
    d = paths.slot_def(slot_id) or {}
    reasons: list[str] = []
    if d.get("handoff"):
        reasons.extend(_slot_handoff_problems(slot_id))
    files = _slot_files(slot_id)
    missing = [f for f in files if not f.exists()]
    if missing:
        if d.get("optional"):
            return reasons
        return reasons + [f"缺少槽位产物 {_slot_display(slot_id)} — 先产出再记 pass"]
    if d.get("block") == "per_repo":
        return reasons
    unit = paths.unit_id_of(slot_id) if paths.is_unit_slot(slot_id) else None
    key = paths.UNIT_SLOT_ID if unit else slot_id
    spec = ARTIFACT_CHECKS.get(key)
    if not spec:
        return reasons + [f"没有为 {slot_id} 登记校验器 —— 未知槽位不能获得放行"
                          f"（已登记: {', '.join(sorted(ARTIFACT_CHECKS))}）"]
    required, cmds = spec
    for n in required:
        rn = expand_slot_id(n, unit)
        if not paths.resolve(rn, run_root()).exists():
            reasons.append(f"缺少 {paths.display(rn, run_root())} —— {slot_id} 的裁决依赖它，不能单独放行")
    if reasons:
        return reasons
    # 校验器的参数也要走统一解析：落点在 .trustee/<阶段>/ 下。
    resolved_cmds = [
        [argv[0], *[paths.display(a, run_root())
                    if (a in paths.ARTIFACT_NAMES or paths.is_unit_slot(a)
                        or (paths.slot_def(a) or {}).get("id") == a) else a
                    for a in argv[1:]]]
        for argv in cmds
    ]
    return reasons + run_scripts(resolved_cmds)


def _feedback_count() -> int:
    fb = paths.trustee_file(paths.FEEDBACK_NAME, run_root())
    try:
        return sum(1 for ln in fb.read_text(encoding="utf-8").splitlines()
                   if ln.startswith("- "))
    except OSError:
        return 0


def settle_on_done(state: dict) -> None:
    """VERIFY 收口进入 DONE 时的交付结算（`gate VERIFY pass` 收口时执行）。

    三件必须在交付那一刻做的事：未到期的可逆默认值按默认落地并逐条列出（人看报告时
    是唯一能推翻的时点）；报 advice 累计条数；按启动选择登记验收（no → skipped）。
    """
    landed = open_pendings(state)
    for p in landed:
        p["status"], p["how"] = "adopted", "enter-done"
        p["resolved_at"] = now()
        log(state, "veto-adopted", id=p["id"], adopted=p["default"])
    if landed:
        print(f"[NOTE] {len(landed)} 项可逆决策按默认值落地（否决窗口未到，交付时一并列出）：")
        for p in landed:
            print(f"       {p['id']} {p['question']} → {_opt_text(p, p['default'])}")
        print("       要改: loopctl.py veto <ID> --choose <字母>（会回到提出它的那个阶段重做）")
    n_fb = _feedback_count()
    if n_fb:
        print(f"[NOTE] 本次记下 {n_fb} 条执行建议（{paths.display(paths.FEEDBACK_NAME, run_root())}）"
              "——只改 loop 本身，要不要沉淀成规则由你决定")
    if state.get("acceptance"):
        return
    plan = acceptance_plan(state)
    if plan == "no":
        state["acceptance"] = {"result": "skipped",
                               "note": "启动时选择不做独立验收", "at": now()}
        log(state, "accept-skip", note="启动时选择不做独立验收")
        print("[NOTE] 启动时选择不做独立验收 → 已记为跳过（不影响交付结论）；"
              "要补做仍可产出 .trustee/DONE/acceptance.md 后 "
              "loopctl.py accept --artifact .trustee/DONE/acceptance.md")
    else:
        print("[NOTE] 启动时选择要独立验收：让未参与实现的独立 subagent 按 "
              "references/VERIFY/acceptance-card.md 产出 .trustee/DONE/acceptance.md，")
        print("       然后 loopctl.py accept --artifact .trustee/DONE/acceptance.md"
              "（改主意用 loopctl.py mode --acceptance no）")


def cmd_accept(args) -> int:
    """DONE 之后的可选独立验收：记录一次独立 subagent 的验收结论，或显式跳过。

    它不是第七道门禁：交付在 `gate VERIFY pass` 收口时已经完成，验收不阻塞交付，也不写 gates。
    它把「跑完之后要不要再用 subagent 验收一次」变成一条有记录的显式选择：
      - 要做 → 独立 subagent 按 assets/VERIFY/acceptance.template.md 产出 acceptance.md，
               check_acceptance 裁决记录格式与结论一致性，登记 artifact + sha；
      - 不做 → --skip --note 留下为什么不做。
    结论「不通过」也登记（这是真发现）；随后的回退按归桶走 `loopctl.py rework <目标>`。
    """
    state = load_loop()
    cur = current_stage(state)
    if cur != "DONE":
        print(f"[DENY] 可选交付验收只在 DONE 之后进行；当前是 {cur}")
        print("       交付前的工作验收属于 VERIFY（evidence / review / convergence / backcheck），"
              "按 next 推进即可")
        return 1
    if args.skip:
        note = (args.note or "").strip() or "用户选择跳过"
        state["acceptance"] = {"result": "skipped", "note": note, "at": now()}
        log(state, "accept-skip", note=note)
        save(state)
        print(f"[OK] 已跳过独立交付验收：{note}（不影响交付结论）")
        return 0
    if not args.artifact:
        print("[ERROR] 给 --artifact <验收记录路径>，或用 --skip 跳过")
        return 1
    ap = Path(args.artifact)
    if not ap.is_absolute() and not ap.exists():
        cand = run_root() / args.artifact
        if cand.exists():
            ap = cand
    if not ap.exists():
        print(f"[ERROR] --artifact 指向的验收记录不存在: {args.artifact}")
        return 1
    if ap.name != "acceptance.md":
        print(f"[DENY] 验收记录文件名必须是 acceptance.md（当前 {ap.name}）— "
              "照 assets/VERIFY/acceptance.template.md 写，落 .trustee/DONE/acceptance.md")
        return 1
    blocking = run_artifact_checks("acceptance.md")
    if blocking:
        print(f"[DENY] {ap.name} 未通过验收记录裁决：")
        for r in blocking:
            print(f"  - {r}")
        return 1
    from check_acceptance import verdict
    conclusion = verdict(ap.read_text(encoding="utf-8"))
    result = {"通过": "pass", "有保留": "pass-with-reservations",
              "不通过": "fail"}.get(conclusion, "")
    if not result:
        print("[DENY] 验收记录里读不出结论（应为 `- 结论：通过 | 有保留 | 不通过`）")
        return 1
    try:
        rel = ap.resolve().relative_to(run_root().resolve()).as_posix()
    except ValueError:
        rel = str(ap)
    sha = fingerprint(ap)
    state["acceptance"] = {"result": result, "conclusion": conclusion,
                           "artifact": rel, "sha": sha, "at": now(),
                           "note": args.note or ""}
    log(state, "accept", result=result, conclusion=conclusion,
        artifact=rel, sha=sha, note=args.note or "")
    save(state)
    if result == "fail":
        print(f"[RESULT] 独立交付验收已登记：不通过（{rel} @{sha}）")
        print("         交付结论不成立：按发现开回退重跑 — "
              "loopctl.py rework <SPEC|SURVEY|DESIGN|IMPLEMENT> --reason '<根因与归桶>'")
        return 0
    print(f"[OK] 独立交付验收已登记：{conclusion}（{rel} @{sha}）")
    if result == "pass-with-reservations":
        print("[NOTE] 有保留 — 交付说明里必须如实写出未验证项与保留理由")
    return 0


# 门禁拒绝时保留的失败输出：总上限 / 开头行数 / 结尾行数（结论多在末尾）
_DENY_KEEP_LINES = 60
_DENY_HEAD = 30
_DENY_TAIL = 29


def run_scripts(cmds: list) -> list[str]:
    """逐个跑裁决脚本；任一 exit≠0 即记为阻塞原因。"""
    reasons = []
    for argv in cmds:
        script = paths.script(argv[0])
        if not script.exists():
            reasons.append(f"校验器不存在: {script} —— 缺了裁决者的放行没有意义")
            continue
        proc = subprocess.run([sys.executable, str(script), *argv[1:]],
                              capture_output=True, text=True)
        if proc.returncode != 0:
            body = (proc.stdout + proc.stderr).strip()
            # 失败原因常在输出末尾（rollup_coverage 这类报告先铺数字、最后才下结论）。
            # 只留前几行等于门禁在最难的时候不说话：长输出保留头尾，中间标明省略。
            lines = body.splitlines()
            if len(lines) > _DENY_KEEP_LINES:
                dropped = len(lines) - _DENY_HEAD - _DENY_TAIL
                lines = (lines[:_DENY_HEAD] + [f"…（中间省略 {dropped} 行）"]
                         + lines[-_DENY_TAIL:])
            reasons.append(f"{argv[0]} exit {proc.returncode}:\n" +
                           "\n".join("        " + ln for ln in lines))
        elif proc.stdout.strip():
            # 通过也可能有话说：上限类判据已降为 [WARN]，不打印等于没降级只有降噪；
            # replay_gate 通过时还要列出仍在的基线既有失败——「放行」不等于「全绿」。
            # 这里曾试过按关键词只留提醒行，结果把后者滤掉了：校验器的输出里
            # 哪些行是例行数字、哪些是交付说明必须照抄的，只有校验器自己知道。
            # 整篇打印的代价是几 KB 上下文；滤掉一句要紧话的代价是交付说明失实。
            for ln in proc.stdout.strip().splitlines():
                print(f"    {ln}")
    return reasons


def print_symbol_summary() -> None:
    """设计出口把「新增了几层、几个只有一个调用方」摆成一行。

    门禁判不了"这层该不该存在"——那是判断，不是格式。但真实项目里四层抽象被逐轮删掉
    （一个封装、一个解析器、两个键），共同原因不是没人审，是**从来没人一次看见全貌**。
    这一行不拦谁，只把"否掉它"的成本从"写完再删"降到"看一眼"。

    这是提示不是判据：读不出来就不打，绝不因为它让门禁变红。
    """
    try:
        wo = paths.resolve("workorders.md")
        if not wo.exists():
            return
        from check_units import symbol_rows
        rows = symbol_rows(wo.read_text(encoding="utf-8"))
    except Exception:
        return
    if not rows:
        return
    solo = [(u, s) for u, s, n in rows if n == 1]
    names = solo or [(u, s) for u, s, _ in rows]
    shown = "，".join(f"{s}（{u}）" for u, s in names[:6])
    if len(names) > 6:
        shown += f" 等 {len(names)} 个"
    if solo:
        print(f"[INFO] 新增对外符号 {len(rows)} 个，其中只有 1 个调用方的 {len(solo)} 个：{shown}")
        print("       删掉它，调用点会更复杂吗？答不上就是多余的一层。现在否掉，比写完再删便宜。")
    else:
        print(f"[INFO] 新增对外符号 {len(rows)} 个：{shown}")


def print_review_evidence_summary() -> None:
    """VERIFY 出口把「哪些维度是跑过的、哪些只是读过的」摆成一行。

    门禁判不了审得准不准。但它能让「八个维度全靠读码」这件事当场可见——
    读码读得出被吞的异常，读不出竞态、时序、资源泄漏，那只有跑能验。
    """
    try:
        rv = paths.resolve("review.md")
        if not rv.exists():
            return
        from check_review import evidence_mix        # noqa: PLC0415
        ran, read = evidence_mix(rv)
    except Exception:
        return
    if not (ran or read):
        return
    print(f"[INFO] 质量证据：跑过 {ran} 个维度 / 只读过 {read} 个")
    if ran == 0:
        print("       一个维度都没有可执行检查覆盖 — 并发、时序、泄漏读不出来，只能跑出来")


# 每个状态除了产物自检之外，还必须在**项目真实状态**上过一遍。
# 只验产物的话，VERIFY 可以在"测试全红"的代码上放行——那正是 1.2.0 之前的老洞。
def registered_baseline_changes() -> list[str]:
    """从 gwt.md 的 REG 块里读出「按新规则应当改变」的基线用例。

    豁免必须写在验收契约里，不能在命令行临时给：写在文档里，review 时看得见，
    事后也答得出"是哪条规则让它变的"。
    """
    gwt = paths.resolve("gwt.md")
    if not gwt.exists():
        return []
    text = gwt.read_text(encoding="utf-8", errors="ignore")
    return [m.group(1) for m in
            re.finditer(r"基线变更[：:]\s*([\w.:/\-]+)\s*[—\-：:]\s*.{6,}", text)]


def check_l0_anchor(state: dict) -> list[str]:
    """L0 原文被改过吗？指纹来自 kickoff，纯 inline 需求无文件可比时跳过。"""
    l0 = state.get("l0") or {}
    src = l0.get("path") or ""
    want = l0.get("sha256") or ""
    if not want or not src or not Path(src).is_file():
        return []
    actual = hashlib.sha256(Path(src).read_bytes()).hexdigest()
    if actual != want:
        return [f"L0 原文已变更: {src}\n"
                f"        登记指纹 {want[:16]}…，当前 {actual[:16]}…\n"
                "        L0 是只读锚：要么改回原文，要么在 charter.md 的变更记录里"
                "登记这次变更并重跑 kickoff，不能直接继续。"]
    return []


def slot_state_checks(slot_id: str, state: dict, logs: dict[str, str] | None = None) -> list[str]:
    """槽位在项目真实状态上的检查：只验产物不够，VERIFY 不能在测试全红的代码上放行。

    按槽位的 `gate` 键分派：同一个裁决器对应同一段检查，阶段由槽位表给出。
    """
    d = paths.slot_def(slot_id) or {}
    gate = d.get("gate") or "none"
    target = paths.stage_for(slot_id) or ""
    reasons: list[str] = []
    logs = {paths.norm_repo(k): v for k, v in (logs or {}).items() if v}

    if target == "CHARTER":
        reasons.extend(check_l0_anchor(state))

    if gate == "toolchain_probe":
        # 启动门禁的问题只有一个：现在能不能自动验收。探针自己会实测 test 槽位。
        probe = paths.script("toolchain-probe.py")
        if not probe.exists():
            return [f"探针不存在: {probe} —— commands.md 门禁没有裁决者"]
        proc = subprocess.run([sys.executable, str(probe), "--root", "."],
                              capture_output=True, text=True)
        body = (proc.stdout + proc.stderr).strip()
        if proc.returncode == 2:
            # 还没有命令契约。立项阶段放行，但把三个问题摆出来——门禁不猜默认命令，
            # 也不拦着绿地项目立项；它只是不允许"没问过用户"被当成"已经问过了"。
            print("[WARN] 还没有命令契约，按绿地项目处理：")
            for ln in body.splitlines():
                print("       " + ln)
            print("       用户不回答时，自己读构建文件试出命令并标注『agent 探测，未确认』。")
            print("       SURVEY 硬性要求 --test-log，那时必须已经有能跑的 test。")
        elif proc.returncode != 0:
            reasons.append("命令契约实测未通过（test 没有可用的裁决依据）：\n" +
                           "\n".join("        " + ln for ln in body.splitlines()[-14:]) +
                           "\n        把 test 命令改到能跑并能解析出用例，或让用户给出他机器上那条命令，"
                           "再重跑 CHARTER。没有可自动执行且可解析的 test，VERIFY 只能退回问人。")

    if gate == "check_l0":
        # L0→L1 的裁决不能等到 VERIFY：那时分母来自 AI 自己写的矩阵。
        if not paths.resolve("traceability.md").exists():
            reasons.append("缺少 traceability.md — L0→L1 原子化与承接没有裁决对象；"
                           "SPEC 阶段必须产出 L0 清单、解释契约与链接表")
        else:
            cmd = ["check_l0.py", paths.display("traceability.md")]
            src = (state.get("l0") or {}).get("path") or ""
            if src and Path(src).is_file():
                cmd += ["--source", src]
            if paths.resolve("spec.md").exists():
                cmd += ["--spec", paths.display("spec.md")]
            reasons.extend(run_scripts([cmd]))

    if gate == "check_reality":
        # 事实回译必须在 SURVEY 就做：reality-audit.md 里"调用方 1 处 / 基线 128 passed"
        # 这类声称如果等到 VERIFY 才核对，中间 DESIGN/IMPLEMENT 全部建在假现状上。
        if paths.resolve("reality-audit.md").exists():
            cmd = ["verify_evidence.py", paths.display("reality-audit.md"), "."]
            for repo in sorted(logs):
                cmd += ["--test-log", logs[repo]]
            cmd += _at_args(repo_bases(state, "survey_base"))
            reasons.extend(run_scripts([cmd]))

    if gate == "check_gwt":
        # SURVEY → DESIGN 的承接：reality-audit 里每个调整项的 `- 回归契约：REG-xx`
        # 必须在 gwt.md 有对应 REG 块（且挂同一个 C-xx）。check_reality 的 gwt 交叉校验
        # 过去只在夹具里手跑、门禁没接——漏写 REG 会一路留到 VERIFY 才暴露。
        if paths.resolve("reality-audit.md").exists():
            cmd = ["check_reality.py", paths.display("reality-audit.md"),
                   paths.display("gwt.md")]
            if paths.resolve("spec.md").exists():
                cmd += ["--spec", paths.display("spec.md")]
            reasons.extend(run_scripts([cmd]))

    if gate in ("coder_unit", "check_evidence"):
        reasons.extend(_replay_checks(state, logs, target))

    if gate == "coder_unit":
        # 单元出口的代码审查：结构可核——独立性、发现、处置、复核；质量本身由审查者判。
        reasons.extend(code_review_problems(slot_id))

    if gate == "check_evidence":
        # 完成度反推与证据核验都属 VERIFY 的裁决范围，不再只写在文档里。
        if paths.resolve("traceability.md").exists():
            # 链接 L1→L2 / L2→L3 由 DESIGN 产物派生（workorders / gwt 的块头 parent），
            # 不在 traceability.md 里再手写一份。
            cmd = ["rollup_coverage.py", paths.display("traceability.md")]
            if paths.resolve("reality-audit.md").exists():
                cmd.append(paths.display("reality-audit.md"))
            cmd += ["--units", paths.display("workorders.md"), "--gwt", paths.display("gwt.md")]
            reasons.extend(run_scripts([cmd]))
        else:
            reasons.append("缺少 traceability.md —— 完成度无法反推")
        if paths.resolve("survey-ledger.md").exists() and paths.resolve("reality-audit.md").exists():
            reasons.extend(run_scripts([[
                "check_survey.py", paths.display("survey-ledger.md"),
                paths.display("reality-audit.md")]]))
        if paths.resolve("reality-audit.md").exists():
            base_recs2 = log_records(state, "baseline_log")
            cmd = ["verify_evidence.py", paths.display("reality-audit.md"), "."]
            for repo in sorted(base_recs2):
                p = (base_recs2.get(repo) or {}).get("path") or ""
                if p:
                    cmd += ["--test-log", p]
            # 数字必须按 SURVEY 那一刻的源码核：那时写的「命中 0 处」是对的，
            # 用交付时的代码重数只会得到「勘察失实」这一条假结论。
            cmd += _at_args(repo_bases(state, "survey_base"))
            reasons.extend(run_scripts([cmd]))
    return reasons


def _replay_checks(state: dict, logs: dict[str, str], target: str) -> list[str]:
    """回归裁决：基线日志 vs 当前日志逐条比（新增失败一律否决）。"""
    reasons: list[str] = []
    base_recs = log_records(state, "baseline_log")
    cur_recs = log_records(state, "current_log")
    names = sorted(set(base_recs) | set(logs) | set(repos_now()))
    multi = len(names) > 1 or names != ["."]
    if not base_recs:
        reasons.append("没有基线日志可用 —— 回归裁决无从执行。\n"
                       "        先重跑 SURVEY 门禁并登记基线：\n"
                       f"        {gate_hint('baseline_tests.txt')}")
        return reasons
    changed = registered_baseline_changes()
    for repo in names:
        tag = f"端仓 {repo} " if multi else ""
        base = (base_recs.get(repo) or {}).get("path") or ""
        if not base:
            reasons.append(f"{tag}没有基线日志可用 —— 回归裁决无从执行。\n"
                           "        先重跑 SURVEY 门禁并登记基线：\n"
                           f"        {gate_hint('baseline_tests.txt')}")
            continue
        cur = logs.get(repo) or (cur_recs.get(repo) or {}).get("path") or ""
        if not Path(base).exists():
            reasons.append(f"{tag}基线日志不存在: {base}")
            continue
        if not cur or not Path(cur).exists():
            cur_text = cur or "current_tests.txt"
            reasons.append(f"{tag}当前测试日志不存在: {cur_text} —— 先跑 test-log 槽位导出\n"
                           f"        {gate_hint('current_tests.txt')}")
            continue
        # --require-green：验收的标准是「现在全绿」，
        # 只比「旧的全部还绿」会放行"新增用例挂红灯"的实现。
        cmd = ["replay_gate.py", base, cur, "--require-green"]
        if changed:
            cmd += ["--allow-changed", ",".join(dict.fromkeys(changed))]
        before = len(reasons)
        reasons.extend(run_scripts([cmd]))
        if multi:
            for i in range(before, len(reasons)):
                reasons[i] = f"[{repo}] {reasons[i]}"
    return reasons


def _at_args(bases: dict[str, str]) -> list[str]:
    """把按仓基线 → verify_evidence.py 的 --at 参数。

    单仓写 `--at <sha>`（老行为不变）；多仓逐仓 `--at <repo>=<sha>`，由
    verify_evidence 按仓各铺一份快照后叠到需求根视图上。
    """
    bases = {paths.norm_repo(k): v for k, v in (bases or {}).items() if v}
    if not bases:
        return []
    if set(bases) <= {"."}:
        return ["--at", bases["."]]
    out: list[str] = []
    for repo, sha in sorted(bases.items()):
        if sha:
            out += ["--at", f"{repo}={sha}"]
    return out


def _escalation(target: str, n: int, note: str) -> dict:
    return {
        "question": f"{target} 连续 {n} 次未通过门禁：{note or '原因未记录'}",
        "options": [
            {"label": "A", "text": "继续在本阶段修（需给出新假设）", "action": "stay"},
            {"label": "B", "text": f"回退到上一阶段（{paths.back_to(target) or '上一阶段'}）修正规格/设计",
             "action": "rework"},
            {"label": "C", "text": "人工接手", "action": "handoff"},
        ],
        "recommend": "A",
        "state": target,
        "at": now(),
    }


HUMAN_TOUCH = ("answer", "veto", "veto-confirmed", "amend", "constrain")
INDEP_ARTIFACTS = (
    ("review.md", "审查"),
    ("evidence.md", "验证"),
    ("convergence.md", "收敛"),
    ("survey-ledger.md", "独立挑战"),
    ("backcheck.md", "回看"),
)


def _history(state: dict) -> list[dict]:
    return state.get("history") or []


def self_reworks(state: dict) -> list[dict]:
    """上次人工介入之后 AI 自己发起的回退（用户 amend/constrain 的强制重跑不算）。"""
    hist = _history(state)
    start = 0
    for i, h in enumerate(hist):
        if h.get("event") in HUMAN_TOUCH:
            start = i + 1
    return [h for h in hist[start:]
            if h.get("event") == "rework" and h.get("via") != "user"]


def run_metrics(state: dict) -> dict:
    """从 append-only history 现算的四个数（status / view 固定输出，不另开命令）。"""
    hist = _history(state)
    gate_ev = [h for h in hist if h.get("event") in ("gate_pass", "gate_fail", "gate_deny")]
    first: dict[str, str] = {}
    for h in gate_ev:
        st = h.get("target") or h.get("stage") or h.get("state") or ""
        if st and st not in first:
            first[st] = h.get("event", "")
    passed = {h.get("target") or h.get("stage") or h.get("state")
              for h in hist if h.get("event") == "gate_pass"}
    passed.discard("")
    rw = [h for h in hist if h.get("event") == "rework"]
    return {
        "gate_total": len(gate_ev),
        "first_pass": len({st for st in passed if first.get(st) == "gate_pass"}),
        "passed_states": len(passed),
        "escalations": sum(1 for h in hist if h.get("event") in ("blocked", "escalate")),
        "reworks": len(rw),
        "reworks_self": len(self_reworks(state)),
        "rework_dist": dict(Counter(h.get("target") or "?" for h in rw)),
    }


def metrics_line(state: dict) -> str:
    m = run_metrics(state)
    dist = " · ".join(f"{k} {v}" for k, v in sorted(
        m["rework_dist"].items(), key=lambda kv: (-kv[1], kv[0])))
    return ("门禁 {n} 次（一次通过 {a}/{b} 阶段）· 升级 {e} 次 · 回退 {r} 次".format(
                n=m["gate_total"], a=m["first_pass"], b=m["passed_states"],
                e=m["escalations"], r=m["reworks"])
            + (f"（{dist}）" if dist else ""))


def independence_notes(state: dict | None = None) -> list[str]:
    """现有产物里与当前执行模式不符的独立性声明。只读声明格式，不判声明真假。

    - multi（多身份 subagent）：独立角色产物声明为降级 / 未声明 = 独立性未保证；
    - single（单 agent，用户指定）：降级是如实声明、不告警；声明「独立」反而与模式
      不符（同一个 agent 不可能独立于自己），未声明照旧告警。
    """
    mode = current_mode(state or {})
    notes: list[str] = []
    for name, role in INDEP_ARTIFACTS:
        p = paths.resolve(name)
        if not p.exists():
            continue
        try:
            level, detail = lexicon.parse_independence(p.read_text(encoding="utf-8"))
        except OSError:
            continue
        if level == "degraded":
            if mode == "multi":
                notes.append(f"{name}（{role}）为降级（同上下文）：{detail}")
        elif level == "independent":
            if mode == "single":
                notes.append(f"{name}（{role}）声明为独立，但当前是单 agent 模式 — "
                             "与模式不符（应写「降级 — 原因：单 agent 模式」）")
        else:
            notes.append(f"{name}（{role}）独立性未声明")
    return notes


def _budget_escalation(origin: str, used: int) -> dict:
    return {
        "question": (f"整轮回退已达上限 {used}/{MAX_REWORKS}：停止自愈，"
                     "按未完成交付收尾还是人工接手？"),
        "options": [
            {"label": "A", "text": "人工接手：给出新假设/新方向后回到本阶段继续", "action": "stay"},
            {"label": "B", "text": "按未完成交付收尾：保留失败面与下一步建议，不再继续",
             "action": "handoff"},
        ],
        "recommend": "A",
        "state": origin,
        "kind": "budget",
        "at": now(),
    }


def _failed_evidence_items() -> list[str]:
    """best-effort：从 evidence.md 表格里挑出标了 FAIL 的条目 ID。"""
    p = paths.resolve("evidence.md")
    if not p.exists():
        return []
    out: list[str] = []
    try:
        for ln in p.read_text(encoding="utf-8").splitlines():
            s = ln.strip()
            if not s.startswith("|") or "FAIL" not in s:
                continue
            cells = [c.strip().strip("`") for c in s.strip("|").split("|")]
            if cells and re.fullmatch(r"(?:RQ|RS|CT|E2E|AC|DS)[\w.-]*", cells[0]):
                out.append(cells[0])
    except OSError:
        return []
    return list(dict.fromkeys(out))


def _unfinished_lines(state: dict) -> list[str]:
    """整轮止损时的「未完成交付」失败面：卡在哪 / 哪条没过 / 已试什么 / 下一步。"""
    hist = _history(state)
    esc = state.get("escalation") or {}
    layer = esc.get("state") or current_stage(state)
    rec = slot_record(state, layer) if paths.slot_def(layer) else {}
    reason = ""
    for h in reversed(hist):
        if h.get("event") in ("gate_fail", "gate_deny") \
                and (h.get("target") or h.get("state")) == layer:
            reason = h.get("note") or h.get("reason") or ""
            break
    if rec:
        why = f"（门禁 {rec.get('result', '未通过')}" + (f"：{reason}" if reason else "") + "）"
    else:
        why = f"（{reason}）" if reason else ""
    failed = _failed_evidence_items()
    rws = self_reworks(state)
    dist = Counter(h.get("target") or "?" for h in rws)
    fails = sum(1 for h in hist if h.get("event") in ("gate_fail", "gate_deny"))
    lines = [
        f"[UNFINISHED] 本次未完成交付 — 整轮回退已达上限 {MAX_REWORKS} 次，停止自愈",
        f"  - 卡在: {layer}{why}",
        "  - 未通过的验收项: " + ("、".join(failed) if failed else "—（见失败原因与 evidence.md）"),
        f"  - 已试: 回退 {len(rws)} 次（"
        + " · ".join(f"{k} {v}" for k, v in dist.most_common())
        + f"）；门禁失败/被拦 {fails} 次",
    ]
    for h in rws[-3:]:
        r = str(h.get("reason") or "")[:80]
        lines.append(f"      · 退回 {h.get('target', '?')}：{r or '（未写原因）'}")
    lines.append("  - 下一步: 不写完成、不进 DONE；人工看失败面与 `.trustee/` 产物，"
                 "给新方向后 `loopctl.py answer A` 继续，或 `answer B` 按未完成交付收尾")
    return lines


def record_deny(state: dict, target: str, reason: str, dry: bool = False) -> None:
    """内容不合格的拦截也计入失败预算。

    与 gate fail 的差别只是「谁先发现问题」：fail 是 AI 主动承认，deny 是门禁当场
    逮到。无人值守时后者才是常态，所以它必须同样能触发升级——否则「连败三次强制
    转人工」只对本来就愿意认输的 AI 生效，而那恰好是最不需要这条护栏的情形。

    用法错误（少了 --artifact、阶段不支持 --run-checks）不计数：那是调用方式错，
    报错后下一句就能改对，不该消耗预算。

    dry=True（预检）：只报告"正式记 gate 会在这里被拦"，不写 state、不计连败。
    """
    # 裁决器的失败原因是多行文本；压成一行再记，否则它会顺着 escalation 流进
    # status 和选择题里，把「一句话说清要人定什么」撑成一段日志。
    reason = " ".join(str(reason).split())[:160]
    if dry:
        print(f"[DRY-RUN] 正式记 gate 会被拦下（并计一次连败）：{reason}")
        print("          预检不写 state、不计连败；修好后重跑预检，或去掉 --dry-run 正式记。")
        return
    n = state.setdefault("deny", {}).get(target, 0) + 1
    state["deny"][target] = n
    log(state, "gate_deny", target=target, attempt=n, reason=reason)
    if n < MAX_DENY:
        save(state)
        if n >= MAX_ATTEMPTS - 1:
            # 从这里开始给「换个阶段试」的建议：同一阶段第 4 次失败，多半是根因不在这里。
            print(f"[STALL] {target} 已连续 {n} 次被拦下。若根因在上一阶段，rework 比原地再试省一轮：")
            print("        loopctl.py rework <SPEC|SURVEY|DESIGN|IMPLEMENT> "
                  "--reason '根因与归桶结论'")
        return
    state["escalation"] = _escalation(target, n, reason)
    log(state, "blocked", target=target, attempts=n)
    save(state)
    print(f"[BLOCKED] {target} 连续 {n} 次被门禁拦下 → 已升级，等待人工回答")
    print("          现在需要的是一个新假设，而不是又一次重跑：loopctl.py answer <A|B|C>")


def cmd_gate(args) -> int:
    state = load()
    raw = str(args.slot or "").strip()
    result = (getattr(args, "result", None) or "pass").lower()
    if result not in ("pass", "fail"):
        print("[ERROR] 门禁结果只能是 pass 或 fail")
        return 1
    dry = bool(getattr(args, "dry_run", False))
    if dry and result != "pass":
        print("[ERROR] --dry-run 只用于预演 pass 能否放行；记 fail 不预检")
        return 1
    cur = current_stage(state)
    stage_alias = raw.upper() in STAGES_PURE
    if stage_alias:
        target = raw.upper()
        if target == "DONE":
            print("[DENY] DONE 是终点：交付已完成；可选验收用 loopctl.py accept --skip "
                  "或 gate acceptance.md pass")
            return 1
        if target != cur:
            print(f"[ERROR] 当前阶段是 {cur}，不能记录 {target} 的门禁")
            return 1
        targets = [x for x in stage_slot_instances(target) if not slot_ok(state, x)]
        ledger_gap = ledger_pending(state, target)
        if not targets and not ledger_gap:
            print(f"[OK] {target} 的必过槽位均已通过；下一步：loopctl.py next")
            return 0
        if ledger_gap and not targets:
            # 产物槽位都还 ok，只有共享账本里本阶段的节待重记：
            # 借道本阶段的代表性产物触发阶段级裁决（内容没变就不算重新裁决下游）
            trigger = LEDGER_REFRESH_SLOT.get(target)
            if trigger:
                targets = [trigger]
    else:
        slot = paths.slot_of(raw)
        if not slot:
            print(f"[ERROR] 未知槽位 {raw}；可用：{', '.join(paths.SLOT_IDS)}"
                  f"（或阶段名 {' / '.join(STAGES_PURE)} 一次裁决本阶段全部待过槽位）")
            return 1
        target = paths.stage_for(slot) or ""
        if target == "DONE":
            if cur != "DONE":
                print(f"[ERROR] 当前阶段是 {cur}；DONE 的可选验收槽位只在交付后登记")
                return 1
        elif target != cur:
            print(f"[ERROR] 当前阶段是 {cur}，{slot} 属于 {target} — 顺序不能跳")
            return 1
        targets = [slot]

    if dry:
        print(f"[DRY-RUN] {target} 预检：跑与正式 gate 相同的裁决，但不写 state、"
              "不计连败、不落 changed.txt / review-input.md")

    # 裸文件名也走统一解析：新布局在 .trustee/<阶段>/。
    raw_logs = [str(x) for x in (args.test_log or []) if str(x).strip()]
    delivery = repos_now()
    repos = [paths.norm_repo(r) for r in (args.repo or []) if str(r).strip()]
    if not repos:
        repos = delivery
    for r in repos:
        prob = paths.repo_problem(Path.cwd(), r)
        if prob:
            print(f"[ERROR] {prob}")
            return 1
    explicit_logs, log_err = (distribute_logs(raw_logs, repos) if raw_logs else ({}, ""))
    if log_err:
        print(f"[ERROR] {log_err}")
        return 1

    # --run-checks / --run-tests：真跑一遍，日志与来源戳一起产出。
    # 这是唯一能证明"日志来自真实执行"的路径；其余路径只能靠 sidecar 或显式降级。
    # SURVEY 基线一经登记就是那一刻源码的事实：重记 SURVEY 门禁（产物改动/级联重跑）
    # 不能拿当前代码把基线日志覆盖成实现后的结果。已有基线时不再自动重跑，
    # 日志走下面「用上次登记的那份」回填路径。
    reuse_survey = (result == "pass" and target == "SURVEY"
                    and bool(log_records(state, "baseline_log")))
    if reuse_survey and (args.run_checks or args.run_tests):
        print("[NOTE] SURVEY 基线已登记 — 复用已登记的基线日志（不重跑：当前代码已不是"
              "基线那一刻，重跑会把基线覆盖成实现后的结果）")
    checks: list[str] = []
    if result == "pass" and not reuse_survey:
        if args.run_checks:
            # build / lint / test 各证明一件事，不能互相顶替：
            #   build 证明能产出产物；lint 证明没有把已知的坏形状又写一遍；test 证明行为对
            checks = ["build", "test-log"]
            if target == "VERIFY":
                checks.append("lint")
        elif args.run_tests:
            checks = ["test-log"]
        elif target == "SURVEY":
            # 基线是后面所有「新增几条」的分母。不在这里钉住，VERIFY 的 lint / build
            # 结论就没有对照物。只跑 lint 与 build：test 的基线有自己的来源（--test-log）。
            try:
                from runtests import contract_path_command      # noqa: PLC0415
                for slot in ("lint", "build"):
                    if any(contract_path_command(Path("."), slot, r) for r in repos):
                        checks.append(slot)
            except Exception:              # 契约读不出来时退回原行为，不阻断检查
                checks = []
    provenance: dict | None = None
    if checks and target not in PROVENANCE_STATES:
        print(f"[ERROR] --run-checks / --run-tests 只用于 {'/'.join(PROVENANCE_STATES)} —"
              " 这些阶段才拿执行结果做裁决")
        return 1
    logs: dict[str, str] = dict(explicit_logs)
    if target in PROVENANCE_STATES and checks:
        from runtests import contract_path_command       # noqa: PLC0415
        runner = paths.script("runtests.py")
        multi = len(repos) > 1 or repos != ["."]
        for repo in repos:
            tag = f" · {repo}" if multi else ""
            for slot in checks:
                if slot in ("lint", "build") and target == "SURVEY":
                    name = f"{slot}-baseline.txt"
                else:
                    name = {"build": "build.txt", "lint": "lint.txt"}.get(slot) or (
                        "baseline_tests.txt" if target == "SURVEY" else "current_tests.txt")
                slot_cmd = contract_path_command(Path("."), slot, repo)
                if slot == "test-log" and not slot_cmd:
                    slot_cmd = contract_path_command(Path("."), "test", repo)
                if not slot_cmd:
                    print(f"[SKIP] {slot}{tag} 未在命令契约里配置 — 证据包里要写"
                          f"「{slot}：未配置：<为什么>」")
                    continue
                if slot == "test-log" and repo in explicit_logs:
                    out = explicit_logs[repo]
                else:
                    out = paths.display(paths.repo_target(name, repo, Path.cwd()))
                if not runner.exists():
                    print(f"[ERROR] 执行器不存在: {runner} — 没有它就只能靠 --test-log 自我证明")
                    return 1
                print(f"[RUN] 执行 {slot}（{target}{tag}）→ {out}")
                cmd = [sys.executable, str(runner), "--root", ".", "--slot", slot,
                       "--out", out]
                if repo != ".":
                    cmd += ["--repo", repo]
                proc = subprocess.run(cmd)
                if proc.returncode != 0:
                    if slot == "test-log":
                        if target == "SURVEY":
                            print(f"[WARN] 基线测试 exit {proc.returncode} — 基线照样登记；"
                                  "reality-audit 的基线结果必须如实写出失败数"
                                  "（既有失败不算本轮回归，但不得写成全绿）")
                        else:
                            print(f"[WARN] 当前测试 exit {proc.returncode} — 日志保留，"
                                  "是否放行交给 replay_gate：只允许基线既有失败留下，"
                                  "新增失败一律否决")
                    if slot == "test-log":
                        pass          # 已在上面按阶段给出 WARN；失败归属交给 replay_gate
                    elif slot == "lint" and target != "SURVEY" and proc.returncode not in (126, 127):
                        print(f"[NOTE] lint 退出码 {proc.returncode} — 有告警是常态，"
                              "是否放行看「本轮新增」而不是总数；日志已留。")
                    elif slot in ("lint", "build") and target == "SURVEY":
                        print(f"[WARN] {slot}{tag} 基线没建成（exit {proc.returncode}）— 契约需要修；"
                              "没有分母时 VERIFY 只能说清「本轮改动文件上的告警」，判不了全局新增。")
                    else:
                        print(f"[DENY] {slot}{tag} 没通过（exit {proc.returncode}）— 日志留下了，"
                              "但它不能作为放行依据")
                        print("        先把失败修掉；没过就记 pass，等于让闸门自己骗自己。")
                        record_deny(state, target, f"{slot}{tag} exit {proc.returncode}", dry=dry)
                        return 1
                if slot == "test-log":
                    logs[repo] = out
                if slot == "lint" and target == "VERIFY":
                    base = paths.display(paths.repo_target("lint-baseline.txt", repo, Path.cwd()))
                    if not Path(base).exists():
                        print(f"[WARN] 没有 lint 基线（{base}）— 把本次结果当作基线建一份。"
                              "下一次起就只比新增，不比总数。")
                        Path(base).parent.mkdir(parents=True, exist_ok=True)
                        Path(base).write_text(Path(out).read_text(encoding="utf-8"),
                                              encoding="utf-8")

    # 红线：改写已推送的历史是这条流水线上唯一回滚不了的操作。
    if result == "pass" and not git_redline_allowed(state):
        rewritten = git_history_rewrite()
        if rewritten:
            print(f"[DENY] 已推送的历史被改写了：上游 {rewritten} 不再是 HEAD 的祖先 —")
            print("       这可能是 rebase / amend 已推送的提交 / force push。它是本轮唯一")
            print("       回滚不了的动作：别人的分支、CI 跑过的提交都对不上了。")
            print("       若用户明确同意过，把这条写下来再重跑：")
            print(f"         loopctl.py rule \"允许改写已推送历史：<原因>\" --scope git")
            record_deny(state, target, "检测到已推送历史被改写", dry=dry)
            return 1

    # 暂存区：diff 只说明工作区改过什么，**进历史的是暂存区**。
    if result == "pass":
        commit_reasons, commit_notes = check_commit_scope(state)
        for note in commit_notes:
            print(f"[WARN] {note}")
        if commit_reasons:
            print("[DENY] 暂存区与这一轮该提交的东西对不上：")
            for r in commit_reasons:
                print(f"  - {r}")
            record_deny(state, target, "暂存区含未申报或产物文件", dry=dry)
            return 1

    # IMPLEMENT 出口：把"这一轮到底改了哪些文件"算成清单，交 VERIFY 与边界表对账。
    if result == "pass" and target == "IMPLEMENT":
        write_changed_list(state, write=not dry)
        scope_reasons, scope_notes = check_design_scope(state)
        for note in scope_notes:
            print(f"[WARN] {note}")
        if scope_reasons:
            print("[DENY] 设计声明与实际改动对不上：")
            for r in scope_reasons:
                print(f"  - {r}")
            record_deny(state, target, "设计声明与改动清单不符", dry=dry)
            return 1
        if design_declared_files():
            print("[OK] 设计声明的文件与本轮源码改动对得上")
        write_review_input(state, write=not dry)

    recorded_logs: dict[str, dict] = {}
    fallback_repos: set[str] = set()
    if result == "pass" and target in ("IMPLEMENT", "VERIFY", "SURVEY"):
        recorded_logs = log_records(
            state, "baseline_log" if target == "SURVEY" else "current_log")
        for repo, rec in recorded_logs.items():
            if repo not in logs and rec.get("path"):
                logs[repo] = rec["path"]
                fallback_repos.add(repo)

    if result == "pass" and target == "SURVEY" and not logs:
        print("[ERROR] SURVEY 记 pass 必须带 --test-log <基线日志>")
        print("        基线是后面所有回归裁决的唯一输入。不在这里钉住，"
              "IMPLEMENT/VERIFY 就无从证明『原本通过的还在』。")
        print(f"        一条命令同时跑测试与写日志（推荐）: {gate_hint('SURVEY')}")
        return 1

    # 日志来源：比测试日志的三个阶段记 pass 必须能证明日志来自真实执行。
    if result == "pass" and target in PROVENANCE_STATES:
        if not logs:
            print(f"[ERROR] {target} 记 pass 必须有一份当前测试日志：带 --test-log，"
                  "或先 --run-checks 跑一遍")
            print("        没有日志就没有回归裁决；空着记 pass 等于让闸门给自己签放行。")
            return 1
        missing_logs = [r for r in delivery if r not in logs]
        if missing_logs:
            print(f"[ERROR] {target} 记 pass 需要每个交付仓都有测试日志 — 还缺端仓: "
                  + "、".join(missing_logs))
            print("        用 --run-checks 自动逐仓跑，或对缺的端仓补 --test-log（可写 仓库=路径）。"
                  "只验一部分端仓就记 pass，会让其余端仓的回归裁决不存在。")
            return 1
        if args.trust_log and raw_logs:
            if not (args.note or "").strip():
                print("[ERROR] --trust-log 必须配 --note 说明日志来源")
                print("        降级可以，但要留下可复查的理由：CI 地址、谁跑的、什么时候。")
                return 1
            provenance = merge_provenance(
                {repo: {"verified": False, "source": (args.note or "").strip()}
                 for repo in logs})
            print("[WARN] 已显式降级：日志来源未经机器证明，此状态会长期显示在 status 里。")
        else:
            per: dict[str, dict] = {}
            multi_tags = len(logs) > 1 or set(logs) != {"."}
            for repo in sorted(logs):
                log_used = logs[repo]
                label = f"（端仓 {repo}）" if multi_tags else ""
                probs = provenance_problems(log_used)
                swappd = False
                rec = (recorded_logs.get(repo) or {}) if repo in fallback_repos else {}
                if not probs and rec:
                    recorded_sha = rec.get("sha") or ""
                    now_sha = fingerprint(Path(log_used))
                    if recorded_sha and recorded_sha != now_sha:
                        swappd = True
                        probs = [f"{log_used} 与上次记 pass 时登记的内容不一致 — "
                                 f"登记 {recorded_sha}，现在 {now_sha}"]
                if probs:
                    print(f"[DENY] {target} 不能放行：{log_used}{label} 没有可信来源")
                    for p_ in probs:
                        print(f"  - {p_}")
                    if swappd:
                        print("        这次没带 --test-log，裁决依据只能是上次登记的那份；"
                              "它已被改过就不能再用来放行。")
                        print("        确有一次新执行：带 --test-log 重新记 pass。"
                              "没有新执行：把日志恢复成原样，或老实跑一遍。")
                    record_deny(state, target, "测试日志无可信来源", dry=dry)
                    return 1
                meta = json.loads(
                    Path(str(Path(log_used)) + META_SUFFIX).read_text(encoding="utf-8"))
                per[repo] = {"verified": True, "cmd": meta.get("cmd", ""),
                             "git_head": meta.get("git_head", ""),
                             "at": meta.get("finished_at", ""),
                             "path": str(Path(log_used).resolve())}
                exit_code = meta.get("exit", 0)
                print(f"[OK] 日志来源已验证{label}：exit {exit_code}，{meta.get('cases', '?')} 个用例"
                      f"（{meta.get('format', '?')}）"
                      + (f"，HEAD {str(meta.get('git_head'))[:7]}" if meta.get("git_head") else "")
                      + ("" if exit_code == 0 else "；含失败用例，是否为既有失败由 replay_gate 裁决"))
                if repo in fallback_repos:
                    print(f"       用的是上次登记的那份：{log_used}（内容与登记时一致）")
            provenance = merge_provenance(per)

    # 记 pass 之前先真的跑裁决脚本。跳过这一步，gate 就只是"AI 说它跑过了"的登记处。
    if result == "pass":
        blocking: list[str] = []
        seen: set[str] = set()
        for tgt in targets:
            for r in run_artifact_checks(tgt, state):
                if r not in seen:
                    seen.add(r)
                    blocking.append(r)
            for r in slot_state_checks(tgt, state, logs):
                if r not in seen:
                    seen.add(r)
                    blocking.append(r)
        for r in ledger_gate_reasons(target, state):
            if r not in seen:
                seen.add(r)
                blocking.append(r)
        if target in ("IMPLEMENT", "VERIFY") and not any(
                (paths.slot_def(t_) or {}).get("gate") in ("coder_unit", "check_evidence")
                for t_ in targets):
            for r in _replay_checks(state, logs, target):
                if r not in seen:
                    seen.add(r)
                    blocking.append(r)
        if blocking:
            print(f"[DENY] {target} 不能放行：产物未通过裁决脚本")
            for i, reason in enumerate(blocking, 1):
                print(f"  {i}. {reason}")
            print("        门禁不接受『我看过了』；只接受脚本 exit 0。")
            record_deny(state, target, blocking[0], dry=dry)
            return 1

    if result == "pass" and not dry:
        attempts_keep = state.setdefault("attempts", {})
        attempts_keep[target] = 0
        (state.get("deny") or {}).pop(target, None)

    # 逐槽位落盘放行记录
    prior_records: dict[str, dict] = {
        t: copy.deepcopy(slot_record(state, t) or {}) for t in targets}
    for tgt in targets:
        rec: dict = {"result": result, "at": now(), "note": args.note or "",
                     "provenance": provenance}
        d_tgt = paths.slot_def(tgt) or {}
        if result == "pass":
            files = [f for f in _slot_files(tgt) if f.exists()]
            if d_tgt.get("shared_ledger"):
                pass                    # 共享账本只按节记（sections），不记整文件 sha
            elif files and not d_tgt.get("block") == "per_repo":
                rec["sha"] = fingerprint(files[0])
            elif d_tgt.get("block") == "per_repo":
                rec["repos"] = {}
                for r in repos_now():
                    fpth = paths.repo_target(expand_slot_id(tgt), r, run_root())
                    if fpth.exists():
                        rec["repos"][r] = {"path": str(fpth.resolve()),
                                           "sha": fingerprint(fpth)}
        store_slot_record(state, tgt, rec)

    if result == "pass":
        record_ledger_sections(state, target)
        # 上游产物真的改过（内容相对上次放行变了）才作废下游：旧的下游放行
        # 是在另一版上游上做的裁决。重记一个内容没变的槽位、或只重记共享账本
        # 的本节（下游用的是 workorders / gwt 这些产物槽位），不该连带把下游全清掉。
        if target in STAGES_PURE[:-2]:          # CHARTER..IMPLEMENT
            if any(_slot_pass_changed(prior_records.get(t) or {}, slot_record(state, t),
                                      paths.slot_def(t) or {}) for t in targets):
                invalidate_from(state, STAGES_PURE[STAGES_PURE.index(target) + 1])
    # 基线在 SURVEY 钉住，之后 IMPLEMENT / VERIFY 都用它做回归裁决。
    if result == "pass" and target == "SURVEY" and logs:
        recs: dict[str, dict] = {}
        bases: dict[str, str] = {}
        for repo, logp in sorted(logs.items()):
            tp = Path(logp)
            recs[repo] = {"path": str(tp.resolve()), "sha": fingerprint(tp)}
            try:
                meta = json.loads(Path(str(tp) + META_SUFFIX).read_text(encoding="utf-8"))
                bases[repo] = str(meta.get("git_head") or "")
            except (OSError, ValueError):
                bases[repo] = ""
        store_log_records(state, "baseline_log", recs)
        filled: dict[str, str] = {}
        for repo in sorted(set(bases) | set(repos)):
            sha = bases.get(repo) or vcs_base(repo)
            if sha:
                filled[repo] = sha
        store_bases(state, "survey_base", filled)
    if result == "pass" and target in ("IMPLEMENT", "VERIFY") and logs:
        recs = {}
        for repo, logp in sorted(logs.items()):
            tp = Path(logp)
            recs[repo] = {"path": str(tp.resolve()), "sha": fingerprint(tp)}
        store_log_records(state, "current_log", recs)

    if result == "pass":
        if dry:
            print(f"[DRY-RUN] 预检通过：{target} 记 pass 应能放行（未写 state、未计连败）")
            print(f"          正式记（去掉 --dry-run）: {gate_hint(target)}")
            return 0
        log(state, "gate_pass", target=target, note=args.note or "")
        # 进入 IMPLEMENT 前钉住实现基线（旧 enter IMPLEMENT 的语义，enter 取消后
        # 由 DESIGN 收口这一步承担）：非 git 项目拍快照，git 项目取 SURVEY 钉的提交。
        # 撮到 IMPLEMENT 门禁时再取会把实现期改动算进"基线之后"，改动清单变成空。
        if target == "DESIGN" and not [x for x in stage_slot_instances(target)
                                       if not slot_ok(state, x)]:
            bases = repo_bases(state, "survey_base")
            for r in repos_now():
                if not bases.get(r):
                    b = vcs_base(r)
                    if b:
                        bases[r] = b
            if bases:
                store_bases(state, "implement_base", bases)
        if target == "VERIFY" and not [x for x in stage_slot_instances(target)
                                       if not slot_ok(state, x)]:
            settle_on_done(state)
        save(state)
        done = "、".join(targets)
        print(f"[OK] {target} 门禁通过（槽位：{done}）")
        if target != "DONE":
            still = [x for x in stage_slot_instances(target) if not slot_ok(state, x)]
            if still:
                print(f"[PENDING] 还差 {', '.join(still)} 才完成 {target}：")
                print(f"          {gate_hint(target)}")
            else:
                print(f"[OK] {target} 必过槽位全部通过；下一步：loopctl.py next")
        if target == "VERIFY" and not [x for x in stage_slot_instances("VERIFY") if not slot_ok(state, x)]:
            print_review_evidence_summary()
        if target == "DESIGN" and not [x for x in stage_slot_instances("DESIGN") if not slot_ok(state, x)]:
            print_symbol_summary()
        return 0

    attempts = state.setdefault("attempts", {}).get(target, 0) + 1
    state["attempts"][target] = attempts
    log(state, "gate_fail", target=target, attempt=attempts, note=args.note or "")
    if attempts >= MAX_ATTEMPTS:
        state["escalation"] = _escalation(target, attempts, args.note or "")
        log(state, "blocked", target=target, attempts=attempts)
        print(f"[BLOCKED] {target} 连续 {attempts} 次失败 → 已升级，等待人工回答")
        print("          用 loopctl.py escalate / answer 记录决策")
    else:
        print(f"[RETRY] {target} 第 {attempts}/{MAX_ATTEMPTS} 次失败；修复后重跑门禁")
    save(state)
    return 0


def cmd_view(args) -> int:
    """打印人轨那一页（`.trustee/README.md`），顺带把它重写一遍。

    存在的理由：这一页是现算的，但"现算"不等于"人能看见"——不指定文件，它只是
    躺在 `.trustee/` 里的一份 markdown。这条命令给人一个不用记路径的入口。
    链坏了就只渲染、不落盘：把被篡改的状态顺带重签，等于把证据修好了。
    """
    state = load(verify=False)
    chain_problems, _ = verify_chain(state)
    if not chain_problems:
        sweep(state)
        save(state)                     # save 内部写视图
    print(render_view(state))
    return 0


def _available_external_capabilities() -> list[dict[str, str]]:
    """sources.md「可用外部能力」里标「可用」的项，供 next 在对应时机点名。

    只列可用项：标「不可用」的列出来只会诱导 AI 去调用一个已经知道用不了的工具。
    """
    try:
        p = paths.resolve("sources.md")
    except Exception:
        return []
    if not p.exists():
        return []
    text = p.read_text(encoding="utf-8", errors="ignore")
    m = re.search(r"^##\s*可用外部能力\s*$(.*?)(?=^##\s|\Z)", text, re.M | re.S)
    if not m:
        return []
    header: list[str] | None = None
    out: list[dict[str, str]] = []

    def cell(cells: list[str], *names: str) -> str:
        for i, h in enumerate(header or []):
            if any(n in h for n in names) and i < len(cells):
                return cells[i]
        return ""

    for raw in m.group(1).splitlines():
        s = raw.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
            continue
        if header is None:
            header = [c.replace(" ", "") for c in cells]
            continue
        sid = cell(cells, "ID")
        if not re.fullmatch(r"SRC-\d{2,}", sid) or cell(cells, "可用性") != "可用":
            continue
        out.append({
            "id": sid,
            "type": cell(cells, "类型"),
            "name": cell(cells, "名称"),
            "provides": cell(cells, "提供"),
            "boundary": cell(cells, "边界"),
        })
    return out


def cmd_next(args) -> int:
    state = load_loop()
    current = current_stage(state)
    mode = current_mode(state)
    ind = independence_notes(state)
    if ind:
        print(f"[独立] 独立性未保证 — {'；'.join(ind)}")
    if mode == "multi":
        print(f"[MODE] multi 多身份 subagent — {current} 角色：{MODE_ROLES.get(current, '—')}；"
              "各自独立上下文、互不可见输入、可交叉比对（角色与隔离矩阵见 "
              "references/control/state-machine.md「角色 → 产物 → 门禁」）；"
              "发现问题写进本角色产物或用 loopctl.py escalate 上报")
    else:
        print("[MODE] single 单 agent — 全部角色由同一 agent 依次承担；"
              "独立角色产物写「- 独立性：降级 — 原因：单 agent 模式」")
    cards = paths.role_card_paths(current)
    if cards:
        if current == "DONE":
            print(f"       角色卡：{'、'.join(cards)} — 独立验收者始终另起未参与实现的上下文（与 mode 无关）")
        elif mode == "multi":
            print(f"       角色卡：{'、'.join(cards)} — 派给独立 subagent 前先让它读卡；"
                  "brief 固定五段（角色卡 / 目标 / 输入 / 产物槽位 / 完成判据），不得口头改写职责")
        else:
            print(f"       角色卡：{'、'.join(cards)} — 同一 agent 依次按卡执行（卡是角色职责唯一权威）")
    keys = stage_tasks(current)
    if current == "BLOCKED":
        esc = state.get("escalation") or {}
        print("[BLOCKED] 等待人工决策：" + esc.get("question", "未记录问题"))
        if esc.get("kind") == "budget":
            for ln in _unfinished_lines(state):
                print(ln)
        for i, opt in enumerate(esc.get("options", []), 1):
            if isinstance(opt, dict):
                mark = " ←推荐" if opt.get("label") == esc.get("recommend") else ""
                print(f"  [{i}] {opt.get('label', _label(i - 1))}. {opt.get('text', '')}"
                      f"（选后：{_ACTION_HINT.get(opt.get('action', 'stay'), '留在本阶段')}）{mark}")
            else:
                print(f"  [{i}] {opt}")
        print("回答后运行: loopctl.py answer <字母或序号>，例如 loopctl.py answer A")
        return 1
    if keys:
        if current == "IMPLEMENT":
            units = ordered_units()
            slots = [f"IMPLEMENT-{u}.md" for u in units] or ["IMPLEMENT-<DS>.md"]
        else:
            slots = [role_slot_id(k) for k in keys]
        print(f"       产出槽位: {' · '.join(slots)}")
        print(f"       派单（生成五段 brief 并卡顺序/前置槽位）: "
              f"loopctl.py brief <角色键> — 本阶段角色键：{' / '.join(keys)}")
    if current == "IMPLEMENT":
        plan, done, cur_u = units_progress(state)
        if plan:
            rest = [u for u in plan if u not in done]
            print(f"       设计单元：已通过 {len(done)}/{len(plan)}"
                  + (f"（{'、'.join(done)}）" if done else "")
                  + (f"；当前 {cur_u}" if cur_u in rest else "")
                  + (f"；未完成 {' → '.join(rest)}" if rest
                     else "；全部通过"))
            if rest:
                u = cur_u if cur_u in rest else rest[0]
                print(f"       本单元派单：loopctl.py brief coder --unit {u}")
            # 单元代码审查（gate coder_unit 会核 `## 代码审查` 节：发现 → 处置 → 复核）
            for u in plan:
                if u not in done:
                    continue
                ph = code_review_phase(u)
                if ph == "missing":
                    print(f"       单元代码审查：loopctl.py brief code-reviewer --unit {u}"
                          f"（{u} 待审；无发现写 `- 无实质发现 — 理由`）")
                elif ph == "fix":
                    print(f"       单元代码审查：{u} 有待处置的发现 → loopctl.py brief coder --unit {u} --fix")
                elif ph == "recheck":
                    print(f"       单元代码审查：{u} 待复核 → loopctl.py brief code-reviewer --unit {u}")
    used_rw = len(self_reworks(state))
    if current not in ("DONE", "BLOCKED") and used_rw >= MAX_REWORKS - 1:
        print(f"[BUDGET] 整轮回退已用 {used_rw}/{MAX_REWORKS}；到顶将停止自愈并按未完成交付收尾")
    pend = open_pendings(state)
    if pend and current != "BLOCKED":
        print(f"[VETO] {len(pend)} 项可逆决策正按默认值推进（{', '.join(p['id'] for p in pend)}）；"
              f"要改: loopctl.py veto {pend[0]['id']} --choose <字母>")
    if current == "DONE":
        acc = state.get("acceptance") or {}
        plan_ = acceptance_plan(state)
        if not acc:
            if plan_ == "yes":
                print("[DONE] 已收敛。启动时选择要独立验收：让未参与实现的独立 subagent 按 "
                      "references/VERIFY/acceptance-card.md 产出 .trustee/DONE/acceptance.md")
                print("       然后 loopctl.py accept --artifact .trustee/DONE/acceptance.md"
                      "（或 loopctl.py gate acceptance.md pass）")
            else:
                print("[DONE] 已收敛。启动时选择不做独立验收："
                      "loopctl.py accept --skip --note '启动时选择不做独立验收'（不阻塞交付）")
        elif acc.get("result") == "skipped":
            print(f"[DONE] 已收敛；独立验收已跳过 — {acc.get('note', '')}")
            if plan_ == "yes":
                print("       已改为要独立验收：产出 acceptance.md 后 "
                      "loopctl.py accept --artifact .trustee/DONE/acceptance.md")
        else:
            print(f"[DONE] 已收敛；独立验收：{acceptance_text(state)}")
            if acc.get("result") == "fail":
                print("       验收不通过：loopctl.py rework <阶段|槽位> --reason '<根因>' 打开回退重跑")
        print("       如需继续优化（自主演进）: loopctl.py evolve \"<方向>\" --from <产物>:<锚点>"
              "（只取已落盘残差；原文外新需求用 init 另建 feature 或问人）")
        cands = evolve_candidates()
        for cand in cands:
            print(f"         候选：{cand}")
        if not cands:
            print("         没有已落盘的残差候选——到此停下交账，不硬找方向")
        return 0

    pending = pending_slots(state, current)
    # 失效槽位单独说清楚：它们记过 pass，但产物改过，必须重跑门禁。
    stale = [x for x in stage_slot_instances(current)
             if (slot_record(state, x) or {}).get("result") == "pass" and slot_stale(state, x)]
    for x in stale:
        print(f"[STALE] {x} 的放行已失效：{slot_stale(state, x)}")
    if stale:
        print(f"        产物改动后必须重跑门禁: {gate_hint(current)}")
        return 1
    ledger_gap = ledger_pending(state, current)
    if ledger_gap and not pending:
        for part in ledger_gap:
            print(f"[STALE] 共享账本 traceability.md 的「{part}」节待重记（属于 {current}）")
        print(f"        共享账本小节改动/未登记时必须重跑门禁: {gate_hint(current)}")
        return 1
    if ledger_gap and pending:
        print(f"       共享账本待重记: {'、'.join(ledger_gap)}（gate {current} 会一并刷新）")
    print(f"[NEXT] 当前 {current}：槽位就绪后记门禁（gate 会自己跑裁决脚本）——"
          "拿不准先预检，预检通过再去掉 --dry-run 正式记")
    if pending:
        print(f"       待过槽位（{len(pending)}/{len(stage_slot_instances(current))}）："
              + "、".join(pending))
        # 还没落盘的槽位：给它模板路径与特有要求，别让人/AI 照记忆手抄漏小节。
        for sid in pending:
            if paths.resolve(sid, run_root()).exists():
                continue
            d = paths.slot_def(sid) or {}
            tpl = d.get("template")
            if tpl:
                hint = f"（模板 {tpl}"
                if sid == "sources.md":
                    hint += "，必有「## 可用外部能力」小节——没有可用能力也要显式写一行"
                elif sid == "commands.md":
                    hint += "，三个必答问题缺一不可"
                hint += "）"
                print(f"       先写 {sid} {hint}")
    # 本阶段写之前要先读到的槽位输入：存在的列出来，缺的也提示（缺不一定是错）。
    reads: list[str] = []
    unit_read_placeholders: list[str] = []
    for sid in stage_slot_instances(current):
        d = paths.slot_def(sid) or {}
        for inp in d.get("inputs") or []:
            if inp == paths.UNIT_SLOT_ID or paths.is_unit_slot(inp):
                if inp not in unit_read_placeholders:
                    unit_read_placeholders.append(inp)
            elif inp not in reads:
                reads.append(inp)
    present = [n for n in reads if paths.resolve(n, run_root()).exists()]
    absent = [n for n in reads if n not in present]
    # 逐单元占位符（IMPLEMENT-<DS>.md）不能原样当文件名报缺：展开成真实单元
    for ph in unit_read_placeholders:
        units = ordered_units()
        miss = [u for u in units
                if not paths.resolve(expand_slot_id(ph, u), run_root()).exists()]
        if miss:
            absent.append(f"{ph}（缺 {', '.join(miss)}）")
        else:
            present.append(f"{ph}（{len(units)} 份逐单元，已齐）")
    if present:
        print(f"       先读: {' · '.join(present)}（落笔前先读完）")
    optional = [n for n in absent if (paths.slot_def(n) or {}).get("optional")
                or n in OPTIONAL_READS]
    absent = [n for n in absent if n not in optional]
    if absent and current != "CHARTER":
        print(f"       缺: {' · '.join(absent)}（不存在；若是漏写，先补再落笔）")
    if optional:
        print(f"       本轮未产出（可选，需要时再建）: {' · '.join(optional)}")
    guide = paths.GUIDE_OF.get(current) or {}
    if guide.get("must"):
        docs = " · ".join(f"references/{d}" for d in guide["must"])
        print(f"       方法必读: {docs}")
    if guide.get("maybe"):
        docs = " · ".join(f"references/{d}" for d in guide["maybe"])
        print(f"       方法按需（触发才读）: {docs}")
    print(f"       {gate_hint(current)}")
    print("       拿不准先预检（不写 state、不计连败）: 上面命令末尾加 --dry-run")
    insts = stage_slot_instances(current)
    if len(insts) > 1:
        print(f"       本阶段必过 {len(insts)} 个槽位（{' + '.join(insts)}），上面这条命令一次裁决全部")
    print("       失败时未通过项会直接打出来，按提示修产物而不是改期望")
    print(f"       单槽位可用: loopctl.py gate <槽位> pass（如 gate spec.md pass）")
    print(f"       失败后: loopctl.py gate {current} fail --note '失败原因'")
    if (state.get("attempts") or {}).get(current, 0) > 0:
        print(f"       已连续失败 {state['attempts'][current]}/{MAX_ATTEMPTS} 次：先归因——"
              f"方向错了用 loopctl.py rework <阶段|槽位> --reason '<根因>' 回退，别硬凑")
    rules = state.get("rules") or []
    if rules:
        print(f"       已定 {len(rules)} 条规矩（落笔前让开，不必再问）:")
        for r in rules:
            scope, text = rule_view(r)
            print(f"         · [{scope}] {text}")
    ext = _available_external_capabilities()
    if ext:
        print(f"       外部能力（sources.md 登记 {len(ext)} 项可用；本阶段需要外部上下文/信息时先按边界取用）:")
        for c in ext:
            print(f"         · {c['id']} [{c['type']}] {c['name']} — {c['provides']}（边界：{c['boundary']}）")
        print("         取用后写进 sources.md「取用记录」（U-xx：来源、取到什么、落点、采用/拒绝与理由）；"
              "用不上写「未取用：理由」。外部能力是输入，不是证据。")
    print("       用户中途补充（零散一句也当场分类落盘，不靠对话记忆）:")
    print("         需求→amend ｜ 约束→constrain ｜ 规范→rule ｜ 外部能力/信息源→source ｜ 建议→advice ｜ 术语·取舍·边界→charter.md")
    print("         一句跨多类就拆开逐类落位；拿不准用选择题问人；不静默丢弃、不擅自归类")
    return 0


def _label(i: int) -> str:
    """选项字母：A/B/C…。视图与文档都用字母，CLI 也必须认字母。"""
    return chr(ord("A") + i) if i < 26 else str(i + 1)


_ACTION_HINT = {"stay": "留在本阶段再试", "rework": "回退上一阶段", "handoff": "人工接手"}


def _parse_options(raw: list[str]) -> list[dict]:
    """选项形如 `A|计入封顶：实付更高|rework`。第三段是动作，可省（默认 stay）。

    action 决定"选它之后状态机干什么"——选项不能只是装饰。
    """
    out = []
    for i, item in enumerate(raw or []):
        parts = item.split("|")
        head = parts[0].strip()
        # 只有"单个字母/单个数字"才算用户显式给的编号；
        # 「改|代价一」这种中文短标签是说明文字，不是编号——若当成 label，
        # 界面上就会冒出 A/B 之外的另一套编号，answer 也得猜。
        if len(parts) >= 2 and re.fullmatch(r"[A-Za-z]|\d{1,2}", head):
            label = head.upper()
            body = parts[1:]
        else:
            label = _label(i)
            body = parts
        action = "stay"
        text = "|".join(body).strip()
        if len(body) >= 2 and body[-1].strip().lower() in _ACTION_HINT:
            action = body[-1].strip().lower()
            text = "|".join(body[:-1]).strip()
        out.append({"label": label, "text": text, "action": action})
    return out


def cmd_escalate(args) -> int:
    state = load_loop()
    # 先抓住"从哪个阶段升上来的"。原实现先把自己改成 BLOCKED 再读 state["state"]，
    # 于是 answer 之后回到 BLOCKED —— 人答完选择题，状态机却原地死锁。
    origin = current_stage(state)
    if origin == "BLOCKED" and state.get("escalation"):
        origin = (state["escalation"].get("state")
                  or state["escalation"].get("stage") or current_stage(state))
    if not (args.reversible or args.one_way):
        # 不给默认路径：两种错法代价不对称，必须让 AI 当场表态。
        # 可逆的当不可逆问 → 人被打断到不再看；不可逆的当可逆自己定 → 没人批准过。
        print("[ERROR] 这个决策回滚得回去吗？先回答，再登记：")
        print("        --reversible  可回滚：定默认值继续跑，窗口内可推翻（不阻塞）")
        print("        --one-way     不可回滚：迁移 / 对外契约 / 删数据 / 计费 / 法务口径，停下等人")
        return 1

    options = _parse_options(args.option)

    if args.reversible:
        if not options:
            print("[ERROR] --reversible 至少要给一个 --option：没有候选的「决定」是结论，直接写进产物即可")
            return 1
        want = args.default or args.recommend
        idx = 0
        if want:
            picked = _resolve_choice(want, options)
            if picked is None:
                shown = "  ".join(f"{o['label']}/{i + 1}" for i, o in enumerate(options))
                print(f"[ERROR] 默认项「{want}」不是任何一个选项；可用：{shown}")
                return 1
            idx = picked
        try:
            hours = parse_window(args.window)
        except ValueError as exc:
            print(f"[ERROR] {exc}")
            return 1
        pid = _next_pending_id(state)
        deadline = (datetime.now().astimezone()
                    + timedelta(hours=hours)).isoformat(timespec="seconds")
        state.setdefault("pendings", []).append({
            "id": pid,
            "question": args.question,
            "options": options,
            "default": options[idx]["label"],
            "state": origin,
            "at": now(),
            "window_h": hours,
            "deadline": deadline,
            "status": "open",
            "how": None,
            "resolved_at": None,
        })
        log(state, "escalate-reversible", id=pid, question=args.question,
            default=options[idx]["label"])
        save(state)
        if hours <= 0:
            shown_window = "立即生效（只留痕，不等人）"
        else:
            span = f"{hours:g}h" if hours >= 1 else f"{hours * 60:g}min"
            shown_window = f"窗口到 {deadline}（{span}）"
        print(f"[PENDING] {pid} 已登记，不阻塞：按默认「{options[idx]['label']}. "
              f"{options[idx]['text']}」继续")
        print(f"          {shown_window}；超时自动采纳默认值")
        print(f"          要改: loopctl.py veto {pid} --choose <字母>（回到 {origin} 重做）")
        return 0

    # ── 不可逆：停下来等人 ──
    if not options:
        options = _parse_options([
            "A|继续在本阶段修（需给出新假设）",
            "B|回退到上一阶段修正（规格/设计）",
            "C|人工接手",
        ])
        options[1]["action"] = "rework"
        options[2]["action"] = "handoff"
    rec = args.recommend
    if rec:
        # 旧实现静默接受 `--recommend 0`（越界还错用 0-based），
        # 界面上却显示推荐箭头指向一个不存在的选项。
        idx = _resolve_choice(rec, options)
        if idx is None:
            shown = "  ".join(f"{o['label']}/{i + 1}" for i, o in enumerate(options))
            print(f"[ERROR] --recommend「{rec}」不是任何一个选项；可用：{shown}")
            return 1
        rec = options[idx]["label"]
    state["escalation"] = {
        "question": args.question,
        "options": options,
        "recommend": rec,
        "state": origin,
        "at": now(),
        "reversible": False,
    }
    log(state, "escalate", question=args.question)
    save(state)
    print(f"[BLOCKED] 已登记不可逆决策：{args.question}")
    for i, opt in enumerate(options, 1):
        mark = " ←推荐" if opt["label"] == rec else ""
        print(f"  [{i}] {opt['label']}. {opt['text']}"
              f"（选后：{_ACTION_HINT[opt['action']]}）{mark}")
    return 0


def cmd_veto(args) -> int:
    state = load_loop()
    p = _pending_by_id(state, args.id)
    if not p:
        print(f"[ERROR] 没有「{args.id}」这个待否决项；loopctl.py status 看清单")
        return 1
    if p.get("status") == "vetoed":
        print(f"[ERROR] {p['id']} 已经被推翻过了，等它重做即可")
        return 1
    idx = _resolve_choice(args.choose, p.get("options") or [])
    if idx is None:
        shown = "  ".join(f"{o['label']}/{i + 1}" for i, o in enumerate(p.get("options") or []))
        print(f"[ERROR] 认不出选项「{args.choose}」；可用：{shown}")
        return 1
    chosen = p["options"][idx]
    target = p.get("state", "SPEC")
    if chosen.get("action") == "rework":
        target = paths.back_to(target) or target
    # 默认值已经被下游用过：只改回状态不够，还要清掉该阶段及之后的门禁，
    # 否则回到 SPEC 后旧的 pass 仍然有效，等于没有真的重做。
    invalidate_from(state, target)
    p["status"], p["how"] = "vetoed", "human"
    p["resolved_at"], p["chosen"] = now(), chosen["label"]
    p["note"] = args.reason or ""
    log(state, "veto", id=p["id"], choice=chosen["label"],
        reason=args.reason or "", target=target)
    save(state)
    print(f"[OK] 已推翻 {p['id']} → 按「{chosen['label']}. {chosen['text']}」重做 {target}")
    print(f"     {target} 及之后的门禁已清空：默认值曾被下游使用，旧 pass 不再作数")
    return 0


def cmd_confirm(args) -> int:
    state = load_loop()
    p = _pending_by_id(state, args.id)
    if not p:
        print(f"[ERROR] 没有「{args.id}」这个待否决项；loopctl.py status 看清单")
        return 1
    if p.get("status") == "vetoed":
        print(f"[ERROR] {p['id']} 已被推翻，不能再确认；如需改回用 veto 选另一个选项")
        return 1
    if p.get("status") == "confirmed":
        print(f"[OK] {p['id']} 已是确认状态，无需重复")
        return 0
    p["status"], p["how"] = "confirmed", "human"
    p["resolved_at"], p["note"] = now(), args.note or ""
    log(state, "veto-confirmed", id=p["id"], choice=p["default"])
    save(state)
    print(f"[OK] {p['id']} 已确认：按「{_opt_text(p, p['default'])}」继续")
    return 0


def _resolve_choice(raw: str, options: list[dict]) -> int | None:
    """接受字母（A/a）或序号（1-based）。两种都认，才不会再出现『界面显示 A，输入 A 就崩』。"""
    raw = (raw or "").strip()
    if not raw:
        return None
    for i, opt in enumerate(options):
        if raw.upper() == opt["label"].upper():
            return i
    if raw.isdigit():
        n = int(raw)
        if 1 <= n <= len(options):
            return n - 1
        if 0 == n and len(options) >= 1:      # 兼容旧的 0-based 习惯，但明确提示
            print("[提示] 选项从 1 开始计数；本次按 0 => A 处理，请用字母避免歧义。")
            return 0
    return None


def cmd_answer(args) -> int:
    state = load()
    if not state.get("escalation"):
        print("[ERROR] 当前没有待回答的升级事项")
        return 1
    esc = state["escalation"]
    options = esc.get("options") or []
    idx = _resolve_choice(args.choice, options)
    if idx is None:
        shown = "  ".join(f"{o['label']}/{i + 1}" for i, o in enumerate(options))
        print(f"[ERROR] 认不出选项「{args.choice}」；可用：{shown}")
        print("        字母和序号都行，例如 loopctl.py answer A")
        return 1
    opt = options[idx]
    choice = f"{opt['label']}|{opt['text']}"
    if args.rule:
        state["rules"].append({"at": now(), "question": esc["question"],
                               "choice": choice, "rule": args.rule})
    log(state, "answer", choice=choice, rule=args.rule or "")
    origin = esc.get("state", "SPEC")
    action = opt.get("action") or "stay"

    if action == "rework":
        # 人选的是"回退上层"，就必须真的回退。原实现所有选项都恢复原状态，
        # 于是"回退"变成了"原地再试一次"——那句话等于装饰。
        target = paths.back_to(origin) or origin
        state["attempts"][target] = 0
        (state.get("deny") or {}).pop(target, None)
        invalidate_from(state, target)
        state["escalation"] = None
        save(state)
        print(f"[OK] 采纳「{choice}」→ 返工到 {target}（{origin} 的上一阶段）；"
              f"修正后重跑该阶段门禁" + ("；规则已沉淀" if args.rule else ""))
        return 0

    if action == "handoff":
        state["escalation"] = None
        state["attempts"][origin] = 0
        (state.get("deny") or {}).pop(origin, None)
        save(state)
        print(f"[OK] 采纳「{choice}」→ 已标记人工接手；由人直接改产物后重跑 gate")
        return 0

    state["attempts"][origin] = 0
    (state.get("deny") or {}).pop(origin, None)
    state["escalation"] = None
    save(state)
    print(f"[OK] 采纳「{choice}」→ 回到 {origin}"
          + ("；规则已沉淀" if args.rule else "；注意：未沉淀规则，同类问题会再问一次"))
    return 0


IMPACT_DOCS = ("spec.md", "traceability.md", "requirements-checklist.md",
               "reality-audit.md", "workorders.md", "gwt.md")


def write_impact_list(text: str, *, reset: bool = False) -> None:
    """需求追加 / 演进后，把「哪些已有工件可能已经不成立」摆出来。

    `amend` 只保证原文与追溯链更新，不保证**仓库里其它文档**跟着改。现场是需求改了
    六次、`amend` 用了、`change-log` 也有，最后仍然是靠人说「我们现在需要更新一下
    文档」——因为没有任何东西把「要确认哪些」列出来。

    脚本判不了「这份文档是否还成立」，那要读内容。它能做的只有一件：给出清单，
    并要求逐项处置（已更新 / 无需同步：理由）。处置由 `check_backcheck` 在 VERIFY 追。

    `reset=True`（`evolve` 用）：注入一条新的变更，上一轮的「已更新」是对旧变更写的，
    不能替新一轮作证——全部退回待确认。
    """
    old: dict[str, str] = {}
    p = paths.resolve("impact.md")
    if p.exists() and not reset:
        for line in p.read_text(encoding="utf-8").splitlines():
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) >= 3 and cells[0].startswith("`"):
                old[cells[0].strip("`")] = cells[2]
    lines = ["# 需求变更影响清单", "",
             "> `amend` / `evolve` 时由脚本生成。追加需求只保证原文与追溯链更新，不保证仓库里"
             "其它文档还成立。",
             "> 逐项写处置：`已更新`（跟着改了哪一处）或 `无需同步：<理由>`。"
             "VERIFY 的回看会追这一页。",
             "> 追加内容：" + " ".join(text.split())[:120], "",
             "| 工件 | 现在 | 处置 |", "|---|---|---|"]
    any_row = False
    for name in IMPACT_DOCS:
        f = paths.resolve(name)
        if not f.exists():
            continue
        any_row = True
        lines.append(f"| `{name}` | 已存在 | {old.get(name, '待确认')} |")
    if not any_row:
        lines.append("| （无） | — | 这一轮还没有可受影响的工件 |")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[OK] 影响清单 → {paths.display('impact.md')}（{len([n for n in IMPACT_DOCS if paths.resolve(n).exists()])} 份工件待确认）")
    print("     它们不会自己更新：逐项写『已更新』或『无需同步：理由』，VERIFY 会追")


def cmd_amend(args) -> int:
    """追加需求：必须落进 L0 变更记录，并把状态拉回 SPEC 重跑门禁。

    用户在对话里补一句需求却没进工件，是上下文丢失的典型形态。
    入口forcing 写盘，不依赖 AI 记得"顺带写一下"。
    """
    state = load()
    paths.ensure_layout()
    # 观测必须可复现，否则它就只是另一种口吻的猜测。这条校验放在写盘之前：
    # 允许落盘再报错，等于允许一条没有出处的"事实"先进入 L0。
    if args.source == "observed" and len(args.evidence.strip()) < 6:
        print("[ERROR] --source observed 必须带 --evidence <可复现的命令/数据查询/文件位置>\n"
              "        「跑了一遍发现不对」不是观测，是叙述。给不出指针就先用 --source stated，\n"
              "        它会被记成待确认，而不是既成事实。")
        return 1
    log_path = paths.target("change-log.md")
    if not log_path.exists():
        log_path.write_text(
            "# L0 变更记录（append-only）\n\n"
            "> 追加需求只写这里，不改 `raw.md`（原文是不可改写的锚）。每条变更都必须重新过 SPEC 门禁。\n\n"
            "| 时间 | 新需求 | 来源 | 证据/理由 |\n|---|---|---|---|\n",
            encoding="utf-8")
    safe_text = args.text.replace("|", "\\|").replace("\n", " ")
    detail = (args.evidence or args.reason or "对话中追加").replace("|", "\\|").replace("\n", " ")
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(f"| {now()} | {safe_text} | {args.source} | {detail} |\n")
    log(state, "amend", text=args.text, reason=args.reason,
        source=args.source, evidence=args.evidence)
    # 原文与追溯链只是「源头」；仓库里已经有六份写在旧需求上的文档。
    write_impact_list(args.text)
    invalidate_from(state, "SPEC")
    state["attempts"]["SPEC"] = 0
    state["escalation"] = None
    state["acceptance"] = None
    log(state, "rework", target="SPEC", reason="追加需求后重跑 L0→L1", via="user")
    save(state)
    print(f"[OK] 追加需求已写入 {log_path.relative_to(Path.cwd())}")
    print("[OK] 状态回到 SPEC；请更新 L1/L2 工件并重跑门禁，不要在 DONE 上继续写代码")
    return 0


EVOLVE_FROM_HINT = "<产物>:<锚点>（如 evidence.md:残余风险 或 spec.md:SL-02）"


def _resolve_from_artifact(spec: str) -> tuple[Path | None, str]:
    """把 `--from <产物>:<锚点>` 拆成 (已存在的文件, 锚点)。

    产物可写槽位名（`evidence.md`）、`.trustee/` 相对路径（`VERIFY/evidence.md`）
    或带前缀的路径；只认 `.trustee/` 里真实存在的产物——演进方向必须来自已落盘的残差。
    """
    if ":" not in spec:
        return None, ""
    name, anchor = spec.rsplit(":", 1)
    name, anchor = name.strip(), anchor.strip()
    if not name or not anchor:
        return None, ""
    root = run_root()
    cands = [Path(name), root / name, root / ".trustee" / name,
             paths.resolve(name, root)]
    for c in cands:
        if c.is_file():
            return c, anchor
    return None, anchor


def evolve_candidates() -> list[str]:
    """DONE 之后可作演进方向的残差位置（只列存在的；不解析自由文本，只报位置）。"""
    root = run_root()
    out: list[str] = []
    p = paths.resolve("spec.md", root)
    if p.exists() and "另一轮" in p.read_text(encoding="utf-8", errors="replace"):
        out.append("spec.md 里标 `另一轮` 的链片（把该 SL 改 `本轮改动`）")
    p = paths.resolve("convergence.md", root)
    if p.exists() and re.search(
            r"目标复核[^\n]*(部分成立|不成立)",
            p.read_text(encoding="utf-8", errors="replace")):
        out.append("convergence.md「目标复核」的处理去向")
    p = paths.resolve("evidence.md", root)
    if p.exists():
        txt = p.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"^##\s*残余风险\s*$(.*?)(?=^##\s|\Z)", txt, re.M | re.S)
        body = m.group(1).strip() if m else ""
        if body and re.sub(r"[\s\-\*（()）。、，,]", "", body) not in ("", "无", "None", "N/A"):
            out.append("evidence.md「残余风险」")
    p = paths.resolve("review.md", root)
    if p.exists() and re.search(r"\bP2\b", p.read_text(encoding="utf-8", errors="replace")):
        out.append("review.md 的 P2 发现")
    p = paths.resolve("acceptance.md", root)
    if p.exists() and re.search(r"有保留|\bP1\b",
                                p.read_text(encoding="utf-8", errors="replace")):
        out.append("acceptance.md「发现」/ 保留项")
    if _feedback_count():
        out.append(f"feedback.md 的执行建议（{_feedback_count()} 条）")
    return out


def cmd_evolve(args) -> int:
    """交付后自主演进：从已落盘的残差里选一个方向，回 SPEC 开下一轮。

    与 `amend` 的分工：`amend` 入口是用户追加需求；`evolve` 是 DONE 之后 AI 不等人
    给新需求、自己继续优化——所以**必须说出方向来自哪条残差**（`--from` 的锚点要能
    在产物里找到），且只取原文内 / 回写去向 / `另一轮` 切片 / 残余风险 / 执行建议；
    原文之外的新需求仍属变更，走 `amend` 或停下来问人。
    演进不是返工：不记 `rework` 事件、不吃整轮返工预算；也不该用来绕过本轮未过的门禁。
    """
    state = load()
    cur = current_stage(state)
    if cur != "DONE":
        print(f"[DENY] evolve 只在交付后（DONE）可用；当前 {cur}："
              "轮内追加需求用 amend，返工用 rework")
        return 1
    direction = (getattr(args, "direction", "") or "").strip()
    if not direction:
        print("[ERROR] 必须给演进方向，如 evolve '把残余风险里的超时重试补成回归用例' "
              "--from evidence.md:残余风险")
        return 1
    src_txt = (getattr(args, "from_", "") or "").strip()
    if not src_txt:
        print(f"[ERROR] --from 必填：{EVOLVE_FROM_HINT} — "
              "演进方向必须来自已落盘的残差，不能凭空新增需求")
        return 1
    src_file, anchor = _resolve_from_artifact(src_txt)
    if src_file is None:
        print(f"[ERROR] --from 要写成 {EVOLVE_FROM_HINT}，且产物要是 .trustee/ 里已存在的文件：{src_txt}")
        return 1
    body = src_file.read_text(encoding="utf-8", errors="replace")
    if anchor not in body:
        print(f"[DENY] 锚点「{anchor}」在 {src_file.name} 里找不到 — "
              "出处必须是产物里真有的节名或条目 ID（如 残余风险 / SL-02 / RS-03）")
        return 1
    log_path = paths.target("change-log.md")
    if not log_path.exists():
        log_path.write_text(
            "# L0 变更记录（append-only）\n\n"
            "> 追加需求只写这里，不改 `raw.md`（原文是不可改写的锚）。每条变更都必须重新过 SPEC 门禁。\n\n"
            "| 时间 | 新需求 | 来源 | 证据/理由 |\n|---|---|---|---|\n",
            encoding="utf-8")
    safe_text = direction.replace("|", "\\|").replace("\n", " ")
    origin = f"{src_file.name}:{anchor}"
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(f"| {now()} | {safe_text} | ai-evolve | 来自 {origin} |\n")
    log(state, "evolve", text=direction, origin=origin)
    write_impact_list(direction, reset=True)
    invalidate_from(state, "SPEC")
    state.setdefault("attempts", {})["SPEC"] = 0
    state["escalation"] = None
    state["acceptance"] = None
    (state.get("deny") or {}).pop("SPEC", None)
    save(state)
    print(f"[OK] 演进方向已写入 {paths.display('change-log.md')}（来源：{origin}）")
    print("[OK] 状态回到 SPEC；按 change-log 更新 spec.md / traceability.md 后重跑门禁"
          "（来源是 `另一轮` 切片时把该 SL 改 `本轮改动`）")
    print("     方向只取已落盘的残差；原文之外的新需求停下来问人（loopctl.py escalate）")
    return 0


def cmd_rule(args) -> int:
    """把人当场给的规范沉淀下来：进 state，同时出现在 `.trustee/README.md`。

    **不写项目根的 AGENTS.md**。以前 `--write` 会往那儿追加一段，代价是两份不同
    生命周期的东西挤进同一个文件：AGENTS.md 是安装时写一次的常驻契约（见
    `agents_hook.py`），而「这一轮用哪个命令行」是本轮工作方式；重装 skill 时
    没人说得清哪一段该留。所以运行期只往 `.trustee/` 里写，AGENTS.md 归安装。
    要跨轮保留的规范由人自己写进 AGENTS.md——我们不代笔，也不在两处各留一半。
    """
    state = load()
    entry = {"at": now(), "text": args.text, "scope": args.scope or "general"}
    state.setdefault("rules", []).append(entry)
    log(state, "rule", **entry)
    save(state)
    if getattr(args, "write", False):
        # 报错会让照着旧文档做的 AI 白跑一轮，所以只提示：结果一样，都在 .trustee/。
        print("[WARN] --write 已停用：运行期不写项目根 AGENTS.md，规矩只落在 .trustee/")
    print(f"[OK] 规范已沉淀并写进 .trustee/README.md（scope={entry['scope']}，"
          f"本轮共 {len(state['rules'])} 条）")
    return 0


def cmd_constrain(args) -> int:
    """约束变化：写到 L0 约束台账（带 C-xx 编号），并回到 SPEC 重跑。

    **编号是这条约束后来能不能被裁决的唯一抓手。** 只有一行文字时，SPEC 抄不抄、
    审查看不看，都没有判据——用户说「只在一处做、用回调返回」，写成约束之后
    门禁照样全绿。所以这里必须发一个稳定 ID，`check_spec.py` 才能要求它进 CON 表，
    `review-input.md` 才能把它摆到审查者面前。
    """
    state = load()
    paths.ensure_layout()
    log_path = paths.target("constraints.md")
    if not log_path.exists():
        log_path.write_text(
            "# L0 约束变更记录（append-only）\n\n"
            "> 改变「什么不可协商」时写这里；它不是新需求，也不是执行建议。\n"
            "> 每条带 `C-xx` 编号：SPEC 必须把它转成 CON 并挂到 RS，"
            "审查必须逐条说明实现有没有让开。\n\n"
            "| ID | 时间 | 新约束 | 理由/来源 |\n|---|---|---|---|\n",
            encoding="utf-8")
    text = log_path.read_text(encoding="utf-8")
    used = [int(m) for m in re.findall(r"\|\s*C-(\d{2,})\s*\|", text)]
    cid = f"C-{max(used, default=0) + 1:02d}"
    safe = (lambda s: (s or "对话中补充").replace("|", "\\|").replace("\n", " "))
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(f"| {cid} | {now()} | {safe(args.text)} | {safe(args.reason)} |\n")
    log(state, "constrain", text=args.text, reason=args.reason, id=cid)
    invalidate_from(state, "SPEC")
    state["attempts"]["SPEC"] = 0
    state["escalation"] = None
    state["acceptance"] = None
    log(state, "rework", target="SPEC", reason="约束变化后重跑 L0→L1", via="user")
    save(state)
    print(f"[OK] 约束 {cid} 已写入 {log_path.relative_to(Path.cwd())}")
    print(f"[OK] 状态回到 SPEC；把它转成 CON-xx 并挂到 RS，"
          f"否则 check_spec 会拒（{cid} 未被任何 CON 承接）")
    return 0


def cmd_advice(args) -> int:
    """执行建议：只记录，不改需求/约束，也不回退状态。"""
    state = load()
    paths.ensure_layout()
    log_path = paths.trustee_file(paths.FEEDBACK_NAME)
    if not log_path.exists():
        log_path.write_text("# 执行建议（append-only）\n\n"
                            "> 改进 loop 本身，不修改交付物内容。\n\n", encoding="utf-8")
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(f"- {now()} [{args.scope or 'general'}] "
                 f"{args.text.replace(chr(10), ' ')}\n")
    log(state, "advice", text=args.text, scope=args.scope or "general")
    save(state)
    print(f"[OK] 执行建议已记录到 {log_path.relative_to(Path.cwd())}；状态不变")
    return 0


SRC_SECTION = "可用外部能力"
SRC_HEADER = ["ID", "类型", "名称 / 工具", "能提供什么", "可用性", "取用边界"]


def _src_clean(s: str) -> str:
    """表格单元格不用转义竖线：check_sources 按竖线切列，转义写法会被切成多列。"""
    return (s or "").replace("|", "／").replace("\n", " ").strip()


def _src_split_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def _src_cols(header: list[str]) -> dict[str, int]:
    def find(*needles: str) -> int:
        for i, h in enumerate(header):
            hn = h.replace(" ", "")
            if any(n in hn for n in needles):
                return i
        return -1
    return {"id": find("ID"), "type": find("类型"), "name": find("名称"),
            "provides": find("提供"), "avail": find("可用性"), "boundary": find("边界")}


def cmd_source(args) -> int:
    """用户补充外部能力（loop 途中零散一句也算）：增量登记进 sources.md，不回退状态。

    为什么不靠 AI 手改 sources.md：用户的原话是逐句、随机来的——有的一开始想不起来，
    中途才想起「可以用 codegraph 查调用链」「内部 MCP 能读需求单」。手改容易漏掉
    编号/「用户补充」标记/原话留痕，也容易和「无可用外部能力」占位行并存。这里
    自动分配 SRC-xx、标「用户补充」+ 原话、缺省补齐类型与边界、用 --id 在原项上
    补细节（不新增重复编号），并在写盘前过 check_sources（不合法不写）。
    """
    state = load()
    paths.ensure_layout()
    quote = _src_clean(args.quote)
    if not quote:
        print("[ERROR] 需要用户原话（留痕与核对用）")
        return 1
    name = _src_clean(args.name or "")
    sid = (args.sid or "").strip().upper()
    create = not sid
    if create and not name:
        print("[ERROR] 新增外部能力必须带 --name <名称>（只更新已登记项用 --id SRC-xx，可省 --name）")
        return 1
    if sid and not re.fullmatch(r"SRC-\d{2,}", sid):
        print(f"[ERROR] --id 必须形如 SRC-01，收到 {sid!r}")
        return 1
    if not create and not any(x is not None for x in (
            args.name, args.type, args.provides, args.boundary, args.availability)):
        print("[ERROR] 更新已有项至少给一个要改的字段：--name / --type / --provides / --boundary / --availability")
        return 1

    path = paths.target("sources.md")
    if path.exists():
        lines = path.read_text(encoding="utf-8").splitlines()
    else:
        lines = ["# SOURCES — 外部能力接入", "", "## 可用外部能力", "",
                 "## 取用记录", "", "- 未取用：尚无外部信息取用", "",
                 "## 冲突与裁决", "", "- 无冲突：尚无外部信息取用"]

    sec_start = None
    for i, ln in enumerate(lines):
        if ln.startswith("## ") and SRC_SECTION in ln:
            sec_start = i
            break
    if sec_start is None:
        print(f"[ERROR] sources.md 缺少「## {SRC_SECTION}」小节 — 先按 assets/CHARTER/sources.template.md "
              "补出三节再登记；本次未改动文件")
        return 1
    sec_end = len(lines)
    for j in range(sec_start + 1, len(lines)):
        if lines[j].startswith("## "):
            sec_end = j
            break

    header_idx = None
    for i in range(sec_start + 1, sec_end):
        if lines[i].lstrip().startswith("|"):
            header_idx = i
            break
    cols: dict[str, int] = {}
    width = len(SRC_HEADER)
    rows: list[tuple[int, list[str]]] = []
    table_end = None
    if header_idx is not None:
        header = _src_split_row(lines[header_idx])
        width = max(len(header), len(SRC_HEADER))
        cols = _src_cols(header)
        if min(cols.values()) < 0:
            print("[ERROR] 「可用外部能力」表头缺列 — 应为 | ID | 类型 | 名称 / 工具 | 能提供什么 | 可用性 | 取用边界 |"
                  "；本次未改动文件")
            return 1
        sep = header_idx + 1
        if sep >= sec_end or not lines[sep].lstrip().startswith("|") or not all(
                re.fullmatch(r":?-{2,}:?", c) for c in _src_split_row(lines[sep])):
            print("[ERROR] 「可用外部能力」表头下缺分隔行（|---|---|...）；本次未改动文件")
            return 1
        i = sep + 1
        while i < sec_end and lines[i].lstrip().startswith("|"):
            rows.append((i, _src_split_row(lines[i])))
            i += 1
        table_end = i

    existing: dict[str, tuple[int, list[str]]] = {}
    for idx, cells in rows:
        cells = list(cells) + [""] * (width - len(cells))
        key = cells[cols["id"]].strip().strip("`")
        existing[key] = (idx, cells)

    if not create:
        if header_idx is None:
            print(f"[ERROR] 还没有「{SRC_SECTION}」清单表，无法更新 {sid}；新增请去掉 --id")
            return 1
        if sid not in existing:
            known = "、".join(sorted(existing)) or "（无）"
            print(f"[ERROR] {sid} 未登记（已有: {known}）；新增请去掉 --id")
            return 1
        idx, cells = existing[sid]
        cells = list(cells) + [""] * (width - len(cells))
        if args.type is not None:
            cells[cols["type"]] = args.type
        if args.provides is not None:
            cells[cols["provides"]] = _src_clean(args.provides)
        if args.boundary is not None:
            cells[cols["boundary"]] = _src_clean(args.boundary)
        if args.availability is not None:
            cells[cols["avail"]] = args.availability
        if args.name is not None:
            nm = _src_clean(args.name)
            cells[cols["name"]] = nm if "用户补充" in nm else f"`{nm}`（用户补充）"
        lines[idx] = "| " + " | ".join(cells[:width]) + " |"
        availability = cells[cols["avail"]].strip()
        note = f"> 用户补充（更新 {sid}，{now()}）「{quote}」"
        lines.insert(table_end, "")
        lines.insert(table_end + 1, note)
    else:
        typ = args.type or "tool"
        provides = _src_clean(args.provides if args.provides is not None else quote)
        if len(re.sub(r"\s+", "", provides)) < 4:
            provides = _src_clean(f"用户补充：{quote}")
        boundary = _src_clean(args.boundary if args.boundary is not None
                              else "只读；只作输入，不写外部系统")
        availability = args.availability or "可用"
        nums = [int(m.group(1)) for k in existing
                if (m := re.fullmatch(r"SRC-(\d{2,})", k))]
        sid = f"SRC-{max(nums, default=0) + 1:02d}"
        cells = [""] * width
        cells[cols.get("id", 0)] = sid
        cells[cols.get("type", 1)] = typ
        cells[cols.get("name", 2)] = name if "用户补充" in name else f"`{name}`（用户补充）"
        cells[cols.get("provides", 3)] = provides
        cells[cols.get("avail", 4)] = availability
        cells[cols.get("boundary", 5)] = boundary
        row_line = "| " + " | ".join(cells[:width]) + " |"
        note = f"> 用户补充：{sid}（{now()}）「{quote}」"
        if header_idx is not None:
            lines.insert(table_end, row_line)
            table_end += 1
            lines.insert(table_end, "")
            lines.insert(table_end + 1, note)
        else:
            placeholder_idx = None
            for i in range(sec_start + 1, sec_end):
                if re.match(r"^\s*[-*]\s*无可用外部能力", lines[i]):
                    placeholder_idx = i
                    break
            table_lines = ["| " + " | ".join(SRC_HEADER) + " |",
                           "|" + "|".join(["---"] * len(SRC_HEADER)) + "|",
                           row_line]
            if placeholder_idx is not None:
                lines[placeholder_idx:placeholder_idx + 1] = table_lines
                table_end = placeholder_idx + len(table_lines)
            else:
                ins = sec_end
                while ins - 1 > sec_start and not lines[ins - 1].strip():
                    ins -= 1
                prefix = [""] if lines[ins - 1].strip() else []
                block = prefix + table_lines
                lines[ins:ins] = block
                table_end = ins + len(block)
            lines.insert(table_end, "")
            lines.insert(table_end + 1, note)

    new_text = "\n".join(lines).rstrip("\n") + "\n"
    try:
        import check_sources  # noqa: PLC0415
        probs = check_sources.check(new_text, Path.cwd())
    except Exception as exc:  # 校验器异常不能吞：宁可不写，也不留一份没核对过的来源表
        print(f"[DENY] 调用 check_sources 失败：{exc} — 本次未改动文件")
        return 1
    if probs:
        print(f"[DENY] 登记后的 sources.md 未过 check_sources（未写入，{len(probs)} 项需修复）:")
        for i, prob in enumerate(probs, 1):
            print(f"  {i}. {prob}")
        return 1

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(new_text, encoding="utf-8")
    log(state, "source", id=sid, name=name, quote=quote,
        type=args.type or "", provides=args.provides or "",
        boundary=args.boundary or "", availability=availability)
    save(state)
    rel = paths.display("sources.md")
    if create:
        print(f"[OK] 外部能力 {sid} 已登记（用户补充 + 原话留痕）→ {rel}")
    else:
        print(f"[OK] 外部能力 {sid} 已更新（用户补充 + 原话留痕）→ {rel}")
    if availability == "不可用":
        print("     当前标「不可用」：next 不再点名；之后能用了用 --id 更新 --availability 可用")
    else:
        print("     之后每次 next 都会点名这项可用能力；取用后写 U-xx（外部能力是输入，不是证据）")
    print("     不回退状态；若成了长期约定，另跑 loopctl.py rule \"…\" --scope tools")
    return 0


def cmd_rework(args) -> int:
    """返工到指定阶段或槽位：作废目标及下游放行。"""
    state = load()
    cur = current_stage(state)
    if cur == "BLOCKED":
        print("[DENY] 当前 BLOCKED，先 loopctl.py answer 回答升级事项再返工")
        return 1
    if cur == "CHARTER":
        print(f"[DENY] 当前 {cur} 不允许返工（立项锚没有上游可回；改原文 / 边界重新 kickoff）")
        return 1
    raw = (args.target or "").strip()
    targets_txt = " / ".join(paths.REWORK_TARGETS)
    slot = paths.slot_of(raw)
    if slot:
        target = paths.stage_for(slot) or ""
        if target not in paths.REWORK_TARGETS:
            print(f"[ERROR] 槽位 {slot} 不在可返工阶段（{targets_txt}）")
            return 1
    else:
        target = raw.upper()
        if target not in paths.REWORK_TARGETS:
            print(f"[ERROR] 返工目标必须是阶段 {targets_txt} 或某个槽位（如 spec.md）")
            return 1
    used = len(self_reworks(state))
    if used >= MAX_REWORKS:
        # 整轮止损：到顶不是再自愈，而是停下并保留未完成交付的真实失败面。
        origin = cur
        state["escalation"] = _budget_escalation(origin, used)
        log(state, "blocked", target=origin, reworks=used, kind="budget")
        save(state)
        print(f"[STOP] 整轮回退已达上限 {used}/{MAX_REWORKS} — 停止自愈，按未完成交付收尾")
        for ln in _unfinished_lines(state):
            print(ln)
        return 1
    state.setdefault("attempts", {})[target] = 0
    (state.get("deny") or {}).pop(target, None)
    # 返工意味着交付物会变：上一次的独立验收记录（如果有）随之失效，必须清掉，
    # 否则新交付会顶着旧验收结论出门。
    had_accept = state.get("acceptance")
    state["acceptance"] = None
    if slot:
        dropped = invalidate_slot(state, slot)
        what = slot
    else:
        dropped = invalidate_from(state, target)
        what = target
    log(state, "rework", target=target if not slot else slot, reason=args.reason,
        dropped_gates=dropped, via="self")
    save(state)
    print(f"[OK] 返工到 {what}；原因已记录。修正后重跑门禁（{gate_hint(target)}）")
    if had_accept:
        print("     上一次的交付验收记录已作废（交付物将变化，重跑后需重新验收或跳过）")
    if dropped:
        print(f"     顺带作废了下游放行：{', '.join(dropped)} — "
              "它们证明的是改动之前的那一版上游，必须逐阶段重跑")
    return 0


def cmd_archive(args) -> int:
    """把上一轮留下的一整套产物挪进 `.trustee/archive/<label>/`。

    为什么需要这个命令，而不是只在 view 里列表：列表只让人"知道"有一堆额外文件，
    不告诉他放哪。没有固定去处，下一轮又会发明第三个目录名（`_previous_run_v2`
    就是这么来的）。给一个位，乱放才成为可以拒绝的行为。

    拒绝的情况都只讲一件事——**别让归档挡住运行目录**：
    搬阶段目录或 `state.json` 会把本轮的工件/状态机搬走。
    """
    base = run_root() / paths.TRUSTEE_DIR
    if not base.is_dir():
        print(f"[ERROR] 没有 {paths.TRUSTEE_DIR}/，先 kickoff")
        return 1

    raw = Path(args.path)
    src = (raw if raw.is_absolute() else base / raw)
    try:
        rel = src.resolve().relative_to(base.resolve())
    except ValueError:
        print(f"[DENY] {args.path} 不在 {paths.TRUSTEE_DIR}/ 里，归档只处理这一处")
        return 1
    if not src.exists():
        print(f"[ERROR] 找不到 {rel.as_posix()}")
        return 1
    # 3.0 布局：`.trustee/<阶段>/` 就是本轮工件容器（阶段目录及其下产物）。
    # 搬走它等于把本轮工件归档——门禁要读的原文/证据会直接消失。
    p0 = rel.parts[0]
    if p0 in paths.STAGES or p0 == "BLOCKED":
        print(f"[DENY] {rel.as_posix()} 是阶段目录或本轮工件，搬走它等于把本轮工件归档。"
              "要整轮存档，先 `init` 新 feature")
        return 1
    if rel.as_posix() in (paths.STATE_NAME, paths.HUMAN_DOC):
        print(f"[DENY] {rel.as_posix()} 是运行态文件，不能归档")
        return 1
    if rel.parts[0] == paths.ARCHIVE_DIR:
        print(f"[DENY] {rel.as_posix()} 已经在 {paths.ARCHIVE_DIR}/ 里")
        return 1

    label = args.label or _archive_label(rel.name)
    dst = base / paths.ARCHIVE_DIR / label
    if dst.exists():
        print(f"[DENY] {paths.ARCHIVE_DIR}/{label} 已存在；换个 --label 或先清理")
        return 1

    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dst))
    state = load()
    log(state, "archive", src=rel.as_posix(), dst=f"{paths.ARCHIVE_DIR}/{label}")
    save(state)
    print(f"[OK] {rel.as_posix()} → {paths.TRUSTEE_DIR}/{paths.ARCHIVE_DIR}/{label}/"
          "（归档位不参与门禁，但仍在 .trustee/ 一处）")
    return 0


def _archive_label(name: str) -> str:
    """`_previous_run_v2` → `previous_run_v2`：去掉前导分隔符就够了，
    不必追问用户"这一轮叫什么"——名字是给人认路的，不是给人起名的。"""
    return name.lstrip("_.-") or name


def cmd_reset(args) -> int:
    # reset 不验链：它正是"状态已经被改坏了"时唯一的合法出口。
    state = load(verify=False)
    problems, sealed = verify_chain(state)
    allowed = set(SEALED_FIELDS) | {"history", "head", "seal", "updated_at",
                                    "charter", "intake"}
    for k in list(state):
        if k not in allowed:
            state.pop(k)
    state["slots"] = {}
    state["attempts"] = {}
    state["deny"] = {}
    state["escalation"] = None
    state["acceptance"] = None
    log(state, "reset", broken_chain=bool(problems) or not sealed)
    save(state)
    if problems:
        print(f"[WARN] 重置前的状态校验失败（{len(problems)} 处）—— 历史已随 reset 重写，"
              "这件事本身记在 reset 事件里")
    print("[OK] 状态已重置为 CHARTER（历史保留）")
    return 0


class _Parser(argparse.ArgumentParser):
    """参数错时回答「那我现在能做什么」，而不是一句 unrecognized arguments。

    真实使用里 BLOCKED 状态下敲 `gate IMPLEMENT pass --note "..."`，只拿到一句
    unrecognized arguments——因为 `--note` 属于 gate，而 gate 还要两个位置参数。
    agent 于是自己绕了两轮。报错本身就是一次交互，它该给出下一步，而不是只否定。
    """

    def error(self, message: str) -> None:          # type: ignore[override]
        print(f"[ERROR] 参数不对：{message}")
        cur = "?"
        try:
            cur = current_stage(load(verify=False))
        except Exception:
            pass
        print(f"[当前状态] {cur}")
        print("  现在能用的三条：")
        if cur == "BLOCKED":
            print("    python3 loopctl.py status                 看卡在哪、等人回答什么")
            print("    python3 loopctl.py answer <序号>           回答升级，回到原状态")
            print("    python3 loopctl.py escalate \"问题\" --one-way --option \"A|代价\"")
        else:
            print("    python3 loopctl.py status                 看阶段、门禁、还差什么")
            print("    python3 loopctl.py next                   下一步该跑哪条")
            print("    python3 loopctl.py gate <槽位|阶段> [pass|fail]")
        print("  说明：--root <项目根> 可放在任意位置；--note 只属于 gate 子命令")
        raise SystemExit(2)


def split_root(argv: list[str]) -> tuple[list[str], str]:
    """把 `--root <路径>` 从任意位置摘出来。

    其它脚本（check_*.py / kickoff.py）都接受 `--root`，只有 loopctl 不收——
    于是同一套命令换个脚本就得改写法。这个差异没有表达任何设计意图，只是历史。
    """
    rest: list[str] = []
    root = ""
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--root":
            if i + 1 < len(argv):
                root = argv[i + 1]
                i += 2
                continue
            root = "."
            i += 1
            continue
        if a.startswith("--root="):
            root = a.split("=", 1)[1]
            i += 1
            continue
        rest.append(a)
        i += 1
    return rest, root


def main() -> int:
    argv, root = split_root(sys.argv[1:])
    if root:
        set_root(root)          # 状态路径跟着根走；其余路径都由 STATE_FILE 推
    parser = _Parser(description="持久化 loop 控制器")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init"); p.add_argument("feature")
    p.add_argument("--mode", choices=list(MODES), default=DEFAULT_MODE,
                   help="执行模式：single 单 agent（未显式选择时的保守默认）/ multi 多身份 subagent")
    p.add_argument("--acceptance", choices=list(ACCEPTANCE_PLANS),
                   default=DEFAULT_ACCEPTANCE_PLAN,
                   help="DONE 后是否做独立验收：yes / no（未显式选择时不做）")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("mode", help="查看或设置工作方式：执行模式（multi/single）与独立验收（yes/no）")
    p.add_argument("value", nargs="?", default="",
                   help="multi 或 single；省略则只打印当前设置（可只改 --acceptance）")
    p.add_argument("--acceptance", choices=list(ACCEPTANCE_PLANS),
                   help="DONE 后是否做独立验收：yes / no")
    p.add_argument("--note", default="", help="改动原因（记进 history）")
    p.set_defaults(func=cmd_mode)

    p = sub.add_parser("brief", help="生成某角色的派单 brief（五段），并卡阶段/前置槽位顺序")
    p.add_argument("task", choices=list(TASK_ORDER),
                   help="角色键：perspective-a|perspective-b|perspective-c|spec-writer|surveyor|"
                        "challenger|designer|coder|code-reviewer|reviewer|verifier|backchecker|acceptor")
    p.add_argument("--unit", default="", help="设计单元 ID（coder / code-reviewer 必填，如 DS-01）")
    p.add_argument("--fix", action="store_true",
                   help="按 `## 代码审查` 的发现返修已写记录但未放行的单元（仅 coder）")
    p.set_defaults(func=cmd_brief)

    p = sub.add_parser("status"); p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_status)

    sub.add_parser("next").set_defaults(func=cmd_next)
    # 人轨那一页：不用记路径，直接打印。
    sub.add_parser("view").set_defaults(func=cmd_view)

    p = sub.add_parser("gate", help="槽位门禁：裁决一个槽位（或一次裁决某阶段全部待过槽位）")
    p.add_argument("slot", help="槽位 id（如 spec.md / IMPLEMENT-DS-01.md）或阶段名（SPEC）")
    p.add_argument("result", nargs="?", default="pass", choices=["pass", "fail"],
                   help="pass（默认）或 fail")
    p.add_argument("--note", default="")
    p.add_argument("--repo", action="append", default=[], metavar="REPO",
                   help="多仓：指定端仓（相对需求根，可重复）；缺省取 SPEC「本轮改动」"
                        "分片里的全部端仓，单仓为 .")
    p.add_argument("--test-log", action="append", default=[], metavar="PATH",
                   help="SURVEY 记基线日志；IMPLEMENT/VERIFY 记当前日志（replay_gate 的输入）。"
                        "可重复；多仓时写 仓库=路径，或让 runtests 生成的来源戳带 repo")
    p.add_argument("--run-checks", action="store_true",
                   help="先真跑 build / lint / test（契约里配了才跑）并各留来源戳——"
                        "测试绿不代表工程能编译，两件都要真跑过")
    p.add_argument("--run-tests", action="store_true",
                   help="只跑测试（--run-checks 的子集，保留旧写法）")
    p.add_argument("--trust-log", action="store_true",
                   help="显式降级：承认日志不是本机执行产生的（必须配 --note，会显示在 status）")
    p.add_argument("--dry-run", action="store_true",
                   help="预检：跑与正式 gate 相同的裁决，但不写 state、不计连败、"
                        "不落 changed.txt / review-input.md——修到预检通过再去掉本参数正式记")
    p.set_defaults(func=cmd_gate)

    p = sub.add_parser("accept", help="DONE 之后的可选独立验收：登记独立 subagent 的验收记录，或 --skip 跳过")
    p.add_argument("--artifact", metavar="PATH",
                   help="验收记录路径（通常 .trustee/DONE/acceptance.md）")
    p.add_argument("--skip", action="store_true", help="跳过可选验收并记下理由（不阻塞交付）")
    p.add_argument("--note", default="", help="跳过理由，或验收补充说明")
    p.set_defaults(func=cmd_accept)

    p = sub.add_parser("escalate", help="登记决策：可逆的给默认值继续跑，不可逆的停下等人")
    p.add_argument("question")
    p.add_argument("--option", action="append",
                   help='选项，形如 "A|计入封顶：实付更高|stay"；'
                        '第三段 action 可省，值为 stay/rework/handoff。字母与序号都会被 answer 接受')
    p.add_argument("--recommend", default="", help="推荐项（字母或序号，必须是选项之一）")
    p.add_argument("--reversible", action="store_true",
                   help="可回滚：不阻塞，默认值先生效，窗口内可推翻")
    p.add_argument("--one-way", dest="one_way", action="store_true",
                   help="不可回滚（迁移/对外契约/删数据/计费/法务）：停下来等人")
    p.add_argument("--default", default="",
                   help="可逆项采纳的默认选项，缺省取 --recommend 或第一个选项")
    p.add_argument("--window", default=None,
                   help="否决窗口，如 30m / 4h / 3d；默认 24h，0 表示立即生效")
    p.set_defaults(func=cmd_escalate)

    p = sub.add_parser("veto", help="推翻可逆决策的默认值，回到提出它的那个阶段重做")
    p.add_argument("id")
    p.add_argument("--choose", required=True, help="改成哪个选项（字母或序号）")
    p.add_argument("--reason", default="", help="为什么推翻；会记进 history")
    p.set_defaults(func=cmd_veto)

    p = sub.add_parser("confirm", help="确认可逆决策的默认值，提前关闭窗口")
    p.add_argument("id")
    p.add_argument("--note", default="")
    p.set_defaults(func=cmd_confirm)

    p = sub.add_parser("answer", help="回答升级问题；choice 用字母（A）或序号（1）")
    p.add_argument("choice")
    p.add_argument("--rule", default="", help="把这次判断沉淀成规则，同类问题不再问")
    p.set_defaults(func=cmd_answer)

    p = sub.add_parser("amend", help="追加需求：写入 L0 变更记录并回到 SPEC 重跑")
    p.add_argument("text")
    p.add_argument("--reason", default="", help="来源/理由")
    # 一条新需求是新事实还是新想象，取决于它从哪来。跑真实数据/压测/既有行为
    # 得到的是观测（observed），必须带可复现指针；其余是转述（stated）。
    # 不分开，"实现后发现要补"这句话永远无法被核对——它两种意思都说得通。
    p.add_argument("--source", choices=["stated", "observed"], default="stated",
                   help="stated 人说/转述；observed 跑出来的事实（必须带 --evidence）")
    p.add_argument("--evidence", default="",
                   help="observed 时必填：可复现的命令、数据查询或文件位置")
    p.set_defaults(func=cmd_amend)

    p = sub.add_parser("evolve", help="交付后自主演进：从已落盘残差选方向开下一轮（回到 SPEC 重跑）")
    p.add_argument("direction", help="优化方向（一句话）")
    p.add_argument("--from", dest="from_", default="", metavar="产物:锚点",
                   help="方向出处，如 evidence.md:残余风险 或 spec.md:SL-02；锚点须在产物里找得到")
    p.set_defaults(func=cmd_evolve)

    p = sub.add_parser("rule", help="沉淀人给的项目规范（如「用 Xcodebuild MCP，不用 xcodebuild CLI」）")
    p.add_argument("text")
    p.add_argument("--scope", default="general", help="范围，如 commands / domain")
    p.add_argument("--write", action="store_true",
                   help="已停用（运行期只写 .trustee/）：保留仅为不打断照旧文档敲命令的人")
    p.set_defaults(func=cmd_rule)

    p = sub.add_parser("constrain", help="约束变化：写 L0 约束台账并回到 SPEC")
    p.add_argument("text")
    p.add_argument("--reason", default="", help="来源/理由")
    p.set_defaults(func=cmd_constrain)

    p = sub.add_parser("advice", help="执行建议：只记录到 .trustee/feedback.md，不改状态")
    p.add_argument("text")
    p.add_argument("--scope", default="general", help="如 loop / verify / docs")
    p.set_defaults(func=cmd_advice)

    p = sub.add_parser("source", help="外部能力补充：用户途中说的工具 / skill / MCP / 信息源登记进 sources.md（标用户补充+原话；不回退）")
    p.add_argument("quote", help="用户原话（留痕用）")
    p.add_argument("--name", default=None, help="工具/能力名称（新增必填；更新已登记项可省）")
    p.add_argument("--type", choices=["skill", "mcp", "tool", "cli"], default=None,
                   help="默认 tool（新增时）")
    p.add_argument("--provides", default=None, help="能提供什么；新增时缺省取用户原话")
    p.add_argument("--boundary", default=None, help="取用边界；新增时缺省「只读；只作输入，不写外部系统」")
    p.add_argument("--availability", choices=["可用", "不可用"], default=None,
                   help="默认 可用；标不可用的项 next 不点名")
    p.add_argument("--id", dest="sid", default="", help="更新已有 SRC-xx（补细节 / 改边界 / 改可用性），不新增编号")
    p.set_defaults(func=cmd_source)

    p = sub.add_parser("rework"); p.add_argument("target"); p.add_argument("--reason", required=True)
    p.set_defaults(func=cmd_rework)

    p = sub.add_parser("archive", help="把上一轮的产物收进 .trustee/archive/<label>/")
    p.add_argument("path", help="相对 .trustee/ 的路径，如 _previous_run_v2")
    p.add_argument("--label", default="", help="归档名，缺省取目录名去掉前导 _ . -")
    p.set_defaults(func=cmd_archive)

    sub.add_parser("reset").set_defaults(func=cmd_reset)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""持久化 loop 控制器：把状态、尝试次数、门禁结果外置到磁盘。

用法:
  python3 loopctl.py init <feature> [--root .]
  python3 loopctl.py status [--json]
  python3 loopctl.py next
  python3 loopctl.py brief <角色键> [--unit DS-xx]      # 生成派单 brief，卡顺序与前置交接单
  python3 loopctl.py enter <STATE>
  python3 loopctl.py gate <STATE> pass|fail [--note TEXT] [--artifact PATH]
  python3 loopctl.py escalate "问题" --reversible --option "做法A|代价" [--default A] [--window 4h]
  python3 loopctl.py escalate "问题" --one-way --option "做法A|代价" --option "做法B|代价" [--recommend 1]
  python3 loopctl.py veto <Q-01> --choose B [--reason "..."]      # 推翻可逆项的默认值
  python3 loopctl.py confirm <Q-01>                                 # 提前确认，不等窗口
  python3 loopctl.py answer <序号> [--rule "沉淀规则"]
  python3 loopctl.py rework <SPEC|SURVEY|DESIGN|IMPLEMENT> --reason TEXT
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
# 脚本按层分了目录，import 仍按裸名，见 scripts/L0/toolchain-probe.py 同一段注释。
sys.path[:0] = [str(SCRIPTS_DIR / d) if d else str(SCRIPTS_DIR)
                for d in ("", "L0", "L1", "L2", "L3", "L4", "AS-IS",
                          "crosscut", "control", "dev", "meta")]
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
# 只允许从这些状态回退（返工），且必须指明目标
# DONE 也在其中：交付后的可选独立验收发现问题时（acceptance 结论不通过），
# 允许按归桶 rework 打开回退回合重跑，而不是让不通过只停在记录里。
REWORK_SOURCES = {"DONE", "VERIFY", "IMPLEMENT", "DESIGN", "SURVEY", "SPEC"}
REWORK_TARGETS = {"SPEC", "SURVEY", "DESIGN", "IMPLEMENT"}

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
# 和模式一样不预设推荐；没得选时取保守侧（不做）。值写进 state.acceptance_plan。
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
    "IMPLEMENT": "Coder（单设计单元上下文）",
    "VERIFY": "Reviewer + Verifier + 回看者（各自独立上下文）",
    "DONE": "独立验收者（可选，未参与实现的 subagent）",
}

# ── 跨 agent 交接：派单由脚本生成，交回落盘为交接单 ─────────────────────
# main Agent 是调度者，不是信息的通道。任何「只在对话里」的传递都可能丢：
# 角色返回的关键发现、未决风险、对下游的约束必须由该角色自己写进
# `.trustee/handoff/<文件>.md`（四节固定），下游角色先读它再开工。
# 顺序由两层保证：
#   - 阶段之间：state 机 + 门禁（未 enter 下一阶段不能派下一阶段的角色）；
#   - 阶段之内：`loopctl.py brief` 只在前置角色的交接单已落盘时才吐 brief，
#     且 `gate` 核本阶段每份交接单齐全（缺一份不放行；DONE 由 accept 核）。
# 交接单不是新工件（不参与覆盖/追溯矩阵），是角色之间的接口。
# 两种模式同一规则：mode 只决定「谁承担角色」与独立性声明怎么写。
HANDOFF_DIR = "handoff"
HANDOFF_SECTIONS = ("产出与落点", "关键发现", "未决与风险", "对下游的约束")
TASK_SPECS = {
    "perspective-a": {
        "stage": "SPEC", "title": "Perspective Writer（A 功能视角）",
        "card": "references/roles/perspective-writer.md",
        "inputs": ["raw.md", "charter.md", "constraints.md"],
        "handoff": "SPEC-perspective-a.md",
        "forbidden": "其余两份视角的交接单与产出、项目代码库、spec.md 及下游产物",
        "outputs": "本角色交接单（含 `## 理解条目` 表）",
        "validators": "交回后由 Spec Writer 归一；check_spec.py / check_l0.py 在 SPEC 门禁裁决",
    },
    "perspective-b": {
        "stage": "SPEC", "title": "Perspective Writer（B 场景视角）",
        "card": "references/roles/perspective-writer.md",
        "inputs": ["raw.md", "charter.md", "constraints.md"],
        "handoff": "SPEC-perspective-b.md",
        "forbidden": "其余两份视角的交接单与产出、项目代码库、spec.md 及下游产物",
        "outputs": "本角色交接单（含 `## 理解条目` 表）",
        "validators": "交回后由 Spec Writer 归一；check_spec.py / check_l0.py 在 SPEC 门禁裁决",
    },
    "perspective-c": {
        "stage": "SPEC", "title": "Perspective Writer（C 约束反例视角）",
        "card": "references/roles/perspective-writer.md",
        "inputs": ["raw.md", "charter.md", "constraints.md"],
        "handoff": "SPEC-perspective-c.md",
        "forbidden": "其余两份视角的交接单与产出、项目代码库、spec.md 及下游产物",
        "outputs": "本角色交接单（含 `## 理解条目` 表）",
        "validators": "交回后由 Spec Writer 归一；check_spec.py / check_l0.py 在 SPEC 门禁裁决",
    },
    "spec-writer": {
        "stage": "SPEC", "title": "Spec Writer",
        "card": "references/roles/spec-writer.md",
        "inputs": ["raw.md", "charter.md", "constraints.md"],
        "prereq": ["perspective-a", "perspective-b", "perspective-c"],
        "handoff": "SPEC-spec-writer.md",
        "forbidden": "项目代码库、实现推理与下游产物（evidence/review/backcheck）",
        "outputs": "spec.md、traceability.md（L1）、convergence.md「理解视角比对」表",
        "validators": "check_spec.py spec.md · check_granularity.py spec.md · check_l0.py traceability.md",
    },
    "surveyor": {
        "stage": "SURVEY", "title": "Surveyor",
        "card": "references/roles/surveyor.md",
        "inputs": ["spec.md", "raw.md", "charter.md", "constraints.md", "commands.md", "sources.md"],
        "handoff": "SURVEY-surveyor.md",
        "forbidden": "无强制禁读产物；不得以注释/命名/未运行推断作结论，旧版现实审计只作线索",
        "outputs": "reality-audit.md（含 `## 现有能力地图`、`## 需求现状盘查`）、survey-ledger.md、逐仓基线日志",
        "validators": "check_reality.py reality-audit.md --spec spec.md · check_survey.py survey-ledger.md reality-audit.md · verify_evidence.py reality-audit.md . --test-log <基线日志>",
    },
    "challenger": {
        "stage": "SURVEY", "title": "独立挑战者",
        "card": "references/roles/challenger.md",
        "inputs": ["spec.md", "reality-audit.md", "survey-ledger.md"],
        "prereq": ["surveyor"],
        "handoff": "SURVEY-challenger.md",
        "forbidden": "主勘察的推理过程、对话上下文、草稿；只认落盘产物与可执行证据",
        "outputs": "survey-ledger.md 的 `## 独立挑战` 节（含 `新增项反证`），并写本角色交接单",
        "validators": "check_survey.py survey-ledger.md reality-audit.md",
    },
    "designer": {
        "stage": "DESIGN", "title": "Designer",
        "card": "references/roles/designer.md",
        "inputs": ["spec.md", "reality-audit.md", "traceability.md", "constraints.md"],
        "handoff": "DESIGN-designer.md",
        "forbidden": "下游 evidence/review 结论；缺现状字段不得在设计里补事实",
        "outputs": "workorders.md（每个 DS 含 `- 复用检查：`）、gwt.md、traceability.md 的 L1→L2/L2→L3 链接",
        "validators": "check_units.py workorders.md traceability.md · check_units.py gwt.md traceability.md · check_granularity.py",
    },
    "coder": {
        "stage": "IMPLEMENT", "title": "Coder（单设计单元）",
        "card": "references/roles/coder.md",
        "inputs": ["workorders.md", "gwt.md", "spec.md", "reality-audit.md", "commands.md", "constraints.md"],
        "prereq": ["designer"],
        "handoff": "IMPLEMENT-<unit>.md",
        "unit": True,
        "forbidden": "其他设计单元的实现推理与改动；review.md / evidence.md 的历史自评结论",
        "outputs": "当前 DS-xx 改动边界内的源码与测试、证据片段（命令/输出/退出码）",
        "validators": "commands.md 的 build/test；commands.md 的 lint；loopctl.py gate IMPLEMENT pass --dry-run 预检",
    },
    "reviewer": {
        "stage": "VERIFY", "title": "Reviewer",
        "card": "references/roles/reviewer.md",
        "inputs": ["raw.md", "spec.md", "gwt.md", "constraints.md", "review-input.md"],
        "handoff": "VERIFY-reviewer.md",
        "forbidden": "实现者推理、evidence.md 自评、上一轮 review 结论、convergence/backcheck 结论",
        "outputs": "review.md、本角色交接单",
        "validators": "check_review.py review.md",
    },
    "verifier": {
        "stage": "VERIFY", "title": "Verifier",
        "card": "references/roles/verifier.md",
        "inputs": ["spec.md", "gwt.md", "constraints.md", "raw.md", "commands.md", "changed.txt", "review-input.md"],
        "handoff": "VERIFY-verifier.md",
        "forbidden": "实现过程与实现者自评、上一轮 evidence 结论、review/backcheck 结论",
        "outputs": "evidence.md、current_tests.txt / build.txt / lint.txt（脚本生成）、traceability.md 的 `## L4 实现证据`、本角色交接单",
        "validators": "check_evidence.py evidence.md spec.md changed.txt · verify_evidence.py · rollup_coverage.py",
    },
    "backchecker": {
        "stage": "VERIFY", "title": "回看者",
        "card": "references/roles/backchecker.md",
        "inputs": ["raw.md", "traceability.md", "charter.md"],
        "handoff": "VERIFY-backchecker.md",
        "forbidden": "spec.md、gwt.md、workorders.md、review/evidence/convergence 结论与实现推理",
        "outputs": "backcheck.md、本角色交接单",
        "validators": "check_backcheck.py backcheck.md traceability.md spec.md",
    },
    "acceptor": {
        "stage": "DONE", "title": "独立验收者",
        "card": "references/roles/acceptor.md",
        "inputs": ["charter.md", "spec.md"],
        "handoff": "DONE-acceptor.md",
        "forbidden": "实现过程与实现者推理；对照 charter/spec 与交付物自行重跑",
        "outputs": "acceptance.md、本角色交接单",
        "validators": "check_acceptance.py acceptance.md",
    },
}
TASK_ORDER = tuple(TASK_SPECS)


def stage_tasks(stage: str) -> list[str]:
    return [k for k in TASK_ORDER if TASK_SPECS[k]["stage"] == stage]


def handoff_rel(key: str, unit: str | None = None) -> str:
    """交接单相对项目根的路径。coder 每个设计单元一份。"""
    name = TASK_SPECS[key]["handoff"]
    if TASK_SPECS[key].get("unit"):
        name = name.replace("<unit>", unit or "<unit>")
    return f"{paths.TRUSTEE_DIR}/{HANDOFF_DIR}/{name}"


def handoff_path(key: str, unit: str | None = None) -> Path:
    return run_root() / handoff_rel(key, unit)


def workorder_units() -> dict[str, str]:
    """读 workorders.md 的 DS-xx 块（id → 正文）；读不到返回空 dict。"""
    p = paths.resolve("workorders.md")
    if not p.exists():
        return {}
    text = p.read_text(encoding="utf-8", errors="ignore")
    parts = re.split(r"^##\s+((?:DS|W|U|T)-\d+)[^\n]*$", text, flags=re.M)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts), 2)}


def workorder_deps(uid: str, units: dict[str, str]) -> list[str]:
    body = units.get(uid) or ""
    m = re.search(r"^-[ \t]*依赖[：:][ \t]*(.*)$", body, re.M)
    if not m:
        return []
    return [d for d in re.findall(r"(?:DS|W|U|T)-\d+", m.group(1)) if d != uid]


def units_progress(state: dict) -> tuple[list[str], list[str], str | None]:
    """设计单元进度：(计划, 已完成, 当前)。

    计划以 workorders.md 为准，完成以对应 `IMPLEMENT-<DS>.md` 交接单落盘且合规为准；
    state.units.current 记录最近一次 `brief coder --unit` 派出的单元（跨会话续跑用）。
    """
    plan = list(workorder_units())
    done = [uid for uid in plan if not _handoff_problems_for("coder", uid)]
    cur = None
    u = state.get("units") if isinstance(state, dict) else None
    if isinstance(u, dict):
        cur = u.get("current") or None
        if cur and cur not in plan:
            cur = None
    return plan, done, cur


def _handoff_problems_for(key: str, unit: str | None = None) -> list[str]:
    rel = handoff_rel(key, unit)
    p = run_root() / rel
    label = f"{key}{'(' + unit + ')' if unit else ''}"
    if not p.exists():
        return [f"缺少交接单 {rel}（{label}）— 角色交回前自己写四节"
                f"（{' / '.join(HANDOFF_SECTIONS)}），先跑 loopctl.py brief {key}"
                + (f" --unit {unit}" if unit else "")]
    try:
        txt = p.read_text(encoding="utf-8", errors="ignore")
    except OSError as e:
        return [f"交接单 {rel} 读取失败：{e}"]
    probs = []
    if not txt.strip():
        probs.append(f"交接单 {rel} 为空 — 写清四节：{' / '.join(HANDOFF_SECTIONS)}")
    for sec in HANDOFF_SECTIONS:
        if not re.search(rf"^#{{2,3}}\s+{re.escape(sec)}", txt, re.M):
            probs.append(f"交接单 {rel} 缺少『## {sec}』节（{label}）")
    if key.startswith("perspective-"):
        if not re.search(r"^#{2,3}\s+理解条目", txt, re.M) or not re.search(
                r"^\|\s*P-\d+", txt, re.M):
            probs.append(f"交接单 {rel} 缺 `## 理解条目` 表（至少一行 `| P-xx | … |`）— "
                         "Spec Writer 要直接读三份条目归一，不能由主 Agent 转述")
    return probs


def check_handoffs(target: str, state: dict) -> list[str]:
    """门禁核本阶段角色的交接单：缺一份不放行（信息不能靠对话转述）。

    两种模式同一规则：single 也按角色落盘，brief 与 gate 没有模式分支。
    """
    keys = stage_tasks(target)
    if not keys:
        return []
    reasons: list[str] = []
    units = workorder_units() if target == "IMPLEMENT" else {}
    for key in keys:
        if TASK_SPECS[key].get("unit"):
            if not units:
                reasons.append("无法核对 Coder 交接单：workorders.md 解析不到 DS-xx")
            else:
                for uid in units:
                    reasons.extend(_handoff_problems_for(key, uid))
        else:
            reasons.extend(_handoff_problems_for(key))
    return reasons


def chosen_mode(state: dict | None) -> str | None:
    """用户选定的执行模式。旧 state 没有该字段按 single（当时本来就只有单 agent）；
    新 state 该字段为 null 时返回 None（还没选，调用方应按未选处理）。"""
    state = state or {}
    if "mode" not in state:
        return DEFAULT_MODE
    m = state.get("mode")
    return m if m in MODES else None


def current_mode(state: dict | None) -> str:
    """当前执行模式（显示与判定用）；未选时取保守侧 single。"""
    return chosen_mode(state) or DEFAULT_MODE


def acceptance_plan(state: dict | None) -> str:
    """DONE 后要不要独立验收：yes / no。旧 state 缺字段按 no（当时没有这一项）。"""
    state = state or {}
    if "acceptance_plan" not in state:
        return DEFAULT_ACCEPTANCE_PLAN
    v = state.get("acceptance_plan")
    return v if v in ACCEPTANCE_PLANS else DEFAULT_ACCEPTANCE_PLAN
MAX_ATTEMPTS = 3
# 「pass 被拦下」也计入同一套失败预算，否则三次上限在最常见的路径上是死的：
# next 指挥的是 `gate X pass --run-checks`，检查不过只会打一行 [DENY]，state 一个
# 字节都不动。AI 于是可以「改一点再试」无限循环——正是 skill 承诺禁止的自愈。
#
# 阈值比 MAX_ATTEMPTS 高：改代码→测试→再改是 TDD 的正常节奏，3 次远不够。
# 5 次还没过基本可以断定是原地打转，而不是在逼近答案。
MAX_DENY = 5
# 整轮止损：层间来回绕时，每次 rework 都会把目标层及下游的连败计数清零，于是每层都
# 不超限、整体可以烧很久。这里再给一个「上次人介入后 AI 自驱回退」的总上限——
# 到顶不再自愈，停下来给未完成交付的真实失败面（卡在哪 / 哪条没过 / 已试什么）。
MAX_REWORKS = 6

# 「要不要问人」的判据不是「AI 有多不确定」，而是「改错了收不收得回来」。
# 可回滚的决策由 AI 定默认值继续跑，人只在窗口内反对时才介入——没人反对不等于
# 没人知道：决定留在 state 与人轨视图里，交付时一并列出。人不在也不该卡死。
VETO_WINDOW_H = 24

# 这些状态的产物是"可以被悄悄改动的文档"。记 pass 时必须指到具体文件并留下指纹，
# 否则事后无法回答：这次放行是关于哪一版 spec 的？
# 凭一句话记 pass 等于伪造许可证——门禁脚本的结论必须能追到具体文件版本。
DOC_STATES = {"SPEC", "SURVEY", "DESIGN", "VERIFY"}
# 每个状态由哪些产物共同担保：gate 逐份裁决，enter 逐份核对，缺一份就不许推进。
# 这是「一个阶段有几份产物」的唯一来源——提示语也从这里生成，不再另抄一份。
# 必交工件表的唯一定义在 paths.py（索引表要标「必交」，而 loopctl 依赖 paths，
# 常量只能住在上游）。这里只别名，不复制。
GATE_REQUIRED_ARTIFACTS = paths.GATE_REQUIRED_ARTIFACTS


# 每个阶段落笔前必须先读到的工件。读者为 `ai` 的工件必须出现在这里——
# check_release.py 会核对，否则「下一轮 AI 会读它」就只是一句没有机制的话。
# 只列"不读就会写错"的：一阶段超过 4 份，说明这一阶段的边界没划清。
# 顺序即重要性：先原文，再契约，再约束。
STAGE_READS = {
    "CHARTER": ["intake.md"],
    "SPEC": ["raw.md", "charter.md", "constraints.md", "requirements-checklist.md"],
    "SURVEY": ["spec.md", "raw.md"],
    "DESIGN": ["spec.md", "reality-audit.md", "traceability.md"],
    "IMPLEMENT": ["workorders.md", "gwt.md", "reality-audit.md"],
    "VERIFY": ["spec.md", "raw.md", "gwt.md", "review.md"],
}

def _fill_artifact_paths(item: str) -> str:
    """把清单里的 `{path:evidence.md}` 换成这一行真正的落点。

    清单原来只写文件名，而它的阶段目录是**产出阶段 ≠ 落点阶段**：证据包在实现期
    写，落点却在 VERIFY 目录。靠猜的代价是实测那一次——写对阶段、放错目录、
    门禁报「缺少 .trustee/L4/VERIFY/evidence.md」，再复制三份去凑。
    路径由 paths.display 现算，清单里不手抄任何目录名。
    """
    return re.sub(r"\{path:([\w.\-]+)\}",
                  lambda m: paths.display(m.group(1), run_root()), item)


# 每个阶段「做完」的判据清单。**唯一权威在这里**：next 每次打印，
# 各层方法文档只写理由，不再各抄一份步骤序列——四份等价描述里，执行者
# 每次抓到的顺序都不一样，这是"流程不规范"的机械原因。
# 一条一行，措辞是动作 + 可判据（谁判），不写成原则。
# 需要指到具体文件时写 `{path:<工件名>}`，由上一行那个函数换算，不手抄目录名。
STAGE_CHECKLIST = {
    "CHARTER": [
        "条件表四必答齐（kickoff 生成，不手抄模板）",
        "可用外部能力已清点并填进 {path:sources.md}（kickoff 已铺骨架，在原位填三节；必有「## 可用外部能力」小节，没有可用能力也要显式写一行；骨架丢了照模板 assets/L0/sources.template.md）",
        "命令契约已写（{path:commands.md}，照模板 assets/L0/commands.template.md），test 槽位实测能跑（toolchain-probe）",
        "RUN 覆盖了 PROJECT 槽位时，偏离表已登记（commands.md）",
    ],
    "SPEC": [
        "原文每句话有去向（check_l0 条款账本）",
        "每条 RS 有维度标签 + 可量化验收 + 边界",
        "每条 TF 写了起始状态表（或显式「单一起点」）：差异落到具体步骤（check_spec）",
        "constraints.md 的每条 C-xx 已转成 CON 并挂到 RS（check_spec）",
        "歧义表逐类表态，没有 [NEEDS CLARIFICATION] 残留",
        "traceability 的 RS 行挂上 RQ parent（后面的 DS/AC/EV 行也要逐层补，"
        "VERIFY 的 rollup_coverage 靠它全局反推）",
    ],
    "SURVEY": [
        "`## 勘察范围` 已写（本轮改动片 → 端仓/目录/入口 + 排除项与理由，带锚点；`本轮沿用` 只查接口面，`另一轮`/`不做` 不盘）（check_reality）",
        "`## 现有能力地图`（含代码叫法/别名）与 `## 需求现状盘查`（每条 RS：已实现/可复用/需开发 + 依据）齐全（check_reality --spec）",
        "六层 Blast Radius 填全，C-xx 都带 文件:行",
        "候选账本 survey-ledger.md：13 类耦合检索各有 Q-xx 与落盘原始输出（非注释行数=命中数；Q 输出是全量分母，H 只登记进入判断的候选），候选命中 100% 处置，每个 C-xx 有可执行行为证据锚点与账本依据（check_survey）",
        "独立挑战由新上下文反证一轮并回写缺口；每个新增 C-xx 有 `新增项反证`（换词/换入口 + 锚点）（check_survey 核对字段与抽查条目；独立性声明写「独立—载体」或如实「降级—原因」）",
        "声称的命中数/基线数字可回译（verify_evidence）",
        "基线日志 + build/lint 基线已建（后面所有「新增几条」的分母）",
    ],
    "DESIGN": [
        "每片四行片内结构都表态（check_units）",
        "同一件事只有一个持有者，跨片不重复（check_units）",
        "每条 DS 挂 GWT，含应判失败的样例（check_units）",
        "每个带 `现状勘察` 的 DS 写 `- 复用检查：<≥8 字 + 锚点>`（check_units）",
        "traceability 补上本阶段的 DS/AC 行（缺的人到 VERIFY 才发现 0/12）",
    ],
    "IMPLEMENT": [
        "每片 build 与 test 全绿（gate --run-checks）",
        "每个设计单元有自己的 `IMPLEMENT-<DS>.md` 交接单；`brief coder --unit DS-xx` 记当前单元，state.units 记已完成进度",
        "改动边界与 changed.txt 双向对账（改了没申报 → 拒；生不出清单要声明「不可用 + 为什么」）",
        "暂存区 ⊆ 申报（产物、被 ignore 仍 add、未申报文件都拒）",
        "review-input.md 已生成，外部输入（含测试改动）有分母",
        "证据包写进 {path:evidence.md} —— 它是 VERIFY 的落点，实现期就开始逐片记；"
        "写在本阶段目录里，VERIFY 会找不到",
    ],
    "VERIFY": [
        "外部输入逐条处置（含测试改动与用户约束，check_review）",
        "八维逐项表态 + 八类缺陷逐类表态（check_review）",
        "证据是 auto/review，没有 self 自报；依赖未就绪写 BLOCKED 并逐条登记进残余风险",
        "回看逐条 RQ + 流程断点（check_backcheck）",
        "amend 过的话，impact.md 逐项写处置（check_backcheck）",
        "review 与 backcheck 由没参与实现的上下文产出——自己审自己等于没审；"
        "多身份模式（multi）产物头部写 `- 独立性：独立 — 载体：<subagent 标识>`，"
        "单 agent 模式（single）写 `- 独立性：降级 — 原因：单 agent 模式`；"
        "multi 下降级 / 缺声明会被标「独立性未保证」",
    ],
}


def missing_artifacts(target: str, gate: dict | None) -> list[str]:
    """这个阶段还差哪几份产物没被裁决过。"""
    have = {Path(a.get("path", "")).name for a in ((gate or {}).get("artifacts") or [])}
    return [n for n in GATE_REQUIRED_ARTIFACTS.get(target, []) if n not in have]


def gate_hint(state: str) -> str:
    """给出「记这次门禁」的确切命令，一次给全本阶段的产物。

    1.2.0 之前这里给的是 `python3 scripts/xxx.py`——那时 gate 只是登记处，
    人得先手跑一遍再"报告通过"。现在 gate 自己跑裁决脚本，再叫人先跑一遍
    就是误导：跑两次、且第二次的结论仍以脚本为准。

    1.3.0 之前 `--artifact` 只能给一份，于是 DESIGN/VERIFY 的提示只带第一份：
    照着做、enter 被拒、再补一份——无人值守时这是一次必然的重复往返。
    """
    arts = "".join(f" --artifact {paths.display(n)}" for n in GATE_REQUIRED_ARTIFACTS.get(state, []))
    # 比测试日志的三个阶段，提示直接给 --run-checks：它自己执行并写来源戳。
    # 给 --test-log 是在教人交一份无法证明来源的文本，1.3.0 起不再这么提示。
    # 1.4.0 起从 --run-tests 换成 --run-checks：build 也要跑，不能只跑测试。
    log = " --run-checks" if state in PROVENANCE_STATES else ""
    return f"loopctl.py gate {state} pass{arts}{log}"


VIEW_BANNER = "本页由 loopctl 在每次状态变更时重写"
DONE_HINT = ("交付完成；可选：让独立 subagent 按 references/L4/acceptance-card.md 再做一次工作验收"
             "（loopctl.py accept --artifact .trustee/L4/DONE/acceptance.md，或 --skip）")


def acceptance_text(state: dict) -> str:
    """交付验收一行话（DONE 后的可选步骤）：status / view / next 共用同一份措辞。"""
    acc = state.get("acceptance") or {}
    if not acc:
        if state.get("state") == "DONE":
            return ("未做（可选：loopctl.py accept --artifact .trustee/L4/DONE/acceptance.md "
                    "或 --skip）")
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

    用户打开 `.trustee/` 看到十几份文件，真正要回答的只有三句：「这份谁看」「它管
    哪一层」「不要行不行」。所以用一张表答完，**不另开一份附录**——两份清单迟早走散，
    而走散之后要维护的就是两份都不是真的。

    还没产出的工件照样占两格（「现在」空着、说明照写），理由是这张表本身就是回答
    「后面还会多出什么」的地方：不提前摆出来，每多一份文件都是一次意外。占位还让
    表保持稳定——落盘只是把空格填上，读的人不用回头重读一遍。

    所以视图不引用 `references/ARTIFACT-MAP.md`：那个路径在 skill 里，在项目里解析
    不了。项目里的这一页必须能独立回答上面三句。
    """
    root = run_root()

    def present(rel: str) -> str:
        return "有" if (root / paths.TRUSTEE_DIR / rel).exists() else "—"

    # 根下这三份不产自任何阶段（README 是投影、state 是状态源、feedback 是建议），
    # 所以写死在前：它们永远在场，不跟着阶段变。
    lines = [
        "| 谁读 | 层 | 阶段 | 文件 | 现在 | 这份文件在讲什么 |",
        "|---|---|---|---|---|---|",
        f"| 人 | 横切 | 全阶段 | `{paths.TRUSTEE_DIR}/{paths.HUMAN_DOC}` | 有 "
        f"| 就是你正在读的这一页：现在在哪、在等你什么。它是 `state.json` 的视图，删掉会自动重建 |",
        f"| 机器 | 横切 | 全阶段 | `{paths.TRUSTEE_DIR}/{paths.STATE_NAME}` | 有 "
        f"| loop 的唯一状态源。只有 `loopctl.py` 能改，手改会被链校验发现 |",
        f"| 人 | 横切 | 全阶段 | `{paths.TRUSTEE_DIR}/{paths.FEEDBACK_NAME}` "
        f"| {present(paths.FEEDBACK_NAME)} "
        f"| {paths.purpose_for(paths.FEEDBACK_NAME)} |",
    ]
    for r in paths.artifact_rows(root=root):
        if r["name"] == paths.HUMAN_DOC:
            continue                      # 上一行已经写了，不重复占位
        has = "有" if paths.resolve(r["name"], root).exists() else "—"
        lines.append(
            f"| {READER_LABEL.get(r['reader'], r['reader'])} | {r['layer']} | {r['stage']} "
            f"| `{r['where']}{r['name']}` | {has} "
            f"| {paths.purpose_for(r['name']) or '—'} |")
    role_keys = [k for k in TASK_ORDER if not TASK_SPECS[k].get("unit")]
    filled = sum(1 for k in role_keys if not _handoff_problems_for(k))
    units = workorder_units()
    unit_done = [u for u in units if not _handoff_problems_for("coder", u)]
    unit_note = f"；IMPLEMENT 单元交接单 {len(unit_done)}/{len(units)}" if units else ""
    hdir = root / paths.TRUSTEE_DIR / HANDOFF_DIR
    lines.append(
        f"| — | 横切 | 全阶段 | `{paths.TRUSTEE_DIR}/{HANDOFF_DIR}/` "
        f"| {'有' if hdir.is_dir() and any(hdir.iterdir()) else '—'} "
        f"| 角色交接单（{filled}/{len(role_keys)} 份角色单已落盘{unit_note}）：四节固定 "
        "产出与落点 / 关键发现 / 未决与风险 / 对下游的约束；两种模式都必写，gate 核（DONE 由 accept 核） |")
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
    """本轮允许出现在 `.trustee/` 里的相对路径（含各代旧位置的豁免）。

    以前是拿 `parts` 长度手写 `len==1 / len==2` 判定，布局改成两级后这种写法
    只能靠再加一层 if——而且每加一代就多一处漏判的机会。改成从 `paths.target()`
    反推：**合法路径集合由工件表算出**，布局再变也不用改这里。
    """
    base = root / paths.TRUSTEE_DIR
    legal: set[str] = {paths.STATE_NAME, paths.HUMAN_DOC, paths.FEEDBACK_NAME}
    for name in paths.ARTIFACT_NAMES:
        rel = paths.target(name, root).relative_to(base).as_posix()
        legal.add(rel)
        legal.add(rel + ".meta.json")          # runtests 写的来源戳 sidecar
    # 旧代际豁免：v3 `.trustee/<阶段>/x`、v2 `.trustee/<层号>/x`、v1 `.trustee/x`。
    # 读取得回去就不算散落，只在 migrate 报告里出现。
    for name in paths.ARTIFACT_NAMES:
        legal.add(name)
        legal.add(name + ".meta.json")
        for stage in paths.STAGES:
            legal.add(f"{stage}/{name}")
            legal.add(f"{stage}/{name}.meta.json")
        for d in paths.LEGACY_LAYER_DIRS:
            legal.add(f"{d}/{name}")
            legal.add(f"{d}/{name}.meta.json")
    return legal


def _legal_evidence_prefixes(root: Path) -> tuple[str, ...]:
    """账本原始输出的合法落点前缀：各阶段工件目录下的 `evidence/`。

    候选账本（survey-ledger.md）要求检索原始输出落盘，约定放在同阶段目录的
    `evidence/` 里；它们是本轮工件的一部分，不该被当成「散落文件」。只放开这一
    个子目录，其余乱放仍会被点名。
    """
    base = root / paths.TRUSTEE_DIR
    out = {"evidence/"}
    for name in paths.ARTIFACT_NAMES:
        out.add(paths.target(name, root).parent.relative_to(base).as_posix() + "/evidence/")
    for stage in paths.STAGES:
        out.add(f"{stage}/evidence/")
    for d in paths.LEGACY_LAYER_DIRS:
        out.add(f"{d}/evidence/")
    return tuple(sorted(out))


# 只在特定条件下才产出的工件：没有就不建，`next` 不把它说成「缺」。
OPTIONAL_READS = frozenset({"constraints.md", "requirements-checklist.md"})
# runtests.py 落盘的日志及其来源戳：早于所属阶段的门禁生成是正常顺序（验证者写证据时要引用）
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
        if rel.split("/")[0] == HANDOFF_DIR:
            continue                      # 角色交接单：角色之间的接口，不进工件表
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
    cur = state.get("state", "CHARTER")
    gate = (state.get("gates") or {}).get(cur) or {}
    a = state.get("attempts", {}).get(cur, 0)
    d = state.get("deny", {}).get(cur, 0)
    verdict = {"pass": "已通过", "fail": "未通过"}.get(gate.get("result", ""), "未记录")
    missing = missing_artifacts(cur, gate)
    if cur == "BLOCKED":
        esc0 = state.get("escalation") or {}
        nxt = ("整轮止损：按未完成交付收尾或人工接手（见下）"
               if (esc0.get("kind") == "budget")
               else "已升级：等人答 `loopctl.py answer <序号>`，别继续自愈")
    elif cur == "DONE":
        nxt = acceptance_text(state) if state.get("acceptance") else DONE_HINT
    elif gate.get("result") == "pass" and not missing:
        # 门禁过了就该往前走。这里若还写 `gate ... pass`，读的人会再跑一遍门禁
        # 而不是推进——正是本轮修掉的那类"提示与状态不一致"。
        nxt = f"`loopctl.py enter {FORWARD.get(cur, 'DONE')}`"
    elif missing:
        # 「还没写」和「写了没裁决」是两件事：前者要它去写，后者只要补记一次门禁。
        gaps = [n for n in missing if not paths.resolve(n, run_root()).exists()]
        nxt = (f"先写 {'、'.join(gaps)}，然后 `{gate_hint(cur)}`" if gaps
               else f"补齐未裁决的产物：`{gate_hint(cur)}`")
    else:
        nxt = f"`{gate_hint(cur)}`"
    arts = "、".join(a_["path"].split("/")[-1] for a_ in (gate.get("artifacts") or [])) or "—"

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
        f"| 阶段 | **{cur}**（{' → '.join(STATES[:-2])}） |",
        f"| 执行模式 | {mode} — {MODE_LABEL[mode]} |",
        f"| 本阶段门禁 | {verdict} |",
        f"| 连续未通过 | gate fail {a}/{MAX_ATTEMPTS} · 记 pass 被拦 {d}/{MAX_DENY} |",
        f"| 整轮回退 | {len(self_reworks(state))}/{MAX_REWORKS}（AI 自驱，上次人介入后） |",
        f"| 度量 | {metrics_line(state)} |",
        f"| 独立性 | {ind_text} |",
        f"| 交付验收 | {acceptance_text(state)}（启动选择：独立验收={plan}） |",
        f"| 已裁决产物 | {arts} |",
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
            "会回到提出它的那一层重做，该层及之后的门禁全部作废。",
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
            "需求原文见 `.trustee/L0/CHARTER/raw.md`（若存在）；若它也不在，说明这次运行",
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
        f"| 同层连败（gate fail {MAX_ATTEMPTS} 次，或记 pass 被拦 {MAX_DENY} 次） | 失败条目 + 已试修复 + 根因假设 | 判断方向，避免其继续盲目尝试 |",
        "| 触及授权红线 | 具体操作 + 影响范围 | 授权或否决 |",
        "",
        "除此之外不来找你。**没有「请确认一下」这种无效确认**——需要确认的只有上面四类。",
        "",
        "**可回滚的取舍不进这张表**：AI 定默认值直接往下走，只留一次否决窗口（见上）。"
        "默认值不是暗箱——它记在 `state.json` 里，交付时逐条列给你，推翻一次回到它那一层重做。",
        "",
        "## 四、目录里有什么，谁该读",
        "",
        "> **人只看本页**；**机器** = 脚本读它内容并据此拒绝；**AI** = 下一阶段落笔前先读。"
        "第二列是层——出问题时回到这一层改，不是回到「出问题的那个文件」。",
        "",
        *existing_artifacts(),
        "",
        "「现在」空着的那几行是还没产出的，不是漏了：轮到它的时候会自动填上，"
        "换行不会变，所以这一页可以一直开着看。",
        "",
        f"目录约定 `{paths.TRUSTEE_DIR}/<层>/<阶段>/<工件>`：同一个阶段可能跨层，"
        "而同一阶段在不同层的产物不一样（`VERIFY` 在 L4 留证据、在 L0 记欠账、在 AS-IS 存测试日志）。"
        "所以找文件先想「哪一层的问题」，比想「哪个阶段」省一次翻找。",
        "",
        f"**本轮产物只写 `{paths.TRUSTEE_DIR}/`，没有第二处。** `AGENTS.md` 是**你自己**"
        "维护的文件：本 skill 只在 `install.sh --with-agents` 被显式要求时往它首尾写一段"
        "入口标记（`--uninstall` 原样撤销）——那是安装钩子，不是本轮产物。",
        "",
        f"命令契约分两级：`PROJECT` 在 `AGENTS.md` 的「命令契约」段（项目自己维护，"
        f"本 skill 只读不写），`RUN` 在 `{paths.TRUSTEE_DIR}/crosscut/CHARTER/"
        f"{paths.COMMANDS_NAME}`（本次开发的取值）。读取逐槽位合并，`RUN` 优先。"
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
    entry = {"at": now(), "event": event, "state": state["state"], **extra}
    state.setdefault("history", []).append(entry)


def gate_of(state: dict, name: str | None = None) -> dict | None:
    return state.get("gates", {}).get(name or state["state"])


def invalidate_from(state: dict, target: str) -> list[str]:
    """作废 target 及**其后每一层**的放行，返回被作废的层名。

    为什么是「及之后」而不是「这一层」：一次 pass 是对**当时那一版上游**的裁决。
    上游一改，下游每条 pass 都在替它没见过的版本背书。最刺眼的一例是回设计层：
    `rework DESIGN` 之后重新实现、`enter IMPLEMENT` 通过，而 IMPLEMENT 的旧 pass
    还在——它冻结的证据文件（changed.txt / evidence.md）在重新实现之前一个字节
    都没变，`gate_stale()` 判不出失效，`enter VERIFY` 直接放行。所以「回上游改
    一轮」曾经能绕过它本该重跑的那道门禁，而绕的方式不需要任何伪造。

    连败计数一并清零：那几次失败是对旧上游的失败，不该算在新一轮头上。
    veto 与 rework 走同一个函数——同一件事只有一种实现。
    """
    if target in STATES and STATES.index(target) <= STATES.index("IMPLEMENT"):
        state.pop("units", None)
    start = STATES.index(target) if target in STATES else 0
    dropped: list[str] = []
    for st in STATES[start:]:
        if state["gates"].pop(st, None):
            dropped.append(st)
        state.setdefault("attempts", {})[st] = 0
        state.setdefault("deny", {}).pop(st, None)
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
    """state 里的按仓基线 → {repo: sha}。老状态单仓是一个字符串，按 "." 读。"""
    v = (state or {}).get(field)
    if isinstance(v, dict):
        return {paths.norm_repo(k): str(x) for k, x in v.items() if x}
    if isinstance(v, str) and v:
        return {".": v}
    return {}


def store_bases(state: dict, field: str, bases: dict[str, str]) -> None:
    """写回基线：单仓保持字符串（老格式不变）；多仓写 {repo: sha}。"""
    bases = {paths.norm_repo(k): v for k, v in bases.items() if v}
    if set(bases) <= {"."}:
        state[field] = bases.get(".", "")
    else:
        state[field] = bases


def log_records(state: dict, field: str) -> dict[str, dict]:
    """state 里的基线/当前日志登记 → {repo: {path, sha}}。"""
    v = (state or {}).get(field) or {}
    if isinstance(v, dict) and isinstance(v.get("repos"), dict):
        return {paths.norm_repo(k): x for k, x in v["repos"].items() if isinstance(x, dict)}
    if isinstance(v, dict) and v.get("path"):
        return {".": v}
    return {}


def store_log_records(state: dict, field: str, records: dict[str, dict]) -> None:
    records = {paths.norm_repo(k): v for k, v in records.items() if v}
    if set(records) <= {"."}:
        state[field] = records.get(".", {})
    else:
        state[field] = {"repos": records}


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
    """所有 git 交付仓暂存区里待提交的文件（需求根相对，多仓带前缀）。空 = 还没 add。"""
    out: list[str] = []
    for r in repos_now():
        d = paths.repo_dir(Path.cwd(), r)
        if not _is_git_repo(d):
            continue
        prefix = "" if r == "." else r.rstrip("/") + "/"
        for line in _git(["diff", "--cached", "--name-only"], d).splitlines():
            name = line.strip().replace("\\", "/")
            # 不能用 lstrip("./")：它按字符集剥，会把 `.trustee/` 剥成 `trustee/`，
            # 于是产物目录看起来像普通目录，判据整条失效。
            while name.startswith("./"):
                name = name[2:]
            if name:
                out.append(prefix + name)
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
AC_PARENT_RE = re.compile(r"parent[：:]\s*((?:DS|W|U|T)-\d+)")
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
                                if SKIP_MARK_RE.search(ln):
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
                    elif ln.startswith("+") and SKIP_MARK_RE.search(ln[1:]):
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
                  "> 来源 `.trustee/crosscut/CHARTER/constraints.md`。审查必须逐条说明"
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
SEALED_FIELDS = ("version", "feature", "state", "attempts", "deny", "gates",
                 "escalation", "pendings", "rules", "l0", "baseline_log", "current_log",
                 "survey_base", "mode", "acceptance_plan", "acceptance", "units")
# 1.6.0 及以前的字段集（= 上面去掉 1.7.0 起新增的 survey_base / mode / acceptance / units）。
# 只用于**读取**旧状态时认一次旧口径的封印：字段集增长不该让途中的一次运行被判成
# 篡改。见 verify_chain。
LEGACY_SEALED_FIELDS = tuple(
    f for f in SEALED_FIELDS
    if f not in ("survey_base", "mode", "acceptance_plan", "acceptance", "units"))
# 逐代列出而不是只留最早一版：升级可能跨不止一个版本，漏一档就会把中间版本的
# 未改状态判成篡改。缺字段按 None 计入，所以更老的 state 可能同时对上多档：
#   2.2 的 state 没有 mode 字段，按 2.2 档与按 2.3 早期档算出的摘要相同，
#   因此 2.2 档必须排在 2.3 早期档前面，才能报出更准确的那一档说明。
LEGACY_SEALED_SETS = (
    (tuple(f for f in SEALED_FIELDS
           if f not in ("mode", "acceptance_plan", "acceptance", "units")),
     "封印按 2.2 的口径核对通过（本版多了 mode、acceptance_plan、acceptance、units 字段）；"
     "下一次写入会自动重封，无需 reset"),
    (tuple(f for f in SEALED_FIELDS if f != "units"),
     "封印按 2.3.0 早期口径核对通过（本版多了 units 字段，记录 IMPLEMENT 设计单元进度）；"
     "下一次写入会自动重封，无需 reset"),
    (LEGACY_SEALED_FIELDS,
     "封印按 1.6.0 的口径核对通过（本版多了 survey_base、mode、acceptance_plan、acceptance、units 字段）；"
     "下一次写入会自动重封，无需 reset"),
)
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
        # 升级当天最常见的"不一致"根本不是篡改：封印覆盖的字段集会随版本增长
        # （1.7.0 加了 `survey_base`，2.3.0 加了 `mode` / `acceptance`），旧版本写下的
        # 摘要按新口径算必然对不上。只认「某个历史口径也能对上」这一种情况，且明说
        # 是旧口径——宽恕一个已知的历史形状，不等于放弃判定。
        for fields, note in LEGACY_SEALED_SETS:
            if state.get("seal") == _digest_with(state, fields):
                CHAIN_NOTES.append(note)
                break
        else:
            problems.append("门禁/尝试次数/当前状态在最后一次事件之后被改动过")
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
            f"          loopctl.py gate <状态> pass --run-checks（或 runtests.py --out {log_path}）",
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
    state = {
        "version": 1,
        "feature": args.feature,
        "state": "CHARTER",
        "attempts": {},
        "deny": {},
        "gates": {},
        "escalation": None,
        "rules": [],
        "history": [],
        "mode": getattr(args, "mode", None) or DEFAULT_MODE,
        "acceptance_plan": getattr(args, "acceptance", None) or DEFAULT_ACCEPTANCE_PLAN,
        "acceptance": None,
    }
    log(state, "init", feature=args.feature, mode=state["mode"],
        acceptance_plan=state["acceptance_plan"])
    save(state)
    print(f"[OK] 初始化 {args.feature} → CHARTER（mode={state['mode']}，"
          f"acceptance={state['acceptance_plan']}）；"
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
        state["mode"] = value
        log(state, "mode", frm=old_mode, to=value, note=note)
    if plan_changed:
        state["acceptance_plan"] = new_plan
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
        if state.get("state") == "DONE" and not state.get("acceptance"):
            print("     DONE 之后按新选择走：要验收就 accept --artifact，不做就 accept --skip")
    return 0


def cmd_brief(args) -> int:
    """按角色生成派单 brief（固定五段），并卡住「顺序不对 / 前置没交回」。

    为什么不是主 Agent 手写 brief：五段里最容易缺的是「输入清单」与「禁读清单」，
    而漏一份输入就是漏一条信息；更糟的是阶段内顺序（三视角 → Spec Writer、
    Surveyor → 挑战者、Designer → Coder 单元）只靠对话约定时，模型会提前开工。
    这里把角色 spec 表放在脚本里，brief 由表生成；前置角色的交接单没落盘
    就拒绝吐 brief（两种模式同一规则）——顺序与输入都不再靠记忆。
    """
    state = load_loop()
    cur = state["state"]
    key = args.task
    spec = TASK_SPECS[key]
    if cur == "BLOCKED":
        print("[DENY] 当前处于 BLOCKED，等待人工回答；不能派单")
        print("       先 loopctl.py status 看问题，loopctl.py answer <字母> 回答后再继续")
        return 1
    if spec["stage"] != cur:
        print(f"[DENY] 当前阶段是 {cur}，{key}（{spec['title']}）属于 {spec['stage']} — "
              "顺序不能跳。先完成当前阶段门禁并 enter。")
        print(f"       当前阶段角色键：{' / '.join(stage_tasks(cur)) or '—'}")
        return 1
    if ((state.get("gates") or {}).get(cur) or {}).get("result") == "pass":
        nxt = FORWARD.get(cur, "DONE")
        print(f"[DENY] {cur} 门禁已通过，下一步是 loopctl.py enter {nxt}，不重复派单")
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
        if unit in done:
            rest = [u for u in plan if u not in done]
            nxt = f"下一单元：{rest[0]}（loopctl.py brief coder --unit {rest[0]}）" if rest else \
                  "全部单元已完成，可跑 gate IMPLEMENT pass --artifact evidence.md"
            print(f"[DENY] {unit} 已完成（.trustee/handoff/IMPLEMENT-{unit}.md 已落盘）；{nxt}")
            return 1

    # 前置交接单：阶段内顺序的项目外化（两种模式同一规则：不落盘不派单）。
    plan_units, done_units, _ = units_progress(state) if spec.get("unit") else ([], [], None)
    prereq_files: list[tuple[str, str, bool]] = []      # (label, rel, exists)
    for pk in spec.get("prereq", []):
        rel = handoff_rel(pk)
        prereq_files.append((pk, rel, (run_root() / rel).is_file()
                             and bool((run_root() / rel).read_text(encoding="utf-8", errors="ignore").strip())))
    if spec.get("unit") and unit:
        for dep in workorder_deps(unit, units):
            rel = handoff_rel(key, dep)
            prereq_files.append((f"{key}（{dep}）", rel, (run_root() / rel).is_file()
                                 and bool((run_root() / rel).read_text(encoding="utf-8", errors="ignore").strip())))
    missing = [(label, rel) for label, rel, ok in prereq_files if not ok]
    if missing:
        print("[DENY] 前置角色尚未交回交接单，不能派单（顺序由交接单保证）：")
        for label, rel in missing:
            print(f"  - 缺 {label}：{rel}")
        print("       先给前置角色派单、按其角色卡完成并写出交接单，再回来跑这条 brief")
        return 1

    card = str(paths.SKILL_ROOT / spec["card"])
    print(f"[BRIEF] {key} — {spec['title']}（{cur}{' · ' + unit if unit else ''}）")
    print(f"1 角色卡：{card}")
    print("   — 先读卡、按卡执行；主 Agent 不得口头改写职责")
    print(f"2 本次目标：{cur} · {spec['title']}" + (f" · 只做 {unit}" if unit else ""))
    print("3 输入清单：")
    for n in spec["inputs"]:
        p = paths.resolve(n)
        mark = "" if p.exists() else ("（可选，未产出）" if n in OPTIONAL_READS else " [缺]")
        print(f"   · {paths.display(n)}{mark}")
    if prereq_files:
        print("   上游交接单（先读，必须逐条承接）：")
        for label, rel, ok in prereq_files:
            print(f"   · {rel}{'' if ok else ' [缺]'}")
    print(f"   禁读（独立性）：{spec['forbidden']}")
    print(f"4 产物与契约：{spec['outputs']}")
    hrel = handoff_rel(key, unit)
    if key == "acceptor":
        hcheck = "accept 登记时核"
    elif spec.get("unit"):
        hcheck = "gate 逐单元核"
    else:
        hcheck = "gate 会核"
    print(f"   交接单（必写，{hcheck}）：{hrel}")
    print(f"   四节固定：{' / '.join(HANDOFF_SECTIONS)}"
          + ("；另含 `## 理解条目` 表（| P-xx | … |）" if key.startswith("perspective-") else ""))
    print(f"   校验器：{spec['validators']}")
    print("5 完成判据：按角色卡「完成判据与上报出口」；预检通过后交回主 Agent 记门禁；"
          "交回前先把交接单落盘")
    print("   — 关键发现 / 未决风险 / 对下游的约束必须写进交接单，不能只在对话里说")
    if spec.get("unit") and unit:
        rest = [u for u in plan_units if u not in done_units and u != unit]
        print(f"   单元进度：已完成 {len(done_units)}/{len(plan_units)}"
              + (f"（{'、'.join(done_units)}）" if done_units else "") + f"；本次 {unit}"
              + (f"；之后 {' → '.join(rest)}" if rest else ""))
        state["units"] = {"plan": plan_units, "current": unit, "done": done_units}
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
    gate = gate_of(state)
    attempts = state["attempts"].get(state["state"], 0)
    print(f"feature : {state['feature']}")
    print(f"state   : {state['state']}")
    mode = current_mode(state)
    print(f"mode    : {mode}（{MODE_LABEL[mode]}）")
    plan = acceptance_plan(state)
    print(f"plan    : 启动选择 独立验收={plan}（{ACCEPTANCE_PLAN_LABEL[plan]}）")
    if state.get("units"):
        up, ud, uc = units_progress(state)
        if up:
            print(f"units   : 设计单元 已完成 {len(ud)}/{len(up)}"
                  + (f"（{'、'.join(ud)}）" if ud else "")
                  + (f"；当前 {uc}" if uc else "")
                  + (f"；未完成 {' → '.join(u for u in up if u not in ud)}"
                     if len(ud) < len(up) else "；全部完成"))
    print(f"attempts: {attempts}/{MAX_ATTEMPTS}")
    # pass 被拦下的次数单独列：它和 attempts 一样是"连败"，只是发现者是门禁而不是 AI。
    # 不显示的话，status 会看起来一片正常，而实际上已经快到升级点了。
    denied = (state.get("deny") or {}).get(state["state"], 0)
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
    if state["state"] == "DONE" or state.get("acceptance"):
        print(f"accept  : {acceptance_text(state)}")
    line = f"gate    : {gate['result'] if gate else '未运行'}"
    if gate and gate.get("note"):
        line += f"  ({gate['note']})"
    arts = (gate.get("artifacts") or []) if gate else []
    for item in arts:
        line += f"\n          artifact: {item['path']} @{item['sha']}"
    prov = (gate or {}).get("provenance")
    if prov:
        per_repo = prov.get("repos") if isinstance(prov.get("repos"), dict) else {}
        if per_repo:
            for r in sorted(per_repo):
                pv = per_repo[r]
                if pv.get("verified"):
                    line += (f"\n          [{r}] 日志来源: 已验证"
                             + (f"（{pv.get('cmd', '')[:48]}）" if pv.get("cmd") else ""))
                else:
                    line += (f"\n          [{r}] 日志来源: 未经验证 — "
                             f"{pv.get('source', '')}（降级放行）")
        else:
            line += ("\n          日志来源: 已验证" + (f"（{prov.get('cmd', '')[:48]}）" if prov.get("cmd") else "")
                     if prov.get("verified") else
                     f"\n          日志来源: 未经验证 — {prov.get('source', '')}（降级放行）")
    print(line)
    stale = gate_stale(state)
    if stale:
        print(f"          失效: {stale} — 需重跑门禁")
    still = missing_artifacts(state["state"], gate)
    if still:
        print(f"          还缺: {', '.join(still)} — 未裁决，enter 会被拒")
    problems, sealed = verify_chain(state)
    if problems:
        print("chain   : 校验失败 — 状态文件在 loopctl 之外被改过")
        for p in problems:
            print(f"          {p}")
        print("          手改的 pass 不认；用 loopctl.py reset 重来")
    elif not sealed:
        print("chain   : 未封印（1.3.0 之前的文件；下次写入时建立基线）")
    else:
        print(f"chain   : 完好（{len(state.get('history') or [])} 条事件，head {state['head'][:8]}）")
    pend = state.get("pendings") or []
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
        # 只报数会让人以为"知道就行"。真正要堵的是它们挡住运行目录：
        # 同一个 spec.md 出现两份时，改错版本的代价是整轮返工。
        print(f"          收进归档位: loopctl.py archive <路径>  → {paths.TRUSTEE_DIR}/{paths.ARCHIVE_DIR}/")
    return 0


def cmd_enter(args) -> int:
    state = load_loop()
    target = args.state.upper()
    if target not in STATES:
        print(f"[ERROR] 未知状态 {target}；合法值: {', '.join(STATES)}")
        return 1
    current = state["state"]
    allowed = {FORWARD.get(current)}
    if target not in allowed:
        legal = sorted(x for x in allowed if x)
        print(f"[DENY] {current} → {target} 非法；允许: {', '.join(legal) if legal else '（无，本层只能 rework）'}")
        if target in REWORK_TARGETS:
            print("       返工请用: loopctl.py rework <目标> --reason ...")
        return 1
    gate = gate_of(state)
    if not gate or gate["result"] != "pass":
        print(f"[DENY] {current} 门禁尚未通过，不能进入 {target}；先记门禁: {gate_hint(current)}")
        print("       gate 会自己跑裁决脚本，不需要先手跑一遍再报告通过。")
        if current == "VERIFY":
            # 验证没过不是死路：定向回退比原地硬改更省一轮。归因写在 --reason 里，
            # 所以不再需要一个只做归因、不产工件、也没有门禁的中间状态。
            print("       已确认是某层的错: loopctl.py rework <SPEC|SURVEY|DESIGN|IMPLEMENT> "
                  "--reason '根因与归桶结论'")
            print("       还没定位: loopctl.py gate VERIFY fail --note '哪几项没过'（三次后转人工）")
        return 1
    # 一个状态可能由多份产物共同担保（DESIGN 要 workorders+gwt，VERIFY 要 evidence+convergence）。
    # 只记了一份就放行，等于让另一半从没被裁决过。
    missing = missing_artifacts(current, gate) if target == FORWARD.get(current) else []
    if missing:
        print(f"[DENY] {current} 还缺门禁记录: {', '.join(missing)}")
        print(f"        {gate_hint(current)}   ← 一条命令补齐，不必逐份记")
        return 1
    stale = gate_stale(state)
    if stale:
        print(f"[DENY] {current} 的放行已失效：{stale}")
        print(f"        产物改动后必须重跑门禁并重新记录: {gate_hint(current)}")
        return 1
    # 交付前最后一道：暂存区。门禁时刻核过，但之后仍可能 add 一次；
    # 进 DONE 之前再看一眼，代价是一次 git diff --cached。
    if target == "DONE":
        commit_reasons, _ = check_commit_scope(state)
        if commit_reasons:
            print("[DENY] 交付前暂存区仍与本轮申报对不上：")
            for r in commit_reasons:
                print(f"  - {r}")
            print("        撤出（git restore --staged）或补进设计声明的改动边界，再 enter DONE")
            return 1
    state["state"] = target
    state["attempts"][target] = 0
    (state.get("deny") or {}).pop(target, None)
    if target == "IMPLEMENT":
        state["units"] = {"plan": list(workorder_units()), "current": None, "done": []}
        # 改动清单以这一刻为分母。用"现在"当起点会把实现之前的改动漏掉，用
        # 仓库第一次提交当起点则会把别人的历史算进来——只在进入实现时钉一次。
        # 基线提交以 SURVEY 钉住的快照为准：返工/重跑时 HEAD 可能已包含本轮提交，
        # 拿 HEAD 当起点会把已做的改动从清单里漏掉。
        bases = repo_bases(state, "survey_base")
        for r in repos_now():
            if not bases.get(r):
                h = vcs_base(r)
                if h:
                    bases[r] = h
        store_bases(state, "implement_base", bases)
    log(state, "enter", target=target)
    # 交付是窗口的终点：还没到期的默认值在这里一并结算，不能带着「待否决」出门。
    # 短跑（十几分钟就跑完）永远到不了 24 小时，所以这个点必须结算；
    # 结算不等于悄悄生效——下面把每一条都打出来，人看报告时能逐条推翻。
    landed = open_pendings(state)
    for p in landed:
        p["status"], p["how"] = "adopted", "enter-done"
        p["resolved_at"] = now()
        log(state, "veto-adopted", id=p["id"], adopted=p["default"], how="enter-done")
    save(state)
    if target == "DONE":
        ind = independence_notes(state)
        if ind:
            print(f"[WARN] 独立性未保证 — {'；'.join(ind)}")
    print(f"[OK] 进入 {target}")
    if landed:
        print(f"[NOTE] {len(landed)} 项可逆决策按默认值落地（否决窗口未到，交付时一并列出）：")
        for p in landed:
            print(f"       {p['id']} {p['question']} → {_opt_text(p, p['default'])}")
        print("       要改: loopctl.py veto <ID> --choose <字母>（会回到提出它的那一层重做）")
    if target == "DONE":
        # advice 只写不读时，它是"写完即归档"的又一例：人既不知道有这几条，
        # 也没机会在交付那一刻决定要不要把它们变成规则。交付是唯一会看结论的时刻，
        # 所以在这里报一次数，而不是让它躺在目录里。
        fb = paths.trustee_file("feedback.md")
        try:
            n_fb = sum(1 for ln in fb.read_text(encoding="utf-8").splitlines()
                       if ln.startswith("- "))
        except OSError:
            n_fb = 0
        if n_fb:
            try:
                shown = fb.relative_to(Path.cwd()).as_posix()
            except ValueError:          # 在别的目录跑 loopctl（如安装目录）
                shown = str(fb)
            print(f"[NOTE] 本次记下 {n_fb} 条执行建议（{shown}）——"
                  "只改 loop 本身，要不要沉淀成规则由你决定")
        plan = acceptance_plan(state)
        if plan == "no":
            if not state.get("acceptance"):
                state["acceptance"] = {"result": "skipped",
                                       "note": "启动时选择不做独立验收", "at": now()}
                log(state, "accept-skip", note="启动时选择不做独立验收")
                save(state)
                print("[NOTE] 启动时选择不做独立验收 → 已记为跳过（不影响交付结论）；"
                      "要补做仍可产出 .trustee/L4/DONE/acceptance.md 后 "
                      "loopctl.py accept --artifact .trustee/L4/DONE/acceptance.md")
        elif not state.get("acceptance"):
            print("[NOTE] 启动时选择要独立验收：让未参与实现的独立 subagent 按 "
                  "references/L4/acceptance-card.md 产出 .trustee/L4/DONE/acceptance.md，")
            print("       然后 loopctl.py accept --artifact .trustee/L4/DONE/acceptance.md"
                  "（改主意用 loopctl.py mode --acceptance no）")
    return 0


# 每个产物由哪个脚本裁决。记 pass 时**必须实际执行**，不能只验文件存在——
# 否则 gate 变成了"AI 说它跑过了"的登记处，正是本 skill 要消灭的那种自我证明。
# 值 = (必需文件, [命令 argv...])；命令的 cwd 是当前工作目录（项目根）。
ARTIFACT_CHECKS = {
    "spec.md": (
        ["spec.md"],
        [["check_spec.py", "spec.md"], ["check_granularity.py", "spec.md"]],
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
        ["gwt.md", "traceability.md"],
        [["check_units.py", "gwt.md", "traceability.md"],
         ["check_granularity.py", "gwt.md"]],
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
}


def run_artifact_checks(ap: Path) -> list[str]:
    """跑产物对应的校验器。返回阻塞原因列表（空 = 全部通过）。"""
    spec = ARTIFACT_CHECKS.get(ap.name)
    if not spec:
        return [f"没有为 {ap.name} 登记校验器 —— 未知产物不能获得放行"
                f"（已登记: {', '.join(sorted(ARTIFACT_CHECKS))}）"]
    required, cmds = spec
    reasons = []
    for name in required:
        if not paths.resolve(name).exists():
            reasons.append(f"缺少 {paths.display(name)} —— {ap.name} 的裁决依赖它，不能单独放行")
    if reasons:
        return reasons
    # 校验器的参数也要走统一解析：新布局在 .trustee/<阶段>/，旧项目仍在根目录。
    resolved_cmds = [
        [argv[0], *[paths.display(a) if a in paths.ARTIFACT_NAMES else a for a in argv[1:]]]
        for argv in cmds
    ]
    return run_scripts(resolved_cmds)


def cmd_accept(args) -> int:
    """DONE 之后的可选独立验收：记录一次独立 subagent 的验收结论，或显式跳过。

    它不是第七道门禁：交付在 enter DONE 已经完成，验收不阻塞交付，也不写 gates。
    它把「跑完之后要不要再用 subagent 验收一次」变成一条有记录的显式选择：
      - 要做 → 独立 subagent 按 assets/L4/acceptance.template.md 产出 acceptance.md，
               check_acceptance 裁决记录格式与结论一致性，登记 artifact + sha；
      - 不做 → --skip --note 留下为什么不做。
    结论「不通过」也登记（这是真发现）；随后的回退按归桶走 `loopctl.py rework <目标>`。
    """
    state = load_loop()
    cur = state["state"]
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
              "照 assets/L4/acceptance.template.md 写，落 .trustee/L4/DONE/acceptance.md")
        return 1
    handoff_probs = _handoff_problems_for("acceptor")
    if handoff_probs:
        print("[DENY] 独立验收者交接单缺失或不合规，不能登记验收：")
        for r in handoff_probs:
            print(f"  - {r}")
        return 1
    blocking = run_artifact_checks(ap)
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


def run_state_checks(target: str, state: dict, logs: dict[str, str] | None = None) -> list[str]:
    reasons: list[str] = []
    logs = {paths.norm_repo(k): v for k, v in (logs or {}).items() if v}

    # 先核本阶段各角色的交接单（两种模式同一规则）：信息不能只活在对话里，缺一份不放行。
    reasons.extend(check_handoffs(target, state))

    if target in ("CHARTER", "SPEC"):
        reasons.extend(check_l0_anchor(state))

    if target == "SPEC":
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

    if target == "CHARTER":
        # 开工先清点当前会话可用的外部能力（其他 skill / MCP / 工具）：
        # 没有清单与取用记录，取到的信息就消失在对话里；没有能力也要显式写一行。
        if not paths.resolve("sources.md").exists():
            reasons.append("缺少 sources.md — 开工时清点当前会话可用的 skill / MCP / 工具，"
                           "登记取到了什么、落在哪、采用还是拒绝；没有就写一行「无可用外部能力…」"
                           "（kickoff 会铺骨架；补写照模板 assets/L0/sources.template.md）")
        else:
            reasons.extend(run_scripts([["check_sources.py", paths.display("sources.md")]]))
        # 启动门禁的问题只有一个：现在能不能自动验收。探针自己会实测 test 槽位。
        probe = paths.script("toolchain-probe.py")
        if not probe.exists():
            return [f"探针不存在: {probe} —— CHARTER 门禁没有裁决者"]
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

    if target == "SURVEY":
        # 事实回译必须在 SURVEY 就做：reality-audit.md 里"调用方 1 处 / 基线 128 passed"
        # 这类声称如果等到 VERIFY 才核对，中间 DESIGN/IMPLEMENT 全部建在假现状上。
        # 基线日志此刻刚由 --test-log 给出，正好是核对"声称的 case 数"的输入。
        #
        # 重跑 SURVEY（reset / rework 回来）时代码可能已经改完：勘察写的是基线那一刻
        # 的事实，必须和 VERIFY 一样绑到基线快照，否则「命中 0 处」会被当前树判失实。
        if paths.resolve("reality-audit.md").exists():
            cmd = ["verify_evidence.py", paths.display("reality-audit.md"), "."]
            for repo in sorted(logs):
                cmd += ["--test-log", logs[repo]]
            cmd += _at_args(repo_bases(state, "survey_base"))
            reasons.extend(run_scripts([cmd]))

    if target in ("IMPLEMENT", "VERIFY"):
        base_recs = log_records(state, "baseline_log")
        cur_recs = log_records(state, "current_log")
        names = sorted(set(base_recs) | set(logs) | set(repos_now()))
        multi = len(names) > 1 or names != ["."]
        if not base_recs:
            reasons.append("没有基线日志可用 —— 回归裁决无从执行。\n"
                           "        先重跑 SURVEY 门禁并登记基线：\n"
                           f"        {gate_hint('SURVEY')}")
        else:
            changed = registered_baseline_changes()
            for repo in names:
                tag = f"端仓 {repo} " if multi else ""
                base = (base_recs.get(repo) or {}).get("path") or ""
                if not base:
                    reasons.append(f"{tag}没有基线日志可用 —— 回归裁决无从执行。\n"
                                   "        先重跑 SURVEY 门禁并登记基线：\n"
                                   f"        {gate_hint('SURVEY')}")
                    continue
                cur = logs.get(repo) or (cur_recs.get(repo) or {}).get("path") or ""
                if not Path(base).exists():
                    reasons.append(f"{tag}基线日志不存在: {base}")
                    continue
                if not cur or not Path(cur).exists():
                    cur_text = cur or "current_tests.txt"
                    reasons.append(f"{tag}当前测试日志不存在: {cur_text} —— 先跑 test-log 槽位导出\n"
                                   f"        {gate_hint(target)}")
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

    if target == "VERIFY":
        # 完成度反推与证据核验都属 VERIFY 的裁决范围，不再只写在文档里。
        if paths.resolve("traceability.md").exists():
            cmds = [["rollup_coverage.py", paths.display("traceability.md")]]
            if paths.resolve("reality-audit.md").exists():
                cmds[0].append(paths.display("reality-audit.md"))
            reasons.extend(run_scripts(cmds))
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
            {"label": "A", "text": "继续在本层修（需给出新假设）", "action": "stay"},
            {"label": "B", "text": f"回退到上一层（{BACK_LAYER.get(target, '上层')}）修正规格/设计",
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
    ("convergence.md", "三视角"),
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
        st = h.get("target") or h.get("state") or ""
        if st and st not in first:
            first[st] = h.get("event", "")
    passed = {h.get("target") or h.get("state") for h in hist if h.get("event") == "gate_pass"}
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
    return ("门禁 {n} 次（一次通过 {a}/{b} 层）· 升级 {e} 次 · 回退 {r} 次".format(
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
            {"label": "A", "text": "人工接手：给出新假设/新方向后回到本层继续", "action": "stay"},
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
    layer = esc.get("state") or state.get("state") or "?"
    gate = (state.get("gates") or {}).get(layer) or {}
    reason = ""
    for h in reversed(hist):
        if h.get("event") in ("gate_fail", "gate_deny") \
                and (h.get("target") or h.get("state")) == layer:
            reason = h.get("note") or h.get("reason") or ""
            break
    if gate:
        why = f"（门禁 {gate.get('result', '未通过')}" + (f"：{reason}" if reason else "") + "）"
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
            # 从这里开始给「换个层试」的建议：同一层第 4 次失败，多半是根因不在这里。
            print(f"[STALL] {target} 已连续 {n} 次被拦下。若根因在上一层，rework 比原地再试省一轮：")
            print("        loopctl.py rework <SPEC|SURVEY|DESIGN|IMPLEMENT> "
                  "--reason '根因与归桶结论'")
        return
    state["state"] = "BLOCKED"
    state["escalation"] = _escalation(target, n, reason)
    log(state, "blocked", target=target, attempts=n)
    save(state)
    print(f"[BLOCKED] {target} 连续 {n} 次被门禁拦下 → 已升级，等待人工回答")
    print("          现在需要的是一个新假设，而不是又一次重跑：loopctl.py answer <A|B|C>")


def cmd_gate(args) -> int:
    state = load()
    target = args.state.upper()
    if target != state["state"]:
        print(f"[ERROR] 当前状态是 {state['state']}，不能记录 {target} 的门禁")
        return 1
    result = args.result.lower()
    if result not in ("pass", "fail"):
        print("[ERROR] 门禁结果只能是 pass 或 fail")
        return 1
    dry = bool(getattr(args, "dry_run", False))
    if dry and result != "pass":
        print("[ERROR] --dry-run 只用于预演 pass 能否放行；记 fail 不预检")
        return 1
    if target == "DONE":
        print("[DENY] DONE 是终态，不再记 gate；交付后的可选独立验收用 "
              "loopctl.py accept --artifact .trustee/L4/DONE/acceptance.md（或 --skip）")
        return 1
    if dry:
        print(f"[DRY-RUN] {target} 预检：跑与正式 gate 相同的裁决，但不写 state、"
              "不计连败、不落 changed.txt / review-input.md")

    # 裸文件名也走统一解析：新布局在 .trustee/<阶段>/，旧项目仍在项目根。
    # 1.3.0 之前这里直接用 Path(args.test_log)，于是"按文档写 baseline_tests.txt"
    # 在 v3 布局下指向一个不存在的路径——门禁报"日志不存在"，而文件明明在 .trustee/ 里。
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

    # 一个阶段可能由多份产物共同担保（DESIGN = workorders + gwt，VERIFY = evidence +
    # convergence）。1.3.0 起 --artifact 可重复，一次把本阶段所有产物都裁决掉：
    # 之前只收一份，提示也只给一份，照着做必然被 enter 拒一次再补一份。
    arts = [str(Path(a)) for a in (args.artifact or []) if a]
    for a in arts:
        if not Path(a).exists():
            print(f"[ERROR] --artifact 指向的文件不存在: {a}")
            print("        不能为一份不存在的产物记放行——那是最隐蔽的伪造。")
            return 1
    artifact = str(Path(arts[0]).resolve()) if arts else ""
    art_sha = fingerprint(Path(arts[0])) if arts else ""

    if result == "pass" and target in DOC_STATES and not arts:
        need = " ".join(f"--artifact {n}" for n in GATE_REQUIRED_ARTIFACTS[target])
        print(f"[ERROR] {target} 记 pass 必须带 --artifact（应含 "
              f"{'、'.join(GATE_REQUIRED_ARTIFACTS[target])}）")
        print("        凭一句话记 pass 等于伪造许可证：门禁结论必须能追到具体的文件版本。")
        print(f"        通过后应为: loopctl.py gate {target} pass {need}")
        return 1

    # --run-checks / --run-tests：真跑一遍，日志与来源戳一起产出。
    # 这是唯一能证明"日志来自真实执行"的路径；其余路径只能靠 sidecar 或显式降级。
    #
    # build 与 test 是两件事，1.4.0 之前只跑后者：测试跑的是产物，build 跑的是
    # **能不能产出产物**。典型现场是单测全绿、工程其实编译不过（增量缓存命中了
    # 旧目标、测试目标不含出错的模块）。那一版的 evidence.md 里 `build：PASS`
    # 只是手写的一行，没有任何东西能证伪它。
    checks: list[str] = []
    if result == "pass":
        if args.run_checks:
            # build / lint / test 各证明一件事，不能互相顶替：
            #   build 证明能产出产物（测试绿不蕴含工程能编过）
            #   lint  证明没有把已知的坏形状又写一遍（静态可判的那部分质量）
            #   test  证明行为对
            # lint 只在 VERIFY 跑：IMPLEMENT 出口再跑一次会覆盖同一份 lint.txt，
            # 让「哪一次结果支撑了这份证据」说不清。SURVEY 与 VERIFY 各有自己的落点。
            checks = ["build", "test-log"]
            if target == "VERIFY":
                checks.append("lint")
        elif args.run_tests:
            checks = ["test-log"]          # 保留旧名：只跑测试的那一档
        elif target == "SURVEY":
            # 基线是后面所有「新增几条」的分母。不在这里钉住，VERIFY 的 lint / build
            # 结论就没有对照物——存量告警会被当成这一轮引入的，或者反过来被一笔抹掉。
            # 只跑 lint 与 build：test 的基线有自己的来源（--test-log），
            # SURVEY 不该因为这里多跑一次就拦住。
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
                # lint / build 都有两个落点：SURVEY 的是基线（分母），VERIFY 的是本轮结果。
                # 同名会互相覆盖，于是下一轮 SURVEY 一跑就把上一轮的结论抹掉。
                if slot in ("lint", "build") and target == "SURVEY":
                    name = f"{slot}-baseline.txt"
                else:
                    name = {"build": "build.txt", "lint": "lint.txt"}.get(slot) or (
                        "baseline_tests.txt" if target == "SURVEY" else "current_tests.txt")
                slot_cmd = contract_path_command(Path("."), slot, repo)
                if slot == "test-log" and not slot_cmd:
                    # test-log 可省：runtests 自己会退回 test 槽位（模板与
                    # 命令契约文档都这么写）。这里按 test-log 判空会在「未配置」
                    # 时跳过整段执行，随后又因没有日志把项目拒死——省掉 test-log
                    # 的合法项目永远跑不完 --run-checks。判有没有可执行命令要按
                    # 回退后的槽位算。
                    slot_cmd = contract_path_command(Path("."), "test", repo)
                if not slot_cmd:
                    # 没配就不跑：纯脚本项目本来就没有编译步骤、也没有 lint。
                    # 但 evidence.md 里必须写「未配置：理由」，check_evidence 会追这一句。
                    print(f"[SKIP] {slot}{tag} 未在命令契约里配置 — 证据包里要写"
                          f"「{slot}：未配置：<为什么>」")
                    continue
                if slot == "test-log" and repo in explicit_logs:
                    out = explicit_logs[repo]
                else:
                    out = paths.display(paths.repo_target(name, repo, Path.cwd()))
                # 落在该阶段目录里（产物单根）：1.3.0 之前 --run-tests 会把日志写到项目根，
                # 而 1.2.0 刚把"项目根零散落"定成原则。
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
                        # 测试日志允许带既有失败：日志是事实，不是放行裁决。
                        # 基线（SURVEY）要求 reality-audit 如实写失败数，当前日志
                        # （IMPLEMENT/VERIFY）交给 replay_gate 比基线——新增失败与
                        # 回归一律否决，基线既有失败可留但要如实登记。
                        if target == "SURVEY":
                            print(f"[WARN] 基线测试 exit {proc.returncode} — 基线照样登记；"
                                  "reality-audit 的基线结果必须如实写出失败数"
                                  "（既有失败不算本轮回归，但不得写成全绿）")
                        else:
                            print(f"[WARN] 当前测试 exit {proc.returncode} — 日志保留，"
                                  "是否放行交给 replay_gate：只允许基线既有失败留下，"
                                  "新增失败一律否决")
                    # lint 与 build/test 的失败语义不同：build/test 非 0 就是「这件事没成」，
                    # lint 非 0 常常只是「存量里本来就有告警」。所以 lint 不在这里拦，
                    # 交给 check_evidence 拿它和 SURVEY 基线比——比的是**本轮新增了几条**。
                    # 126/127 例外：那是命令本身跑不起来（找不到工具），基线同样跑不起来，
                    # 两句错互相印证会让「lint 一直是绿的」这种假象过关。
                    if slot == "test-log":
                        pass          # 已在上面按阶段给出 WARN；失败归属交给 replay_gate
                    elif slot == "lint" and target != "SURVEY" and proc.returncode not in (126, 127):
                        print(f"[NOTE] lint 退出码 {proc.returncode} — 有告警是常态，"
                              "是否放行看「本轮新增」而不是总数；日志已留。")
                    elif slot in ("lint", "build") and target == "SURVEY":
                        # 基线是这里顺带建的，不是用户要求的动作。工具没装好、工程本来就编不过，
                        # 都不该把 SURVEY 拦住——那会让人为了过门禁去删槽位。VERIFY 时再严格：
                        # 那时是交付，跑不起来的 lint / 编不过的工程不能算「没有新增」。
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
                    # 老项目在 VERIFY 才第一次配 lint，没有基线可比。用本次结果补一份，
                    # 让分母从这一轮开始存在；否则「新增 0 条」将永远无从验证。
                    base = paths.display(paths.repo_target("lint-baseline.txt", repo, Path.cwd()))
                    if not Path(base).exists():
                        print(f"[WARN] 没有 lint 基线（{base}）— 把本次结果当作基线建一份。"
                              "下一次起就只比新增，不比总数。")
                        Path(base).parent.mkdir(parents=True, exist_ok=True)
                        Path(base).write_text(Path(out).read_text(encoding="utf-8"),
                                              encoding="utf-8")

    # 红线：改写已推送的历史是这条流水线上唯一回滚不了的操作。用户没有把
    # 「允许改写」写下来（`rule --scope git`）时，这里一律拦——force push 之后
    # 别人手里的分支、CI 上跑过的提交都对不上了，而没有任何一份产物能证明它发生过。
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
    # 这道检查原先只挂在 IMPLEMENT 出口，而那时暂存区往往是空的——AI 先过门禁、
    # 事后再 `git add`，检查就永远看不到那一步。所以每个门禁时刻都核一次：
    # 早发现只是提醒，晚发现就是产物进了历史。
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
    if result == "pass" and target in ("IMPLEMENT", "VERIFY"):
        recorded_logs = log_records(state, "current_log")
        for repo, rec in recorded_logs.items():
            if repo not in logs and rec.get("path"):
                logs[repo] = rec["path"]
                fallback_repos.add(repo)

    if result == "pass" and target == "SURVEY" and not logs:
        print("[ERROR] SURVEY 记 pass 必须带 --test-log <基线日志>")
        print("        基线是后面所有回归裁决的唯一输入。不在这里钉住，"
              "IMPLEMENT/VERIFY 就无从证明『原本通过的还在』。")
        print("        一条命令同时跑测试与写日志（推荐）: "
              f"{gate_hint('SURVEY')}")
        return 1

    # 日志来源：1.3.0 起，比测试日志的三个阶段记 pass 必须能证明日志来自真实执行。
    # 没有 sidecar 就是"AI 交来的一纸自述"——复制基线成当前即可通过闸门。
    #
    # 1.5.0 起校验的是**实际参与裁决的那一份**，不再只看 --test-log：
    # 此前 `gate IMPLEMENT pass` 不带 --test-log 时整段被跳过，而 run_state_checks
    # 仍会拿 state.current_log 里登记的路径去跑 replay_gate。于是同一份日志——
    # 带 --test-log 记 pass 被 DENY，不带则放行。实测可复现：先前一次合法运行登记了
    # current_log，事后把该文件换成基线副本，`gate IMPLEMENT pass --artifact ...`
    # 直接 exit 0。这正是"修不动就把日志换掉"的那条捷径。
    if result == "pass" and target in PROVENANCE_STATES:
        if not logs:
            # 一份都没有时，run_state_checks 会退回字面 "current_tests.txt"（cwd 下），
            # 老布局项目里那可能真有文件——于是回归裁决在没有来源的情况下照样跑。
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
                        # sidecar 也对得上（连它一起伪造了）也拦在这里：这次没带
                        # --test-log，能作为依据的只有上次登记的那一份。
                        swappd = True
                        probs = [f"{log_used} 与上次记 pass 时登记的内容不一致 — "
                                 f"登记 {recorded_sha}，现在 {now_sha}"]
                if probs:
                    print(f"[DENY] {target} 不能放行：{log_used}{label} 没有可信来源")
                    for p in probs:
                        print(f"  - {p}")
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
        blocking = []
        for a in arts:
            blocking += run_artifact_checks(Path(a))
        blocking += run_state_checks(target, state, logs)
        if blocking:
            print(f"[DENY] {target} 不能放行：产物未通过裁决脚本")
            for i, reason in enumerate(blocking, 1):
                print(f"  {i}. {reason}")
            print("        门禁不接受『我看过了』；只接受脚本 exit 0。")
            record_deny(state, target, blocking[0], dry=dry)
            return 1

    prev = state.setdefault("gates", {}).get(target) or {}
    recorded = list(prev.get("artifacts") or []) if prev.get("result") == "pass" else []
    for a in arts:
        p, sha = str(Path(a).resolve()), fingerprint(Path(a))
        recorded = [r for r in recorded if r.get("path") != p]
        recorded.append({"path": p, "sha": sha})
    state["gates"][target] = {
        "result": result, "at": now(), "note": args.note or "",
        "artifact": artifact, "artifact_sha": art_sha,
        "artifacts": recorded,
        # 来源随门禁一起记：事后要答得出"这次放行基于哪一次执行"。
        "provenance": provenance,
    }
    if result == "pass" and target == "IMPLEMENT":
        plan = list(workorder_units())
        state["units"] = {"plan": plan, "current": None, "done": plan}
    # 基线在 SURVEY 钉住，之后 IMPLEMENT / VERIFY 都用它做回归裁决。
    if result == "pass" and target == "SURVEY" and logs:
        recs: dict[str, dict] = {}
        bases: dict[str, str] = {}
        for repo, logp in sorted(logs.items()):
            tp = Path(logp)
            recs[repo] = {"path": str(tp.resolve()), "sha": fingerprint(tp)}
            # 勘察写的是「改动前」的事实。VERIFY 再核这些数字时必须回到这一刻，
            # 否则改完的代码自然对不上（实测「命中 0 处」变成 24 处，被判失实）。
            # 基线提交以基线日志来源戳为准：重跑 SURVEY 时 HEAD 可能已经是实现后的版本，
            # 拿 HEAD 当快照会把基线事实判成失实。
            try:
                meta = json.loads(
                    Path(str(tp) + META_SUFFIX).read_text(encoding="utf-8")
                )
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
            nxt = FORWARD.get(target)
            still = missing_artifacts(
                target, {"artifacts": [{"path": a} for a in arts]})
            print(f"[DRY-RUN] 预检通过：{target} 记 pass 应能放行（未写 state、未计连败）")
            if still:
                print(f"          还差 {', '.join(still)} 才允许 enter {nxt}：")
                print(f"          {gate_hint(target)}")
            else:
                print(f"          正式记（去掉 --dry-run）: {gate_hint(target)}")
                if nxt:
                    print(f"          通过后: loopctl.py enter {nxt}")
            return 0
        state["attempts"][target] = 0
        # 过了就清零：预算是「连续」，不是累计。跨修复累计会让长任务在第 6 次
        # 正常迭代时莫名转人工。
        (state.get("deny") or {}).pop(target, None)
        log(state, "gate_pass", note=args.note or "")
        save(state)
        nxt = FORWARD.get(target)
        done = ", ".join(sorted({Path(a["path"]).name for a in recorded}))
        still = missing_artifacts(target, state["gates"][target])
        print(f"[OK] {target} 门禁通过" + (f"（已裁决 {done}）" if done else ""))
        if still:
            # 不装成"可以走了"：还剩几份没裁决就直说，并给出一次就能补齐的命令。
            print(f"[PENDING] 还差 {', '.join(still)} 才允许 enter {nxt}：")
            print(f"          {gate_hint(target)}")
        elif nxt:
            print(f"[OK] 下一步: loopctl.py enter {nxt}")
        if target == "VERIFY" and not still:
            print_review_evidence_summary()
        if target == "DESIGN" and not still:
            # 设计出口是"否决一层"最后一个便宜的时刻：再往后，删它要动测试、文档、证据。
            # 只在 DESIGN 真的走完（两份产物都裁决过）时打一次，免得每记一次 pass 就重复一遍。
            print_symbol_summary()
        return 0

    attempts = state["attempts"].get(target, 0) + 1
    state["attempts"][target] = attempts
    log(state, "gate_fail", attempt=attempts, note=args.note or "")
    if attempts >= MAX_ATTEMPTS:
        state["state"] = "BLOCKED"
        state["escalation"] = _escalation(target, attempts, args.note or "")
        log(state, "blocked", attempts=attempts)
        print(f"[BLOCKED] {target} 连续 {attempts} 次失败 → 已升级，等待人工回答")
        print(f"          用 loopctl.py escalate / answer 记录决策")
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
    current = state["state"]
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
                  "brief 固定五段（角色卡 / 目标 / 输入 / 产物契约 / 完成判据），不得口头改写职责")
        else:
            print(f"       角色卡：{'、'.join(cards)} — 同一 agent 依次按卡执行（卡是角色职责唯一权威）")
    keys = stage_tasks(current)
    if keys:
        if current == "IMPLEMENT":
            hs = [f"{paths.TRUSTEE_DIR}/{HANDOFF_DIR}/IMPLEMENT-<DS-xx>.md（每个设计单元一份）"]
        else:
            hs = [handoff_rel(k) for k in keys]
        hdesc = " · ".join(hs)
        hcheck = ("accept 登记时核" if current == "DONE"
                  else "gate 逐单元核" if current == "IMPLEMENT" else "gate 会核")
        print(f"       交接单（必写，{hcheck}）: {hdesc}")
        print(f"       派单（生成五段 brief 并卡顺序/前置交接单）: "
              f"loopctl.py brief <角色键> — 本阶段角色键：{' / '.join(keys)}")
    if current == "IMPLEMENT":
        plan, done, cur = units_progress(state)
        if plan:
            rest = [u for u in plan if u not in done]
            print(f"       设计单元：已完成 {len(done)}/{len(plan)}"
                  + (f"（{'、'.join(done)}）" if done else "")
                  + (f"；当前 {cur}" if cur in rest else "")
                  + (f"；未完成 {' → '.join(rest)}" if rest
                     else "；全部完成，可记 gate IMPLEMENT"))
            if rest:
                u = cur if cur in rest else rest[0]
                print(f"       本单元派单：loopctl.py brief coder --unit {u}")
    used_rw = len(self_reworks(state))
    if current not in ("DONE", "BLOCKED") and used_rw >= MAX_REWORKS - 1:
        print(f"[BUDGET] 整轮回退已用 {used_rw}/{MAX_REWORKS}；到顶将停止自愈并按未完成交付收尾")
    pend = open_pendings(state)
    if pend and current != "BLOCKED":
        print(f"[VETO] {len(pend)} 项可逆决策正按默认值推进（{', '.join(p['id'] for p in pend)}）；"
              f"要改: loopctl.py veto {pend[0]['id']} --choose <字母>")
    if current == "BLOCKED":
        esc = state.get("escalation") or {}
        print("[BLOCKED] 等待人工决策：" + esc.get("question", "未记录问题"))
        if esc.get("kind") == "budget":
            for ln in _unfinished_lines(state):
                print(ln)
        # 选项是 dict（label/text/action）。直接打印 dict 会让人看到
        # {'label':'A','text':...} 这种原始结构，编号还和显示的字母对不上。
        for i, opt in enumerate(esc.get("options", []), 1):
            if isinstance(opt, dict):
                mark = " ←推荐" if opt.get("label") == esc.get("recommend") else ""
                print(f"  [{i}] {opt.get('label', _label(i - 1))}. {opt.get('text', '')}"
                      f"（选后：{_ACTION_HINT.get(opt.get('action', 'stay'), '留在本层')}）{mark}")
            else:
                print(f"  [{i}] {opt}")
        print("回答后运行: loopctl.py answer <字母或序号>，例如 loopctl.py answer A")
        return 1
    if current == "DONE":
        acc = state.get("acceptance") or {}
        plan = acceptance_plan(state)
        if not acc:
            if plan == "yes":
                print("[DONE] 已收敛。启动时选择要独立验收：让未参与实现的独立 subagent 按 "
                      "references/L4/acceptance-card.md 产出 .trustee/L4/DONE/acceptance.md")
                print("       然后 loopctl.py accept --artifact .trustee/L4/DONE/acceptance.md")
            else:
                print("[DONE] 已收敛。启动时选择不做独立验收："
                      "loopctl.py accept --skip --note '启动时选择不做独立验收'（不阻塞交付）")
        elif acc.get("result") == "skipped":
            print(f"[DONE] 已收敛；独立验收已跳过 — {acc.get('note', '')}")
            if plan == "yes":
                print("       已改为要独立验收：产出 acceptance.md 后 "
                      "loopctl.py accept --artifact .trustee/L4/DONE/acceptance.md")
        else:
            print(f"[DONE] 已收敛；独立验收：{acceptance_text(state)}")
            if acc.get("result") == "fail":
                print("       验收不通过：loopctl.py rework <SPEC|SURVEY|DESIGN|IMPLEMENT> --reason '<根因>' 打开回退重跑")
        print("       如需新需求: loopctl.py init 另建 feature")
        return 0
    stale = gate_stale(state)
    if stale:
        print(f"[STALE] {current} 的放行已失效：{stale}")
        print(f"        产物改动后必须重跑门禁: {gate_hint(current)}")
        return 1
    gate = gate_of(state)
    if gate and gate["result"] == "pass":
        # 门禁 pass 只代表"已裁决的那几份过了"。本阶段还有产物没裁决时，
        # 说"下一步 enter"就是在指挥一次必然被拒的推进——换会话读到这句的 AI 会照做。
        still = missing_artifacts(current, gate)
        if still:
            print(f"[PENDING] {current} 已裁决的产物通过了，但还差 {', '.join(still)}，enter 会被拒：")
            print(f"          {gate_hint(current)}")
            return 0
        nxt = FORWARD.get(current, "DONE")
        print(f"[NEXT] 门禁已通过 → loopctl.py enter {nxt}")
        return 0
    if gate and gate["result"] == "fail" and current == "VERIFY":
        # 验证没过不是死路：定向回退比在原地硬改更省一轮，而且归因写在 --reason 里，
        # 事后答得出"为什么退到这一层"。这原本由一个只做归因、不产工件、没有门禁的
        # TRIAGE 状态承担——一个从不产出、从不裁决的状态不值得占一格。
        print("[NEXT] VERIFY 已判失败：先归因，再定向回退到出问题的那一层")
        print("       loopctl.py rework <SPEC|SURVEY|DESIGN|IMPLEMENT> --reason '根因与归桶结论'")
        print(f"       定位不了就继续同层修: {gate_hint('VERIFY')}（连败超限会自动停下来问你）")
        return 0
    # 所有活跃状态（CHARTER / SPEC / SURVEY / DESIGN / IMPLEMENT / VERIFY）的裁决
    # 都由 gate 自己执行。人/AI 只需写出产物和日志，然后记一次门禁。
    # 早先「先运行 xxx.py，通过后 gate pass」的提示已不成立，也不该再出现。
    # 「直接记门禁」会让 AI 跳过预检去赌连败预算；正式记之前先预检才是默认动作。
    print(f"[NEXT] 当前 {current}：产物就绪后记门禁（gate 会自己跑裁决脚本）——"
          "拿不准先预检（见下），预检通过再去掉 --dry-run 正式记")
    # 本阶段的判断建立在哪几份上。跨会话时 AI 唯一会读的输出就是这一句——
    # 写进流程文档是没用的，它不会去翻。只列出真实存在的：让人去找一份
    # 还没生成的文件，等于教它跳过这一步。
    reads = [n for n in STAGE_READS.get(current, []) if paths.resolve(n).exists()]
    if reads:
        print(f"       先读: {' · '.join(reads)}（落笔前先读完）")
    # 先读清单里缺的那几份必须说出来。只列存在的文件有个副作用：charter.md 没生成时
    # 这一行直接消失，AI 看到的是「本阶段不用先读什么」——于是它在没有契约摘要的
    # 情况下开始写规格，而且全程没有任何东西提醒过它。缺不一定是错（绿地项目没有
    # raw.md 是正常的），所以这里是提示不是拦截。
    # 缺不一定是错，所以是提示不是拦截。CHARTER 阶段例外：那时锚还在建，
    # 绿地项目本来就没有 intake.md，提示它只会教人忽略提示。
    absent = ([] if current == "CHARTER"
              else [n for n in STAGE_READS.get(current, []) if not paths.resolve(n).exists()])
    # 可选产物没产出是常态（没有用户约束就没有 constraints.md）：说成「缺」会诱导
    # 无人值守的 AI 去造一份空文件。只有必读的才叫「缺」。
    optional = [n for n in absent if n in OPTIONAL_READS]
    absent = [n for n in absent if n not in OPTIONAL_READS]
    if absent:
        print(f"       缺: {' · '.join(absent)}（不存在；若是漏写，先补再落笔）")
    if optional:
        print(f"       本轮未产出（可选，需要时再建）: {' · '.join(optional)}")
    # 本阶段的方法文档也点名。GUIDE_OF 曾经只是一张被索引读的表：next 只报项目
    # 工件，不报告 references/ 里哪几篇是这一阶段的必读/按需——跨会话的 AI 只读
    # next 的输出，表格在索引里等于没写。带技能根路径，直接打开就行。
    guide = paths.GUIDE_OF.get(current) or {}
    if guide.get("must"):
        docs = " · ".join(str(paths.SKILL_ROOT / "references" / d)
                           for d in guide["must"])
        print(f"       方法必读（references/）: {docs}")
    if guide.get("maybe"):
        docs = " · ".join(str(paths.SKILL_ROOT / "references" / d)
                           for d in guide["maybe"])
        print(f"       方法按需（触发才读）: {docs}")
    # 一条命令给全本阶段产物——gate_hint 从 GATE_REQUIRED_ARTIFACTS 生成。
    # 这里不再补「另一份也要记一次」：1.3.0 起 --artifact 可重复，那一行会让 AI
    # 多跑一次 gate，恰好抵消上一版修掉的东西。
    print(f"       {gate_hint(current)}")
    print("       拿不准先预检（不写 state、不计连败）: 上面命令末尾加 --dry-run")
    if len(GATE_REQUIRED_ARTIFACTS.get(current, [])) > 1:
        print(f"       本阶段由 {' + '.join(GATE_REQUIRED_ARTIFACTS[current])} 共同担保，"
              f"上面这条命令一次裁决全部")
    print("       失败时未通过项会直接打出来，按提示修产物而不是改期望")
    print(f"       失败后: loopctl.py gate {current} fail --note '失败原因'")
    # 本阶段「做完」的判据：这里是唯一权威，各层方法文档只写理由。
    # 跨会话的 AI 只会读 next 的输出，把清单写进文档等于没写。
    checks = STAGE_CHECKLIST.get(current) or []
    if checks:
        print("       本阶段清单（逐项做完再记门禁）:")
        for item in checks:
            print(f"         □ {_fill_artifact_paths(item)}")
    # 人沉淀的规矩在这里复述一遍：只渲染进视图等于没写，AI 不读那一页。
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
    # 用户的补充是随机、零散的：一句「对了…」「顺便…」里可能是需求、约束、规范、
    # 能力来源、建议或术语/取舍依据。跨会话的 AI 只读 next 的输出，所以把
    # 「先分类再当场落盘」写在这里——不能靠语气判断，也不能攒到最后或只留在对话里。
    print("       用户中途补充（零散一句也当场分类落盘，不靠对话记忆）:")
    print("         需求→amend ｜ 约束→constrain ｜ 规范→rule ｜ 外部能力/信息源→source ｜ 建议→advice ｜ 术语·取舍·边界→charter.md")
    print("         一句跨多类就拆开逐类落位；拿不准用选择题问人；不静默丢弃、不擅自归类")
    return 0


def _label(i: int) -> str:
    """选项字母：A/B/C…。视图与文档都用字母，CLI 也必须认字母。"""
    return chr(ord("A") + i) if i < 26 else str(i + 1)


_ACTION_HINT = {"stay": "留在本层再试", "rework": "回退上一层", "handoff": "人工接手"}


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
    # 先抓住"从哪一层升上来的"。原实现先把自己改成 BLOCKED 再读 state["state"]，
    # 于是 answer 之后回到 BLOCKED —— 人答完选择题，状态机却原地死锁。
    origin = state["state"]
    if origin == "BLOCKED" and state.get("escalation"):
        origin = state["escalation"].get("state", "BLOCKED")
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
            "A|继续在本层修（需给出新假设）",
            "B|回退到上一层修正（规格/设计）",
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
    state["state"] = "BLOCKED"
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
        target = BACK_LAYER.get(target, target)
    # 默认值已经被下游用过：只改回状态不够，还要清掉该层及之后的门禁，
    # 否则回到 SPEC 后旧的 pass 仍然有效，等于没有真的重做。
    invalidate_from(state, target)
    p["status"], p["how"] = "vetoed", "human"
    p["resolved_at"], p["chosen"] = now(), chosen["label"]
    p["note"] = args.reason or ""
    state["state"] = target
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


BACK_LAYER = {"SPEC": "CHARTER", "SURVEY": "SPEC", "DESIGN": "SURVEY",
              "IMPLEMENT": "DESIGN", "VERIFY": "IMPLEMENT"}


def cmd_answer(args) -> int:
    state = load()
    if state["state"] != "BLOCKED" or not state.get("escalation"):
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
        target = BACK_LAYER.get(origin, origin)
        state["state"] = target
        state["attempts"][target] = 0
        (state.get("deny") or {}).pop(target, None)
        state["gates"].pop(target, None)
        state["escalation"] = None
        save(state)
        print(f"[OK] 采纳「{choice}」→ 返工到 {target}（{origin} 的上一层）；"
              f"修正后重跑该层门禁" + ("；规则已沉淀" if args.rule else ""))
        return 0

    if action == "handoff":
        state["escalation"] = None
        state["attempts"][origin] = 0
        (state.get("deny") or {}).pop(origin, None)
        save(state)
        print(f"[OK] 采纳「{choice}」→ 已标记人工接手；状态停在 BLOCKED，"
              f"由人直接改产物后重跑 gate")
        return 0

    state["state"] = origin
    state["attempts"][origin] = 0
    (state.get("deny") or {}).pop(origin, None)
    state["escalation"] = None
    save(state)
    print(f"[OK] 采纳「{choice}」→ 回到 {origin}"
          + ("；规则已沉淀" if args.rule else "；注意：未沉淀规则，同类问题会再问一次"))
    return 0


IMPACT_DOCS = ("spec.md", "traceability.md", "requirements-checklist.md",
               "reality-audit.md", "workorders.md", "gwt.md")


def write_impact_list(text: str) -> None:
    """需求追加后，把「哪些已有工件可能已经不成立」摆出来。

    `amend` 只保证原文与追溯链更新，不保证**仓库里其它文档**跟着改。现场是需求改了
    六次、`amend` 用了、`change-log` 也有，最后仍然是靠人说「我们现在需要更新一下
    文档」——因为没有任何东西把「要确认哪些」列出来。

    脚本判不了「这份文档是否还成立」，那要读内容。它能做的只有一件：给出清单，
    并要求逐项处置（已更新 / 无需同步：理由）。处置由 `check_backcheck` 在 VERIFY 追。
    """
    old: dict[str, str] = {}
    p = paths.resolve("impact.md")
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) >= 3 and cells[0].startswith("`"):
                old[cells[0].strip("`")] = cells[2]
    lines = ["# 需求变更影响清单", "",
             "> `amend` 时由脚本生成。追加需求只保证原文与追溯链更新，不保证仓库里"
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
    state["state"] = "SPEC"
    state["gates"] = {}
    state["attempts"]["SPEC"] = 0
    state["escalation"] = None
    state["acceptance"] = None
    log(state, "rework", target="SPEC", reason="追加需求后重跑 L0→L1", via="user")
    save(state)
    print(f"[OK] 追加需求已写入 {log_path.relative_to(Path.cwd())}")
    print("[OK] 状态回到 SPEC；请更新 L1/L2 工件并重跑门禁，不要在 DONE 上继续写代码")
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
    state["state"] = "SPEC"
    state["gates"] = {}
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
        print(f"[ERROR] sources.md 缺少「## {SRC_SECTION}」小节 — 先按 assets/L0/sources.template.md "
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
    state = load()
    if state["state"] not in REWORK_SOURCES:
        print(f"[DENY] 当前 {state['state']} 不允许返工")
        return 1
    target = args.target.upper()
    if target not in REWORK_TARGETS:
        print(f"[ERROR] 返工目标必须是 {', '.join(sorted(REWORK_TARGETS))}")
        return 1
    used = len(self_reworks(state))
    if used >= MAX_REWORKS:
        # 整轮止损：到顶不是再自愈，而是停下并保留未完成交付的真实失败面。
        origin = state["state"]
        state["state"] = "BLOCKED"
        state["escalation"] = _budget_escalation(origin, used)
        log(state, "blocked", target=origin, reworks=used, kind="budget")
        save(state)
        print(f"[STOP] 整轮回退已达上限 {used}/{MAX_REWORKS} — 停止自愈，按未完成交付收尾")
        for ln in _unfinished_lines(state):
            print(ln)
        return 1
    state["state"] = target
    state["attempts"][target] = 0
    (state.get("deny") or {}).pop(target, None)
    # 返工意味着交付物会变：上一次的独立验收记录（如果有）随之失效，必须清掉，
    # 否则新交付会顶着旧验收结论出门。
    had_accept = state.get("acceptance")
    state["acceptance"] = None
    # 返工作废的不只是这一层的放行，是**它下游全部的放行**（理由见 invalidate_from）。
    dropped = invalidate_from(state, target)
    log(state, "rework", target=target, reason=args.reason,
        dropped_gates=dropped, via="self")
    save(state)
    print(f"[OK] 返工到 {target}；原因已记录。修正后重跑该层门禁")
    if had_accept:
        print("     上一次的交付验收记录已作废（交付物将变化，重跑后需重新验收或跳过）")
    if dropped:
        print(f"     顺带作废了下游放行：{', '.join(dropped)} — "
              "它们证明的是改动之前的那一版上游，必须逐层重跑")
    return 0


def cmd_archive(args) -> int:
    """把上一轮留下的一整套产物挪进 `.trustee/archive/<label>/`。

    为什么需要这个命令，而不是只在 view 里列表：列表只让人"知道"有一堆额外文件，
    不告诉他放哪。没有固定去处，下一轮又会发明第三个目录名（`_previous_run_v2`
    就是这么来的）。给一个位，乱放才成为可以拒绝的行为。

    拒绝的情况都只讲一件事——**别让归档挡住运行目录**：
    搬层目录或 `层/阶段/` 目录会把本轮的工件搬走；搬 state.json 等于把状态机存档。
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
    # 目录改成 `<层>/<阶段>` 两级之后，`L2/` 与 `L2/DESIGN/` 都是"本轮工件容器"，
    # 只认 parts[0] in STATES 会把它们放过去——`archive L0` 能一次搬走 CHARTER 的
    # 原文和 VERIFY 的回看，而这两份正是门禁要读的。所以三级都拒。
    p0 = rel.parts[0]
    is_container = (p0 in set(paths.DIR_OF_LAYER.values())
                    or p0 in STATES                      # v3 遗留：`.trustee/DESIGN/`
                    or (len(rel.parts) == 2 and rel.parts[1] in STATES))
    if is_container:
        print(f"[DENY] {rel.as_posix()} 是层目录或阶段目录，搬走它等于把本轮工件归档。"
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
    state["state"] = "CHARTER"
    state["attempts"] = {}
    state["deny"] = {}
    state["gates"] = {}
    state["escalation"] = None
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
            cur = load(verify=False).get("state", "?")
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
            print("    python3 loopctl.py gate <STATE> pass|fail --artifact <文件>")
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

    p = sub.add_parser("brief", help="生成某角色的派单 brief（五段），并卡阶段/前置交接单顺序")
    p.add_argument("task", choices=list(TASK_ORDER),
                   help="角色键：perspective-a|perspective-b|perspective-c|spec-writer|surveyor|"
                        "challenger|designer|coder|reviewer|verifier|backchecker|acceptor")
    p.add_argument("--unit", default="", help="设计单元 ID（coder 必填，如 DS-01）")
    p.set_defaults(func=cmd_brief)

    p = sub.add_parser("status"); p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_status)

    sub.add_parser("next").set_defaults(func=cmd_next)
    # 人轨那一页：不用记路径，直接打印。
    sub.add_parser("view").set_defaults(func=cmd_view)

    p = sub.add_parser("enter"); p.add_argument("state"); p.set_defaults(func=cmd_enter)

    p = sub.add_parser("gate"); p.add_argument("state"); p.add_argument("result")
    p.add_argument("--note", default="")
    p.add_argument("--artifact", action="append", metavar="PATH",
                   help="产物路径，可重复；记 pass 时必须给（CHARTER/IMPLEMENT 除外）。"
                        "本阶段有几份产物就传几次，缺一份 enter 会拒")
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
                   help="验收记录路径（通常 .trustee/L4/DONE/acceptance.md）")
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

    p = sub.add_parser("veto", help="推翻可逆决策的默认值，回到提出它的那一层重做")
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

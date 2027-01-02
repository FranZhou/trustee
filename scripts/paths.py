#!/usr/bin/env python3
"""trustee 工件路径解析：所有输出只有一个家 —— 项目根的 `.trustee/`。

3.0 布局：**`.trustee/<阶段>/<槽位产物>` 一级目录**。
槽位（`scripts/model/slots.py`）是唯一的一等对象：它同时决定落点、读者、
模板、判据与阶段归属；本模块只做路径拼接与投影，不另存一份映射表。

为什么路径仍然只能在此定义：
  - 布局改过一次就失联一次（v1 根级 → v2 层号 → v3 阶段 → v4 层/阶段 → 3.0 阶段）。
    读写路径若散在 20 个脚本里，改一次就要对 20 处，漏一处就是静默失联。
  - 查找顺序 / 写入位 / 显示名 / 根目录推导都在这里收口：

      target()    写入位：`.trustee/<STAGE>/<name>`
      resolve()   读取位：同 target；绝对路径原样返回
      display()   给用户看的相对路径
      root_of()   从已存在的工件反推项目根

人没有自己的工件。给人看的东西是 `loopctl.py view` 渲染的 `.trustee/README.md`
——它是 state.json 的投影，删掉会自动重建。
"""

from __future__ import annotations

import os
import re
from pathlib import Path

# 槽位表（唯一模型）
_SCRIPTS = Path(__file__).resolve().parent
import sys as _sys

if str(_SCRIPTS) not in _sys.path:
    _sys.path.insert(0, str(_SCRIPTS))
from model import slots as _slots  # noqa: E402

TRUSTEE_DIR = ".trustee"
STATE_NAME = "state.json"
HUMAN_DOC = "README.md"
FEEDBACK_NAME = "feedback.md"
SOURCES_NAME = "sources.md"
COMMANDS_NAME = "commands.md"
ARCHIVE_DIR = "archive"
STAGES = _slots.STAGES

SKILL_ROOT = Path(__file__).resolve().parent.parent

# 状态文件与工件同根。
STATE_FILE = None  # 由 state_file(root) 现算，避免导入时绑死 cwd


def slot_def(slot_id: str) -> dict | None:
    """槽位定义；逐单元 id（IMPLEMENT-DS-01.md）回落到模板槽位。"""
    d = SLOT_BY_ID.get(slot_id)
    if d:
        return d
    if re.fullmatch(_slots.UNIT_SLOT_RE, slot_id):
        return SLOT_BY_ID.get(_slots.UNIT_SLOT_ID)
    return None


SLOTS = tuple(_slots.SLOTS)
SLOT_BY_ID = {s["id"]: s for s in _slots.SLOTS}
STAGE_OF = {s["id"]: s["stage"] for s in _slots.SLOTS if s["block"] != "per_unit"}
ARTIFACT_NAMES = tuple(STAGE_OF)
SLOT_IDS = tuple(s["id"] for s in _slots.SLOTS)
UNIT_SLOT_ID = _slots.UNIT_SLOT_ID
KINDS = _slots.KINDS
AUTO_GATES = _slots.AUTO_GATES
LEDGER_PARTS = _slots.LEDGER_PARTS
OPTIONAL_KINDS = _slots.OPTIONAL_KINDS
REWORK_TARGETS = _slots.REWORK_TARGETS
back_to = _slots.back_to


def is_unit_slot(name: str) -> bool:
    return bool(re.fullmatch(_slots.UNIT_SLOT_RE, Path(name).name))


def unit_id_of(name: str) -> str:
    m = re.search(r"DS-\d+", Path(name).name)
    return m.group(0) if m else ""


def gate_required(slot_id: str) -> bool:
    """该槽位是否需要单独过一次门禁（必过、有真实裁决器）。"""
    d = slot_def(slot_id) or {}
    return not d.get("optional") and d.get("gate") not in _slots.AUTO_GATES


def stage_gate_slots(stage: str) -> list[dict]:
    """阶段完成必须通过的槽位（逐单元 / 逐仓展开由调用方处理）。"""
    return [s for s in _slots.slots_of_stage(stage) if gate_required(s["id"])]


def stage_for(name: str) -> str | None:
    """产物 → 所属阶段（决定目录）。逐单元槽位按 id 形态归属 IMPLEMENT。"""
    n = Path(name).name
    if n in STAGE_OF:
        return STAGE_OF[n]
    if re.fullmatch(_slots.UNIT_SLOT_RE, n):
        return "IMPLEMENT"
    return None


def is_artifact_name(name: str) -> bool:
    return stage_for(Path(name).name) is not None


def slot_of(name: str) -> str | None:
    """规格名 → 槽位键；逐单元 id 保留原样（IMPLEMENT-DS-01.md）。"""
    n = Path(name).name
    if n in SLOT_BY_ID:
        return n
    if re.fullmatch(_slots.UNIT_SLOT_RE, n):
        return n
    return None


def kind_for(name: str) -> str:
    d = slot_def(slot_of(name) or "")
    return (d or {}).get("kind", "—")


def slots_of_stage(stage: str) -> list[dict]:
    return _slots.slots_of_stage(stage)


def required_slots(stage: str) -> list[dict]:
    """某阶段参与完成判定的槽位定义（含逐单元 / 逐仓）。"""
    return _slots.required_slot_defs(stage)


def slots_in_stage(stage: str) -> list[str]:
    return [s["id"] for s in slots_of_stage(stage)]


# ── 读者 / 说明 ─────────────────────────────────────────────────────
READERS = ("human", "machine", "ai")
READER_OF = {s["id"]: s["reader"] for s in _slots.SLOTS}

PURPOSE_OF = {
    "raw.md": "需求原文的快照（保留原文结构，便于人工复核）。只读锚：条款账本按句子核对它，任何人不改写它",
    "intake.md": "一句话启动的条件表（目标 / 不做 / 验收 / 已知现状），kickoff 的输入",
    "change-log.md": "对话里追加或改动过的需求与约束，每条都带来源与依据；未登记在此的改动视为未发生",
    "charter.md": "这次运行的边界：目标、验收口径、不做清单、已知现状、授权红线",
    "constraints.md": "不可协商的约束（权限、合规、数据规则），每条带 C-xx；SPEC 必须转成 CON 挂到 RS，审查逐条表态",
    "commands.md": "本次开发的 build / test / lint 取值。与项目级（AGENTS.md）不一致的槽位必须登记偏离，否则 CHARTER 不放行",
    "sources.md": "外部能力接入：可用的 skill / MCP / 工具清单（含 loopctl source 增量登记的用户补充与原话）+ 取用记录（落点、采用/拒绝与理由）+ 冲突裁决",
    "spec.md": "需求怎么被理解 + 这一趟怎么走完（Flow Views UJM/TF/UF/SF 按改动选用、TF 必用；含从哪几种合法起点出发） + 设计约束。写「必须做成什么」，不写「怎么实现」",
    "SPEC-perspective-a.md": "视角 A 功能视角的理解与假设（独立上下文产出）：以 `## 理解条目` 表作交接体",
    "SPEC-perspective-b.md": "视角 B 场景视角的理解与假设（独立上下文产出）：以 `## 理解条目` 表作交接体",
    "SPEC-perspective-c.md": "视角 C 约束反例视角的理解与假设（独立上下文产出）：以 `## 理解条目` 表作交接体",
    "perspective-merge.md": "三视角理解比对：逐条列 A 功能 / B 场景 / C 约束反例三列，一致与消解依据——分叉未消解不能进 spec",
    "traceability.md": "五层追溯矩阵 RQ → RS → DS → AC → EV，回答「这条需求最后被谁兑现了」；按节（RS / DS+AC / EV）独立记账",
    "requirements-checklist.md": "需求的单元测试：33 条问句逐条自查；逐项自检清单，不参与阶段完成判定",
    "impact.md": "需求追加后的影响清单：哪些已有工件可能已经不成立，逐项写处置——amend 只保证原文与追溯链，不保证仓库里的文档跟着改",
    "reality-audit.md": "代码现状的快照与差距矩阵（C-xx）：动手前先说清哪里已经不一样",
    "survey-ledger.md": "现状勘察的候选账本：检索记录与落盘原始输出、候选命中逐条处置、行为证据锚点、独立挑战",
    "baseline_tests.txt": "动手前的基线测试日志（带执行来源戳），用于证明旧行为没被破坏",
    "current_tests.txt": "交付时的测试日志（带来源戳），与基线逐条比对",
    "build.txt": "本轮 build 的输出与来源戳：测试绿不代表工程能编译，这一份才是能编出产物的证据",
    "build-baseline.txt": "动手前的 build 基线（带来源戳）：编译器告警是未来的错误，没有它「本轮新增 0 条」就没有分母",
    "lint.txt": "本轮 lint 的输出与来源戳：与基线比的是新增了几条告警，不是总数",
    "lint-baseline.txt": "动手前的 lint 基线（带来源戳）：没有它，「新增 0 条」就没有分母",
    "changed.txt": "IMPLEMENT 出口现算的改动文件清单（git 仓 git diff / 非 git 项目文件快照，带来源戳）：与 evidence 的边界表对账，差集即夹带或虚报",
    "review-input.md": "审查外部输入：测试缺口 / 返工热点 / 声明符号的实际出现次数，脚本现算，供 review 逐条处置",
    "workorders.md": "实施设计：模块、接口、状态机、设计单元 DS、实施顺序",
    "gwt.md": "验收契约：每个设计单元的可观测行为与失败样例，验收照它执行",
    "IMPLEMENT-<DS>.md": "逐设计单元的实现记录：改动边界、先红后绿证据与本角色交接四节",
    "evidence.md": "实现证据：改了哪些文件、build 与 test 各跑出什么、哪条 AC 由哪条 EV 证明",
    "review.md": "独立上下文的审查结论，每条发现落到 文件:行，P0/P1 必须交代处置",
    "convergence.md": "收敛签字：回写记录、Loop 轮次信息增量与三侧签字（规格 / 实现 / 证据是否对齐）",
    "backcheck.md": "交付前回看需求原文与 Task Flow，把未完成项登记为 L0 欠账",
    "acceptance.md": "交付后的可选独立验收：未参与实现的 subagent 对照用户验收口径逐条复核并给出结论（通过 / 有保留 / 不通过）",
    "feedback.md": "执行建议：改 loop 本身，不改交付物（append-only）。不进门禁，是写给维护者的",
}


def purpose_for(name: str) -> str | None:
    return PURPOSE_OF.get(Path(name).name)


def template_of(name: str) -> str | None:
    """槽位 → 可复制模板（相对 skill 根）。"""
    d = slot_def(slot_of(name) or "")
    rel = (d or {}).get("template")
    return rel if rel and (SKILL_ROOT / rel).exists() else None


# ── 查找顺序与脚本 ──────────────────────────────────────────────────
SCRIPT_DIRS = ("", "control", "CHARTER", "SPEC", "SURVEY", "DESIGN",
               "VERIFY", "crosscut", "dev", "meta", "model")

# 脚本 → 所在桶（与 references/ 一样按阶段分桶：判据脚本放它裁决的槽位所在阶段）。
SCRIPT_BUCKET = {
    "check_sources.py": "CHARTER",
    "toolchain-probe.py": "CHARTER",
    "check_l0.py": "SPEC",
    "check_spec.py": "SPEC",
    "check_reality.py": "SURVEY",
    "check_survey.py": "SURVEY",
    "verify_evidence.py": "SURVEY",
    "check_units.py": "DESIGN",
    "check_backcheck.py": "VERIFY",
    "check_acceptance.py": "VERIFY",
    "check_convergence.py": "VERIFY",
    "check_evidence.py": "VERIFY",
    "check_review.py": "VERIFY",
    "replay_gate.py": "VERIFY",
    "rollup_coverage.py": "VERIFY",
    "check_granularity.py": "crosscut",
    "lexicon.py": "crosscut",
    "kickoff.py": "control",
    "loopctl.py": "control",
    "agents_hook.py": "control",
    "selftest.py": "dev",
    "runtests.py": "dev",
    "check_release.py": "meta",
    "check_doc_commands.py": "meta",
}
SCRIPT_SHARED = ("paths.py", "cli.py")
SLOT_MODEL_MODULE = "model/slots.py"
TEMPLATE_STANDALONE: tuple[str, ...] = ()


def script(name: str) -> Path | None:
    for d in SCRIPT_DIRS:
        p = SKILL_ROOT / "scripts" / d / name if d else SKILL_ROOT / "scripts" / name
        if p.exists():
            return p
    return None


# ── 路径 ────────────────────────────────────────────────────────────
def state_file(root: Path | None = None) -> Path:
    return (root or Path.cwd()) / TRUSTEE_DIR / STATE_NAME


def state_read_file(root: Path | None = None) -> Path:
    return state_file(root)


def trustee_file(name: str, root: Path | None = None) -> Path:
    return (root or Path.cwd()) / TRUSTEE_DIR / name


def target(name: str, root: Path | None = None) -> Path:
    """槽位产物的唯一写入位：`.trustee/<STAGE>/<name>`。根级文件落在 `.trustee/`。"""
    root = root or Path.cwd()
    stage = stage_for(name)
    if stage:
        return root / TRUSTEE_DIR / stage / Path(name).name
    return root / TRUSTEE_DIR / Path(name).name


def resolve(name: str | Path, root: Path | None = None) -> Path:
    """读取位：同写入位；绝对路径原样返回；含目录的相对路径按项目根解析。"""
    root = root or Path.cwd()
    p = Path(name)
    if p.is_absolute():
        return p
    if len(p.parts) > 1:
        cand = root / p
        return cand if cand.exists() else cand
    t = target(p.name, root)
    return t


def display(name: str, root: Path | None = None) -> str:
    root = root or Path.cwd()
    p = resolve(name, root)
    try:
        return str(p.relative_to(root))
    except ValueError:
        return str(p)


def root_of(path: str | Path) -> Path:
    """从一个**已经存在**的工件路径回到项目根（在 `.trustee` 之前截断）。"""
    p = Path(path).resolve()
    if TRUSTEE_DIR in p.parts:
        cut = p.parts.index(TRUSTEE_DIR)
        return Path(*p.parts[:cut]) if cut else Path(p.anchor or ".")
    return p.parent


def ensure_layout(root: Path | None = None) -> None:
    root = root or Path.cwd()
    for name in ARTIFACT_NAMES:
        target(name, root).parent.mkdir(parents=True, exist_ok=True)
    target(_slots.UNIT_SLOT_ID, root).parent.mkdir(parents=True, exist_ok=True)


# ── 索引投影 ────────────────────────────────────────────────────────
def artifact_rows(existing_only: bool = False, root: Path | None = None) -> list[dict]:
    """槽位总表的行：读者 → 阶段 → 槽位 → 落点 → 判据 → 是否必过。"""
    rows: list[dict] = [{
        "reader": "human", "stage": "全阶段", "kind": "—", "name": HUMAN_DOC,
        "where": f"{TRUSTEE_DIR}/", "gate": "—", "required": False,
    }]
    for s in _slots.SLOTS:
        if existing_only and not resolve(s["id"], root).exists():
            continue
        rows.append({
            "reader": s["reader"],
            "stage": s["stage"],
            "kind": s["kind"],
            "name": s["id"],
            "where": f"{TRUSTEE_DIR}/{s['stage']}/",
            "gate": s["gate"],
            "required": not s["optional"],
            "optional": s.get("optional"),
        })
    rows.sort(key=lambda r: (READERS.index(r["reader"]) if r["reader"] in READERS else len(READERS),
                             STAGES.index(r["stage"]) if r["stage"] in STAGES else -1,
                             not r["required"],
                             r["name"]))
    return rows


def index_table() -> str:
    """槽位总表（references/ARTIFACT-MAP.md 的标记块内容，由本函数现算）。"""
    lines = ["| 读者 | 阶段 | 声明 | 槽位 | 落点 | 判据 | 必过 |",
             "|---|---|---|---|---|---|---|"]
    for r in artifact_rows():
        opt = "" if r["required"] else (f"（{r['optional']}）" if r.get("optional") else "")
        lines.append(f"| {r['reader']} | {r['stage']} | {r['kind']} | `{r['name']}` "
                     f"| `{r['where']}` | `{r['gate']}` | {'是' if r['required'] else '否' + opt} |")
    return "\n".join(lines)


def stage_read_table() -> str:
    """表 A：一个阶段一行——读什么、产出哪些槽位、抄哪份模板、由哪些判据裁决。"""
    lines = ["| 阶段 | 开工必读（`references/`） | 按需（触发才读） | 产出槽位 → 落点 | 模板 | 判据 |",
             "|---|---|---|---|---|---|"]
    sep = "<br>"
    for stage in STAGES:
        guide = GUIDE_OF.get(stage, {})
        must = sep.join(f"`{d}`" for d in guide.get("must", [])) or "—"
        maybe = sep.join(f"`{d}`" for d in guide.get("maybe", [])) or "—"
        ss = _slots.slots_of_stage(stage)
        prod = sep.join(f"`{s['id']}`" for s in ss) or "—"
        where = f"`{TRUSTEE_DIR}/{stage}/`" if ss else "—"
        tpl = sep.join(f"`{s['template']}`" for s in ss if s.get("template")) or "—"
        gates = " + ".join(f"`{g}`" for g in dict.fromkeys(s["gate"] for s in ss)) or "—"
        lines.append(f"| **{stage}** | {must} | {maybe} | {prod} → {where} | {tpl} | {gates} |")
    return "\n".join(lines)


def cross_doc_table() -> str:
    """表 B：不绑阶段的文档——先答「它落在哪个桶」，再答「什么时候读」。"""
    lines = ["| 文档（`references/`） | 适用 | 什么时候读 |", "|---|---|---|"]
    for rel in sorted(CROSS_DOCS, key=lambda r: (DIR_ORDER.index(r.split("/")[0])
                                                 if r.split("/")[0] in DIR_ORDER else 99, r)):
        scope, when = CROSS_DOCS[rel]
        lines.append(f"| `{rel}` | {scope} | {when} |")
    return "\n".join(lines)


def file_index_table() -> str:
    """表 C：每个文档、每个脚本、每份模板归到哪个桶、躺在哪。"""
    seen: dict[str, tuple[str, str, str, str]] = {}

    def add(bucket: str, kind: str, name: str, where: str) -> None:
        seen.setdefault(where, (bucket, kind, name, where))

    for g in GUIDE_OF.values():
        for d in list(g.get("must", [])) + list(g.get("maybe", [])):
            add(d.split("/")[0], "文档", os.path.basename(d), f"references/{d}")
    for rel in CROSS_DOCS:
        add(rel.split("/")[0], "文档", os.path.basename(rel), f"references/{rel}")
    for name in INDEX_DOCS:
        add("—", "索引", name, f"references/{name}")
    for name, d in SCRIPT_BUCKET.items():
        add(d, "脚本", name, f"scripts/{d}/{name}")
    for name in SCRIPT_SHARED:
        add("—", "脚本", name, f"scripts/{name}")
    for rel in TEMPLATE_OF.values():
        add(rel.split("/")[1], "模板", os.path.basename(rel), rel)

    order = ("CHARTER", "SPEC", "SURVEY", "DESIGN", "IMPLEMENT", "VERIFY",
             "DONE", "crosscut", "control", "roles", "dev", "meta")
    kind_rank = {"文档": 0, "脚本": 1, "模板": 2, "索引": 3}
    rows = sorted(seen.values(), key=lambda r: (
        order.index(r[0]) if r[0] in order else 99, kind_rank.get(r[1], 9), r[2]))
    lines = ["| 归属 | 种类 | 文件 | 位置 |", "|---|---|---|---|"]
    for bucket, kind, name, where in rows:
        lines.append(f"| {bucket} | {kind} | `{name}` | `{where}` |")
    return "\n".join(lines)


def write_doc_map(doc: Path | None = None) -> tuple[bool, str]:
    """把三张资料表写回 references/DOC-MAP.md。"""
    doc = doc or SKILL_ROOT / "references" / "DOC-MAP.md"
    for key, table in (("a", stage_read_table()), ("b", cross_doc_table()),
                       ("c", file_index_table())):
        ok, where = _write_block(doc, key, "--write-doc-map", table)
        if not ok:
            return False, where
    return True, str(doc)


def doc_map_tables(doc: Path | None = None) -> tuple[str, str, str]:
    """读出 DOC-MAP 三张表现存内容，供自检比对（顺序：A、B、C）。"""
    doc = doc or SKILL_ROOT / "references" / "DOC-MAP.md"
    return _read_block(doc, "a"), _read_block(doc, "b"), _read_block(doc, "c")


# ── 阶段文档读法（references/ 索引） ────────────────────────────────
GUIDE_OF = {
    "CHARTER": {
        "must": ["crosscut/methodology.md", "CHARTER/agents-contract.md"],
        "maybe": ["control/one-shot.md", "CHARTER/command-contract.md"],
    },
    "SPEC": {
        "must": ["crosscut/methodology.md", "SPEC/spec-card.md"],
        "maybe": ["SPEC/spec.md", "SPEC/change-dimensions.md",
                  "crosscut/granularity-ladder.md"],
    },
    "SURVEY": {
        "must": ["crosscut/methodology.md", "SURVEY/survey-card.md"],
        "maybe": ["SURVEY/codebase-reality.md", "crosscut/layered-traceability.md",
                  "SURVEY/harness-discipline.md"],
    },
    "DESIGN": {
        "must": ["crosscut/methodology.md", "DESIGN/design-card.md"],
        "maybe": ["DESIGN/design.md", "crosscut/granularity-ladder.md"],
    },
    "IMPLEMENT": {
        "must": ["crosscut/methodology.md", "IMPLEMENT/implement.md"],
        "maybe": ["IMPLEMENT/debug-fix.md"],
    },
    "VERIFY": {
        "must": ["crosscut/methodology.md", "VERIFY/verify-card.md"],
        "maybe": ["VERIFY/verify.md", "VERIFY/rework-routing.md",
                  "VERIFY/understanding-fidelity.md", "control/metrics.md"],
    },
    "DONE": {
        "must": ["crosscut/methodology.md", "VERIFY/acceptance-card.md"],
        "maybe": ["control/state-machine.md"],
    },
}

CROSS_DOCS = {
    "crosscut/methodology.md": ("全槽位", "开工前先对齐方法论：如何推导、工程判据、如何判断完成、何时自主决策与何时停下"),
    "crosscut/naming-system.md": ("全槽位", "命名、ID 前缀、owns / does-not-own 有分歧"),
    "crosscut/document-architecture.md": ("全槽位", "不确定某内容给谁看、落在哪个槽位"),
    "crosscut/slots-vs-layers.md": ("全槽位", "分不清槽位 / 阶段 / 追溯层 L0–L4 各指什么"),
    "crosscut/granularity-ladder.md": ("全链", "怀疑已经写完，但下游仍无法执行"),
    "crosscut/layered-traceability.md": ("全链", "要算完成度反推、质疑覆盖缺口"),
    "crosscut/execution-flows.md": ("全链", "按改动类型选执行流、或判断某类改动该过哪些槽位"),
    "control/one-shot.md": ("—", "首次使用本 skill，只需读这一篇"),
    "control/state-machine.md": ("—", "槽位状态能否推进或跳过、角色职责如何划分"),
    "control/loop-controller.md": ("—", "loopctl 子命令语义、槽位怎么落盘"),
    "control/autonomous-loop.md": ("—", "无人值守的边界、什么时候必须找人"),
    "control/metrics.md": ("—", "需要度量流程是否确实改善"),
    "roles/perspective-writer.md": ("—", "SPEC：某视角 Writer 开工前读（multi 派单 / single 自查）"),
    "roles/spec-writer.md": ("—", "SPEC：Spec Writer 开工前读（综合三视角、写 spec.md）"),
    "roles/surveyor.md": ("—", "SURVEY：Surveyor 开工前读（只读盘点代码现状）"),
    "roles/challenger.md": ("—", "SURVEY：独立挑战者开工前读（反证主勘察）"),
    "roles/designer.md": ("—", "DESIGN：Designer 开工前读（设计单元与验收契约）"),
    "roles/coder.md": ("—", "IMPLEMENT：Coder 开工前读（单设计单元实现）"),
    "roles/code-reviewer.md": ("—", "IMPLEMENT：代码审查者开工前读（单元出口只审代码、不看契约）"),
    "roles/reviewer.md": ("—", "VERIFY：Reviewer 开工前读（独立审查）"),
    "roles/verifier.md": ("—", "VERIFY：Verifier 开工前读（逐条验收、组装证据）"),
    "roles/backchecker.md": ("—", "VERIFY：回看者开工前读（拿原文回看交付物）"),
    "roles/acceptor.md": ("—", "DONE：独立验收者开工前读（交付后的可选验收）"),
    "meta/methodology-map.md": ("—", "每个环节对标谁、下一步往哪演进"),
    "meta/tooling-map.md": ("—", "某项检查该自建还是用现成工具"),
    "meta/harness-survey.md": ("—", "调研可复用的 harness 组件，避免重复实现"),
    "meta/e2e-validation-findings.md": ("—", "查阅两轮实证中的失败案例，避免重复"),
}

ROLE_CARDS = {
    "Perspective Writer": ("SPEC", "roles/perspective-writer.md"),
    "Spec Writer": ("SPEC", "roles/spec-writer.md"),
    "Surveyor": ("SURVEY", "roles/surveyor.md"),
    "独立挑战者": ("SURVEY", "roles/challenger.md"),
    "Designer": ("DESIGN", "roles/designer.md"),
    "Coder": ("IMPLEMENT", "roles/coder.md"),
    "代码审查者": ("IMPLEMENT", "roles/code-reviewer.md"),
    "Reviewer": ("VERIFY", "roles/reviewer.md"),
    "Verifier": ("VERIFY", "roles/verifier.md"),
    "回看者": ("VERIFY", "roles/backchecker.md"),
    "独立验收者": ("DONE", "roles/acceptor.md"),
}
ROLE_CARD_SECTIONS = ("唯一职责", "三条最容易犯的错", "必读输入", "禁读输入",
                      "工具权限", "作业程序", "输出契约", "完成判据与上报出口")


def role_card_paths(stage: str) -> list[str]:
    return [f"references/{rel}" for name, (st, rel) in ROLE_CARDS.items() if st == stage]


DIR_GLOSS = {
    "crosscut": "跨阶段规则（写工件）",
    "control": "流程控制（状态机与门禁）",
    "roles": "角色卡（subagent 派单）",
    "meta": "维护方法（改 skill 的人）",
}
DIR_ORDER = ("crosscut", "control", "roles", "meta")
INDEX_DOCS = ("ARTIFACT-MAP.md", "DOC-MAP.md")

TEMPLATE_OF = {s["id"]: s["template"] for s in _slots.SLOTS if s.get("template")}

# ── 标记块读写 ──────────────────────────────────────────────────────
TABLE_BEGIN = "<!-- table:begin"
TABLE_END = "<!-- table:end -->"


def _markers(name: str = "") -> tuple[str, str]:
    key = f"table:{name}" if name else "table"
    return f"<!-- {key}:begin", f"<!-- {key}:end -->"


def _read_block(doc: Path, name: str = "") -> str:
    begin, end = _markers(name)
    text = doc.read_text(encoding="utf-8")
    body = text.split(begin, 1)[1].split("-->", 1)[1]
    return body.split(end, 1)[0].strip()


def _write_block(doc: Path, name: str, generator: str, table: str) -> tuple[bool, str]:
    begin, end = _markers(name)
    if not doc.exists():
        return False, f"找不到 {doc}"
    text = doc.read_text(encoding="utf-8")
    if begin not in text or end not in text:
        return False, f"{doc.name} 缺少 {begin} / {end} 标记，无法定位替换范围"
    head = text[:text.index(begin)]
    tail = text[text.index(end):]
    doc.write_text(head + f"{begin} 由 paths.py {generator} 生成 -->\n"
                   + table + "\n\n" + tail, encoding="utf-8")
    return True, str(doc)


def write_artifact_map(doc: Path | None = None) -> tuple[bool, str]:
    doc = doc or SKILL_ROOT / "references" / "ARTIFACT-MAP.md"
    return _write_block(doc, "", "--write-artifact-map", index_table())


def artifact_map_table(doc: Path | None = None) -> str:
    return _read_block(doc or SKILL_ROOT / "references" / "ARTIFACT-MAP.md")


# ── 需求工作区与端仓 ────────────────────────────────────────────────
REPO_AT_RE = re.compile(r"^(?P<label>[^@]+?)\s*@\s*(?P<path>\S+)\s*$")


def norm_repo(value: str | None) -> str:
    v = (value or "").strip().strip("`").strip()
    while v.startswith("./"):
        v = v[2:]
    v = v.rstrip("/")
    return v or "."


def parse_repo_cell(value: str) -> tuple[str, str | None]:
    v = (value or "").strip().strip("`").strip()
    m = REPO_AT_RE.match(v)
    if m:
        return m.group("label").strip(), norm_repo(m.group("path"))
    if v == "." or "/" in v:
        return v, norm_repo(v)
    return v, None


def repo_dir(root: Path, repo: str) -> Path:
    r = norm_repo(repo)
    return root if r == "." else root / r


def repo_key(repo: str) -> str:
    r = norm_repo(repo)
    return "" if r == "." else r.replace("/", ".")


def repo_artifact_name(name: str, repo: str) -> str:
    key = repo_key(repo)
    if not key:
        return name
    stem, dot, ext = name.rpartition(".")
    return f"{stem}.{key}.{ext}" if dot else f"{name}.{key}"


def repo_target(name: str, repo: str = ".", root: Path | None = None) -> Path:
    p = target(name, root)
    if norm_repo(repo) == ".":
        return p
    return p.with_name(repo_artifact_name(p.name, repo))


def repo_problem(root: Path, repo: str) -> str:
    r = norm_repo(repo)
    if r == ".":
        return "" if root.is_dir() else f"需求根目录不存在: {root}"
    p = Path(r)
    if p.is_absolute():
        return f"端仓「{r}」不能是绝对路径 — 写相对需求根的路径（如 server/）"
    if ".." in p.parts:
        return f"端仓「{r}」不能用 .. 跳出需求工作区 — 端仓要放在需求根下"
    t = (root / p).resolve()
    try:
        t.relative_to(root.resolve())
    except ValueError:
        return f"端仓「{r}」解析后落在需求工作区之外"
    if not t.is_dir():
        return f"端仓目录「{r}」不存在 — 端仓要作为子目录放在需求工作区里"
    return ""


def delivery_repos(root: Path | None = None) -> list[str]:
    root = root or Path.cwd()
    spec = resolve("spec.md", root)
    if not spec.exists():
        return ["."]
    try:
        import check_spec
        model = check_spec.chain_model(spec.read_text(encoding="utf-8", errors="ignore"))
    except Exception:
        return ["."]
    repos = sorted({norm_repo(v.get("repo")) for v in (model.get("slices") or {}).values()
                    if v.get("status") == "本轮改动" and v.get("repo")})
    return repos or ["."]


if __name__ == "__main__":
    import sys
    from cli import guard_help  # --help 不打印整张索引表（见 cli.py）
    guard_help(__doc__, usage=(
        "用法: python3 scripts/paths.py [--write-artifact-map] [--write-doc-map]\n"
        "  不带参数：打印槽位总表。\n"
        "  --write-artifact-map：重生成 references/ARTIFACT-MAP.md 的槽位总表。\n"
        "  --write-doc-map：重生成 references/DOC-MAP.md 的三张资料表。"
    ))
    writers = {"--write-artifact-map": write_artifact_map,
               "--write-doc-map": write_doc_map}
    for flag, fn in writers.items():
        if flag in sys.argv:
            ok, where = fn()
            print(f"{'[OK] 已写入' if ok else '[ERROR]'} {where}")
            sys.exit(0 if ok else 1)
    print(index_table())

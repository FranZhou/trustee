#!/usr/bin/env python3
"""槽位表：3.0 的唯一一等对象。

一个槽位 = 一份落盘产物 + 它的产出者、上游输入、判据、模板、读者与形态。
阶段只是槽位的分组标签（流程顺序），层退成 `kind` 语义标签，交接并入产物
（`handoff=True` 的槽位在产物末尾写 `## 交接` 四节）。目录、`next` / `brief` /
`gate` / 视图 / 索引表全部从这一张表派生，不再另抄第二份。

字段：
  id          唯一 ID，等于文件名；重复块写 `<占位符>`，由 `block` 展开
  stage       所属阶段（CHARTER / SPEC / SURVEY / DESIGN / IMPLEMENT / VERIFY / DONE）
  kind        语义标签（anchor / contract / view / spec / current / design /
              acceptance / record / evidence / review）
  producer    产出者：角色键、human、script:<动作>
  inputs      上游槽位 id 列表（brief 的必读清单与顺序闸从这里来）
  gate        裁决器键（loopctl 按此分发到校验器；none 仅用于 optional 槽位）
  template    模板路径（相对 skill 根）；无模板为 None
  reader      machine（脚本读）/ ai（落笔前读）/ human（视图投影）
  block       once / per_unit（按 DS-xx）/ per_repo（按端仓）
  optional    True = 不参与阶段完成判定
  handoff     True = 产物末尾必须有 `## 交接` 四节（视角槽位以 `## 理解条目` 表为交接体）
  shared_ledger True = 允许下游阶段按节追加、逐节记 sha（仅 traceability.md）
"""

from __future__ import annotations

STAGES = ("CHARTER", "SPEC", "SURVEY", "DESIGN", "IMPLEMENT", "VERIFY", "DONE")
KINDS = ("anchor", "contract", "view", "spec", "current", "design",
         "acceptance", "record", "evidence", "review")

SLOTS = [
    # ── CHARTER：立项与横切契约 ─────────────────────────────────────
    {"id": "raw.md", "stage": "CHARTER", "kind": "anchor", "producer": "human",
     "inputs": [], "gate": "l0_anchor", "template": None, "reader": "machine",
     "block": "once", "optional": False, "handoff": False},
    {"id": "intake.md", "stage": "CHARTER", "kind": "contract", "producer": "script:kickoff",
     "inputs": [], "gate": "exists", "template": "assets/CHARTER/intake.template.md",
     "reader": "machine", "block": "once", "optional": False, "handoff": False},
    {"id": "charter.md", "stage": "CHARTER", "kind": "contract", "producer": "human",
     "inputs": ["raw.md", "intake.md"], "gate": "exists", "template": None,
     "reader": "ai", "block": "once", "optional": False, "handoff": False},
    {"id": "change-log.md", "stage": "CHARTER", "kind": "contract", "producer": "script:amend",
     "inputs": [], "gate": "none", "template": None, "reader": "machine",
     "block": "once", "optional": True, "handoff": False},
    {"id": "constraints.md", "stage": "CHARTER", "kind": "contract", "producer": "script:constrain",
     "inputs": [], "gate": "none", "template": None, "reader": "ai",
     "block": "once", "optional": True, "handoff": False},
    {"id": "commands.md", "stage": "CHARTER", "kind": "contract", "producer": "human",
     "inputs": ["sources.md"], "gate": "toolchain_probe",
     "template": "assets/CHARTER/commands.template.md", "reader": "machine",
     "block": "once", "optional": False, "handoff": False},
    {"id": "sources.md", "stage": "CHARTER", "kind": "contract", "producer": "script:kickoff",
     "inputs": [], "gate": "check_sources", "template": "assets/CHARTER/sources.template.md",
     "reader": "machine", "block": "once", "optional": False, "handoff": False},
    {"id": "impact.md", "stage": "CHARTER", "kind": "contract", "producer": "script:amend",
     "inputs": ["change-log.md"], "gate": "none", "template": None, "reader": "machine",
     "block": "once", "optional": True, "handoff": False},

    # ── SPEC：理解、视角比对与需求规格 ─────────────────────────────
    {"id": "SPEC-perspective-a.md", "stage": "SPEC", "kind": "view",
     "producer": "perspective-a",
     "inputs": ["raw.md", "charter.md", "constraints.md"], "gate": "perspective",
     "template": None, "reader": "machine", "block": "once", "optional": False,
     "handoff": True},
    {"id": "SPEC-perspective-b.md", "stage": "SPEC", "kind": "view",
     "producer": "perspective-b",
     "inputs": ["raw.md", "charter.md", "constraints.md"], "gate": "perspective",
     "template": None, "reader": "machine", "block": "once", "optional": False,
     "handoff": True},
    {"id": "SPEC-perspective-c.md", "stage": "SPEC", "kind": "view",
     "producer": "perspective-c",
     "inputs": ["raw.md", "charter.md", "constraints.md"], "gate": "perspective",
     "template": None, "reader": "machine", "block": "once", "optional": False,
     "handoff": True},
    {"id": "perspective-merge.md", "stage": "SPEC", "kind": "spec", "producer": "spec-writer",
     "inputs": ["SPEC-perspective-a.md", "SPEC-perspective-b.md", "SPEC-perspective-c.md",
                "raw.md"], "gate": "perspective_merge", "template": None,
     "reader": "machine", "block": "once", "optional": False, "handoff": False},
    {"id": "spec.md", "stage": "SPEC", "kind": "spec", "producer": "spec-writer",
     "inputs": ["perspective-merge.md", "raw.md", "charter.md", "constraints.md"],
     "gate": "check_spec", "template": "assets/SPEC/spec.template.md", "reader": "machine",
     "block": "once", "optional": False, "handoff": True},
    {"id": "traceability.md", "stage": "SPEC", "kind": "spec", "producer": "spec-writer",
     "inputs": ["raw.md", "spec.md"], "gate": "check_l0",
     "template": "assets/SPEC/traceability.template.md", "reader": "machine",
     "block": "once", "optional": False, "handoff": False, "shared_ledger": True},
    {"id": "requirements-checklist.md", "stage": "SPEC", "kind": "spec",
     "producer": "spec-writer", "inputs": ["spec.md"], "gate": "none",
     "template": "assets/SPEC/requirements-checklist.template.md", "reader": "ai",
     "block": "once", "optional": True, "handoff": False},

    # ── SURVEY：现状勘察与基线 ─────────────────────────────────────
    {"id": "reality-audit.md", "stage": "SURVEY", "kind": "current", "producer": "surveyor",
     "inputs": ["spec.md", "raw.md", "charter.md", "constraints.md", "commands.md",
                "sources.md"], "gate": "check_reality",
     "template": "assets/SURVEY/reality-audit.template.md", "reader": "machine",
     "block": "once", "optional": False, "handoff": True},
    {"id": "survey-ledger.md", "stage": "SURVEY", "kind": "current", "producer": "surveyor",
     "inputs": ["spec.md", "reality-audit.md"], "gate": "check_survey",
     "template": "assets/SURVEY/survey-ledger.template.md", "reader": "machine",
     "block": "once", "optional": False, "handoff": True},
    {"id": "baseline_tests.txt", "stage": "SURVEY", "kind": "evidence", "producer": "script:runtests",
     "inputs": ["commands.md"], "gate": "log_provenance", "template": None,
     "reader": "machine", "block": "per_repo", "optional": False, "handoff": False},
    {"id": "build-baseline.txt", "stage": "SURVEY", "kind": "evidence",
     "producer": "script:runtests", "inputs": ["commands.md"], "gate": "log_provenance",
     "template": None, "reader": "machine", "block": "per_repo", "optional": True,
     "handoff": False},
    {"id": "lint-baseline.txt", "stage": "SURVEY", "kind": "evidence",
     "producer": "script:runtests", "inputs": ["commands.md"], "gate": "log_provenance",
     "template": None, "reader": "machine", "block": "per_repo", "optional": True,
     "handoff": False},

    # ── DESIGN：实施设计与验收契约 ─────────────────────────────────
    {"id": "workorders.md", "stage": "DESIGN", "kind": "design", "producer": "designer",
     "inputs": ["spec.md", "reality-audit.md", "traceability.md", "constraints.md"],
     "gate": "check_workorders", "template": "assets/DESIGN/workorders.template.md",
     "reader": "machine", "block": "once", "optional": False, "handoff": True},
    {"id": "gwt.md", "stage": "DESIGN", "kind": "acceptance", "producer": "designer",
     "inputs": ["spec.md", "workorders.md", "reality-audit.md"], "gate": "check_gwt",
     "template": "assets/DESIGN/gwt.template.md", "reader": "machine",
     "block": "once", "optional": False, "handoff": False},

    # ── IMPLEMENT：逐设计单元的实现记录 ────────────────────────────
    {"id": "IMPLEMENT-<DS>.md", "stage": "IMPLEMENT", "kind": "record", "producer": "coder",
     "inputs": ["workorders.md", "gwt.md", "spec.md", "reality-audit.md", "commands.md",
                "constraints.md"], "gate": "coder_unit", "template": None,
     "reader": "machine", "block": "per_unit", "optional": False, "handoff": True},

    # ── VERIFY：证据、审查、收敛与回看 ─────────────────────────────
    {"id": "current_tests.txt", "stage": "VERIFY", "kind": "evidence",
     "producer": "script:runtests", "inputs": ["commands.md"], "gate": "log_provenance",
     "template": None, "reader": "machine", "block": "per_repo", "optional": False,
     "handoff": False},
    {"id": "build.txt", "stage": "VERIFY", "kind": "evidence", "producer": "script:runtests",
     "inputs": ["commands.md"], "gate": "log_provenance", "template": None,
     "reader": "machine", "block": "per_repo", "optional": True, "handoff": False},
    {"id": "lint.txt", "stage": "VERIFY", "kind": "evidence", "producer": "script:runtests",
     "inputs": ["commands.md"], "gate": "log_provenance", "template": None,
     "reader": "machine", "block": "per_repo", "optional": True, "handoff": False},
    {"id": "changed.txt", "stage": "VERIFY", "kind": "evidence", "producer": "script:loopctl",
     "inputs": [], "gate": "exists", "template": None, "reader": "machine",
     "block": "once", "optional": True, "handoff": False},
    {"id": "review-input.md", "stage": "VERIFY", "kind": "record", "producer": "script:review-input",
     "inputs": [], "gate": "exists", "template": None, "reader": "machine",
     "block": "once", "optional": True, "handoff": False},
    {"id": "evidence.md", "stage": "VERIFY", "kind": "evidence", "producer": "verifier",
     "inputs": ["gwt.md", "IMPLEMENT-<DS>.md", "changed.txt"], "gate": "check_evidence",
     "template": "assets/VERIFY/evidence.template.md", "reader": "machine",
     "block": "once", "optional": False, "handoff": True},
    {"id": "review.md", "stage": "VERIFY", "kind": "review", "producer": "reviewer",
     "inputs": ["raw.md", "spec.md", "gwt.md", "constraints.md", "review-input.md"],
     "gate": "check_review", "template": "assets/VERIFY/review.template.md",
     "reader": "machine", "block": "once", "optional": False, "handoff": True},
    {"id": "convergence.md", "stage": "VERIFY", "kind": "review", "producer": "main",
     "inputs": ["perspective-merge.md", "evidence.md", "review.md"], "gate": "check_convergence",
     "template": "assets/VERIFY/convergence.template.md", "reader": "machine",
     "block": "once", "optional": False, "handoff": False},
    {"id": "backcheck.md", "stage": "VERIFY", "kind": "review", "producer": "backchecker",
     "inputs": ["raw.md", "traceability.md", "charter.md"], "gate": "check_backcheck",
     "template": "assets/VERIFY/backcheck.template.md", "reader": "machine",
     "block": "once", "optional": False, "handoff": True},

    # ── DONE：交付后的可选独立验收 ─────────────────────────────────
    {"id": "acceptance.md", "stage": "DONE", "kind": "review", "producer": "acceptor",
     "inputs": ["charter.md", "spec.md"], "gate": "check_acceptance",
     "template": "assets/VERIFY/acceptance.template.md", "reader": "machine",
     "block": "once", "optional": True, "handoff": True},
]

# 逐单元槽位：`IMPLEMENT-<DS>.md` 按 workorders.md 的 DS-xx 展开为真实槽位 id。
UNIT_SLOT_RE = r"IMPLEMENT-(?:DS|W|U|T)-\d+\.md"
UNIT_SLOT_ID = "IMPLEMENT-<DS>.md"

# 不需要单独 `gate <slot>` 的裁决键：产物生成时就保证了（kickoff / 存在性 / 指纹核），
# 由阶段门禁顺带核对，不占一次显式门禁记录。
AUTO_GATES = ("none", "exists", "l0_anchor")

# 共享账本按阶段记账的节组：traceability.md 的三段写者。
LEDGER_PARTS = {
    "RS": ("原文条款", "L0 干系人需求", "L1 需求规格", "L0→L1 解释契约", "链接 L0→L1"),
    "DS+AC": ("L2 实施设计", "L3 验收契约", "链接 L1→L2", "链接 L2→L3"),
    "EV": ("L4 实现证据",),
}


def slot_map() -> dict:
    return {s["id"]: s for s in SLOTS}


def slots_of_stage(stage: str) -> list[dict]:
    return [s for s in SLOTS if s["stage"] == stage]


def required_slot_defs(stage: str) -> list[dict]:
    """某阶段参与完成判定的槽位（含逐单元、逐仓槽位模板）。"""
    return [s for s in SLOTS if s["stage"] == stage and not s["optional"]]

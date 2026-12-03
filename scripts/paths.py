#!/usr/bin/env python3
"""trustee 工件路径解析：新项目用 .trustee/<阶段>/ 结构，旧项目根目录文件继续可用。

为什么需要它：
  - 用户要求文档按 L0/L1/L2/L3/L4 分目录，不能再全部堆在项目根；
  - 但不能让存量项目一次性失联，也不能让每个门禁脚本各自猜路径。
所有脚本统一通过本模块解析：新布局优先，找不到就回退到项目根同名的旧文件。
"""

from __future__ import annotations

from pathlib import Path

TRUSTEE_DIR = ".trustee"

# 工件名 → 阶段目录。SURVEY/VERIFY 也作为独立阶段目录，便于"按阶段看文档"。
STAGE_OF = {
    "intake.md": "L0",
    "charter.md": "L0",
    "raw.md": "L0",
    "change-log.md": "L0",
    "constraints.md": "L0",
    "spec.md": "L1",
    "traceability.md": "L1",
    "requirements-checklist.md": "L1",
    "human-cards.md": "L1",
    "reality-audit.md": "SURVEY",
    "baseline_tests.txt": "SURVEY",
    "current_tests.txt": "SURVEY",
    "workorders.md": "L2",
    "gwt.md": "L3",
    "evidence.md": "L4",
    "review.md": "L4",
    "convergence.md": "L4",
}

ARTIFACT_NAMES = tuple(STAGE_OF)


def stage_for(name: str) -> str | None:
    return STAGE_OF.get(Path(name).name)


def target(name: str, root: Path | None = None) -> Path:
    """新布局下该工件应该写到哪里。"""
    root = root or Path.cwd()
    stage = stage_for(name)
    if stage:
        return root / TRUSTEE_DIR / stage / Path(name).name
    return root / name


def resolve(name: str | Path, root: Path | None = None) -> Path:
    """读取时优先新布局，回退旧根目录。"""
    root = root or Path.cwd()
    p = Path(name)
    if p.is_absolute():
        return p
    new = target(p.name, root)
    if new.exists():
        return new
    old = root / p
    return old


def display(name: str, root: Path | None = None) -> str:
    """给用户看的路径：优先实际存在的那个。"""
    root = root or Path.cwd()
    p = resolve(name, root)
    try:
        return str(p.relative_to(root))
    except ValueError:
        return str(p)


def trustee_file(name: str, root: Path | None = None) -> Path:
    """不属于某个阶段的 .trustee 顶层文件（如 feedback.md）。"""
    root = root or Path.cwd()
    return root / TRUSTEE_DIR / name


def ensure_layout(root: Path | None = None) -> None:
    root = root or Path.cwd()
    for stage in ("L0", "L1", "SURVEY", "L2", "L3", "L4"):
        (root / TRUSTEE_DIR / stage).mkdir(parents=True, exist_ok=True)

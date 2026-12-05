#!/usr/bin/env python3
"""把存量项目布局迁到当前代（v3：按阶段分目录），不改写任何文件内容。

用法: python3 migrate_layout.py [--root .] [--dry-run]

为什么需要三代回退：布局已经换过两次——v1 全堆项目根，v2 按层号分目录
（.trustee/L0..L4，已随 SKILL.md 发布过），v3 按阶段分目录。每代都有存量项目，
所以读取端必须一直能回退，而搬迁端要把两代旧位置都认出来。

搬迁范围：
  - STAGE_OF 登记的工件：v1 项目根 / v2 层号目录 → v3 阶段目录
  - state.json：v1/v2 的 .ai-workflow/state.json → .trustee/state.json
  - v2 的 L2/ 与 L3/ 都并入 DESIGN/（一个阶段产两层工件，文件名不同不会冲突）

保守原则：目标已存在就跳过并报告，绝不覆盖——覆盖别人的文档比少搬一份严重得多。
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_SCRIPTS / d) if d else str(_SCRIPTS)
                for d in ("", "L0", "L1", "L2", "L3", "L4", "AS-IS",
                          "crosscut", "control", "dev", "meta")]
import paths

# v2 布局里各层号目录与 v3 阶段目录的对应（仅用于搬迁，读取回退见 paths.py）
LEGACY_DIR_OF = {
    "L0": "CHARTER",
    "L1": "SPEC",
    "SURVEY": "SURVEY",
    "L2": "DESIGN",
    "L3": "DESIGN",
    # v2 的 L4/ 一个目录管两件事（代码侧与证据侧），目标不能按目录名推，只能按工件
    # 自身查 paths.STAGE_OF——1.9.0 的搬迁器把 L4 整目录跳过了，这些文件至今留在原地，
    # 而文档说"已搬迁"。本版起 IMPLEMENT 不再有工件，L4 的已知工件都落 VERIFY；
    # v2 遗留的 diff-audit.md 已不是工件，留在原地不动（没有读者，也就没有搬的理由）。
    "L4": None,
}


def collect(root: Path) -> list[tuple[Path, Path, str]]:
    """返回 (源, 目标, 来源代) 三元组，按 v2 → v1 → 旧 state 的顺序。"""
    moves: list[tuple[Path, Path, str]] = []

    legacy_root = root / paths.LEGACY_ROOT_DIR
    for name in paths.STAGE_OF:
        new = paths.target(name, root)
        # v2：.trustee/<层号>/<工件>。目标一律取 paths.target()——L4 的分流也是它算的，
        # 目录名只用来在报告里写"这东西原来住在哪一代"。
        for legacy in LEGACY_DIR_OF:
            old = root / paths.TRUSTEE_DIR / legacy / name
            if old.is_file() and old != new:
                moves.append((old, new, f"v2:{legacy}"))
        # v1：项目的 `.ai-workflow/<层号>/<工件>`（1.6–1.9 的真实形状，
        # 不是"只有 state.json"）。漏这一条，目录永远非空、永远删不掉。
        for legacy in LEGACY_DIR_OF:
            old = legacy_root / legacy / name
            if old.is_file() and old != new:
                moves.append((old, new, f"v1:.ai-workflow/{legacy}"))
        # v1：项目根
        old = root / name
        if old.is_file() and old != new:
            moves.append((old, new, "v1:root"))

    # 机器状态：与工件同根，不再另开 .ai-workflow/
    old_state = legacy_root / paths.STATE_NAME
    if old_state.is_file():
        moves.append((old_state, paths.state_file(root), "v1/v2:.ai-workflow"))
    return moves


def leftovers(root: Path) -> list[Path]:
    """搬完之后 `.ai-workflow/` 里还剩什么。

    这个函数存在的理由：老版收尾是 `rmdir` 一个"应该是空的"目录，删不掉就静默跳过。
    而真正该报的不是"删不掉"，是"还有东西没搬走"——这两件事被合成一句
    「沙箱不让删目录」，把一个真 bug 盖了整整一版。
    """
    legacy = root / paths.LEGACY_ROOT_DIR
    if not legacy.is_dir():
        return []
    return sorted(p for p in legacy.rglob("*") if p.is_file())


def main() -> int:
    ap = argparse.ArgumentParser(description="迁移 trustee 布局到当前代（按阶段分目录）")
    ap.add_argument("--root", default=".")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    root = Path(args.root).expanduser().resolve()

    info = paths.layout_report(root)
    print(f"当前布局代际: {info['generation']}  (v3={info['v3']} v2={info['v2']} v1={info['v1']})")

    moves = collect(root)
    if not moves:
        print("[OK] 没有需要搬迁的文件")
        return 0

    if not args.dry_run:
        paths.ensure_layout(root)

    done, skipped = 0, 0
    for old, new, origin in moves:
        try:
            src_disp = old.relative_to(root)
            dst_disp = new.relative_to(root)
        except ValueError:
            src_disp, dst_disp = old, new
        if new.exists():
            print(f"[SKIP] 目标已存在，不覆盖: {dst_disp}  （旧位置保留 {src_disp}）")
            skipped += 1
            continue
        print(f"{'[DRY-RUN] ' if args.dry_run else '[MOVED] '}{src_disp} → {dst_disp}   ({origin})")
        done += 1
        if not args.dry_run:
            new.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(old), str(new))

    rc = 0
    if not args.dry_run:
        # 收尾只看一件事：`.ai-workflow/` 里还剩没剩下文件。全搬空了才收目录；
        # 还剩东西就逐条列出来并返回非零——「删不掉」从来不是环境问题，
        # 是「还有东西没搬」的另一种说法。
        rest = leftovers(root)
        if rest:
            print(f"[INCOMPLETE] {paths.LEGACY_ROOT_DIR}/ 里还有 {len(rest)} 个文件没搬：")
            for p in rest:
                print(f"  - {p.relative_to(root)}")
            print("  这些文件不属于当前工件表（可能已废弃，或有读者但没登记）。"
                  f"确认后手工删除，或把它们登记进 paths.STAGE_OF 再跑一次。")
            rc = 3
        else:
            stale = root / paths.LEGACY_ROOT_DIR
            if stale.is_dir():
                # 先深后浅删空目录：`.ai-workflow/L0/` 这类层目录搬空后本身还在。
                for d in sorted((p for p in stale.rglob("*") if p.is_dir()),
                                key=lambda p: len(p.parts), reverse=True):
                    if not any(d.iterdir()):
                        d.rmdir()
                if not any(stale.iterdir()):
                    stale.rmdir()
    print(f"合计搬迁 {done} 项，跳过 {skipped} 项"
          + ("（dry-run，未改动任何文件）" if args.dry_run else ""))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())

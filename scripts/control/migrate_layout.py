#!/usr/bin/env python3
"""把存量项目布局迁到当前代（v4：`.trustee/<层>/<阶段>/`），不改写任何文件内容。

用法: python3 migrate_layout.py [--root .] [--dry-run]

为什么需要四代回退：布局换过三次——v1 全堆项目根，v2 按层号分目录
（.trustee/L0..L4，已随 SKILL.md 发布过），v3 按阶段分目录，v4 层与阶段两级。
每代都有存量项目，所以读取端必须一直能回退，而搬迁端要把三代旧位置都认出来。

搬迁范围：
  - STAGE_OF 登记的工件：v1 项目根 / v2 层号目录 / v3 阶段目录 → v4 `<层>/<阶段>/`
  - state.json：v1/v2 的 .ai-workflow/state.json → .trustee/state.json
  - v2 的 L2/ 与 L3/ 分别落到 L2/DESIGN/ 与 L3/DESIGN/（v3 时它们并进同一个目录，
    现在按层重新分开——这一步只能按工件查表，不能按目录名推）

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
    seen: set[Path] = set()
    for name in paths.STAGE_OF:
        new = paths.target(name, root)
        # v3：.trustee/<阶段>/<工件>。v4 之前的主流形状，必须搬——否则 `L2/DESIGN/`
        # 空着、旧文件还在 `.trustee/DESIGN/`，而门禁按新位置读，会报"工件缺失"。
        for stage in paths.STAGES:
            old = root / paths.TRUSTEE_DIR / stage / name
            if old.is_file() and old != new and old not in seen:
                seen.add(old)
                moves.append((old, new, f"v3:{stage}"))
        # v2：.trustee/<层号>/<工件>。目标一律取 paths.target()——L4 的分流也是它算的，
        # 目录名只用来在报告里写"这东西原来住在哪一代"。
        for legacy in LEGACY_DIR_OF:
            old = root / paths.TRUSTEE_DIR / legacy / name
            if old.is_file() and old != new and old not in seen:
                seen.add(old)
                moves.append((old, new, f"v2:{legacy}"))
        # v1：项目的 `.ai-workflow/<层号>/<工件>`（1.6–1.9 的真实形状，
        # 不是"只有 state.json"）。漏这一条，目录永远非空、永远删不掉。
        for legacy in LEGACY_DIR_OF:
            old = legacy_root / legacy / name
            if old.is_file() and old != new and old not in seen:
                seen.add(old)
                moves.append((old, new, f"v1:.ai-workflow/{legacy}"))
        # v1：项目根
        old = root / name
        if old.is_file() and old != new and old not in seen:
            seen.add(old)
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


def prune_empty(base: Path) -> tuple[list[Path], list[Path]]:
    """删掉搬空的目录，收回 `.trustee/` 里只剩 archive 与真实工件的形状。

    v3 → v4 之后，`.trustee/SPEC/`、`.trustee/L2/` 这类旧目录会空着留在磁盘上。
    空目录不参与任何判定，但人打开会以为"这一层还有东西"——与 ensure_layout
    不建空目录是同一条理由，只是方向相反。`archive/` 永不删。

    返回 (已删, 删不掉)。删不掉不算失败：文件已经搬完了，剩下的只是空壳，
    而某些环境（含本仓库的沙箱）会拒绝删除目录。**但必须逐条说出来**——
    「搬完了」和「目录还在」同时成立而不解释，正是上一版 `.ai-workflow`
    删不掉却报成功的那次事故。
    """
    removed: list[Path] = []
    kept: list[Path] = []
    for d in sorted((p for p in base.rglob("*") if p.is_dir()),
                    key=lambda p: len(p.parts), reverse=True):
        if paths.ARCHIVE_DIR in d.parts:
            continue
        if any(d.iterdir()):
            continue
        try:
            d.rmdir()
            removed.append(d)
        except OSError:
            kept.append(d)
    return removed, kept


def main() -> int:
    ap = argparse.ArgumentParser(description="迁移 trustee 布局到当前代（层/阶段两级）")
    ap.add_argument("--root", default=".")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    root = Path(args.root).expanduser().resolve()

    info = paths.layout_report(root)
    print(f"当前布局代际: {info['generation']}  (v4={info['v4']} v3={info['v3']} "
          f"v2={info['v2']} v1={info['v1']})")

    # 测试日志的来源戳 sidecar 必须跟着日志一起走。`runtests.py` 写
    # `<日志>.meta.json`，`gate` 靠它认"这份日志来自一次真实执行"；只搬日志会
    # 让搬迁后的项目在 SURVEY 门禁上被判成"没有可信来源"——内容明明都在，却因为
    # 一次搬家失去了证据链。真实项目演练时第一版就漏了这一项。
    with_sidecar: list[tuple[Path, Path, str]] = []
    for old, new, origin in collect(root):
        with_sidecar.append((old, new, origin))
        side = old.with_name(old.name + ".meta.json")
        if side.is_file():
            with_sidecar.append((side, new.with_name(new.name + ".meta.json"), origin + "+meta"))
    moves = with_sidecar

    if not moves:
        print("[OK] 没有需要搬迁的文件")
        return 0

    # 不调 ensure_layout：那会把每个可能用到的目录都建出来，包括本项目根本没有
    # 工件的层（空目录随后又要 prune，来回折腾）。搬迁只在真正落地时建父目录。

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
        removed, kept = prune_empty(root / paths.TRUSTEE_DIR)
        for d in removed:
            print(f"[CLEAN] 空目录已移除: {d.relative_to(root)}")
        if kept:
            print(f"[NOTE] {len(kept)} 个空目录删不掉（内容已搬空，可手动删除）：")
            for d in kept:
                print(f"  - {d.relative_to(root)}")
    print(f"合计搬迁 {done} 项，跳过 {skipped} 项"
          + ("（dry-run，未改动任何文件）" if args.dry_run else ""))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())

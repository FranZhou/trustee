#!/usr/bin/env python3
"""把存量项目的根目录工件迁到 .trustee/<阶段>/，不改写内容。

用法: python3 migrate_layout.py [--root .] [--dry-run]
只搬 STAGE_OF 登记的文件；state.json 仍留在 .ai-workflow/（它是机器状态，不是文档）。
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import paths


def main() -> int:
    ap = argparse.ArgumentParser(description="迁移 trustee 文档到分阶段目录")
    ap.add_argument("--root", default=".")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    root = Path(args.root).expanduser().resolve()
    paths.ensure_layout(root)
    moved = []
    for name in paths.STAGE_OF:
        old = root / name
        new = paths.target(name, root)
        if old.is_file() and old != new:
            if new.exists():
                print(f"[SKIP] 新位置已存在: {new.relative_to(root)}（旧文件保留: {name}）")
                continue
            moved.append((old, new))
            if not args.dry_run:
                new.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(old), str(new))
    if not moved:
        print("[OK] 没有需要迁移的根目录工件")
        return 0
    for old, new in moved:
        print(f"{'[DRY-RUN] ' if args.dry_run else '[MOVED] '}{old.name} → {new.relative_to(root)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

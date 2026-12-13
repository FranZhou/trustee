#!/usr/bin/env python3
"""收敛判据检查：判定 loop 是否真的收敛到正确，而非收敛到自洽。

检查三件事：
1. 三视角理解有无未消解的分叉点
2. 每次回写是否四要素齐全（L0 只读，回写只到 L1/L2）
3. loop 是否有信息增量，是否连续空转

不再检查「金丝雀召回率」与「A/B/C 三类审查齐全」：
  前者要求注入已知缺陷再统计召回，但注入者、审查者、统计者是同一个上下文，
  它自证；后者与 `review.md` + `backcheck.md` 职责重复——审查有没有发现、发现
  有没有被处置，`check_review.py` 判得更死（每条必须落到 file:line）。一份产物
  一个职责，比同一件事在四份文件里各写一遍可靠。

成功静默、失败才输出，避免把日志塞进上下文。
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

import argparse
import re
import sys
from pathlib import Path

PLACEHOLDERS = {"", "-", "—", "tbd", "n/a", "待定", "无记录"}


def parse_sections(text):
    """按 '## ' 切分 markdown 段落。"""
    sections, current, buf = {}, None, []
    for line in text.splitlines():
        if line.startswith("## "):
            if current is not None:
                sections[current] = buf
            current, buf = line[3:].strip(), []
        elif current is not None:
            buf.append(line)
    if current is not None:
        sections[current] = buf
    return sections


def find_section(sections, prefix):
    for key, lines in sections.items():
        if key.startswith(prefix):
            return lines
    return []


def parse_table(lines):
    """解析段落内第一张 markdown 表格，返回 dict 列表。"""
    rows, header, in_table = [], None, False
    for line in lines:
        stripped = line.strip()
        if not stripped.startswith("|"):
            if in_table:
                break
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if not in_table:
            header, in_table = cells, True
            continue
        if all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
            continue
        rows.append(dict(zip(header, cells)))
    return rows


def is_blank(value):
    return (value or "").strip().lower() in PLACEHOLDERS or (value or "").strip().startswith("{")


def is_yes(value):
    return (value or "").strip().lower() in {"yes", "y", "是", "true", "1"}


def is_no(value):
    return (value or "").strip().lower() in {"no", "n", "否", "false", "0"}


def check(text):
    errors = []
    sections = parse_sections(text)

    # 1. 理解分叉
    perspective_rows = parse_table(find_section(sections, "理解视角比对"))
    if not perspective_rows:
        errors.append("理解视角比对：无条目，三视角交叉比对未执行")
    for row in perspective_rows:
        if (row.get("一致") or "").strip().lower() in {"no", "n", "否"}:
            if is_blank(row.get("消解依据")):
                errors.append(f"分叉未消解：{row.get('ID', '?')}（一致=no 但无消解依据）")

    # 2. 回写四要素
    writeback_rows = parse_table(find_section(sections, "回写记录"))
    for row in writeback_rows:
        change_id = row.get("变更 ID") or row.get("变更ID") or "?"
        reason = row.get("原因")
        impact = next((v for k, v in row.items() if k.startswith("影响面")), None)
        if is_blank(reason):
            errors.append(f"回写 {change_id}：缺少原因")
        if is_blank(impact):
            errors.append(f"回写 {change_id}：缺少影响面（哪些 RS / AC / EV 需重验）")

    # 3. 信息增量 / 空转检测
    loop_rows = parse_table(find_section(sections, "Loop 轮次"))
    if not loop_rows:
        errors.append("Loop 轮次：无记录，无法判断是否空转")
    else:
        flags = [(row.get("有信息增量") or "").strip().lower() for row in loop_rows]
        if not any(is_yes(flag) for flag in flags):
            errors.append("全程无信息增量：loop 在自证，未真正收敛")
        if len(flags) >= 2 and all(is_no(flag) for flag in flags[-2:]):
            errors.append("连续 2 轮无信息增量：判定为自洽空转，强制换视角重审或升级")

    return errors


def main():
    parser = argparse.ArgumentParser(description="检查 AI 开发 loop 是否真的收敛")
    parser.add_argument("convergence", help="convergence.md 路径")
    args = parser.parse_args()

    path = Path(args.convergence)
    if not path.exists():
        print(f"文件不存在：{path}")
        sys.exit(2)

    errors = check(path.read_text(encoding="utf-8"))
    if errors:
        print("CONVERGENCE 未通过：")
        for error in errors:
            print(f"  - {error}")
        sys.exit(1)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""收敛判据检查：判定 loop 是否真的收敛到正确，而非收敛到自洽。

检查五件事：
1. 三视角理解有无未消解的分叉点
2. 金丝雀缺陷召回率是否达到阈值（review 可信度元验证）
3. A/B/C 三类审查是否齐全且无未清 P0/P1
4. 每次回写是否四要素齐全（L0 只读，回写只到 L1/L2）
5. loop 是否有信息增量，是否连续空转

成功静默、失败才输出，避免把日志塞进上下文。
"""

from __future__ import annotations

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


def check(text, min_recall):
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

    # 2. 金丝雀召回率（review 可信度元验证）
    canary_rows = parse_table(find_section(sections, "金丝雀缺陷召回"))
    if not canary_rows:
        errors.append("金丝雀缺陷召回：无记录，review 可信度未经验证")
    else:
        last = canary_rows[-1]
        try:
            injected = int(last.get("注入数", "0"))
            detected = int(last.get("检出数", "0"))
            if injected <= 0:
                errors.append("金丝雀注入数 = 0，无法验证 review 可信度")
            elif detected / injected < min_recall:
                errors.append(
                    f"金丝雀召回率 {detected}/{injected} < {min_recall:.0%}，本轮 review 不可信，禁止作为收敛依据"
                )
        except ValueError:
            errors.append("金丝雀缺陷召回：注入数/检出数不是整数")

    # 3. 三类对抗式审查
    review_rows = parse_table(find_section(sections, "三类审查结论"))
    found_types = [row.get("类型", "") for row in review_rows]
    for required in ("A-一致性", "B-回溯", "C-遗漏"):
        if not any(required in name for name in found_types):
            errors.append(f"审查类型缺失：{required}（三类缺一不可）")
    for row in review_rows:
        try:
            count = int(row.get("P0/P1 数", "0"))
            if count > 0:
                errors.append(f"{row.get('类型', '?')}：{count} 个 P0/P1 未清")
        except ValueError:
            errors.append(f"{row.get('类型', '?')}：P0/P1 数不是整数")

    # 4. 回写四要素
    writeback_rows = parse_table(find_section(sections, "回写记录"))
    for row in writeback_rows:
        change_id = row.get("变更 ID") or row.get("变更ID") or "?"
        reason = row.get("原因")
        impact = next((v for k, v in row.items() if k.startswith("影响面")), None)
        if is_blank(reason):
            errors.append(f"回写 {change_id}：缺少原因")
        if is_blank(impact):
            errors.append(f"回写 {change_id}：缺少影响面（哪些 U/E 需重验）")

    # 5. 信息增量 / 空转检测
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
    parser.add_argument(
        "--min-recall", type=float, default=2 / 3,
        help="金丝雀最低召回率，默认 0.667",
    )
    args = parser.parse_args()

    path = Path(args.convergence)
    if not path.exists():
        print(f"文件不存在：{path}")
        sys.exit(2)

    errors = check(path.read_text(encoding="utf-8"), args.min_recall)
    if errors:
        print("CONVERGENCE 未通过：")
        for error in errors:
            print(f"  - {error}")
        sys.exit(1)


if __name__ == "__main__":
    main()

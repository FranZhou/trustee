#!/usr/bin/env python3
"""收敛判据检查：判定 loop 是否真的收敛到正确，而非收敛到自洽。

检查三件事：
1. 三视角理解有无未消解的分叉点
2. 每次回写是否四要素齐全（L0 只读，回写只到 L1/L2）
3. loop 是否有信息增量，是否连续无信息增量

「有信息增量」不采信它自己的 yes/no：模板给了五项计数（新增 GWT / 改设计 /
新发现 P0P1 / 消解分叉 / 新增 auto 证据），结论必须与计数一致。同理，三视角
必须是三句不同的话——同一句话写三遍不是「三人想到一起」，是比对没发生。
签字的勾也要真勾上。

不再检查「金丝雀召回率」与「A/B/C 三类审查齐全」：
  前者要求注入已知缺陷再统计召回，但注入者、审查者、统计者是同一个上下文，
  它由作者自我证明；后者与 `review.md` + `backcheck.md` 职责重复——审查有没有发现、发现
  有没有被处置，`check_review.py` 判得更死（每条必须落到 file:line）。一份产物
  一个职责，比同一件事在四份文件里各写一遍可靠。

成功静默、失败才输出，避免把日志塞进上下文。
"""


from __future__ import annotations

import sys
from pathlib import Path

# 脚本按阶段分桶，但仍按裸名互相 import（check_backcheck 用 check_spec 的解析器、
# 探针用 runtests 的契约读取）。把 scripts/ 与其下各阶段桶一起放进 sys.path，
# 于是"谁在哪一层"只影响阅读，不影响 import。
_SCRIPTS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_SCRIPTS / d) if d else str(_SCRIPTS)
                for d in ("", "CHARTER", "SPEC", "SURVEY", "DESIGN", "VERIFY",
                          "crosscut", "control", "dev", "meta")]

import argparse
import re
import sys
from pathlib import Path

import lexicon

PLACEHOLDERS = {"", "-", "—", "tbd", "n/a", "待定", "无记录", "…", "..."}

# ── 「有信息增量」是结论，五个计数是它的证据 ─────────────────────────────
# 模板一直写着「一轮有信息增量 = 新增/改 GWT、改设计、发现新 P0/P1、消解分叉、
# 新增 auto 证据，至少一项」，五个可数的格子就在表里。而旧脚本只读最后那个 yes/no：
# 「五项全 0 + 有信息增量=yes」一路放行——于是无进展被记成了收敛，而
# 「连续 2 轮 no」这条判据永远触发不了，因为它要等的那两个 no 不会有人写。
# 这里让结论与计数对账，两个方向都判：写反了、以及干脆没填，都拦得住。
LOOP_COUNT_COLS = ("新增GWT", "改设计", "新发现P0P1", "消解分叉", "新增auto证据")
LOOP_FLAG_COL = "有信息增量"

# ── 三视角必须是三句话 ────────────────────────────────────────────────
# 三份理解由三个互不可见的上下文各自生成。三列写成同一句话，说明比对没有真的
# 发生——是「一个人写了三遍」，不是「三人都想到了」。而「一致=yes」本身分辨不了
# 这两种情形：它由写的人自己填。判两件机器能判的事：三列都有内容，且互不相同。
PERSPECTIVE_COLS = ("A 功能视角", "B 场景视角", "C 约束反例视角")

# 比对前先抹掉空白与标点：三个视角的措辞必然不同，差别只在实词上。
NORM_DROP_RE = re.compile(r"[\s\u3000-\u303f\uff00-\uffef!-/:-@\[-`{-~]")
COUNT_RE = re.compile(r"^\d+$")


def norm_text(value: str) -> str:
    return NORM_DROP_RE.sub("", value or "").lower()


def col_key(row: dict, needle: str) -> str | None:
    """表头定位：忽略空格、认前缀。手填的表现在常写成「新增 auto 证据」「A 功能视角（…）」。

    精确匹配的代价不是"更严格"，是"报出来的错跟真实原因无关"——列明明在，
    判据说它缺，人会去补一列重复的。
    """
    want = re.sub(r"\s+", "", needle)
    for key in row:
        got = re.sub(r"\s+", "", key)
        if got == want or got.startswith(want):
            return key
    return None


def parse_count(value: str) -> int | None:
    s = (value or "").strip().strip("`* ")
    return int(s) if COUNT_RE.match(s) else None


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


def check_perspective_merge(text: str | None) -> list[str]:
    """三视角理解比对（perspective-merge.md）：分叉必须逐条消解。"""
    errors: list[str] = []
    sections = parse_sections(text or "")
    perspective_rows = parse_table(find_section(sections, "理解视角比对"))
    if not perspective_rows:
        errors.append("理解视角比对：无条目，三视角交叉比对未执行")
    for row in perspective_rows:
        label = (row.get("ID") or "").strip() or "?"
        cols = [col_key(row, c) for c in PERSPECTIVE_COLS]
        if not all(cols):
            errors.append(f"{label} 的视角列不全 — 应为 | ID | A 功能视角 | B 场景视角 | "
                          "C 约束反例视角 | 一致 | 消解依据 |")
            continue
        values = [(row.get(c) or "").strip() for c in cols]
        blank = [c for c, v in zip(cols, values) if is_blank(v)]
        if blank:
            errors.append(f"{label} 的 {'、'.join(blank)} 是空的 — 三个视角各写一句；"
                          "空着的那一列等于那个视角没做，而「一致=yes」会替它作保")
        elif len({norm_text(v) for v in values}) == 1:
            errors.append(f"{label} 的三个视角逐字相同 — 三份理解由三个互不可见的上下文"
                          "各自生成，写成同一句话说明比对没有真的发生"
                          "（是「一个人写了三遍」，不是三人都想到了）")
        verdict = (row.get("一致") or "").strip()
        if not (is_yes(verdict) or is_no(verdict)):
            errors.append(f"{label} 的「一致」要写 yes 或 no"
                          f"（现在写的是「{verdict[:8] or '空'}」）— 写成「基本一致」"
                          "这类词，分叉就没有判据了")
        elif is_no(verdict) and is_blank(row.get("消解依据")):
            errors.append(f"分叉未消解：{label}（一致=no 但无消解依据）")
    return errors


def check(text):
    errors = []
    level, detail = lexicon.parse_independence(text)
    if level in ("missing", "invalid"):
        errors.append(detail)
    sections = parse_sections(text)

    # （理解视角比对已随 3.0 拆到 SPEC 的 perspective-merge.md，由 check_perspective_merge 核）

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

    # 3. 信息增量 / 无进展轮次检测：结论必须与五项计数对账
    loop_rows = parse_table(find_section(sections, "Loop 轮次"))
    if not loop_rows:
        errors.append("Loop 轮次：无记录，无法判断是否无信息增量")
    else:
        flags = []
        for row in loop_rows:
            rnd = (row.get("轮次") or "").strip() or "?"
            counts = None
            keys = {c: col_key(row, c) for c in LOOP_COUNT_COLS}
            missing = [c for c, k in keys.items() if not k]
            if missing:
                errors.append(f"第 {rnd} 轮缺计数列 {'、'.join(missing)} — 这五列是"
                              "「有信息增量」的证据，删掉之后结论就没法对账了")
            else:
                got: dict[str, int] = {}
                for col in LOOP_COUNT_COLS:
                    cell = (row.get(keys[col]) or "").strip()
                    n = parse_count(cell)
                    if n is None:
                        errors.append(f"第 {rnd} 轮的「{col}」不是数字"
                                      f"（写的是「{cell[:8]}」）— "
                                      "这一列记的是这轮发生了几次，不是「有/无」")
                    else:
                        got[col] = n
                if len(got) == len(LOOP_COUNT_COLS):
                    counts = got

            flag_key = col_key(row, LOOP_FLAG_COL)
            if not flag_key:
                errors.append(f"第 {rnd} 轮没有「{LOOP_FLAG_COL}」列 — 信息增量检测读的就是这一列，"
                              "缺了它「连续 2 轮 no」无从判断")
                continue
            flag = (row.get(flag_key) or "").strip()
            if not (is_yes(flag) or is_no(flag)):
                errors.append(f"第 {rnd} 轮的「{LOOP_FLAG_COL}」要写 yes 或 no"
                              f"（现在写的是「{flag[:8] or '空'}」）")
                continue
            flags.append(flag)
            if counts is None:
                continue
            total = sum(counts.values())
            if is_yes(flag) and total == 0:
                errors.append(
                    f"第 {rnd} 轮写了有信息增量=yes，但五项计数全是 0 — 模板里「有信息增量」"
                    "的定义就是这五项至少一项 > 0；全 0 的一轮没有信息增量，记成 yes 之后"
                    "「连续 2 轮 no」这条判据再也触发不了")
            if is_no(flag) and total > 0:
                errors.append(f"第 {rnd} 轮写了 no，但五项计数合计 {total} — 这一轮明明有产出，"
                              "写成 no 会把有效轮次算成无进展轮次")
        if not any(is_yes(flag) for flag in flags):
            errors.append("全程无信息增量：loop 未产生新信息，未真正收敛")
        if len(flags) >= 2 and all(is_no(flag) for flag in flags[-2:]):
            errors.append("连续 2 轮无信息增量：判定为无信息增量的循环，须更换视角重审或升级")

    # 4. 签字：三侧都表过态，才叫「收敛签字」
    sign = find_section(sections, "收敛签字")
    if not sign:
        errors.append("缺「## 收敛签字」小节 — 代码侧 / 理解侧 / loop 侧各自的结论要有一处落点")
    else:
        unchecked = [ln.strip() for ln in sign if re.match(r"^\s*-\s*\[ \]", ln)]
        if unchecked:
            errors.append(f"「收敛签字」还有 {len(unchecked)} 项没勾 "
                          f"（{unchecked[0][:24]} …）— 勾选是「我确认过这一侧」的表态，"
                          "没勾就在跑收敛裁定，等于把结论写在了没读过的证据上")
        elif not any(re.search(r"\[[xX]\]", ln) for ln in sign):
            errors.append("「收敛签字」一项都没勾 — 至少要有「代码侧 / 理解侧 / loop 侧」三行表态")

    return errors


def main():
    parser = argparse.ArgumentParser(description="检查 AI 开发 loop 是否真的收敛")
    parser.add_argument("convergence", help="convergence.md 路径（或 perspective-merge.md）")
    parser.add_argument("--part", choices=["full", "merge"], default="full",
                        help="full 核 convergence.md 全文；merge 只核 perspective-merge.md 的比对表")
    args = parser.parse_args()

    path = Path(args.convergence)
    if not path.exists():
        print(f"文件不存在：{path}")
        sys.exit(2)

    text = path.read_text(encoding="utf-8")
    if args.part == "merge":
        errors = check_perspective_merge(text)
        if errors:
            print("PERSPECTIVE-MERGE 未通过：")
            for error in errors:
                print(f"  - {error}")
            sys.exit(1)
        return
    level, detail = lexicon.parse_independence(text)
    if level == "degraded":
        print(f"[CONVERGENCE] {path} — 提醒（不阻塞）：{lexicon.independence_warning(detail)}")
    errors = check(text)
    if errors:
        print("CONVERGENCE 未通过：")
        for error in errors:
            print(f"  - {error}")
        sys.exit(1)


if __name__ == "__main__":
    main()

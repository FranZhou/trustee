#!/usr/bin/env python3
"""检查 L2 实施设计与 L3 验收契约 的可执行性。

用法:
  python3 check_units.py workorders.md [traceability.md]
  python3 check_units.py gwt.md [traceability.md]

设计目标: 把"人工 review 规格拆得对不对、细节够不够"自动化。
  - 设计单元（DS-xx）：结构/组织信息——parent、规模、依赖、改动边界、验收指针。
  - 验收契约（AC-xxa/b/c + REG-xx Regression Invariant）：验证信息——Given/When/Then、类型、parent、失败样例。
  - 传 traceability.md 时核每个 DS/AC 都出现在追溯矩阵里（完成度反推不漏算）；
    关系标记（解释/补充/新增）与「新增」的回写来源在单元块内判（链接 L1→L2 由
    rollup_coverage 从 workorders.md 派生，不再要求单独手写一份链接表）。
  - 依赖（横向追溯）：引用的 DS 必须存在，且依赖图无环。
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

import re
import sys
from pathlib import Path

import lexicon  # noqa: E402

BOUNDARY_WORDS = ["边界", "异常", "失败", "超时", "重复", "并发", "空", "权限", "重试", "回滚",
                  "boundary", "error", "failure", "timeout", "duplicate", "concurrent",
                  "empty", "permission", "retry", "rollback"]
SCALE_LIMIT = 200
BLANK = {"", "-", "—", "无", "N/A", "tbd"}
# 设计意见必须钉到具体符号：接受标识符（可带点号/井号成员、括号），拒绝「整体」这类泛称。
SYMBOL_NAME_RE = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_]*(?:[.#][A-Za-z_][A-Za-z0-9_]*)*(?:\([^()\n]{0,40}\))?$")

# 规模超限只警告：它是"该拆单"的建议，不是"不能跑"的事实。
# 与 check_spec 的上限同一口径——上限判质量，下限判完整性；只有后者会把人叫来。
WARNINGS: list[str] = []


def warn(msg: str) -> None:
    WARNINGS.append(msg)

# 「新增符号」表：这一版新增了哪些类型/协议/文件，各自几个调用方。
#
# 门禁判不了"这层该不该存在"——那是判断，不是格式。但它能逼这句话的原料写出来：
# **一个调用方的抽象，一旦把"调用方数=1"写进表里就看得见**。真实项目里四层被逐轮删掉
# （Reporter、Resolver、pageKey、pageIdentity），每一层在门禁眼里都是"与设计一致"的，
# 因为它从来没被要求回答"没有它，不做的代价"。
#
# 顺序也重要：这张表在 DESIGN 出口填。等到 IMPLEMENT 之后再发现多余，删一层要动测试、
# 文档、证据——那时"要不要删"已经不是一个设计问题，而是一笔沉没成本。
SYMBOL_SECTION = ("新增符号", "对外形态", "new symbols", "new symbol", "public shape")
SYMBOL_SHAPES = ("class", "struct", "enum", "protocol", "actor",
                 "extension", "func", "file", "type")
SYMBOL_COLS = ("符号", "形态", "文件", "可见性", "调用方", "不做的代价")
# 「不做的代价」的假答案：说的是"以后也许有用"，不是"现在具体影响"。
# 抽层时的标准借口就这几种，命中就要求换成具体场景。
VAGUE_PAIN = ("扩展性", "可扩展", "复用", "解耦", "统一", "规范", "以后", "将来",
              "后续", "可能", "方便", "预留", "架构", "分层", "职责单一", "扩展点",
              "extensibility", "scalable", "reusable", "reuse", "decoupling",
              "decouple", "unify", "standardize", "future", "later", "possibly",
              "convenient", "reserved", "architecture", "layering",
              "separation of concerns", "extension point")
def find_cycles(graph: dict[str, list[str]]) -> list[list[str]]:
    """返回依赖图中的环（DFS 三色标记）。"""
    WHITE, GRAY, BLACK = 0, 1, 2
    color = {node: WHITE for node in graph}
    stack: list[str] = []
    cycles: list[list[str]] = []

    def dfs(node: str) -> None:
        color[node] = GRAY
        stack.append(node)
        for nxt in graph.get(node, []):
            if nxt not in color:
                continue
            if color[nxt] == GRAY:
                cycles.append(stack[stack.index(nxt):] + [nxt])
            elif color[nxt] == WHITE:
                dfs(nxt)
        stack.pop()
        color[node] = BLACK

    for node in list(graph):
        if color[node] == WHITE:
            dfs(node)
    return cycles


def parse_units(text: str, pattern: str) -> list[tuple[str, str]]:
    parts = re.split(pattern, text, flags=re.M)
    return [(parts[i], parts[i + 1]) for i in range(1, len(parts), 2)]


FENCE_RE = re.compile(r"```.*?```", re.S)
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
PLACEHOLDER_RE = re.compile(r"\{[^{}\n]{1,60}\}")


def check_placeholders(text: str, problems: list[str]) -> int:
    """骨架整份照抄要能被拒：占位符还在，说明这份文档没被真正写过。

    模板首行承诺「占位符未填时门禁会失败」。没有这条检查，这句承诺是空的：
    模板每一节都在、每个字段都有值（值是 `{...}`），于是原样提交能一路通过 DESIGN 与
    IMPLEMENT——设计可以空手上桌，且门禁看起来在工作。代码块与行内代码先剥掉，
    那里出现的花括号是示例，不是没填的格子。
    """
    body = INLINE_CODE_RE.sub("", FENCE_RE.sub("", text))
    left = PLACEHOLDER_RE.findall(body)
    if left:
        shown = "、".join(sorted(set(left))[:3])
        problems.append(f"还有 {len(left)} 处占位符没填（如 {shown}）— 这份还是骨架，"
                        "不是设计")
    return len(left)


def subsection(body: str, aliases: tuple[str, ...]) -> str | None:
    """取单元体里某个 `### ` 小节（含标题行）。找不到返回 None。"""
    for part in re.split(r"(?m)^###\s+", body)[1:]:
        head = part.splitlines()[0] if part.strip() else ""
        low = head.lower()
        if any(a.lower() in low for a in aliases):
            return part
    return None


def md_rows(sec: str) -> list[list[str]]:
    """把一小节里的表格读成行；跳过分隔行。"""
    rows = []
    for line in sec.splitlines():
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if cells and all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
            continue
        rows.append(cells)
    return rows


def cell_of(cells: list[str], idx: dict[str, int], col: str) -> str:
    """按表头索引取一格。缺格时返回空串，让调用方按"没写"报，而不是抛异常。"""
    i = idx[col]
    return cells[i] if i < len(cells) else ""


def check_symbols(uid: str, body: str, problems: list[str]) -> None:
    """设计单元必须表态：新增了哪些对外符号、各自几个调用方、不做的代价。"""
    sec = subsection(body, SYMBOL_SECTION)
    if sec is None:
        problems.append(
            f"{uid} 没有『新增符号』表 — 这一版新增了哪些类型/协议/文件、各自几个调用方，"
            "不写出来就只能等写完代码再一层层删。没有新增就写"
            "「- 无新增符号：<复用了哪个现有类型、为什么够用>」")
        return
    m = re.search(r"无新增符号[：:]\s*(.+)", sec)
    if m:
        if len(m.group(1).strip()) < 6:
            problems.append(f"{uid} 写了「无新增符号」但没给理由 — 复用了哪个类型？为什么够用？")
        return
    rows = md_rows(sec)
    if len(rows) < 2:
        problems.append(f"{uid} 『新增符号』表只有表头没有行 — 要么列符号，"
                        "要么写「- 无新增符号：<理由>」，二选一")
        return
    header = rows[0]
    missing = [c for c in SYMBOL_COLS if not any(c in h for h in header)]
    if missing:
        problems.append(f"{uid} 『新增符号』表缺列 {', '.join(missing)} — 六列缺一列，"
                        "「调用方数」与「不做的代价」正是这张表存在的理由")
        return
    idx = {c: next(i for i, h in enumerate(header) if c in h) for c in SYMBOL_COLS}
    for cells in rows[1:]:
        sym = cell_of(cells, idx, "符号").strip().strip("`").strip()
        shape = cell_of(cells, idx, "形态").strip().strip("`")
        where = cell_of(cells, idx, "文件").strip().strip("`")
        vis = cell_of(cells, idx, "可见性").strip().strip("`")
        n_raw = cell_of(cells, idx, "调用方").strip().strip("`")
        pain = cell_of(cells, idx, "不做的代价").strip()
        if sym in BLANK:
            problems.append(f"{uid} 『新增符号』有一行没写符号名 — 空行不算表态，删掉它")
            continue
        if not any(s in shape.lower() for s in SYMBOL_SHAPES):
            problems.append(f"{sym} 的形态『{shape or '空'}』不明确 — 写 class/protocol/struct/"
                            "enum/func/file 之一；形态不清的『抽象』最后都变成一层转发")
        if not re.search(r"[./]", where):
            problems.append(f"{sym} 的文件『{where or '空'}』不像路径 — 至少写到 "
                            "`Sources/X.swift`，否则没人知道它落在哪")
        if vis in BLANK:
            problems.append(f"{sym} 没写可见性 — public 与 internal 是两种承诺，写清楚")
        if not re.fullmatch(r"\d+", n_raw):
            problems.append(f"{sym} 的调用方数『{n_raw or '空'}』不是数字 — "
                            "这一格是整张表的关键：1 就该想想它是否值得存在")
        if len(pain) < 8:
            problems.append(f"{sym} 的「不做的代价」太短（{pain or '空'}）— "
                            "回答『哪条需求/哪个调用点会因为少这一层变复杂』，而不是『重要』")
        elif not lexicon.has_anchor(pain):
            problems.append(
                f"{sym} 的「不做的代价」没给出可核对锚点（{pain[:24]}）— "
                "换成具体场景：哪个调用方 / 哪条需求（RS-xx）/ 哪个文件:行号会因为"
                "少这一层变复杂；写不出锚点的理由只是『以后也许有用』，答不上就先别建")


# 「既有符号」表：这一片要动哪些**已经存在**的类型/函数/协议。
#
# 1.5.0 的「新增符号」只看得见"多出来的一层"，看不见"被改坏的那一层"，而真实返工
# 多数发生在后者：签名一改调用方全错，职责一改旧测试还在按老语义断言。这里不加
# 判断题（命名好不好，门禁判不了），只逼出判断的原料：**动的是谁、几个调用方、
# 为什么非动不可**。调用方数一写出来，"顺带重命名一下"就自己显出成本。
EXIST_SECTION = ("既有符号", "改动的既有", "existing symbols", "modified symbols")
ACTION_KINDS = ("改签名", "改职责", "改命名", "改语义", "合并", "拆分",
                "移动", "删除", "降级",
                "signature change", "change signature", "change responsibility",
                "rename", "change name", "change semantics", "merge", "split",
                "move", "delete", "remove", "downgrade")
EXIST_COLS = ("符号", "动作", "文件", "调用方", "为什么改")

# 「设计意见」表：落不到行的意见（命名、职责、过度封装）唯一合法的住处。
#
# 为什么要限流：这是全流程唯一一处门禁只能验"填了没"、验不了"对不对"的地方。
# 不设上限，它必然长成免责声明——七条"建议关注"配七个"已记录"，看上去很负责。
# 所以三条上限、必须钉到具体符号、处置只有"已改"与"不改+理由"两种：**意见要么
# 变成 diff，要么变成一句能被下一个人否掉的话**，不允许停在"记录了"。
OPINION_SECTION = ("设计意见", "落不到行", "design opinions", "design comments")
OPINION_COLS = ("意见", "符号", "处置", "owner")
OPINION_LIMIT = 3
# 不是符号的说法：钉在它们上面的意见等于没钉，因为它没有可以改的东西。
NOT_A_SYMBOL = ("整体", "全局", "全部", "所有", "代码风格", "架构", "本文件",
                "overall", "global", "everything", "code style", "architecture", "this file")

# 「片内结构」：文件内部怎么组织，以及**同一件事归谁做**。
#
# 四行都是与领域无关的设计判据：所有权唯一、职责边界、错误契约、依赖方向。
# 它们补的是「新增符号 / 既有符号」两张表看不见的那一半——表说得清"多了哪些
# 符号、放在哪个文件、谁调用"，说不清"这个文件内部怎么组织"。缺了这一半，
# 同一件事在两层各落一份（各一个状态位、各一份缓存、各一把锁）在门禁眼里
# 完全合法：单看每处都自洽，合起来才出问题。
#
# 项目特有的架构约束不在这里承载（"本项目只允许某一层持有队列"这类），那是
# `constraints.md` 的事：它是这个项目的约定，不是方法的判据。所以这里不判
# "设计得好不好"（判不了），只逼出四件能让下一个人当场否掉的事：归属与触达、
# 不在这一层做、函数与错误、依赖方向。
INNER_SECTION = ("片内结构", "结构约束", "片内约定", "internal structure", "internal design")
INNER_KEYS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("归属与触达", ("归属与触达", "归属与调用", "归属", "owner", "ownership", "belongs to")),
    ("不在这一层做", ("不在这一层做", "不在本层做", "不在这里做", "不做的事",
                     "not in this layer", "not done here", "out of scope")),
    ("函数与错误", ("函数与错误", "函数拆分与错误", "函数拆分", "错误处理",
                   "functions and errors", "function split", "error handling")),
    ("依赖方向", ("依赖方向", "调用方向", "谁调谁",
                 "dependency direction", "call direction", "who calls whom")),
)
# 「片内结构」里最贵的空话：它们让一段话看起来像结论，实际什么都没定。
INNER_VAGUE = ("按需", "视情况", "酌情", "合理", "适当", "灵活", "看情况",
               "根据需要", "具体问题具体分析",
               "as needed", "as appropriate", "when needed", "when appropriate",
               "reasonable", "appropriate", "flexible", "case by case",
               "depending on", "it depends")
# 跨片冲突只认这几类「同一件事」：并发、缓存、可变状态、事务、呈现、重试。
# 不把任意名词都算进去——那会把「两个 DS 都在改同一个类型」这种正常情形
# 也判成冲突；冲突的前提是**同一类资源**被两处各自声称唯一持有。
# 一个关注点有多种说法（队列 / 串行 / 并发是同一件事），归到同一个族再比，
# 否则同一处冲突会因为换了词而被报两遍，读的人以为有两件事。
OWNER_CONCERNS: tuple[tuple[str, str], ...] = (
    ("并发控制", "队列 串行 并发 线程 锁 Semaphore 信号量"),
    ("状态与缓存", "状态 缓存"),
    ("事务", "事务"),
    ("呈现", "弹窗 呈现 模态 路由"),
    ("重试与定时", "重试 定时 超时"),
)


def check_existing(uid: str, body: str, problems: list[str]) -> None:
    """设计单元必须表态：动了哪些既有符号、各自几个调用方、为什么非动不可。"""
    sec = subsection(body, EXIST_SECTION)
    if sec is None:
        problems.append(
            f"{uid} 没有『既有符号』表 — 这一片要改哪些已存在的类型/函数、动几个调用方、"
            "为什么非改不可。只写新增不看修改，被改坏的那些永远不在分母里。"
            "只新增时写一行：「- 无既有符号改动：<这一片只新增 X，不动既有结构>」")
        return
    m = re.search(r"无既有符号改动[：:]\s*(.+)", sec)
    if m:
        if len(m.group(1).strip()) < 8:
            problems.append(f"{uid} 写了「无既有符号改动」但没给理由 — "
                            "是这一片确实只新增，还是根本没查调用方？")
        return
    rows = md_rows(sec)
    if len(rows) < 2:
        problems.append(f"{uid} 『既有符号』表只有表头没有行 — 要么列符号，"
                        "要么写「- 无既有符号改动：<理由>」，二选一")
        return
    header = rows[0]
    missing = [c for c in EXIST_COLS if not any(c in h for h in header)]
    if missing:
        problems.append(f"{uid} 『既有符号』表缺列 {', '.join(missing)} — 五列缺一列，"
                        "「调用方数」与「为什么改」正是它和新增表分开的理由")
        return
    idx = {c: next(i for i, h in enumerate(header) if c in h) for c in EXIST_COLS}
    for cells in rows[1:]:
        sym = cell_of(cells, idx, "符号").strip().strip("`").strip()
        act = cell_of(cells, idx, "动作").strip()
        where = cell_of(cells, idx, "文件").strip().strip("`")
        n_raw = cell_of(cells, idx, "调用方").strip().strip("`")
        why = cell_of(cells, idx, "为什么改").strip()
        if sym in BLANK:
            problems.append(f"{uid} 『既有符号』有一行没写符号名 — 空行不算表态，删掉它")
            continue
        if not lexicon.any_term(act, ACTION_KINDS):
            problems.append(f"{sym} 的动作『{act or '空'}』不在枚举里 — 写 "
                            "改签名/改职责/改命名/改语义/合并/拆分/移动/删除/降级 之一；"
                            "动作不清的改动，回归范围就无从确定")
        if not re.search(r"[./]", where):
            problems.append(f"{sym} 的文件『{where or '空'}』不像路径 — 至少写到 "
                            "`Sources/X.swift`，否则无法与 IMPLEMENT 的改动清单对账")
        if not re.fullmatch(r"\d+", n_raw):
            problems.append(f"{sym} 的调用方数『{n_raw or '空'}』不是数字 — "
                            "这一格决定这次改动是局部还是面状：答不出就是没查")
        if len(why) < 10:
            problems.append(f"{sym} 的「为什么改」太短（{why or '空'}）— "
                            "回答『不改会怎样』，而不是『顺带优化』")
        elif not lexicon.has_anchor(why):
            problems.append(
                f"{sym} 的「为什么改」没给出可核对锚点（{why[:24]}）— "
                "换成具体后果：哪个调用方 / 哪条需求（RS-xx）/ 哪个文件:行号现在不改会坏")


def check_opinions(uid: str, body: str, problems: list[str]) -> None:
    """落不到行的设计意见：可以提，但必须钉到符号、给出处置、有 owner，且不超过三条。"""
    sec = subsection(body, OPINION_SECTION)
    if sec is None:
        return                      # 没有意见就不必写这一节，空表比没有更浪费
    if re.search(r"(?m)^\s*[-*]\s*无\s*$", sec):
        return
    rows = md_rows(sec)
    if len(rows) < 2:
        problems.append(f"{uid} 『设计意见』表只有表头没有行 — 这条意见要么写完整，"
                        "要么删掉这一节")
        return
    header = rows[0]
    missing = [c for c in OPINION_COLS if not any(c in h for h in header)]
    if missing:
        problems.append(f"{uid} 『设计意见』表缺列 {', '.join(missing)} — "
                        "没钉到符号、没有处置的意见等于没提")
        return
    idx = {c: next(i for i, h in enumerate(header) if c in h) for c in OPINION_COLS}
    if len(rows) - 1 > OPINION_LIMIT:
        warn(f"{uid} 设计意见 {len(rows) - 1} 条 > {OPINION_LIMIT} — "
             "这一节只收真的改不动的那几条；能落行的写进 diff，不要攒意见")
    for cells in rows[1:]:
        idea = cell_of(cells, idx, "意见").strip()
        sym = cell_of(cells, idx, "符号").strip().strip("`").strip()
        deal = cell_of(cells, idx, "处置").strip()
        owner = cell_of(cells, idx, "owner").strip()
        if len(idea) < 8:
            problems.append(f"{uid} 有一条设计意见没写清（{idea or '空'}）— "
                            "至少指出改哪里、改成什么")
        if sym in BLANK or not SYMBOL_NAME_RE.match(sym):
            problems.append(f"{uid} 的设计意见钉在『{sym or '空'}』上 — "
                            "必须落到具体符号名（类/函数/类型标识符，可用反引号包裹）："
                            "钉在「整体」「代码风格」这类说法上没有可改的东西，"
                            "下一个读到它的人只能照旧")
        if "已改" not in deal and "不改" not in deal:
            problems.append(f"{uid} 设计意见的处置『{deal or '空'}』不是有效结论 — "
                            "只能写「已改」或「不改：<为什么现状是对的>」")
        elif "不改" in deal:
            reason = re.split(r"[：:]", deal, maxsplit=1)
            if len(reason) < 2 or len(reason[1].strip()) < 8:
                problems.append(f"{uid} 设计意见写了「不改」但没给理由 — "
                                "不改是要辩护的：现状为什么已经成立？")
        if owner in BLANK:
            problems.append(f"{uid} 设计意见没写 owner — 没有人的意见不会被读第二遍")


def check_inner_shape(uid: str, body: str, problems: list[str]) -> None:
    """文件内部的怎么组织，以及同一件事归谁做。

    这是 DESIGN 出口最后一处只能靠人补的空白：workorders 说清了"新增哪些符号、
    放哪个文件、谁调用"，但**没说这个文件内部怎么组织**，也没说**同一件事
    （并发、缓存、状态）由谁唯一持有、另一层通过什么方式触达它**。于是
    "两层各放一份同样的锁或状态"在门禁眼里完全合法——它从没被问过。

    判据只到"四条都表态、都不是空话"：归属归谁是对的，脚本判不了；但"没写"
    与"写了个不管用的话"能判，而这两样正是返工的来源。
    """
    sec = subsection(body, INNER_SECTION)
    if sec is None:
        problems.append(
            f"{uid} 没有『片内结构』— 说清了放哪个文件，没说文件内部怎么组织、"
            "并发/状态这类东西归谁。必须写四行：「归属与触达」（一件事只能有一个 "
            "owner，另一层通过什么调它）、「不在这一层做」、「函数与错误」、「依赖方向」")
        return
    for label, aliases in INNER_KEYS:
        line = ""
        for raw in sec.splitlines():
            s = raw.strip().lstrip("-*").strip()
            low = s.lower()
            if any(low.startswith(a.lower()) for a in aliases):
                line = s
                break
        if not line:
            problems.append(f"{uid} 『片内结构』缺「{label}」— "
                            "这一格空着，实现时就按自己的默认水平填，没有第二次机会")
            continue
        _, _, value = line.partition("：") if "：" in line else line.partition(":")
        value = value.strip()
        if re.fullmatch(r"\{[^{}]*\}", value):
            continue              # 没填的格子由 check_placeholders 统一报，不重复
        if len(value) < 6:
            problems.append(f"{uid} 『片内结构』的「{label}」只有 "
                            f"『{value or '空'}』— 至少说清是什么，不是只写个标题")
            continue
        if not lexicon.has_anchor(value):
            problems.append(
                f"{uid} 『{label}』只写到『{value[:24]}』，没有可核对锚点 — "
                "归属与触达必须点到具体类型名 / 调用方式（反引号标识符、文件:行号或 ID），"
                "「按需」「合理」这类写法没有落点")


def check_owner_conflicts(blocks: list[tuple[str, str]], problems: list[str]) -> None:
    """同一件事被两个设计单元各声明一个 owner。

    片内结构是**逐片**表态的，而「同一件事只能有一个持有者」是**跨片**的性质。
    两个 DS 各写「队列由我唯一持有」，逐片看都合法，合起来就是两个队列——
    正是 review 里最难发现的那类：单看每一处都不算错。
    """
    claimed: dict[str, dict[str, list[str]]] = {}
    for uid, body in blocks:
        sec = subsection(body, INNER_SECTION)
        if not sec:
            continue
        for line in sec.splitlines():
            if not re.search(r"唯一|独占", line):
                continue
            for clause in re.split(r"[，,；;。]", line):
                if not re.search(r"唯一|独占", clause):
                    continue
                idents = re.findall(r"`([A-Za-z_][\w]*)`", clause)
                if not idents:
                    continue
                owner = idents[0]
                for family, words in OWNER_CONCERNS:
                    if any(w in clause for w in words.split()):
                        claimed.setdefault(family, {}).setdefault(owner, []).append(uid)
    for concern, owners in sorted(claimed.items()):
        if len(owners) < 2:
            continue
        detail = "；".join(f"{o} ← {', '.join(sorted(set(u)))}" for o, u in owners.items())
        problems.append(
            f"『{concern}』被 {len(owners)} 个类型各自声明为唯一持有（{detail}）— "
            "片内结构逐片表态，「同一件事只能有一个 owner」却是跨片的性质："
            "定下一个持有者，另一处改成「不持有它、只经它触达」")


def declared_symbols(text: str) -> list[dict]:
    """workorders 里声明要碰的全部符号（新增 + 既有），供 IMPLEMENT 出口与 diff 对账。

    只读表，不做判断：两类表的列名不同（新增有可见性、既有有动作），但「符号 / 文件 /
    调用方」三列是共同语言，对账只需要这三样。
    """
    out: list[dict] = []
    pattern = r"^#{2,3}\s+(DS-\d+).*$"
    for uid, body in parse_units(text, pattern):
        for kind, aliases, cols in (
                ("new", SYMBOL_SECTION, ("符号", "文件", "调用方")),
                ("exist", EXIST_SECTION, ("符号", "文件", "调用方"))):
            sec = subsection(body, aliases)
            if not sec:
                continue
            if re.search(r"无(?:新增|既有)符号", sec):
                continue
            rows = md_rows(sec)
            if len(rows) < 2:
                continue
            header = rows[0]
            idx = {}
            for c in cols:
                i = next((k for k, h in enumerate(header) if c in h), None)
                if i is None:
                    break
                idx[c] = i
            if len(idx) < len(cols):
                continue
            i_shape = next((k for k, h in enumerate(header) if "形态" in h), None)
            for cells in rows[1:]:
                sym = cell_of(cells, idx, "符号").strip().strip("`").strip()
                if sym in BLANK:
                    continue
                where = cell_of(cells, idx, "文件").strip().strip("`").strip()
                raw = cell_of(cells, idx, "调用方").strip().strip("`")
                shape = (cells[i_shape].strip().strip("`").strip()
                         if i_shape is not None and i_shape < len(cells) else "")
                out.append({"uid": uid, "sym": sym, "kind": kind, "shape": shape,
                            "file": where, "callers": int(raw) if raw.isdigit() else -1})
    return out


def symbol_rows(text: str) -> list[tuple[str, str, int]]:
    """读 workorders 里的新增符号，返回 [(单元, 符号, 调用方数)]。调用方数非法记 -1。

    给 `loopctl.py gate DESIGN pass` 打汇总行用：**一次看见全部新增层与各自的调用方数**，
    比在 IMPLEMENT 之后一层层删便宜一个数量级。
    """
    out: list[tuple[str, str, int]] = []
    pattern = r"^#{2,3}\s+(DS-\d+).*$"
    for uid, body in parse_units(text, pattern):
        sec = subsection(body, SYMBOL_SECTION)
        if not sec:
            continue
        rows = md_rows(sec)
        if len(rows) < 2:
            continue
        header = rows[0]
        i_sym = next((i for i, h in enumerate(header) if "符号" in h), None)
        i_n = next((i for i, h in enumerate(header) if "调用方" in h), None)
        if i_sym is None or i_n is None:
            continue
        for cells in rows[1:]:
            sym = cells[i_sym].strip().strip("`").strip() if i_sym < len(cells) else ""
            if sym in BLANK:
                continue
            raw = cells[i_n].strip().strip("`") if i_n < len(cells) else ""
            out.append((uid, sym, int(raw) if raw.isdigit() else -1))
    return out


# ── 起始状态与验收契约的双向一致 ──────────────────────────────────
# SPEC 里想清楚的「这一趟还有哪几种合法起点」，到 L3 必须有一条 AC 真的去验它。
# 只在 SPEC 里写、L3 按 Happy Path 一条验完，等于那份 S 表写完就无人阅读——而它恰恰是
# QA 用例的前置条件。反过来，AC 引用一个 spec 里不存在的 S-xx，是凭空造前置。
# 与 CON↔RS 用同一套双向一致：不新增概念，只是换个对象。
def spec_start_states(gwt_path: Path) -> dict[str, str] | None:
    """找到本轮 spec.md 并读出 S 表；找不到返回 None（单测夹具常见）。

    「没得比」不等于「不一致」：缺 spec 时跳过，而不是报错。
    """
    cands: list[Path] = [gwt_path.parent / "spec.md"]
    try:
        import paths as _paths                     # noqa: PLC0415
        # 按**工件所属的项目根**解析，不按 cwd：gwt 在 `.trustee/DESIGN/`，
        # spec 在 `.trustee/SPEC/`，两个目录不同；而从哪个目录敲的命令是不定的。
        # 解析不到就跳过（"没得比"≠"不一致"），所以一旦基准错了，这道双向核对
        # 就静默消失——跳过设计得越温和，基准就越不能靠 cwd。
        cands.append(_paths.resolve("spec.md", _paths.root_of(gwt_path)))
    except Exception:
        pass
    for p in cands:
        if p.exists():
            try:
                import check_spec                      # noqa: PLC0415
                return check_spec.start_states(p.read_text(encoding="utf-8"))
            except Exception:
                return None
    return None


def check_start_consistency(blocks, gwt_path: Path, problems: list[str]) -> None:
    states = spec_start_states(gwt_path)
    if states is None:
        return
    refs: dict[str, list[str]] = {}
    for uid, body in blocks:
        m = re.search(r"^[-*]\s*起始状态[：:]\s*(.+)", body, re.M)
        if not m:
            continue
        for sid in re.findall(r"S-\d{2,}", m.group(1)):
            refs.setdefault(sid, []).append(uid)
    for sid in sorted(refs):
        if sid not in states:
            problems.append(
                f"{'、'.join(refs[sid])} 引用了起始状态 {sid}，但 spec 里没有这一条 — "
                "验收契约不能凭空造前置状态：补进对应 TF 的起始状态表，或改引用")
    for sid, diff in sorted(states.items()):
        if "基准" in diff:
            continue          # 基准就是 Happy Path，它本来就有 Happy Path 类型的 AC
        if sid not in refs:
            problems.append(
                f"spec 的起始状态 {sid}（{diff[:24]}）没有任何验收契约引用 — "
                "SPEC 想到了，L3 却按 Happy Path 一条验完，这条状态就没人验。"
                f"在验它的 AC 里写「- 起始状态：{sid}」")


def spec_flow_views(gwt_path: Path) -> dict | None:
    """找到本轮 spec.md 并读出 Flow Views（UJM/UF/SF）；找不到返回 None（单测夹具常见）。"""
    cands: list[Path] = [gwt_path.parent / "spec.md"]
    try:
        import paths as _paths
        cands.append(_paths.resolve("spec.md", _paths.root_of(gwt_path)))
    except Exception:
        pass
    for p in cands:
        if p.exists():
            try:
                import check_spec
                return check_spec.flow_view_model(p.read_text(encoding="utf-8"))
            except Exception:
                return None
    return None


def check_flow_view_consistency(blocks, gwt_path: Path, problems: list[str]) -> None:
    """Flow Views ↔ 验收契约双向一致：UF/SF 声明了就必须有 AC 引用，AC 也不能引不存在的。

    TF 是 Happy Path，AC 通过 DS 的 parent/对应需求回溯；UF/SF 是 SPEC 里新增的「合法路径」与
    「屏/状态节点」——写了没人验等于装饰，引用了不存在的是凭空造界面。与 S-xx 同一套双向核对。
    """
    views = spec_flow_views(gwt_path)
    if views is None:
        return
    uf_refs: dict[str, list[str]] = {}
    sf_refs: dict[str, list[str]] = {}
    for uid, body in blocks:
        for pattern, bucket in ((r"User Flow", uf_refs),
                                (r"Screen Flow", sf_refs)):
            m = re.search(rf"^[-*]\s*{pattern}[：:]\s*(.+)", body, re.M)
            if not m:
                continue
            for ref in re.findall(r"(?:UF|SF)-\d+", m.group(1)):
                bucket.setdefault(ref, []).append(uid)
    for ref, users in sorted(uf_refs.items()):
        if ref not in views["uf"]:
            problems.append(
                f"{'、'.join(users)} 引用了 User Flow {ref}，但 spec 里没有这条 — "
                "要么补进「Flow Views」的 User Flow，要么删掉引用")
    for ref, title in sorted(views["uf"].items()):
        if ref not in uf_refs:
            problems.append(
                f"spec 的 User Flow {ref}（{title[:24]}）没有任何验收契约引用 — "
                "User Flow 写了却没人验，和没定义一样。在验它的 AC 里写「- User Flow："
                f"{ref}」")
    for ref, users in sorted(sf_refs.items()):
        if ref not in views["sf"]:
            problems.append(
                f"{'、'.join(users)} 引用了 Screen Flow {ref}，但 spec 里没有这条 — "
                "要么补进「Flow Views」的 Screen Flow 表，要么删掉引用")
    for ref, name in sorted(views["sf"].items()):
        if ref not in sf_refs:
            problems.append(
                f"spec 的 Screen Flow {ref}（{name[:24]}）没有任何验收契约引用 — "
                "这个屏/状态写了却没人验，和没定义一样。在验它的 AC 里写「- Screen Flow："
                f"{ref}」")


def spec_chain(gwt_path: Path) -> dict | None:
    """读本轮 spec 的链路模型；找不到 spec 返回 None（单测夹具常见）。"""
    cands: list[Path] = [gwt_path.parent / "spec.md"]
    try:
        import paths as _paths
        cands.append(_paths.resolve("spec.md", _paths.root_of(gwt_path)))
    except Exception:
        pass
    for p in cands:
        if p.exists():
            try:
                import check_spec
                return check_spec.chain_model(p.read_text(encoding="utf-8"))
            except Exception:
                return None
    return None


def check_chain_acceptance(blocks, gwt_path: Path, problems: list[str]) -> None:
    """验收契约覆盖链路：每条被触及 Contract Edge 两侧各有 AC，每条端到端验收有 AC。

    验证侧与 RS 落在哪条链片**解耦**：一个需求（如「续费成功」）可能只挂在一个端上，
    但它要验的 Contract Edge 是跨端的——AC 写自己验哪一侧即可，不能再要求 RS 所在链片
    与验证侧一致。一侧也不能写成「双侧」：一条 AC 只对应一份证据，两侧都要验
    就写两条 AC，各自有可复现证据（否则一侧没跑也会被这一条带过去）。
    """
    chain = spec_chain(gwt_path)
    if chain is None:
        return
    slices, edges, e2es = chain.get("slices") or {}, chain.get("edges") or {}, chain.get("e2es") or {}
    if not slices:
        return
    changed = set(chain.get("changed_slices") or
                  {sid for sid, v in slices.items() if v.get("status") == "本轮改动"})
    in_scope_e2es = set(chain.get("in_scope_e2es") or [])

    def rs_slices(body: str) -> set[str]:
        out: set[str] = set()
        m = re.search(r"对应需求[：:]\s*([^\n]+)", body)
        if not m:
            return out
        for rid in re.findall(r"RS-\d+[a-z]?", m.group(1)):
            sid = (chain.get("rs_to_slice") or {}).get(rid)
            if sid:
                out.add(sid)
        return out

    ct_sides: dict[str, set[str]] = {}
    e2e_hits: set[str] = set()
    for uid, body in blocks:
        for cid in re.findall(r"^\s*[-*]\s*(?:Contract Edge|契约边)[：:]\s*(CT-\d{2,})", body, re.M):
            if cid not in edges:
                problems.append(f"{uid} 引用了不存在的 Contract Edge {cid} — spec 的 Contract Edge 表里没有它")
                continue
            side = re.search(r"^\s*[-*]\s*验证侧[：:]\s*([^\n]*)$", body, re.M)
            if not side or not side.group(1).strip():
                problems.append(f"{uid} 关联了 {cid} 但没写「- 验证侧：生产侧 / 消费侧」— "
                                "每条 AC 只验一侧；两侧都要验就写两条 AC，各自有证据")
                continue
            sv = side.group(1).strip()
            if sv not in ("生产侧", "消费侧"):
                problems.append(f"{uid} 关联了 {cid} 的「验证侧」写成「{sv}」— "
                                "只能是 生产侧 或 消费侧 单值；两侧都要验就各写一条 AC，"
                                "一条 AC 只对应一份证据")
                continue
            ct_sides.setdefault(cid, set()).add(sv)
        for eid in re.findall(r"^\s*[-*]\s*端到端[：:]\s*(E2E-\d{2,})", body, re.M):
            if eid not in e2es:
                problems.append(f"{uid} 引用了不存在的端到端验收 {eid} — spec 的端到端表里没有它")
                continue
            e2e_hits.add(eid)

    def involved_slices(einfo: dict) -> set[str]:
        out: set[str] = set()
        for ref in re.findall(r"(?:SL|CT)-\d{2,}", einfo.get("refs") or ""):
            if ref in slices:
                out.add(ref)
            elif ref in edges:
                out.add(edges[ref].get("producer") or "")
                out.add(edges[ref].get("consumer") or "")
        out.discard("")
        return out

    touched_cts = set(chain.get("touched_cts") or [
        cid for cid, info in edges.items()
        if {info.get("producer"), info.get("consumer")} & changed])
    for cid in sorted(touched_cts):
        if cid not in edges:
            continue
        got = ct_sides.get(cid, set())
        if "生产侧" not in got:
            problems.append(f"Contract Edge {cid} 被本轮改动触及，但验收契约里没有生产侧验证 — "
                            "在 AC 里写「- Contract Edge：%s」「- 验证侧：生产侧」" % cid)
        if "消费侧" not in got:
            problems.append(f"Contract Edge {cid} 被本轮改动触及，但验收契约里没有消费侧验证 — "
                            "在 AC 里写「- Contract Edge：%s」「- 验证侧：消费侧」" % cid)
    for cid in sorted(ct_sides):
        if cid in edges and not ({edges[cid].get("producer"), edges[cid].get("consumer")} & changed):
            problems.append(f"验收契约引用了 {cid}，但该 Contract Edge 两侧都不在本轮改动面内 — "
                            "未触及的 Contract Edge 不需要本轮 AC，留在验证方式里由既有回归证明即可")
    for eid, info in e2es.items():
        inv = involved_slices(info)
        if in_scope_e2es:
            if eid not in in_scope_e2es:
                continue                # 依赖另一轮/不做片的 E2E 本轮不承诺完成
        elif inv & {sid for sid, v in slices.items()
                    if v.get("status") in ("另一轮", "不做")}:
            continue
        if eid not in e2e_hits:
            problems.append(f"端到端验收 {eid} 没有对应的 AC — 在验收契约里写「- 端到端：{eid}」"
                            "并给出可观测行为")
    for uid, body in blocks:
        for eid in re.findall(r"^\s*[-*]\s*端到端[：:]\s*(E2E-\d{2,})", body, re.M):
            if eid in e2es:
                rss = rs_slices(body)
                inv = involved_slices(e2es[eid])
                if rss and inv and not (rss & inv):
                    problems.append(f"{uid} 关联了 {eid}，但对应需求不在该端到端路径经过的链片里 — "
                                    "端到端 AC 要挂在路径上的需求下")



def check_change_coverage(blocks, problems: list[str]) -> None:
    """C-xx ↔ DS-xx 反向：每个变更项至少被一个设计单元引用。

    SURVEY 只产出 C-xx 与现状证据，不预写尚未存在的 DS 编号；对应关系在 DESIGN
    阶段建立。正向（每个 DS 引用 C）在逐块校验里判，这里补反向：有 C 无人承接
    说明现状差距没有进入设计，会被 L1→L2 追溯当作「已覆盖」漏掉。
    """
    try:
        import paths  # noqa: PLC0415
        reality = paths.resolve("reality-audit.md")
    except Exception:
        return
    if not reality.exists():
        return
    rtext = reality.read_text(encoding="utf-8", errors="ignore")
    c_ids = set(re.findall(r"^##\s+(C-\d+)", rtext, flags=re.M))
    if not c_ids:
        return
    refs: set[str] = set()
    for _uid, body in blocks:
        for m in re.finditer(r"关联变更项[：:]\s*([^\n]+)", body):
            refs.update(re.findall(r"C-\d+", m.group(1)))
    missing = sorted(c_ids - refs)
    if missing:
        problems.append(
            "变更项未被任何设计单元引用: " + "、".join(missing)
            + " — 每个 C-xx 至少在一个 DS 写 `- 关联变更项：C-xx`")


def check_design_chain(blocks, wo_path: Path, problems: list[str]) -> None:
    """设计单元只能落在本轮改动的链片上：没改的片不该有设计/实现。"""
    chain = spec_chain(wo_path)
    if chain is None or not chain.get("slices"):
        return
    rs_to_slice = chain.get("rs_to_slice") or {}
    slices = chain.get("slices") or {}
    for uid, body in blocks:
        m = re.search(r"parent[：:]\s*(RS-\d+)", body)
        if not m:
            continue
        rid = m.group(1)
        if rid not in rs_to_slice:
            digits = re.search(r"\d+", rid).group(0).lstrip("0") or "0"
            rid = next((r for r in rs_to_slice
                        if (re.search(r"\d+", r).group(0).lstrip("0") or "0") == digits), "")
        if not rid:
            continue
        sid = rs_to_slice.get(rid)
        if not sid:
            continue
        st = (slices.get(sid) or {}).get("status")
        if st != "本轮改动":
            problems.append(f"{uid} 的 parent {rid} 挂在 {sid}（{st}）上 — 只有本轮改动的链片"
                            "才做设计与实现；未改的片不写 DS，兼容性由 Contract Edge 验收证明")


HOOK_PATH_RE = re.compile(
    r"[A-Za-z0-9_][A-Za-z0-9_./-]*\.(?:py|js|mjs|cjs|ts|tsx|swift|json|md|html|css|sh|"
    r"go|rs|java|kt|rb|yml|yaml|txt)")


def _hook_segment(body: str) -> str:
    """『证据钩子』字段的文本：含续行，直到下一条字段 / 空行 / 小节标题。"""
    out: list[str] = []
    on = False
    for ln in body.splitlines():
        if not on:
            if "证据钩子" in ln:
                on = True
                out.append(ln.split("证据钩子", 1)[1])
            continue
        if not ln.strip() or re.match(r"^\s*[-*]\s+\S+[：:]", ln) or ln.lstrip().startswith("#"):
            break
        out.append(ln)
    return "\n".join(out)


def _declared_change_text(workorders_text: str) -> str:
    """workorders.md 里各 DS 的『会改的模块』声明拼起来的文本（排除不能动清单）。"""
    parts: list[str] = []
    for m in re.finditer(r"^-[ \t]*会改的模块[：:](.*)$", workorders_text, re.M):
        seg = m.group(1)
        # 续行（缩进项）也算；遇到下一条顶层字段停止
        rest = workorders_text[m.end():]
        extra = []
        for ln in rest.splitlines():
            if re.match(r"^\s+[-*]\s", ln) or (ln.strip() and not ln.lstrip().startswith(("-", "*", "#"))):
                extra.append(ln)
            else:
                break
        parts.append(seg + "\n" + "\n".join(extra))
    return "\n".join(parts)


def check_evidence_hook_paths(uid: str, body: str, declared: str,
                              problems: list[str]) -> None:
    """证据钩子点名的文件：要么仓库里已有，要么在某个 DS 的改动边界里被申报。

    设计期这些新文件还没创建；ADO 漏申报会让实现期没人认领测试文件（或拼错文件名
    一路漏到 VERIFY 才被发现）。这条检查让设计出口就能拦住。
    """
    seg = _hook_segment(body)
    if not seg:
        return
    seen: set[str] = set()
    for m in HOOK_PATH_RE.finditer(seg):
        tok = m.group(0).rstrip(".,;:)")
        if tok in seen or "/" not in tok or tok.startswith("/"):
            continue
        if any(ch in tok for ch in "*<>{}"):
            continue
        seen.add(tok)
        if Path(tok).exists():
            continue
        if tok in declared:
            continue
        problems.append(
            f"{uid} 的证据钩子指向 {tok} — 仓库里不存在，且不在 workorders.md 任何"
            "设计单元的『会改的模块』里：该文件无人负责创建/修改（或是文件名写错了）")


def main() -> int:
    if len(sys.argv) < 2:
        print("用法: python3 check_units.py <workorders.md|gwt.md> [traceability.md]")
        return 2
    WARNINGS.clear()                  # 被 import 反复调用时不要把上一轮的超限带进来
    path = Path(sys.argv[1])
    if not path.exists():
        print(f"[ERROR] 文件不存在: {path}")
        return 2

    text = path.read_text(encoding="utf-8")
    problems: list[str] = []
    name = path.name.lower()

    is_gwt = "gwt" in name
    # REG-xx（Regression Invariant）必须单独成块。漏掉它，REG 段会并进前一个 AC 块：
    # 该 AC 会凭空继承 REG 的维度标签与字段（误报），而 REG 自己的必填项
    # （变更项 / 证据强度要求）从不被逐条校验（漏报），且多个 REG 只有一个能被检查到。
    pattern = (r"^#{2,3}\s+((?:AC|REG)-\d+[a-z]?).*$" if is_gwt
               else r"^#{2,3}\s+(DS-\d+).*$")
    blocks = parse_units(text, pattern)
    if not blocks:
        hint = "『## AC-01a』" if is_gwt else "『## DS-01』"
        problems.append(f"未发现 {hint} 格式的单元 — 检查文档命名")
    else:
        check_placeholders(text, problems)

    unit_ids = {uid for uid, _ in blocks}
    dep_graph: dict[str, list[str]] = {}
    declared_hooks = ""
    if is_gwt:
        wo = path.parent / "workorders.md"
        if wo.exists():
            try:
                declared_hooks = _declared_change_text(wo.read_text(encoding="utf-8"))
            except OSError:
                declared_hooks = ""

    for uid, body in blocks:
        if is_gwt:
            # L3 验收契约：Given/When/Then + parent + 类型 + 证据钩子
            for marker in ["Given", "When", "Then"]:
                if marker not in body:
                    problems.append(f"{uid} 缺少 {marker} 要素 — 无法验证")
            if not re.search(r"parent[：:]\s*DS-\d+", body):
                problems.append(f"{uid} 缺少 parent（DS-xx）— 无法反推到设计单元")
            if not re.search(r"对应需求[：:]\s*RS-\d+", body):
                problems.append(f"{uid} 缺少对应需求（RS-xx）— 无法回溯到 L1")
            if not any(k in body for k in ["Happy Path", "主路径", "边界", "异常",
                                            "Regression Invariant", "回归不变式"]):
                problems.append(f"{uid} 未标注类型（Happy Path / 边界 / 异常 / Regression Invariant）")
            if "证据钩子" not in body:
                problems.append(f"{uid} 未写证据钩子 — VERIFY 阶段无法绑定证据")
            elif declared_hooks:
                check_evidence_hook_paths(uid, body, declared_hooks, problems)
            # 变更维度标签：合法值 × 证据兼容
            raw_dims = re.findall(r"D-(VISUAL|DATA|DOMAIN|INTERACTION|INTERFACE)", body)
            dims = set(raw_dims)
            m_dim = re.search(r"维度[：:]\s*(.+)", body)
            if m_dim and not raw_dims:
                bad = re.findall(r"D-[A-Z]+", m_dim.group(1))
                if bad:
                    problems.append(
                        f"{uid} 维度标签非法: {', '.join(bad)} — "
                        "必须是 D-VISUAL/D-DATA/D-DOMAIN/D-INTERACTION/D-INTERFACE")
            if dims & {"VISUAL", "INTERACTION"}:
                # 判据是「证据能不能观察到渲染/交互结果」，不是「必须写走查」。
                # 词表只是近似：走查/截图/快照、UI 自动化、浏览器/模拟器端到端、
                # 样式或 DOM 断言都算；具体方式由项目决定。
                visual_evidence = bool(lexicon.any_term(
                    body,
                    ["走查", "人工", "snapshot", "快照", "截图", "截屏", "录屏",
                     "UI 测试", "UI 自动化", "XCUITest", "Espresso", "Playwright",
                     "Cypress", "Selenium", "Appium", "Detox", "浏览器", "模拟器",
                     "渲染", "样式", "DOM", "计算样式", "可访问性", "对比度",
                     "端到端", "E2E", "e2e", "review", "walkthrough", "manual",
                     "screenshot", "screen recording", "rendered", "computed style",
                     "accessibility", "browser", "simulator", "emulator", "visual test"]))
                if not visual_evidence:
                    problems.append(
                        f"{uid} 标了视觉/交互维度但证据钩子只有普通逻辑测试 — "
                        "证据必须能观察到渲染或交互结果（走查/截图/快照/UI 自动化/"
                        "样式或 DOM 断言/端到端等，方式随项目）")
            if "DATA" in dims:
                if not lexicon.any_term(body, ["存量", "迁移", "兼容", "旧数据", "旧版本",
                                               "existing data", "migration", "migrate",
                                               "compatible", "legacy", "old version"]):
                    problems.append(f"{uid} 标了 D-DATA 但无存量/迁移样例 — 只测新数据不测存量是数据改动最大风险")
            if "Regression Invariant" in body or "回归不变式" in body:
                if not re.search(r"变更项[：:]\s*C-\d+", body):
                    problems.append(f"{uid} Regression Invariant 缺变更项（C-xx）— 无法追溯到 Blast Radius")
                if not re.search(r"证据强度要求[：:]\s*(auto|review)", body):
                    problems.append(f"{uid} Regression Invariant 证据强度必须是 auto/review — self 不能证明无回归")
                # 基线变更登记：规格与基线真的冲突时，唯一合法出口。
                # 这里只校验"写法带理由"，不允许留空或多行模糊；
                # 具体是哪几条由 loopctl 读出后传给 replay_gate --allow-changed。
                for m in re.finditer(r"基线变更[：:]\s*(.+)", body):
                    line = m.group(1).strip()
                    if not re.match(r"[\w.:/\-]+\s*[—\-：:]\s*.{6,}", line):
                        problems.append(
                            f"{uid} 基线变更登记格式不对（{line}）— 必须是"
                            "『用例名 — 为什么按新规则应当改变（决策人/依据）』，"
                            "没有理由的豁免会在一次复述中变成永久漏洞")
        else:
            # L2 实施设计：parent + 关系 + 规模 + 依赖 + 改动边界 + 验收指针
            if not re.search(r"parent[：:]\s*RS-\d+", body):
                problems.append(f"{uid} 缺少 parent（RS-xx）— 无法反推到需求规格")
            m_rel = re.search(r"关系[：:]\s*\[(解释|补充|新增)\]", body)
            if not m_rel:
                problems.append(f"{uid} 缺少关系标记 [解释]/[补充]/[新增] — 无法判断是否需求漂移")
            elif m_rel.group(1) == "新增" and not re.search(r"回写[：:][ \t]*\S", body):
                problems.append(f"{uid} 标为 [新增] 但未写回写来源 — 视为需求漂移，"
                                "须先回写 spec.md（SPEC）并在块内写 `- 回写：<哪条 + 来源>`")
            m = re.search(r"规模[：:]\s*(\d+)", body)
            if m and int(m.group(1)) > SCALE_LIMIT:
                warn(f"{uid} 规模 {m.group(1)} 行 > {SCALE_LIMIT} — 建议拆单")
            if "依赖" not in body:
                problems.append(f"{uid} 未写依赖 — 无法判断能否并行")
            else:
                deps = re.findall(r"DS-\d+", body.split("依赖", 1)[-1].split("\n")[0])
                dep_graph[uid] = [d for d in deps if d != uid]
            if "改动边界" not in body or "不能动" not in body:
                problems.append(f"{uid} 改动边界缺『不能动』的模块 — 无法界定范围")
            if "接口契约" not in body:
                problems.append(f"{uid} 未写接口契约 — AI 实现时会自行设计")
            # 设计必要性：新增了什么、几个调用方、不做的代价。
            # 这一项比"接口契约写全没"更能挡住多余的那一层——契约只证明"写清楚了"，
            # 不证明"该存在"。
            check_symbols(uid, body, problems)
            # 修改既有结构：新增表只管"多出来的一层"，改坏的从来不在它的分母里。
            # 动作 + 调用方数 + 为什么改，三格拼起来才看得见"这是一次面状改动"。
            check_existing(uid, body, problems)
            # 落不到行的意见（命名、职责、过度封装）：允许存在，但必须钉到符号、有处置、限量。
            check_opinions(uid, body, problems)
            # 文件内部怎么组织、同一件事归谁：说清了"放哪个文件"不等于说清了"里面怎么放"。
            check_inner_shape(uid, body, problems)
            if "验收契约指针" not in body:
                problems.append(f"{uid} 未指向验收契约 — 设计单元无法被验证；应只列 AC-xx ID")
            elif not re.search(r"(?:REG|AC)-\d+[a-z]?", body.split("验收契约指针")[-1]):
                problems.append(f"{uid} 验收契约指针为空 — 每个设计单元至少配一条验收契约")
            # 设计单元的现状来源：五层追溯格式（带『现状勘察』段）必须有 C-xx，
            # 否则设计是凭记忆写的。旧格式无该段时不判，避免存量文档全量误报。
            if "现状勘察" in body and not re.search(r"关联变更项[：:]\s*C-\d+", body):
                problems.append(f"{uid} 未引用变更项（C-xx）— 设计没有现状来源，属凭空设计")
            # 复用检查：设计不能只信 SURVEY 的结论就把新模块造出来。
            # 每个 DS 必须写明：为这一片的能力在代码/依赖里找过什么（别名、入口、
            # 既有组件），复用了什么 / 为什么没有可复用的。没有锚点等于没查。
            if "现状勘察" in body:
                m_reuse = re.search(r"^-[ \t]*复用检查[：:][ \t]*(.+)$", body, re.M)
                if not m_reuse:
                    problems.append(
                        f"{uid} 缺『复用检查』— 写清本单元要接的能力在代码/依赖里找过什么"
                        "（别名/入口/既有组件，带 C-xx/Q-xx/文件:行号 锚点）、复用了什么，"
                        "或为什么没有可复用的实现（防重复造轮子）")
                else:
                    val = m_reuse.group(1).strip()
                    if len(val) < 8 or not lexicon.has_anchor(val):
                        problems.append(
                            f"{uid} 的『复用检查』缺可核对锚点 — 指到 C-xx / Q-xx / 文件:行号 / 符号；"
                            "只写『已确认无重复』不算查过")

    # 横向追溯：依赖必须指向存在的单元，且不得成环
    if not is_gwt:
        # 跨片冲突：逐片自洽、合起来两个 owner。它是 review 里最难发现的形态，
        # 因为每一处在自己的 DS 里都写得对。
        check_owner_conflicts(blocks, problems)
        for uid, deps in dep_graph.items():
            for dep in deps:
                if dep not in unit_ids:
                    problems.append(f"{uid} 依赖了不存在的设计单元 {dep} — 横向追溯断裂")
        for cycle in find_cycles(dep_graph):
            problems.append(f"设计单元依赖成环: {' → '.join(cycle)} — 无法排期与并行")

    # 验收契约文档的失败样例表
    if is_gwt and "失败样例" not in text:
        problems.append("验收契约文档缺少失败样例表 — 测试会只认正确路径")

    # 起始状态 ↔ 验收契约：SPEC 想了的状态，L3 得有人去验
    if is_gwt:
        check_start_consistency(blocks, path, problems)
        check_flow_view_consistency(blocks, path, problems)
        check_chain_acceptance(blocks, path, problems)
    else:
        check_design_chain(blocks, path, problems)
        check_change_coverage(blocks, problems)

    # 对照追溯矩阵
    if len(sys.argv) >= 3:
        tp = Path(sys.argv[2])
        if tp.exists():
            tr = tp.read_text(encoding="utf-8")
            tr_ids = set(re.findall(r"\b(?:REG|AC|DS)-\d+[a-z]?\b", tr))
            for uid, _ in blocks:
                if uid not in tr_ids:
                    problems.append(f"{uid} 未出现在追溯矩阵中 — 完成度反推会漏算")

    if WARNINGS:
        print(f"[WARN] {path} — {len(WARNINGS)} 项超限（不拦放行，但建议处理）:")
        for w in WARNINGS:
            print(f"  - {w}")

    if not problems:
        return 0
    label = "验收契约" if is_gwt else "设计单元"
    print(f"[{'AC' if is_gwt else 'DS'} CHECK FAILED] {path} — {len(problems)} 项需要修复:")
    for i, p in enumerate(problems, 1):
        print(f"  {i}. {p}")
    return 1


if __name__ == "__main__":
    from cli import guard_help  # --help 不当作输入文件去裁决，见 cli.py
    guard_help(__doc__)
    sys.exit(main())

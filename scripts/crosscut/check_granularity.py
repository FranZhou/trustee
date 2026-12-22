#!/usr/bin/env python3
"""下沉程度检查：层间越界（过度下沉）与留白（下沉不足）。

设计目标: 把"这一层还没下沉够 / 已经沉过头"变成可判定。
  字段齐备性由 check_spec.py / check_units.py 负责；本脚本只查**层位错配**。

  L1 需求规格 — 消解意图不确定性
    · 出现实现级符号（类名/方法签名/文件路径/DDL） → 过度下沉，需求被方案绑架
    · 出现未决词（待定/根据实际情况…）              → 下沉不足

  L2 实施设计 — 消解结构不确定性
    · 出现未决占位符                                → 决策残留，L3 会写不出可测判据
    · 出现判据词（功能正常/符合预期）                → 串层，判据属于 L3
    · 出现断言代码                                  → 越界到 L4

  L3 验收契约 — 消解判据不确定性
    · 判据不可判定（功能正常/跑通即可…）             → 门禁退化为自我评价
    · 写断言代码（XCTAssert/expect…）               → 验收被实现绑架
    · 含质量属性词但无数字+单位                      → 不可判定

豁免: 同一行出现「约束」或「不可协商」时跳过（设计约束允许提及接口要求）。

用法:
  python3 check_granularity.py spec.md workorders.md gwt.md
  python3 check_granularity.py --layer L2 workorders.md
退出码: 0 = 通过, 1 = 有问题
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

import re
import sys
from pathlib import Path

import lexicon  # noqa: E402

# ---------- 层识别 ----------
NAME_LAYER = {
    "spec.md": "L1", "top-spec.md": "L1",
    "workorders.md": "L2", "workorder.md": "L2",
    "gwt.md": "L3", "ac.md": "L3", "acceptance.md": "L3",
    "requirements-checklist.md": "CHK", "checklist.md": "CHK",
}
LAYER_NAME = {
    "L1": "L1 需求规格（意图）",
    "L2": "L2 实施设计（结构）",
    "L3": "L3 验收契约（判据）",
    "CHK": "需求质量清单（需求的单元测试）",
}

# ---------- 词汇表 ----------
# 未决词：任何层的条目里出现都意味着"这一项还没人拍板"
UNDECIDED = [
    "待定", "TBD", "tbd", "待确认", "待补充", "后续补充", "视情况",
    "根据实际情况", "参考现有实现", "类似现有", "参照已有", "自行决定",
    "酌情", "看情况", "再议",
    "to be decided", "to be determined", "pending confirmation", "pending",
    "to be confirmed", "as appropriate", "depending on", "it depends",
    "decide later", "decided later", "will be decided", "follow existing implementation", "same as existing",
    "similar to existing", "as needed", "case by case", "revisit later",
]

# 判据不可判定词：只在 L3 是硬错误（L2 出现则是串层提示）
VAGUE_JUDGEMENT = [
    "功能正常", "符合预期", "正常工作", "无异常", "显示正确", "正确显示",
    "没问题", "跑通即可", "能跑就行", "体验流畅", "性能良好", "响应迅速",
    "表现正确", "结果正确", "无报错即可",
    "works as expected", "works normally", "functions correctly", "functions normally",
    "normal operation", "no errors", "no error", "looks right", "displays correctly",
    "correct result", "fast enough", "smooth experience", "acceptable performance",
    "responds quickly", "meets expectations",
]

# 实现级符号
IMPL_TYPES = re.compile(
    r"\b[A-Z][A-Za-z]{2,}(?:Service|Manager|Repository|Store|ViewModel|"
    r"ViewController|Controller|Coordinator|Handler|Provider|Factory|"
    r"Adapter|Client|Session|Router|Interactor|Presenter)\b")
IMPL_SIGNATURE = re.compile(
    r"\b[a-z][A-Za-z0-9_]*\([^)\n]{0,80}:\s*[A-Z][A-Za-z0-9_\[\]<>?, ]{0,40}\)"
    r"\s*(?:->|throws|async)")
IMPL_PATH = re.compile(
    r"\b[\w./-]+\.(?:swift|m|mm|h|kt|kts|java|ts|tsx|js|jsx|mjs|py|rs|go|rb|cs|cpp|cc|c|hpp|"
    r"php|dart|scala|lua|ex|exs|clj|vue|svelte)\b")
IMPL_DDL = re.compile(r"\b(CREATE\s+TABLE|ALTER\s+TABLE|ADD\s+COLUMN|DROP\s+COLUMN)\b",
                      re.I)

# 断言代码
ASSERT_CODE = re.compile(
    r"(XCTAssert\w*\s*\(|#expect\s*\(|\bexpect\s*\(|\bassert\s*\(|@Test\b|\bXCTUnwrap\s*\()")

# 质量属性词（需量化）
NFR_WORDS = ["性能", "耗时", "延迟", "响应时间", "内存占用", "包体积",
             "功耗", "冷启动", "流畅", "响应快", "并发", "吞吐",
             "performance", "latency", "response time", "memory", "bundle size",
             "power", "cold start", "startup", "throughput", "concurrent"]
QUANTIFIED = re.compile(
    r"\d+(?:\.\d+)?\s*(?:ms\b|毫秒|milliseconds?\b|s\b|秒|seconds?\b|secs?\b|"
    r"min\b|minutes?\b|分钟|h\b|hours?\b|小时|MB\b|KB\b|GB\b|bytes?\b|"
    r"%|fps\b|px\b|次|个|行|台|人日|times?\b|items?\b|requests?\b|rps\b|QPS\b)", re.I)

EXEMPT = ("约束", "不可协商", "CON-")

ID_RE = re.compile(r"^#{2,4}\s+((?:RQ|RS|REG|DS|AC|EV|O|N|R|W|G|E)-\d+[a-z]?)", re.M)


def pick_layer(path: Path, forced, text=""):
    """先按文件名，再按内容特征嗅探；两者都失败才要求 --layer。

    内容嗅探是必要的：工件文件名是可改的约定，同名文档可能来自不同项目，
    按文件名硬判会在真实项目里直接误判整份文档的层位。
    """
    if forced:
        return forced
    by_name = NAME_LAYER.get(path.name.lower())
    if by_name:
        return by_name

    score = {"L1": 0, "L2": 0, "L3": 0, "CHK": 0}
    signals = {
        "L1": [r"#\s*SPEC\b", r"需求规格", r"非目标", r"^###\s*RS-", r"验收映射表",
               r"(?i:non-goals)", r"(?i:out of scope)", r"(?i:requirements? spec)",
               r"(?i:acceptance mapping)"],
        "L2": [r"#\s*WORKORDER", r"实施设计", r"接口契约", r"改动边界",
               r"^##\s*DS-", r"验收契约指针", r"(?i:implementation design)",
               r"(?i:interface contract)", r"(?i:change boundary)"],
        "L3": [r"#\s*ACCEPTANCE", r"#\s*GWT", r"验收契约", r"^##\s*AC-",
               r"^\s*Given\s", r"^\s*When\s", r"^\s*Then\s", r"失败样例",
               r"(?i:acceptance contract)", r"(?i:failure example)"],
        "CHK": [r"-\s*\[[ xX]\]\s*CHK\d{3}", r"需求质量清单",
                r"(?i:requirements? checklist)"],
    }
    for layer, pats in signals.items():
        for pat in pats:
            score[layer] += len(re.findall(pat, text, re.M))

    best = max(score, key=lambda k: score[k])
    return best if score[best] > 0 else None


def blocks_with_lines(text):
    """按 ID 标题切块，返回 [(id, [(lineno, line), ...]), ...]；无 ID 时给一个整篇块。

    块尾取「下一个 ID」与「下一个章标题」中更早的那个。只认下一个 ID 会让最后一条
    需求的块一路吃到文件末尾——于是写在 `## 用户旅程` 里的 `改动位置：
    ImagePickerViewModel.swift` 被算成 L1 泄漏，报在 RS-10 头上。

    边界只认一级/二级标题，不认三级：`### DS-01` 段内部本来就有 `### 接口契约`
    这类三级小节，按三级切会把段切碎，段里的「待定」就再也扫不到。
    """
    marks = [(m.start(), m.group(1)) for m in ID_RE.finditer(text)]
    if not marks:
        return [("(全文)", list(enumerate(text.splitlines(), 1)))]
    out = []
    head_re = re.compile(r"^#{1,2}\s", re.M)
    for i, (pos, uid) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        # 从本块标题行的下一行开始找，免得把 `### RS-10` 自己当成边界。
        body_at = text.find("\n", pos)
        body_at = len(text) if body_at < 0 else body_at + 1
        nxt_head = head_re.search(text, body_at)
        if nxt_head and nxt_head.start() < end:
            end = nxt_head.start()
        start_line = text[:pos].count("\n") + 1
        lines = list(enumerate(text[pos:end].splitlines(), start_line))
        out.append((uid, lines))
    return out


def hit(words, line):
    return [w for w in words if lexicon.term_in(line, w)]


def check(uid, lines, layer):
    problems = []
    joined = "\n".join(l for _, l in lines)
    in_gate = False          # 『## 门禁』是自检清单，不是规格/设计/判据正文

    def add(msg, lineno=None):
        problems.append(f"{uid} 第 {lineno} 行：{msg}" if lineno else f"{uid}：{msg}")

    for lineno, line in lines:
        if line.startswith("## "):
            # 『门禁』是自检清单，『失败样例』是缺陷写法示例——两处都会引用坏写法本身
            low = line.lower()
            in_gate = any(k in line for k in ("门禁", "失败样例")) \
                or "gate" in low or "failure example" in low
            continue
        if in_gate:
            continue
        if any(k in line for k in EXEMPT):
            continue
        if line.lstrip().startswith(">"):  # 说明性引用块不算条目正文
            continue

        if layer == "L1":
            # 证据行豁免实现级检查：L1 要求每条需求写明"怎么证明"，
            # 指向测试/脚本属于验收手段，不是方案绑架。误报会逼用户把证据写模糊。
            is_evidence_line = bool(re.match(r"\s*[-*]\s*(证据|验证|测试)[：:]", line))
            if is_evidence_line:
                pass
            elif IMPL_TYPES.search(line):
                add(f"出现实现类型名 `{IMPL_TYPES.search(line).group(0)}` — "
                    "L1 只写意图与约束，类型名属 L2；若确为约束请写成"
                    "『必须兼容 …』并带『约束』字样", lineno)
            elif IMPL_SIGNATURE.search(line):
                add("出现方法签名 — 接口属 L2，L1 写签名会让需求被方案钉死", lineno)
            elif IMPL_PATH.search(line) or IMPL_DDL.search(line):
                add("出现文件路径/DDL — 实现结构属 L2", lineno)
            if hit(UNDECIDED, line):
                add(f"未决词 {hit(UNDECIDED, line)} — 意图未消解，"
                    "带此标记不得过 G1", lineno)

        elif layer == "L2":
            if hit(UNDECIDED, line):
                add(f"未决词 {hit(UNDECIDED, line)} — 结构不确定性残留，"
                    "L3 将无法写出可测判据", lineno)
            if hit(VAGUE_JUDGEMENT, line):
                add(f"判据词 {hit(VAGUE_JUDGEMENT, line)} — 验收标准属 L3，"
                    "请改为指向 AC-xx", lineno)
            if ASSERT_CODE.search(line):
                add("出现断言代码 — 测试实现属 L4", lineno)

        elif layer == "CHK":
            m = re.match(r"\s*-\s*\[[ xX]\]\s*(CHK\d{3})\s*(.+)$", line)
            if not m:
                continue
            cid, body = m.group(1), m.group(2).strip()
            # 中文不适用 \b（中文与中文之间无词边界），英文才需要词边界
            impl_verb = (re.match(r"(?:验证|测试|确认|检查|核对|跑通)", body)
                         or re.match(r"(?:Verify|Test|Confirm|Check)\b", body))
            if impl_verb:
                problems.append(
                    f"{cid}（第 {lineno} 行）：以实现验证开头 —— "
                    "清单测的是需求质量，不是实现行为；改成『是否定义了…』『是否量化了…』")
            elif not body.rstrip().endswith(("？", "?")):
                problems.append(
                    f"{cid}（第 {lineno} 行）：不是问句 —— "
                    "清单条目必须是可回答的质量问题，否则无法判定通过与否")

        elif layer == "L3":
            if ASSERT_CODE.search(line):
                add("出现断言代码 — 验收契约只写可观测行为，"
                    "写断言会让『改断言即通过』成为可能", lineno)
            if IMPL_SIGNATURE.search(line):
                add("出现方法签名 — 验收应描述外部可观测行为，不是内部调用", lineno)
            vague = hit(VAGUE_JUDGEMENT, line)
            if vague:
                add(f"判据不可判定 {vague} — 无法给出 pass/fail，"
                    "门禁会退化为自我评价", lineno)
            if hit(UNDECIDED, line):
                add(f"未决词 {hit(UNDECIDED, line)} — 判据未定，不得进入 L4", lineno)
            nfr_hit = hit(NFR_WORDS, line)
            if nfr_hit and not QUANTIFIED.search(line):
                add(f"含质量属性词 {nfr_hit} 但无数字+单位 — 不可判定", lineno)

    return problems


def check_doc_level(text, layer):
    """文档级检查：反例是整篇文档的性质，不能按条目切块判。"""
    if layer == "L3" and not re.search(
            r"(不算通过|反例|失败样例|不得|禁止|does not count as pass|not a pass|"
            r"counterexample|failure example|must not|prohibited|never)", text, re.I):
        return ["整篇：缺少反例表述（什么情况不算通过）— "
                "只写正例的验收，实现怎么写都能过"]
    return []


def main():
    args = sys.argv[1:]
    forced = None
    files = []
    i = 0
    while i < len(args):
        if args[i] == "--layer" and i + 1 < len(args):
            forced = args[i + 1].upper()
            i += 2
        else:
            files.append(args[i])
            i += 1

    if not files:
        print("用法: check_granularity.py [--layer L1|L2|L3] <文档> [更多文档...]")
        return 2

    all_problems = []
    checked = []
    for f in files:
        p = Path(f)
        if not p.exists():
            all_problems.append(f"{f}：文件不存在")
            continue
        layer = pick_layer(p, forced, p.read_text(encoding="utf-8"))
        if not layer:
            all_problems.append(f"{f}：无法识别所属层（文件名与内容特征均未命中），"
                                "请用 --layer 指定")
            continue
        checked.append((p, layer))
        text = p.read_text(encoding="utf-8")
        for uid, lines in blocks_with_lines(text):
            all_problems.extend(check(uid, lines, layer))
        all_problems.extend(check_doc_level(text, layer))

    if not all_problems:
        for p, layer in checked:
            print(f"[OK] {p} — {LAYER_NAME[layer]} 下沉到位")
        return 0

    print(f"[GRANULARITY CHECK FAILED] {len(all_problems)} 项层位错配:")
    for n, pr in enumerate(all_problems, 1):
        print(f"  {n}. {pr}")
    print("\n修复口径：")
    print("  · L1 出现类名/签名/路径 → 移到 L2，或改写成『约束』语句")
    print("  · L2 出现待定/TBD      → 先把结构决策拍下来，不要让 L3 猜")
    print("  · L3 出现功能正常/断言  → 改成 可观测结果 + 反例 + 阈值")
    print("  · CHK 出现 验证/测试开头 → 改成『是否定义了…』的问句")
    return 1


if __name__ == "__main__":
    from cli import guard_help  # --help 不当作输入文件去裁决，见 cli.py
    guard_help(__doc__)
    sys.exit(main())

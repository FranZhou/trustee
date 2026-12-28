#!/usr/bin/env python3
"""静态检查规格的可验证性。成功静默，失败才输出问题列表。

用法: python3 check_spec.py <spec.md>

设计目标: 在 G1 门禁前拦截"不可验证的规格"。不做语义理解，只做确定性检查。

散文类规则（模糊词/逃生条款/开放结尾/未决标记/术语替换）优先交给 Vale：
  - 它带 Markdown 解析器，会跳过围栏代码块与行内代码，我们的正则会误伤代码里的词；
  - 规则可维护在 assets/vale/styles/DomainSpec/*.yml，改词不用改代码；
  - Vale 不可用时自动退回内置词表，不阻塞（装了才跑，没装也能用）。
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

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import paths  # noqa: E402  （sys.path 在上面设好后才能裸名导入）
import lexicon  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parents[2]
VALE_INI = SKILL_ROOT / "assets" / "vale" / ".vale.ini"
VALE_CANDIDATES = [
    os.environ.get("VALE_BIN", ""),
    shutil.which("vale") or "",
    str(SKILL_ROOT / ".tools" / "vale"),
]


# 模糊词表：中英常见说法只是近似，语义是否模糊由模型/审查判断——
# 词表用于确定性提示，覆盖不到其他语言时宁可漏检也不误杀。
VAGUE_TERMS = [
    "尽快", "友好", "大概", "尽量", "适当", "合理", "若干", "常见",
    "较好", "良好", "高效", "流畅", "少量", "大量", "及时",
    "as soon as possible", "reasonable", "appropriate", "several",
    "user-friendly", "fast", "good enough", "etc.", "and so on",
    "quickly", "robust", "efficient", "adequate", "sufficient", "minimal",
    "intuitive", "seamless", "properly", "convenient", "easy to use",
    "as needed", "when appropriate", "if possible", "where possible",
    "nice", "smoothly",
]

ACCEPTANCE_MARKERS = ["Given ", "When ", "While ", "The ", "- [RS-", "- [R-"]
CONFIRMATION_RE = re.compile(r"\[NEEDS CONFIRMATION[^\]]*\]", re.I)
# 规模纪律：SKILL.md 与 references/SPEC/spec.md 都写着"单份规格 ≤ 2000 字"。
# 1.2.0 及之前这句话没有任何裁决者——文档声明、脚本不管，正是本 skill 自己定义的
# F12（声明存在，机制缺失）。口径：剥掉代码块/行内代码/引用块后按非空白字符计，
# 否则表格分割线与代码符号会被算成"字"，逼人为了过闸门去删格式。
SPEC_MAX_CHARS = 2000

# 上限类判据一律是警告，不是门禁。
#
# 长度与条数都是**质量的代理指标**：它抓得住"写太长"，抓不住"写得不对"。而它一旦硬拦，
# 代价是实打实的：真实项目里「规格 2003 字 > 2000」连续被拦 5 次，状态一路推到 BLOCKED
# ——多写三个字换来一次人工中断，而 BLOCKED 的语义是"需要人做判断"。
# 下限仍然硬拦（流程 <3 步、缺小节、缺字段）：那说明东西没写完，不是写多了。
WARNINGS: list[str] = []


def warn(msg: str) -> None:
    WARNINGS.append(msg)

EVIDENCE_MARKER = "证据"
# D-DATA 的读侧必须表态到「查询范围」这一级：只写"能读到/接口返回"不够，
# 那正是 groupIds 那次漏掉过滤逻辑时的措辞。
READ_SCOPE_WORDS = ["过滤", "查询条件", "查询范围", "检索条件", "访问路径", "读取点",
                    "命中范围", "排序依据", "分页口径", "不影响查询",
                    "filter", "filtering", "query condition", "query scope",
                    "query range", "search criteria", "access path", "read path",
                    "read point", "hit range", "sort order", "pagination",
                    "does not affect query", "doesn't affect query"]

# ---- 枝干（BR）：原文没写的条件分支必须有来源，否则无法与幻觉区分 ----
# 判别不看 AI 自述的把握，只看两件可外部核查的事：
#   来源（锚在原文 / 锚在现状 / 两处都没有）× 可逆性（判错了能不能低成本改回来）
# 只有「无锚 × 不可逆」才允许停下等人；其余一律由 AI 自主决定，这是减少人工的唯一途径。
BR_SOURCES = {"derived", "observed", "assumed", "escalated"}
BR_REVERSIBILITY = {"reversible", "one-way"}
BR_STATES = {"confirmed", "assumed", "rejected", "pending"}
BR_COLS = ["ID", "适用 RS", "对象", "触发", "期望行为", "来源", "锚点", "可逆性", "状态"]
BR_MAX_ROWS = 30
TRIGGER_CLASSES = {
    "空": ["为空", "空值", "null", "空列表", "不存在", "无值", "缺省", "没有值", "未填",
           "empty", "blank", "missing", "absent", "none"],
    "边界": ["边界", "极值", "上限", "下限", "最大", "最小", "超出", "超过", "刚好", "临界", "满",
             "boundary", "edge", "limit", "maximum", "minimum", "overflow", "exceed"],
    "重复": ["重复", "幂等", "再次", "二次", "重放", "多次",
             "duplicate", "idempotent", "repeat", "replay", "again"],
    "并发": ["并发", "同时", "竞态", "并行",
             "concurrent", "race", "parallel", "simultaneous"],
    "超时": ["超时", "中断", "断网", "重试", "网络失败",
             "timeout", "offline", "retry", "network failure"],
    "越权": ["越权", "权限", "无权", "跨组", "跨租户", "未授权", "其他用户", "他人", "别的账号",
             "unauthorized", "forbidden", "permission", "cross-tenant", "other user", "another account"],
    "失败": ["失败", "异常", "报错", "回滚", "降级", "错误码", "拒绝", "抛",
             "failure", "error", "exception", "rollback", "fallback", "reject", "throw"],
}
# 各维度的必答异常面。不是"所有格都要填"，而是"这几格不许空着"——
# 触发类由维度机械决定，不要求 AI 自己判断"这条需求适不适用"，那会退回用词判词的老路。
MUST_TRIGGERS = {
    "D-DATA": {"空", "越权"},
    "D-DOMAIN": {"失败"},
    "D-LOGIC": {"失败"},
    "D-INTERACTION": {"空"},
    "D-UI": {"空"},
    "D-VISUAL": {"空"},
    "D-DESIGN": {"空"},
    "D-INTERFACE": {"失败"},
}
# 空断言：只有「成功/正常」而没有可观测结果。它无法区分对错，UT 全绿也证明不了交付达标。
EMPTY_ASSERT = ["返回成功", "正常返回", "不报错", "功能正常", "符合预期", "工作正常",
                "一切正常", "可用", "没有问题",
                "returns success", "return success", "works as expected",
                "works normally", "functions correctly", "functions normally",
                "no errors", "no error", "works fine", "everything works",
                "passes", "is available", "without errors"]
# 「可用」两栖：既是"只写了成功"的弱断言，也是「可用宽度 / 可用行数」这种正常量词的
# 前半截。按子串判会把后者一律判成弱断言——实测「超出可用宽度」被迫补一截可观测结果
# 才能过。中文没有词边界，用"后面不再跟汉字"近似：`可用。` / `可用$` 才算断言；
# 前面是「不/无/非/未」时是另一个词（`不可用`），不算空断言。
WEAK_TAIL_ONLY = {"可用"}
OBSERVABLE_ASSERT = ["状态码", "退出码", "403", "400", "401", "409", "422", "500", "为空",
                     "不为空", "重试", "幂等", "降级", "回滚", "抛", "记录", "提示", "跳转",
                     "重定向", "等于", "大于", "小于", "不超过", "不写入", "不返回", "只延长",
                     "条数", "计数", "耗时", "p95", "毫秒", "秒内", "字段值", "日志", "拒绝",
                     "status code", "exit code", "non-empty", "idempotent", "fallback",
                     "rollback", "throws", "error code", "redirect", "equals", "greater than",
                     "less than", "no more than", "does not write", "does not return",
                     "count", "latency", "field value", "reject", "visible", "highlight",
                     "returns 200", "returns 4", "within", "toast", "prompt"]


def weak_assert_in(line: str) -> str:
    """这一行里的空断言词；没有就返回空串。`可用` 只在句尾算断言。"""
    for w in EMPTY_ASSERT:
        if w in WEAK_TAIL_ONLY:
            if re.search(r"(?<![不无非未])" + re.escape(w) + r"(?![\u4e00-\u9fff])", line):
                return w
        elif lexicon.term_in(line, w):
            return w
    return ""


def trigger_hit(cls: str, blob: str) -> bool:
    """这一片是否覆盖了某类触发面。

    词表里是「为空 / 空值 / …」这类具体说法，而模板给的示例是「空/边界/重复…之一」：
    照模板写下类名的人，词表里找不到它，于是被判「没覆盖」。类名只在**当标签用**时
    才算（后面跟冒号、分隔符或到边界），否则含「空白」「空洞」这类词会被误判成覆盖了空值面。
    """
    if any(lexicon.term_in(blob, w) for w in TRIGGER_CLASSES.get(cls, [])):
        return True
    return bool(re.search(rf"(?<![\w]){re.escape(cls)}(?![\w\u4e00-\u9fff])", blob))

# 正式名 + 旧名兼容（旧名见 references/crosscut/naming-system.md 迁移表）
# 各维度的强制关键词：AC 正文必须出现其一
# 词表只是「可观察内容」的近似，不是验收方式的限定：项目可以用任何方式验证，
# 但 AC 正文要说出这个维度里用户/调用方能看到什么。
_VISUAL_WORDS = ["标注", "色值", "间距", "字号", "字体", "设计稿", "走查", "视觉",
                "布局", "对齐", "颜色", "图标", "圆角", "对比度", "渲染", "截图", "截屏",
                "annotation", "color", "colour", "spacing", "font", "font size", "mockup",
                "design spec", "walkthrough", "visual", "layout", "alignment", "icon",
                "corner radius", "contrast", "render", "screenshot"]
_INTERACTION_WORDS = ["加载", "空", "失败", "成功", "四态", "导航", "键盘", "点击",
                      "输入", "提示", "状态", "呈现", "禁用", "启用", "反馈", "弹窗",
                      "滚动", "手势", "焦点", "错误", "重试", "返回", "提交",
                      "loading", "empty", "failure", "error", "success", "navigation",
                      "keyboard", "click", "tap", "input", "prompt", "state", "present",
                      "disabled", "enabled", "feedback", "dialog", "modal", "scroll",
                      "gesture", "focus", "retry", "back", "submit"]
DIMENSION_REQUIRED = {
    "D-DATA": ["迁移", "存量", "旧数据", "兼容", "回滚", "回填",
               "migration", "migrate", "legacy", "existing data", "compatible", "rollback", "backfill"],
    "D-VISUAL": _VISUAL_WORDS,
    "D-DESIGN": _VISUAL_WORDS,
    "D-INTERACTION": _INTERACTION_WORDS,
    "D-UI": _INTERACTION_WORDS,
    # 程序化接口（CLI / HTTP / 库 API）：交互态同样是"加载/空/失败/成功"，
    # 但它的形态是退出码、stderr、状态码，不是页面。两种都需要可观察结果，
    # 验证方式（机器断言或人工核对）由项目决定。
    "D-INTERFACE": ["退出码", "stderr", "stdout", "状态码", "响应", "返回码",
                    "返回", "错误", "超时", "重试", "参数",
                    "exit code", "status code", "response", "return code",
                    "error", "timeout", "retry", "argument", "parameter", "flag"],
    "D-DOMAIN": [],   # 领域规则无强制关键词，失败路径由边界检查覆盖
    "D-LOGIC": [],
}
# 横切标签：X-NFR 必须量化，X-INTERFACE 必须有兼容性交代
NFR_WORDS = ["性能", "耗时", "延迟", "响应时间", "冷启动", "内存", "包体积",
             "功耗", "吞吐", "加密", "无障碍", "VoiceOver",
             "performance", "latency", "response time", "cold start", "startup",
             "memory", "bundle size", "power", "throughput", "encryption", "accessibility"]
QUANTIFIED = re.compile(
    r"\d+(?:\.\d+)?\s*(?:ms\b|毫秒|milliseconds?\b|s\b|秒|seconds?\b|secs?\b|"
    r"min\b|minutes?\b|分钟|h\b|hours?\b|小时|MB\b|KB\b|GB\b|bytes?\b|"
    r"%|fps\b|px\b|次|个|倍|条|行|times?\b|items?\b|requests?\b|rps\b|QPS\b)",
    re.I)
INTERFACE_WORDS = ["协议变更", "接口变更", "破坏性变更", "breaking", "字段兼容",
                   "序列化格式", "跨端契约",
                   "protocol change", "interface change", "breaking change",
                   "contract change", "backward compatible", "backwards compatible",
                   "wire format", "serialization format", "field compatibility"]


def find_vale() -> str | None:
    """按 VALE_BIN → PATH → 仓库内 .tools 顺序查找可执行文件。"""
    for cand in VALE_CANDIDATES:
        if cand and Path(cand).is_file() and os.access(cand, os.X_OK):
            return cand
    return None


def run_vale(spec: Path) -> tuple[list[str], str | None]:
    """跑 Vale 散文规则。返回 (["第 N 行：消息", ...], 跳过原因)。

    任意 cwd 都可用：StylesPath 相对 .vale.ini 所在目录解析，因此配置必须走绝对路径。
    """
    binary = find_vale()
    if not binary or not VALE_INI.exists():
        return [], None          # 未安装视为"未启用"，静默，不算失败
    try:
        proc = subprocess.run(
            [binary, f"--config={VALE_INI}", "--output=line", str(spec)],
            capture_output=True, text=True, timeout=60,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return [], f"Vale 调用失败（{exc}）— 已退回内置词表"

    hits: list[str] = []
    for line in proc.stdout.splitlines():
        m = re.match(r"^(.+?):(\d+):(\d+):(.+)$", line)
        if not m:
            continue
        msg = re.sub(r"^DomainSpec\.\w+:", "", m.group(4)).strip()
        hits.append(f"第 {m.group(2)} 行{m.group(3)} 列：{msg}")
    return hits, None


def unit_segment(text: str, rid: str) -> str:
    """取一条需求的正文：到下一个 ## 或 ### 为止。

    只按 '### ' 切会让最后一条需求忽略其后的所有 ## 章节（门禁清单里的
    X-NFR/CON 说明会污染它），造成"最后一条永远报错"的假阳性。
    """
    m = re.search(rf"^###\s*{re.escape(rid)}(?!\d)[^\n]*\n(.*?)(?=^##\s|^###\s|\Z)",
                  text, flags=re.M | re.S)
    return m.group(1) if m else ""


def strip_code(text: str) -> str:
    """剥掉围栏代码块、行内代码、引用块与元信息章节。

    前三者是示例、命令或说明；『门禁』是自检清单（会提到标记名本身），
    『歧义狩猎记录』会列出已被消解的模糊词本身。这几处都在"谈论"缺陷，
    不是在"犯"缺陷；不剥离就会造成自指悖论——合规文档永远无法通过。
    """
    text = re.sub(r"^```[^\n]*\n.*?^```", "", text, flags=re.M | re.S)
    text = re.sub(r"`[^`\n]*`", "", text)
    text = re.sub(r"^>.*$", "", text, flags=re.M)
    for title in ("门禁", "歧义狩猎"):
        text = re.sub(rf"^##\s+{title}[^\n]*\n.*?(?=^##\s|\Z)", "", text,
                      flags=re.M | re.S)
    return text


def branch_section(text: str) -> str:
    m = re.search(r"^##\s*枝干清单[^\n]*\n(.*?)(?=^##\s|\Z)", text, flags=re.M | re.S)
    return m.group(1) if m else ""


def parse_md_table(chunk: str) -> tuple[list[str], list[dict[str, str]]]:
    """只吃以 | 开头的行；引用块（> |）里的说明表因此不会混进来。"""
    header: list[str] = []
    rows: list[dict[str, str]] = []
    for raw in chunk.splitlines():
        line = raw.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
            continue
        if not header:
            header = cells
            continue
        rows.append({k: v for k, v in zip(header, cells)})
    return header, rows


# ── 交互闭环：把"没写"变成表格里的空格 ────────────────────────────
# 为什么不再只查「四态」关键词：写一句「四态有图/空/失败/成功」就能过，而真实
# 漏掉的是控件自己的离场条件——点图片是不是立刻回调、点了 banner 有没有反应、
# 确认之后弹窗关不关、能不能取消。这些不是四态，是每个控件的五条命。
# 关键词可以糊过去，空格不能：一眼看得出哪一格没填。
INTERACTION_DIMS = {"D-INTERACTION", "D-UI"}
INTERACTION_COLS = ("元素", "触发", "成功反馈", "取消/离场", "失败", "来源")
CELL_EMPTY = {"", "-", "—", "–", "待补", "tbd", "todo", "…", "...", "n/a", "na"}
EXIT_WORDS = {"无", "没有", "不需要", "不适用", "n/a"}


def tables_in(text: str) -> list[tuple[list[str], list[dict[str, str]]]]:
    """切出正文里所有表格（按连续 | 行分块）。"""
    blocks: list[list[str]] = []
    cur: list[str] = []
    for line in text.splitlines():
        if line.strip().startswith("|"):
            cur.append(line)
        elif cur:
            blocks.append(cur)
            cur = []
    if cur:
        blocks.append(cur)
    return [parse_md_table("\n".join(b)) for b in blocks]


def check_interaction(rid: str, segment: str,
                      raw_norm: str | None = None) -> list[str]:
    """交互维度的需求必须有一张「元素 × 五条命 + 来源」的表，且不许留空格。

    控件清单是交付面的分母：它同样不能由 AI 自己写。每行的『来源』要写清这个
    控件是从原文哪句、现有哪个界面/接口清单、或哪条需求推导出来的；脚本只核
    形式与锚点（原文型反查 raw.md），不判断推导是否合理，也不要求列全。
    """
    found = None
    for header, rows in tables_in(segment):
        if "元素" in header and any(("取消" in h or "离场" in h) for h in header):
            found = (header, rows)
            break
    if not found:
        return [f"{rid} 标了交互维度却没有「交互闭环」表 — 至少要有 "
                "| 元素 | 触发 | 成功反馈 | 取消/离场 | 失败 | 来源 | 六列，一行一个控件。"
                "没有这张表，控件漏了响应、弹窗没有出口这类缺口在文档里是不可见的"]
    header, rows = found
    missing = [c for c in INTERACTION_COLS if c not in header]
    if missing:
        return [f"{rid} 的交互闭环缺列：" + "、".join(missing) +
                " — 按 | 元素 | 触发 | 成功反馈 | 取消/离场 | 失败 | 来源 | 补齐"]
    if not rows:
        return [f"{rid} 的交互闭环是空表 — 一个控件都没列，等于没做"]

    problems: list[str] = []
    for row in rows:
        el = (row.get("元素") or "").strip().strip("`")
        if not el or el in CELL_EMPTY:
            problems.append(f"{rid} 交互闭环有一行的『元素』是空的 — 先说是哪个控件")
            continue
        for col in INTERACTION_COLS:
            v = (row.get(col) or "").strip().strip("`")
            if v.lower() in CELL_EMPTY:
                problems.append(
                    f"{rid} 控件『{el}』的『{col}』没填 — 空格就是没想过。"
                    "确实不适用也要写一句「不适用：原因」，不能留白")
        exit_cell = (row.get("取消/离场") or "").strip().strip("`")
        if exit_cell in EXIT_WORDS:
            problems.append(
                f"{rid} 控件『{el}』的取消/离场只写了『{exit_cell}』— "
                "不可取消的控件也要说清为什么（如「常驻 banner，随权限变化消失」）")
        kind, body, prob = lexicon.parse_source(row.get("来源") or "")
        if prob:
            problems.append(f"{rid} 控件『{el}』的{prob}")
        elif kind == "原文":
            problems += lexicon.source_text_problems(
                kind, body, raw_norm, f"{rid} 控件『{el}』的「来源」")
    return problems


# ── Task Flow（TF, Task Flow）：从「这句话」到「这件事的意义」 ────────
# 条款账本保证「每句原文有人管」，交互闭环保证「每个控件有去向」。两者合起来仍然
# 只覆盖了「原文说了什么」——它管不到「原文为什么这么说、用户这一趟怎么走完」。
# 真实漏掉的正是这一层：点一下图片就把数据回调回去（流程的终点被当成了起点）、
# banner 上加了确认按钮却没接响应（流程里没有那一步的终点）。
#
# 可判形态：把「想没想过」落成四个必须填的格子 + 一份候选需求账本。
#   目标     用户从什么状态到达什么状态（必须是用户视角，不能是系统动作）
#   流程     起点 / 中段 / 终点 / 中断 —— 少一段就说明有一类离场没想过
#   候选需求 我分析出、原文没有的，每条必须有处置：进 RS / 不做 + 代价 / 待确认
# 候选需求合计为 0 是允许的，但那等于声明「这份需求字面上就完整」——极罕见，
# 所以 0 条要单独说明理由，不能默认沉默。
TF_TITLE = "Task Flow"
TF_PHASES = ("起点", "中段", "终点", "中断")
PHASE_MIN_CHARS = 6
TF_MIN_CANDIDATES = 1
# 推导必须有尽头：候选需求超过这个数，说明它已经跑出了本次改动的影响面。
# 与 BR_MAX_ROWS 同一个理由——不是"不许想得多"，是"想得多了要拆 feature"。
TF_MAX_CANDIDATES = 8
# 影响面三行：本次实现 / 改动位置 / 关联功能。三者的并集就是推导的边界：
# 面内的必须处置，面外的不许进。没有这三行，"该想到哪"就没有下限也没有上限。
SCOPE_LABELS = ("本次实现", "改动位置", "关联功能")
# 改动位置必须指得着：文件:行 / 文件.扩展名 / 函数()。写"选择器模块"等于没写。
LOCATOR_RE = re.compile(r"[\w/.-]+\.(?:py|ts|tsx|js|jsx|mjs|go|rs|java|kt|kts|swift|m|mm|"
                        r"sql|sh|json|ya?ml|toml|xml|vue|dart)(?::\d+)?|\w+\(\)")
IMPACT_WORDS = ("影响", "不受影响", "沿用", "需改", "需同步", "复用", "不变",
                "affects", "affected", "unaffected", "not affected", "reuse",
                "reused", "unchanged", "needs change", "needs update",
                "requires change", "requires update")
# 目标写的是用户终态。出现系统视角的词，说明这一格被写成了 Acceptance Criteria，
# 而 Acceptance Criteria 在 RS 里已经有一份了——重复一遍等于这条流程没写。
SYSTEM_VIEW = ["the system shall", "接口返回", "写入数据库", "落库", "调用接口",
               "返回 200", "返回200", "字段值",
               "the api returns", "api returns", "writes to the database",
               "writes to database", "persists to database", "calls the api"]
DISPOSITION_RE = re.compile(
    r"→\s*(?:RS-\d+|(?:本轮)?不做[:：]\s*.{4,}|待确认[:：]\s*.{4,}|待问[:：]\s*.{4,})")


def tf_section(text: str) -> str:
    m = re.search(rf"^##\s*(?:{_title_pattern(TF_TITLE)})[^\n]*\n(.*?)(?=^##\s|\Z)",
                  text, flags=re.M | re.S)
    return m.group(1) if m else ""


def tf_blocks(text: str) -> list[tuple[str, str]]:
    """按 `### TF-xx` 切块；返回 [(id, 正文)]。"""
    chunk = tf_section(text)
    if not chunk:
        return []
    parts = re.split(r"^###\s*((?:TF)-\d+)[^\n]*\n", chunk, flags=re.M)
    return [(parts[i], parts[i + 1]) for i in range(1, len(parts) - 1, 2)]


def field_line(block: str, name: str) -> str:
    # 名字后面允许续写（`- 原文没说、必须有的：`），所以不要求紧跟冒号：
    # 否则「原文没说」这一格永远读不到，账本恒为空，报错也恒为「0 条」。
    m = re.search(rf"^[-*]\s*{name}[^\n：:]*[：:]\s*(.+)$", block, flags=re.M)
    return (m.group(1) or "").strip() if m else ""


def explicit_field(block: str, name: str) -> str:
    """取显式的 `- <name>：值` 字段（只认该标签，不扫整段散文猜关键词）。"""
    m = re.search(rf"^\s*[-*]\s*{re.escape(name)}[：:]\s*(.*)$", block, flags=re.M)
    return (m.group(1) or "").strip() if m else ""


def field_items(block: str, name: str) -> list[str]:
    """取字段行（含）之后、下一个顶层字段之前的子弹条目。

    两种写法都认：条目内联在字段行上（`- 覆盖：RS-01、RS-02`），
    或缩进成子条目（`- 流程：` 后接 `  - 起点：…`）。
    """
    lines = block.splitlines()
    for i, line in enumerate(lines):
        if re.match(rf"^[-*]\s*{name}[^\n：:]*[：:]", line):
            items = []
            inline = re.sub(rf"^[-*]\s*{name}[^\n：:]*[：:]\s*", "", line).strip()
            if inline:
                items.append(inline)
            for nxt in lines[i + 1:]:
                if not nxt.strip():
                    continue
                if re.match(r"^[-*]\s", nxt) and not nxt.startswith((" ", "\t")):
                    break          # 下一个顶层字段
                if re.match(r"^\s+[-*]\s+", nxt):
                    items.append(re.sub(r"^\s+[-*]\s+", "", nxt).strip())
            return [x for x in items if x]
    return []


def phase_text(block: str, phase: str) -> str:
    items = field_items(block, "流程")
    for item in items:
        m = re.match(rf"^[-*]?\s*{phase}[：:]\s*(.*)$", item)
        if m:
            return m.group(1).strip()
    return ""


def _raw_source_norm(root: Path | None) -> str | None:
    """读本轮的 raw.md（＋变更记录）并归一，供原文型来源逐字核对。

    孤立夹具（如只跑 check_spec 的临时目录）没有 raw.md 时返回 None：
    只核对来源形式，不判逐字命中——真实门禁里 CHARTER 必然产出 raw.md。
    """
    if root is None:
        return None
    raw = paths.resolve("raw.md", root)
    if not raw.exists():
        return None
    txt = raw.read_text(encoding="utf-8")
    cl = raw.with_name("change-log.md")
    if cl.exists():
        txt += "\n" + cl.read_text(encoding="utf-8")
    return lexicon.norm_source(txt)


def check_tf(text: str, raw_norm: str | None = None,
                  root: Path | None = None) -> list[str]:
    """意图与流程：目标、四段流程、候选需求账本、来源锚点，缺一不可。"""
    section = tf_section(text)
    if not section:
        return [f"缺少「## {TF_TITLE}」小节 — 条款账本只证明原文每句话有人管，"
                "证明不了这句话背后的事被想清楚了。点一下就回调、加了按钮没接响应，"
                "都是这一层没写：没有终点就没有「什么时候算选完」，没有中断就没有"
                "「怎么退出」。每个功能切片一节，写目标、四段流程、候选需求"]
    if raw_norm is None and root is not None:
        raw_norm = _raw_source_norm(root)
    blocks = tf_blocks(text)
    if not blocks:
        return [f"「{TF_TITLE}」节里没有 `### TF-01 — 切片名` 条目 — "
                "这一节要按功能切片分，不是一段总述"]

    problems: list[str] = []
    covered: set[str] = set()
    all_rs = set(re.findall(r"^###\s*((?<![A-Za-z])RS-\d+)", text, re.M))

    for uid, block in blocks:
        # 1. 覆盖：这一节讲的是哪几条 RS 的事
        cover = " ".join(field_items(block, "覆盖"))
        rs_ids = set(re.findall(r"\bRS-\d+\b", cover))
        if not rs_ids:
            problems.append(f"{uid} 没写「覆盖：RS-xx」— 这一节讲的是哪条需求的事？"
                            "不写就没法核对有没有 RS 落在流程之外")
        else:
            covered |= rs_ids
            for rid in sorted(rs_ids - all_rs):
                problems.append(f"{uid} 的覆盖指向了不存在的 {rid}")

        # 2. 目标：用户视角的终态，不是系统动作
        goal = field_line(block, "目标")
        if not goal:
            problems.append(f"{uid} 没写「目标」— 不知道用户做完这件事之后什么变了，"
                            "就无法判断「选完」是哪一刻")
        else:
            hit = lexicon.any_term(goal, SYSTEM_VIEW) or None
            if hit:
                warn(f"{uid} 的目标写成了系统动作（出现「{hit}」）— 仅提示不拦；"
                     "若确实是用户终态可忽略，系统行为属于 RS 的 AC")
            if len(goal) < PHASE_MIN_CHARS:
                problems.append(f"{uid} 的目标太短（{goal}）— 说不出终态就等于没写")

        # 3. 成功判据：怎么算做成了
        if not field_line(block, "成功判据"):
            problems.append(f"{uid} 没写「成功判据」— 没有判据，「做完」只能靠感觉，"
                            "而交付后最常被追加的正是「这算做完了吗」")

        # 3.5 来源：这一条流程从哪来。分母不能由 AI 自己写——原文哪句、现有哪个
        #     路由/页面/接口/角色、或从哪条 RS 推导；脚本只核形式与锚点。
        src_val = explicit_field(block, "来源")
        kind, body, prob = lexicon.parse_source(src_val)
        if prob:
            problems.append(f"{uid} {prob}")
        elif kind == "原文":
            problems += lexicon.source_text_problems(
                kind, body, raw_norm, f"{uid} 的「来源」")

        # 4. 四段流程
        for phase in TF_PHASES:
            val = phase_text(block, phase)
            if not val:
                hint = {"起点": "用户从哪进来的、进来前在干什么（决定返回时回到哪）",
                        "终点": "用户在哪一刻算完成、完成后落在哪（决定要不要二次确认）",
                        "中断": "取消/手势退出/进程被杀之后去哪、原处留没留下痕迹"}
                problems.append(f"{uid} 的流程缺「{phase}」— {hint.get(phase, '这一段不能空')}")
            elif len(val) < PHASE_MIN_CHARS:
                problems.append(f"{uid} 的「{phase}」只写了「{val}」— 太短，"
                                "写清具体动作与落到哪里")

        # 4.5 影响面：推导的范围。没有它，「该想到哪」既无下限也无上限——
        #     要么一条不想，要么把整个产品线都推一遍。
        scope = {}
        for label in SCOPE_LABELS:
            items = field_items(block, label)
            scope[label] = " ".join(items)
            if not items:
                problems.append(
                    f"{uid} 没写「{label}」— 影响面三行是推导的边界：本次实现（这一趟"
                    "自己）、改动位置（动到的入口/接口及调用方）、关联功能（谁依赖它）。"
                    "没有边界，推导只能靠「想全」，而「想全」既判不了也做不到")
        loc = scope.get("改动位置", "")
        if loc and not LOCATOR_RE.search(loc):
            problems.append(
                f"{uid} 的「改动位置」没指到具体位置（{loc[:30]}）— 写文件:行、"
                "文件.扩展名或函数()。写模块名等于说「我大概改了那儿」，"
                "复核的人没法确认影响面对不对")
        rel = scope.get("关联功能", "")
        if rel and not lexicon.any_term(rel, IMPACT_WORDS):
            warn(f"{uid} 的「关联功能」疑似只列了功能名，没说会不会受影响 — "
                 "每个关联项补一句结论（影响 / 不受影响 / 沿用 / 需改）；若已写明可忽略")

        # 5. 候选需求账本：原文没说的，想过没有
        cands = field_items(block, "原文没说") + field_items(block, "考虑过但不做")
        cands = [c for c in cands if c and c not in CELL_EMPTY]
        if len(cands) > TF_MAX_CANDIDATES:
            warn(
                f"{uid} 的候选需求 {len(cands)} 条 > {TF_MAX_CANDIDATES} — "
                "这不是「想得全」，是推导跑出了影响面。先把超出影响面的写进"
                "「另一轮」（条款账本的去向），或把这条需求拆成两个 feature")
        if len(cands) < TF_MIN_CANDIDATES:
            problems.append(
                f"{uid} 的「原文没说、必须有的」与「考虑过但不做」合计 0 条 — "
                "这等于声明这份需求字面上就完整。真如此就写一条「0 条：已按 "
                "空/边界/权限/失败/离场 五项核过，确实没有」并说明怎么核的")
        for c in cands:
            if not DISPOSITION_RE.search(c):
                problems.append(
                    f"{uid} 的候选需求「{c[:24]}」没给处置 — 每条都要落到 "
                    "`→ RS-03`（做）、`→ 不做：代价是什么`（不做）、"
                    "`→ 待确认：要人定什么`（问用户）。分析了却不处置，等于没分析")

    orphan = sorted(all_rs - covered)
    if orphan:
        problems.append("这些 RS 不在任何 Task Flow 里：" + "、".join(orphan) +
                        " — 每条需求都应该服务于用户走完的某一趟；落不进任何一趟，"
                        "要么它其实是个技术动作（那就写清服务于哪趟），要么它是多余的")
    return problems


# ── Happy Path 流程（F）：把「这一趟」拆成可数的步 ──────────────────────
# 四段流程只说「从哪到哪、中途走了留下什么」，说不清「第几步做什么、这一步之后
# 看到什么」。真实的失败就在这里：付完款返回 App 应该看到什么？如果实现成「仍
# 显示已到期、3 秒后才刷新」，AC 是过的（最终有效期变了），用户看到的是「付了钱
# 没生效」。四段是散文，散文没有「步」这个单位，就没法数、也没法比对。
#
# 所以把 TF 块下沉成一张表：一行一步，四列 = 阶段 / 用户动作 / 期望可观测状态 / 去向。
# 只拦四类确实可机械发现的欠账：
#   1. 步数跑出 3–7：太少说明这趟不该独立成 TF，太多说明两趟被塞进了一条；
#   2. 期望状态是感受（流畅/及时/友好）或没有可观测动词——无法判断做没做对；
#   3. 某一步没有需求承接（去向不是 RS/BR）——这一步由谁定义就成了空话；
#   4. 终点与「成功判据」没有一个共同词——流程走完了，走的却不是判据说的那件事。
# 外加两条交叉核对：覆盖了却没步骤的要显式登记，交互需求不许用「无用户操作」豁免。
#
# 不做的事：不写分支（异常进 BR）、不画图（图无法被门禁读）、不新增工件文件
# （Happy Path 表是 TF 的子结构，拆出去必然与 TF 不同步）。
FLOW_MIN_STEPS = 3
FLOW_MAX_STEPS = 7
FLOW_STATE_MIN = 6
# 阶段列只认这四个值（允许带「点/段」后缀）。写「准备」「收尾」就等于自造了一个
# 与四段流程对不上的坐标，四段与流程的交叉核对也就失去了共同语言。
FLOW_PHASES = {"起", "起点", "中", "中段", "终", "终点", "断", "中断"}
# 可观测动词：状态列必须至少出现一个，否则「等结果」「处理完成」这类写法无法判断。
FLOW_OBSERVABLE = (
    "出现", "显示", "消失", "关闭", "打开", "跳转", "置灰", "可见", "可点", "不可点",
    "变为", "弹出", "收起", "刷新", "提示", "加载", "恢复", "保留", "清空", "进入",
    "返回", "回到", "不再", "只剩", "置为", "高亮", "收到", "重绘", "移除", "响应",
    "appear", "show", "shown", "display", "disappear", "hide", "hidden", "close",
    "open", "navigate", "navigates", "grayed", "visible", "clickable", "disabled",
    "become", "pop up", "collapse", "refresh", "prompt", "load", "loading",
    "recover", "keep", "clear", "enter", "return", "no longer", "only", "highlight",
    "receive", "redraw", "remove", "respond", "enabled", "selected", "checked",
)
# 感受词：写在这里就是把「状态」写成了主观评价，实现时做成什么样都算对。
FLOW_FEELING = ("流畅", "顺滑", "友好", "清晰", "快速", "稳定", "自然", "合理",
                "正常", "良好", "满意", "及时", "丝滑", "方便",
                "smooth", "smoothly", "fluent", "friendly", "clear", "fast",
                "quick", "stable", "natural", "reasonable", "normal", "good",
                "satisfied", "timely", "convenient")
# 阶段列的中英写法归一；模型写的值可能是英文，列名与四段结构仍按模板。
FLOW_PHASE_CANON = (
    ("断", ("中断", "断")), ("终", ("终点", "终")),
    ("起", ("起点", "起")), ("中", ("中段", "中")),
)
FLOW_PHASE_EN = {"interrupt": "断", "abort": "断", "cancel": "断", "end": "终",
                 "finish": "终", "start": "起", "begin": "起",
                 "mid": "中", "middle": "中"}


def norm_flow_phase(raw: str) -> str:
    p = (raw or "").strip()
    if not p:
        return ""
    if p in FLOW_PHASES:
        return p
    low = p.lower()
    for canon, words in FLOW_PHASE_CANON:
        if any(w in p for w in words):
            return canon
    for word, canon in FLOW_PHASE_EN.items():
        if word in low:
            return canon
    return p
FLOW_DEST_RE = re.compile(r"^(?:(?:RS|BR)-\d+(?:\s*[、,，]\s*(?:RS|BR)-\d+)*|无[:：].{4,})$")
FLOW_EXEMPT_RE = re.compile(
    r"^[-*]\s*(?:Happy Path|主路径)[^：:]*[：:]\s*无用户操作[：:]\s*(.{6,})$", re.M)
FLOW_GAP_RE = re.compile(r"^[-*]\s*不落在步骤里[^：:]*[：:]\s*(.+)$", re.M)


def flow_table(block: str) -> list[dict[str, str]]:
    """TF 块里的 Happy Path 表。用列名认，不用位置认——顺序可以换，语义不能丢。

    四个列名一起认：同一个 TF 块里还有起始状态表，它的「起始状态」列也含「状态」，
    只看两列会把起始状态表当成流程表，然后报「阶段写了不合法」这种驴唇不对马嘴的错。
    """
    for header, rows in tables_in(block):
        if (any("动作" in h for h in header) and any("状态" in h for h in header)
                and any("阶段" in h for h in header) and any("去向" in h for h in header)):
            return rows
    return []


def flow_gaps(block: str) -> dict[str, str]:
    """覆盖了但没有对应步骤的 RS：必须在这里显式登记原因，沉默不算。"""
    m = FLOW_GAP_RE.search(block)
    if not m:
        return {}
    return {rid: why.strip()
            for rid, why in re.findall(r"(RS-\d+)\s*[（(]([^）)]*)[）)]", m.group(1))}


def interactive_rs(text: str) -> set[str]:
    """标了交互 / 视觉维度的 RS——它们不可能没有用户步骤。"""
    out: set[str] = set()
    for rid in re.findall(r"^###\s*((?<![A-Za-z])RS-\d+)", text, re.M):
        dim = field_line(unit_segment(text, rid), "维度")
        if any(d in dim for d in ("D-INTERACTION", "D-UI", "D-VISUAL")):
            out.add(rid)
    return out


def check_flow(text: str) -> list[str]:
    """Happy Path 流程：一趟走完的每一步，必须能数、能看、能落到规格。"""
    problems: list[str] = []
    blocks = tf_blocks(text)
    if not blocks:
        return []          # 没有 TF 由 check_tf 报，这里不重复
    interactive = interactive_rs(text)

    for uid, block in blocks:
        cover = set(re.findall(r"RS-\d+", " ".join(field_items(block, "覆盖"))))
        rows = flow_table(block)

        if not rows:
            if FLOW_EXEMPT_RE.search(block):
                bad = sorted(cover & interactive)
                if bad:
                    problems.append(
                        f"{uid} 声明「无用户操作」，但它覆盖了 {'、'.join(bad)}"
                        "（交互 / 视觉维度）— 交互需求不可能没有用户步骤，"
                        "这是把豁免当成了跳过")
                continue
            problems.append(
                f"{uid} 没有 Happy Path 流程表 — 四段流程只说「这一趟从哪到哪」，"
                "说不出「第几步做什么、这一步之后看到什么」。补一张表"
                "（# / 阶段 / 用户动作 / 期望可观测状态 / 去向），确实没有用户"
                "动作才写「- Happy Path：无用户操作：{原因}」")
            continue

        n = len(rows)
        if n < FLOW_MIN_STEPS:
            problems.append(
                f"{uid} 的 Happy Path 只有 {n} 步 < {FLOW_MIN_STEPS} — 一趟真正的用户"
                "操作不可能两步走完。这种情况应该合并进相邻的流程，而不是单开一条")
        elif n > FLOW_MAX_STEPS:
            warn(
                f"{uid} 的 Happy Path {n} 步 > {FLOW_MAX_STEPS} — 流程过长通常是两趟"
                "被塞进了一条流程：按用户目标拆开，而不是把每一步都写进来")

        raw_phases = [(r.get("阶段") or "").strip() for r in rows]
        phases = [norm_flow_phase(p) for p in raw_phases]
        for raw_p, p in zip(raw_phases, phases):
            if raw_p and p not in FLOW_PHASES:
                problems.append(
                    f"{uid} 的 Happy Path 阶段列写了「{raw_p}」— 只认 起 / 中 / 终 / 断"
                    "（可带「点」「段」后缀；英文写 start/mid/end/interrupt 亦可）。"
                    "自造坐标没法与四段流程对齐")
        for need, hint in (("起", "从哪进来、进来前在干什么"),
                           ("终", "哪一刻算完成、完成后落在哪"),
                           ("断", "取消/退出/进程被杀之后去哪")):
            if not any(need in p for p in phases):
                problems.append(
                    f"{uid} 的 Happy Path 没有一行标「{need}」— 四段流程写了「{hint}」，"
                    "但流程里找不到对应的那一步，说明那一段是凭印象写的")

        dests: set[str] = set()
        for i, row in enumerate(rows, 1):
            action = (row.get("用户动作") or "").strip()
            state = (row.get("期望可观测状态") or "").strip()
            dest = (row.get("去向") or "").strip()

            if not action:
                problems.append(f"{uid} 第 {i} 步没有「用户动作」— 这一步谁做了什么？")
            if not state:
                problems.append(
                    f"{uid} 第 {i} 步没有「期望可观测状态」— 没有它，这一步做成"
                    "什么样都算对")
            elif len(re.sub(r"\s", "", state)) < FLOW_STATE_MIN:
                problems.append(
                    f"{uid} 第 {i} 步的期望状态只写了「{state}」— 太短，写清用户"
                    "看到的具体变化")
            else:
                feel = lexicon.any_term(state, FLOW_FEELING)
                if feel:
                    problems.append(
                        f"{uid} 第 {i} 步的期望状态出现「{feel}」— 这是感受不是状态。"
                        "要写用户看得见的变化：出现/显示/消失/置灰/跳转")
                elif not lexicon.any_term(state, FLOW_OBSERVABLE):
                    problems.append(
                        f"{uid} 第 {i} 步的期望状态「{state[:18]}」没有一个可观测"
                        "动词 —「等结果」「处理完成」这类写法无法判断做没做对")

            if not dest:
                problems.append(
                    f"{uid} 第 {i} 步没有「去向」— 这一步由哪条需求或枝干承接？")
            elif not FLOW_DEST_RE.match(dest):
                problems.append(
                    f"{uid} 第 {i} 步的去向「{dest}」不合法 — 只能是 RS-xx / BR-xx，"
                    "或「无：{为什么这一步不需要规格}」。整表都写「无」等于这趟"
                    "没有需求")
            else:
                dests |= set(re.findall(r"(?:RS|BR)-\d+", dest))

        rs_in_flow = {d for d in dests if d.startswith("RS-")}
        for rid in sorted(rs_in_flow - cover):
            problems.append(
                f"{uid} 的流程引用了 {rid}，但「覆盖」里没登记 — 要么补进覆盖，"
                "要么这一步根本不属于这趟流程")
        gaps = flow_gaps(block)
        for rid in sorted(cover - rs_in_flow):
            if rid in gaps and len(gaps[rid]) >= 4:
                continue
            problems.append(
                f"{uid} 覆盖了 {rid}，但没有任何一步指向它 — 要么补上这一步，"
                f"要么在「- 不落在步骤里：{rid}（{{为什么没有用户步骤}}）」登记。"
                "沉默等于这条需求在这一趟里没有落点")

        # 终点与成功判据必须说同一件事：否则流程能走完，但走完的不是判据要的结果。
        # 这类「僵尸流程」每行都合规、合起来什么都没说，只有这一步能把它照出来。
        criterion = field_line(block, "成功判据")
        end_rows = [r for r in rows if "终" in (r.get("阶段") or "")]
        if criterion and end_rows:
            end_state = (end_rows[-1].get("期望可观测状态") or "").strip()
            if end_state and not (bigrams(squash(criterion)) & bigrams(squash(end_state))):
                problems.append(
                    f"{uid} 的终点状态「{end_state[:18]}」与「成功判据」"
                    f"「{criterion[:18]}」没有一个共同词 — 流程走完了，但走的不是"
                    "成功判据说的那件事。要么终点写错了，要么成功判据本身不可观测，"
                    "两边至少改一边")

    return problems


# ── 起始状态（S）：同一趟流程，从不同的合法起点出发，期望不一样 ──────────
# 一条 testcase 拆成三段：前置状态 / 步骤 / 预期。后两段都有承接——步骤在 flow 表，
# 预期在 AC 与交互闭环表；只有「前置」这一段两块都不管：
#   · flow 按定义只写一条 Happy Path（异常分支不进那张表）；
#   · BR 只接异常与边界（空 / 重复 / 并发 / 超时 / 越权 / 失败）。
# 于是「正常但起点不同」落在两块之间的缝里。它是产品决策而不是实现细节：
# 「进行中的请求再提交一次」该幂等还是该拒，只有人能定。实现按一条 Happy Path 做完，
# QA 一测就异——这类返工不是做得不细，是需求里根本没有这一格。
#
# 判据只拦三件机械可查的事：差异说不清（感受词 / 无可观测动词）、
# 差异落不到具体步骤、以及**两个状态写成同一份差异**（列了状态却没找到区别）。
# 最后一条是这一节的全部意义：它把「列状态」从形式主义变成「必须找到真实差异」。
START_ID_RE = re.compile(r"^S-\d{2,}$")
START_EXEMPT_RE = re.compile(r"^[-*]\s*起始状态[^\n：:]*[：:]\s*单一起点[：:]\s*(.{6,})$", re.M)
START_DEST_RE = re.compile(
    r"^(?:(?:RS|BR)-\d+(?:\s*[、,，]\s*(?:RS|BR)-\d+)*|无[:：].{4,})$")


def cell_by(row: dict[str, str], *needles: str) -> str:
    """按列名里的关键词取值：表头允许写成「与 Happy Path 的差异」「差在第几步」。"""
    for key, val in row.items():
        if any(n in key for n in needles):
            return (val or "").strip()
    return ""


# ── 需求链路（SL / CT / E2E）：分析永远面向整条链，本轮只圈定交付面 ──────
# 2.0 重构前的「交付边界 / 端表 / 链路步骤」把「一人一端」写进了分析基准：
# 别端条款写 `他端: <端名>` 移出分母，只要求「契约文档存在」。一人负责整条链时，
# 这会让跨端衔接永远不在核验范围内——各端 AC 分开看全绿，联调才炸。
#
# 这一版把「需求链路」定为一等对象：
#   SL 链片：可独立验收的交付片；端/仓库只是属性；本轮状态决定它这次改不改；
#   CT（Contract Edge）：链片之间的契约（生产方/消费方/交互形态/契约源/兼容/验证方式）；
#   E2E 端到端验收：跨片合成的用户可观察结果。
# 一次运行只改部分端也只是把对应 SL 标成「本轮改动」，分析形状不变：
# 仍要列全链的 SL、CT、E2E；没改的片只能标「本轮沿用 / 另一轮 / 不做」。
SL_ID_RE = re.compile(r"^SL-\d{2,}$")
CT_ID_RE = re.compile(r"^CT-\d{2,}$")
E2E_ID_RE = re.compile(r"^E2E-\d{2,}$")
SL_STATUS = ("本轮改动", "本轮沿用", "另一轮", "不做")
PLACEHOLDER_RE = re.compile(r"^(\{.*\}|[.…\-—]+|n/?a|待定|待补|tbd|todo|无|未填)$", re.I)


def _section(text: str, title: str) -> str:
    m = re.search(rf"^##[^\n]*{re.escape(title)}[^\n]*\n(.*?)(?=^##\s|\Z)",
                  text, flags=re.M | re.S)
    return m.group(1) if m else ""


def _section_any(text: str, titles: tuple[str, ...]) -> str:
    """按别名依次找小节：新英文标题优先，旧中文标题继续可读。"""
    for title in titles:
        chunk = _section(text, title)
        if chunk:
            return chunk
    return ""


def _substantive(val: str, min_chars: int = 2) -> bool:
    v = (val or "").strip().strip("`").strip()
    if not v or PLACEHOLDER_RE.match(v):
        return False
    return len(re.sub(r"\s+", "", v)) >= min_chars


def chain_model(text: str) -> dict:
    """解析链路三张表与 RS→SL 映射。供 check_evidence / check_units 复用。"""
    out: dict = {"slices": {}, "rs_to_slice": {}, "edges": {}, "e2es": {},
                 "task_flows": [uid for uid, _ in tf_blocks(text)]}
    sl_chunk = _section(text, "链路分片")
    if sl_chunk:
        _, rows = parse_md_table(sl_chunk)
        for r in rows:
            sid = (cell_by(r, "ID") or "").strip().strip("`")
            if not sid:
                continue
            end_raw = cell_by(r, "端", "仓库")
            out["slices"][sid] = {
                "id": sid,
                "name": cell_by(r, "链片"),
                "end": end_raw,
                "label": paths.parse_repo_cell(end_raw)[0],
                "repo": paths.parse_repo_cell(end_raw)[1],
                "deliverable": cell_by(r, "交付物"),
                "status": cell_by(r, "本轮状态", "状态"),
                "basis": cell_by(r, "依据", "代价"),
            }
    ct_chunk = _section_any(text, ("Contract Edge", "契约边"))
    if ct_chunk:
        _, rows = parse_md_table(ct_chunk)
        for r in rows:
            cid = (cell_by(r, "ID") or "").strip().strip("`")
            if cid:
                out["edges"][cid] = {
                    "id": cid,
                    "producer": cell_by(r, "生产"),
                    "consumer": cell_by(r, "消费"),
                    "form": cell_by(r, "交互"),
                    "source": cell_by(r, "契约源"),
                    "compat": cell_by(r, "兼容", "版本"),
                    "verify": cell_by(r, "验证"),
                }
    e2e_chunk = _section(text, "端到端验收")
    if e2e_chunk:
        _, rows = parse_md_table(e2e_chunk)
        for r in rows:
            eid = (cell_by(r, "ID") or "").strip().strip("`")
            if eid:
                out["e2es"][eid] = {
                    "id": eid,
                    "result": cell_by(r, "可观察", "结果"),
                    "refs": cell_by(r, "涉及"),
                    "verify": cell_by(r, "验证"),
                    "task_flow": cell_by(r, "覆盖"),
                }
    # RS → 链片：每条 RS 块里唯一一行 `- 链片：SL-xx`
    for m in re.finditer(r"^###\s*((?:RS|R)-\d+[a-z]?)", text, re.M):
        rid = m.group(1)
        seg = unit_segment(text, rid)
        found = re.findall(r"^\s*[-*]\s*链片[：:]\s*(SL-\d+)\s*$", seg, re.M)
        if found:
            out["rs_to_slice"][rid] = found[0]
    # 本轮交付仓：改动片的端仓路径（唯一事实源是 SL 表，不另存清单）
    out["repos"] = sorted({v["repo"] for v in out["slices"].values()
                           if v.get("status") == "本轮改动" and v.get("repo")})
    # 派生集合只算一次，下游（check_units / check_evidence）共用同一份推导：
    #   changed_slices  本轮改动的片
    #   touched_cts     被本轮改动触及的 Contract Edge（任一侧是改动片）
    #   in_scope_e2es   本轮交付面内应闭合的端到端验收（不依赖另一轮/不做的片）
    changed = {sid for sid, v in out["slices"].items() if v.get("status") == "本轮改动"}
    outside = {sid for sid, v in out["slices"].items()
               if v.get("status") in ("另一轮", "不做")}
    out["changed_slices"] = sorted(changed)
    out["touched_cts"] = sorted(
        cid for cid, e in out["edges"].items()
        if {e.get("producer"), e.get("consumer")} & changed)

    def _slices_of(einfo: dict) -> set[str]:
        inv: set[str] = set()
        for ref in re.findall(r"(?:SL|CT)-\d{2,}", einfo.get("refs") or ""):
            if ref in out["slices"]:
                inv.add(ref)
            elif ref in out["edges"]:
                inv.add(out["edges"][ref].get("producer") or "")
                inv.add(out["edges"][ref].get("consumer") or "")
        inv.discard("")
        return inv

    out["in_scope_e2es"] = sorted(
        eid for eid, info in out["e2es"].items()
        if not (_slices_of(info) & outside))
    return out


def _contract_source_missing(value: str, root: Path | None) -> str:
    """契约源写到具体文件就要存在；写成「文档名 + 小节」由验证方式承接。"""
    v = (value or "").strip().strip("`").strip()
    looks_path = ("/" in v or re.search(
        r"\.(?:md|mdx|rst|ya?ml|json|proto|graphql|gql|ts|js|py|swift|kt|go|sql|avro)$", v))
    if not looks_path:
        return ""
    # 允许 `文件:行号` / `文件:起:止` / `文件#小节` / `文件#L12` 这几种定位写法，存在性只核文件本身
    base = re.sub(r"(?::\d+){1,2}$", "", v.split("#")[0].strip()).strip()
    base = re.sub(r":\d+(?::\d+)?$", "", base)
    if not base:
        return ""
    cands = [Path(base)] if Path(base).is_absolute() else []
    if root is not None:
        cands += [root / base]
    for c in cands:
        if c.exists():
            return ""
    return f"契约源「{v}」指的文件不存在 — 不存在的契约和没写一样"


def check_chain(text: str, root: Path | None = None,
                spec_path: Path | None = None) -> list[str]:
    """链路切分门禁：SL 表、CT 表、E2E 表与 RS→SL 归属。"""
    problems: list[str] = []
    model = chain_model(text)
    slices = model["slices"]
    rs_ids = [m.group(1) for m in re.finditer(r"^###\s*((?:RS|R)-\d+[a-z]?)", text, re.M)]

    # ---- 1. 链路分片（SL）----
    sl_chunk = _section(text, "链路分片")
    if not sl_chunk.strip():
        problems.append(
            "缺少「## 链路分片（SL）」小节 — 需求分析永远面向整条链：先把需求拆成可独立"
            "验收的链片，标清每片的端/仓库、交付物与本轮状态（本轮改动 / 本轮沿用 / 另一轮 / 不做）")
    else:
        header, rows = parse_md_table(sl_chunk)
        need = ("ID", "链片", "端/仓库", "交付物", "本轮状态", "依据/代价")
        miss = [c for c in need if col_any(header, c) is None]
        if miss:
            problems.append("链路分片表缺列：" + "、".join(miss) +
                            " — 应为 | ID | 链片 | 端/仓库 | 交付物 | 本轮状态 | 依据/代价 |")
        elif not rows:
            problems.append("链路分片表是空的 — 至少列出一个链片，单端项目就是只有一个 SL-01")
        else:
            seen: set[str] = set()
            path_rows: list[tuple[str, str]] = []
            for r in rows:
                sid = (cell_by(r, "ID") or "").strip().strip("`")
                if not SL_ID_RE.match(sid):
                    problems.append(f"链片 ID 非法: {sid!r} — 用 SL-01 形式")
                    continue
                if sid in seen:
                    problems.append(f"链片 {sid} 重复 — 一片一行")
                seen.add(sid)
                end_raw = cell_by(r, "端", "仓库")
                for label, val, mn in (("链片", cell_by(r, "链片"), 2),
                                       ("交付物", cell_by(r, "交付物"), 2),
                                       ("依据/代价", cell_by(r, "依据", "代价"), 6)):
                    if not _substantive(val, mn):
                        problems.append(f"{sid} 没写清「{label}」— 空着等于这片没被分析过")
                if (not _substantive(end_raw, 1)
                        and paths.parse_repo_cell(end_raw)[1] is None):
                    problems.append(f"{sid} 没写清「端/仓库」— 空着等于这片没被分析过")
                st = (cell_by(r, "本轮状态", "状态") or "").strip()
                if st not in SL_STATUS:
                    problems.append(f"{sid} 的「本轮状态」是「{st or '空'}」— 只能是 "
                                    f"{' / '.join(SL_STATUS)}")
                _, repo = paths.parse_repo_cell(end_raw)
                if repo is not None:
                    path_rows.append((sid, repo))
                    if root is not None:
                        bad = paths.repo_problem(root, repo)
                        if bad:
                            problems.append(f"{sid} 的端仓路径不可用：{bad}")
                if st == "本轮改动" and repo is None:
                    problems.append(
                        f"{sid} 标了「本轮改动」但端/仓库只写了概念名「{end_raw or '空'}」— "
                        "要改的片必须写出需求工作区里的仓库路径（server/ 或 服务端 @ server/；"
                        "单仓写 .）：没有仓库路径，命令契约、改动清单与证据都不知道落在哪个仓")
            changed = {sid for sid, v in slices.items() if v.get("status") == "本轮改动"}
            if not changed:
                problems.append("链路分片表里没有任何一片标「本轮改动」— 这一轮没有要改的"
                                "交付面；要么把要改的片标出来，要么先确认这次要交付什么")
            repos = sorted({repo for _, repo in path_rows})
            if "." in repos and len(repos) > 1:
                problems.append(
                    "链片表里同时写了「.」和别的仓库路径（" +
                    "、".join(r for r in repos if r != ".") +
                    "）— 「.」只在需求根自身就是唯一仓库时用；多仓工作区把每个端仓写成"
                    "相对子目录（如 server/）")

            # RS → SL：每条 RS 只属于一片，且该片必须是本轮改动
            for rid in rs_ids:
                seg = unit_segment(text, rid)
                refs = re.findall(r"^\s*[-*]\s*链片[：:]\s*(SL-\d+)\s*$", seg, re.M)
                if not refs:
                    problems.append(f"{rid} 没写「- 链片：SL-xx」— 每条需求规格必须挂到一个"
                                    "「本轮改动」的链片上，否则它的改动归属不明")
                    continue
                if len(set(refs)) > 1:
                    problems.append(f"{rid} 挂了多个链片（{'、'.join(sorted(set(refs)))}）— "
                                    "一条 RS 只属于一个本轮改动链片，跨片的能力请拆 RS")
                sid = refs[0]
                if sid not in slices:
                    problems.append(f"{rid} 指向的链片 {sid} 不在链路分片表里 — 悬空归属")
                elif slices[sid].get("status") != "本轮改动":
                    problems.append(
                        f"{rid} 挂在 {sid}（{slices[sid].get('status')}）上 — 只有"
                        "「本轮改动」的链片才写 RS/AC/证据；未改的片留在链路分片表里"
                        "（本轮沿用 / 另一轮 / 不做），详细验收写进 Contract Edge（CT）或端到端 E2E")
            for sid in sorted(changed):
                if not any(v == sid for v in model["rs_to_slice"].values()):
                    problems.append(f"{sid} 标了「本轮改动」却没有任何 RS 挂在它下面 — "
                                    "要改什么没写成需求规格")

    # ---- 2. Contract Edge（CT）----
    ct_chunk = _section_any(text, ("Contract Edge", "契约边"))
    if not ct_chunk.strip():
        problems.append(
            "缺少「## Contract Edge（CT）」小节 — 链片之间靠什么衔接（生产方/消费方/交互形态/"
            "契约源/兼容与版本/验证方式）必须是一等交付物；没有跨片契约就写一行"
            "「- 无 Contract Edge：{为什么没有}」")
    else:
        none_line = re.search(r"^\s*[-*]\s*无\s*(?:Contract Edge|契约边)[：:]\s*(.+)$", ct_chunk, re.M)
        header, rows = parse_md_table(ct_chunk)
        if none_line and rows:
            problems.append("Contract Edge 同时写了「无 Contract Edge」和表 — 二选一")
        elif none_line:
            if len(re.sub(r"\s+", "", none_line.group(1))) < 6:
                problems.append("「无 Contract Edge」要写清为什么没有跨片契约（至少 6 个字）")
        elif not rows:
            problems.append("Contract Edge 既没有表，也没有「- 无 Contract Edge：{理由}」— 沉默无法区分"
                            "「没有跨片依赖」和「没想过」")
        else:
            need = ("ID", "生产片", "消费片", "交互形态", "契约源", "兼容/版本", "验证方式")
            miss = [c for c in need if col_any(header, c) is None]
            if miss:
                problems.append("Contract Edge 表缺列：" + "、".join(miss) +
                                " — 应为 | ID | 生产片 | 消费片 | 交互形态 | 契约源 | 兼容/版本 | 验证方式 |")
            else:
                seen: set[str] = set()
                for r in rows:
                    cid = (cell_by(r, "ID") or "").strip().strip("`")
                    if not CT_ID_RE.match(cid):
                        problems.append(f"Contract Edge ID 非法: {cid!r} — 用 CT-01 形式")
                        continue
                    if cid in seen:
                        problems.append(f"Contract Edge {cid} 重复")
                    seen.add(cid)
                    prod = (cell_by(r, "生产") or "").strip().strip("`")
                    cons = (cell_by(r, "消费") or "").strip().strip("`")
                    for label, sid in (("生产片", prod), ("消费片", cons)):
                        if sid not in slices:
                            problems.append(f"{cid} 的{label}「{sid or '空'}」不在链路分片表里 — 悬空边")
                    if prod and cons and prod == cons:
                        problems.append(f"{cid} 的生产片与消费片都是 {prod} — Contract Edge 必须连接两片")
                    for label, val, mn in (("交互形态", cell_by(r, "交互"), 2),
                                           ("契约源", cell_by(r, "契约源"), 3),
                                           ("兼容/版本", cell_by(r, "兼容", "版本"), 3),
                                           ("验证方式", cell_by(r, "验证"), 4)):
                        if not _substantive(val, mn):
                            problems.append(f"{cid} 没写清「{label}」— Contract Edge 不能只写名字；"
                                            "没有定义、兼容策略或验证方式的契约不算交付物")
                    bad = _contract_source_missing(cell_by(r, "契约源"), root)
                    if bad:
                        problems.append(f"{cid} 的{bad}")

    # ---- 3. 端到端验收（E2E）----
    e2e_chunk = _section(text, "端到端验收")
    if not e2e_chunk.strip():
        problems.append(
            "缺少「## 端到端验收（E2E）」小节 — 跨片合成的用户可观察结果必须单列；"
            "各片 AC 分开看全绿不等于整件事成立")
    else:
        header, rows = parse_md_table(e2e_chunk)
        need = ("ID", "用户可观察结果", "涉及片/边", "验证方式", "覆盖")
        miss = [c for c in need if col_any(header, c) is None]
        if miss:
            problems.append("端到端验收表缺列：" + "、".join(miss) +
                            " — 应为 | ID | 用户可观察结果 | 涉及片/边 | 验证方式 | 覆盖 TF |")
        elif not rows:
            problems.append("端到端验收表是空的 — 至少一条跨片用户可观察结果；"
                            "单端单片的项目就把 TF-01 落成 E2E-01")
        else:
            seen = set()
            tflows = set(model["task_flows"])
            covered_tf: set[str] = set()
            for r in rows:
                eid = (cell_by(r, "ID") or "").strip().strip("`")
                if not E2E_ID_RE.match(eid):
                    problems.append(f"端到端验收 ID 非法: {eid!r} — 用 E2E-01 形式")
                    continue
                if eid in seen:
                    problems.append(f"端到端验收 {eid} 重复")
                seen.add(eid)
                if not _substantive(cell_by(r, "可观察", "结果"), 4):
                    problems.append(f"{eid} 没写清用户可观察结果 — 端到端验收不是内部接口自测")
                refs = cell_by(r, "涉及")
                ref_ids = re.findall(r"(?:SL|CT)-\d{2,}", refs or "")
                if not ref_ids:
                    problems.append(f"{eid} 的「涉及片/边」没有指向任何 SL/CT — 说不出它穿过哪些片")
                for ref in ref_ids:
                    if ref not in slices and ref not in model["edges"]:
                        problems.append(f"{eid} 引用了不存在的片/边 {ref} — 悬空端到端路径")
                if not _substantive(cell_by(r, "验证"), 4):
                    problems.append(
                        f"{eid} 没写清验证方式 — 写明怎么验（脚本 / 人工走查 / 可复核步骤皆可）")
                tfrefs = re.findall(r"TF-\d+", cell_by(r, "覆盖") or "")
                if not tfrefs:
                    problems.append(
                        f"{eid} 没写「覆盖 TF」— 端到端验收要挂回 Task Flow TF-xx")
                for uid in tfrefs:
                    if tflows and uid not in tflows:
                        problems.append(
                            f"{eid} 覆盖的 {uid} 在「Task Flow」里不存在 — 悬空覆盖")
                    covered_tf.add(uid)
            for uid in sorted(tflows - covered_tf):
                problems.append(f"Task Flow {uid} 没有任何端到端验收（E2E）覆盖 — "
                                "写了用户走完的流程，就要有一条端到端验收证明它成立")
    return problems


def col_any(header: list[str], needle: str) -> str | None:
    """表头里有包含该关键词的列就返回它；用于『ID/链片/端/仓库』这类宽松列名。"""
    key = needle.replace(" ", "")
    for h in header:
        if key in h.replace(" ", ""):
            return h
    return None


def start_table(block: str) -> list[dict[str, str]]:
    """TF 块里的起始状态表：有「起始」与「差异」，且不含「动作」（那是 Happy Path 表）。"""
    for header, rows in tables_in(block):
        if (any("起始" in h for h in header) and any("差异" in h for h in header)
                and not any("动作" in h for h in header)):
            return rows
    return []


def start_states(text: str) -> dict[str, str]:
    """全规格的起始状态：S-xx → 与 Happy Path 的差异。L3 的双向一致要用它。"""
    out: dict[str, str] = {}
    for _uid, block in tf_blocks(text):
        for row in start_table(block):
            sid = cell_by(row, "ID").strip("`")
            if START_ID_RE.match(sid):
                out[sid] = cell_by(row, "差异")
    return out


def check_start_states(text: str) -> list[str]:
    """起始状态等价类：这一趟从哪几种合法状态出发，各自差在哪一步。"""
    problems: list[str] = []
    blocks = tf_blocks(text)
    if not blocks:
        return []          # 没有 TF 由 check_tf 报
    for uid, block in blocks:
        rows = start_table(block)
        flow_rows = flow_table(block)
        if not rows:
            # 整趟没有用户步骤时一起豁免：没有步骤，也就没有「从哪种状态出发」。
            if START_EXEMPT_RE.search(block) or FLOW_EXEMPT_RE.search(block):
                continue
            problems.append(
                f"{uid} 没有起始状态表 — 这一趟从哪几种合法状态出发、各自差在哪一步，"
                "现在没有落点：flow 只写一条 Happy Path，BR 只接异常。补一张表"
                "（ID / 起始状态 / 与 Happy Path 的差异 / 差在第几步 / 承接）；"
                "确实只有一种起点就写「- 起始状态（S）：单一起点：{为什么只有一种}」")
            continue

        if len(rows) < 2:
            problems.append(
                f"{uid} 的起始状态表只有 {len(rows)} 行 — 只有基准行等于「这一趟只有一种"
                "起点」，那就不该建表。建了表就说明还有别的起点，至少列两个；"
                "真的只有一种，改写「- 起始状态（S）：单一起点：{为什么只有一种}」")
            continue

        base_diff = cell_by(rows[0], "差异")
        if not any(w in base_diff for w in ("基准", "Happy Path", "主路径")) \
                and not lexicon.any_term(base_diff, ("baseline", "main path", "mainline")):
            problems.append(
                f"{uid} 起始状态表第一行没标「基准」（差异列现在写的是「{base_diff[:16]}」）— "
                "Happy Path 表按基准起点走，下面几行的「差在第几步」都相对它；"
                "没有基准，步骤号就没有参照")

        cover = set(re.findall(r"RS-\d+", " ".join(field_items(block, "覆盖"))))
        flow_ids = {str(i) for i in range(1, len(flow_rows) + 1)}
        seen: dict[str, str] = {}
        for row in rows[1:]:
            sid = cell_by(row, "ID").strip("`")
            diff = cell_by(row, "差异")
            steps = cell_by(row, "步")
            dest = cell_by(row, "承接", "去向")

            if not START_ID_RE.match(sid):
                problems.append(
                    f"{uid} 的起始状态行 ID 写成「{sid}」— 必须是 S-01、S-02 这样的编号："
                    "L3 的验收契约要靠它引用，没有编号就追不到")
            if not diff:
                problems.append(
                    f"{uid} {sid or '某条起始状态'} 没写「与 Happy Path 的差异」— 与基准走同一条路、"
                    "期望也一样，那它不是一个独立的状态；要么写出差在哪，要么合并进基准")
                continue
            if len(re.sub(r"\s", "", diff)) < FLOW_STATE_MIN:
                problems.append(
                    f"{uid} {sid} 的差异只写了「{diff}」— 太短，写清用户看到的具体变化")
            else:
                feel = lexicon.any_term(diff, FLOW_FEELING)
                if feel:
                    problems.append(
                        f"{uid} {sid} 的差异出现「{feel}」— 这是感受不是差异。"
                        "要写用户看得见的变化：出现/显示/置灰/不出现/提示")
                elif not lexicon.any_term(diff, FLOW_OBSERVABLE):
                    problems.append(
                        f"{uid} {sid} 的差异「{diff[:18]}」没有一个可观测动词 — "
                        "「表现不同」「处理方式不同」这种写法，QA 拿不到断言")

            nums = re.findall(r"\d+", steps)
            if not nums:
                problems.append(
                    f"{uid} {sid} 没写「差在第几步」— 差异必须落到具体步骤，"
                    "否则实现和验收都不知道该改哪一步")
            elif flow_rows:
                for n in nums:
                    if n not in flow_ids:
                        problems.append(
                            f"{uid} {sid} 说差异在第 {n} 步，但 Happy Path 只有 "
                            f"{len(flow_rows)} 步 — 步骤号对不上，S 表与 flow 表不是同一趟")

            if not dest:
                problems.append(
                    f"{uid} {sid} 没写「承接」— 这个状态的差异由哪条需求或枝干定义？")
            elif not START_DEST_RE.match(dest):
                problems.append(
                    f"{uid} {sid} 的承接「{dest}」不合法 — 只能是 RS-xx / BR-xx，"
                    "或「无：{为什么这一步不需要规格}」")
            else:
                for rid in sorted(set(re.findall(r"RS-\d+", dest)) - cover):
                    problems.append(
                        f"{uid} 的起始状态引用了 {rid}，但「覆盖」里没登记 — "
                        "这条状态不属于这趟流程")

            # 两个状态写成同一份差异：列了状态却没找到区别，正是这一节要拦的形式主义。
            key = squash(diff) + "|" + ",".join(sorted(set(nums)))
            if key in seen:
                problems.append(
                    f"{uid} {sid} 与 {seen[key]} 的差异和步骤完全相同 — 两个状态走同一条路、"
                    "期望也一样，那它们不是两个等价类：要么找出真实差异，要么合并成一条")
            else:
                seen[key] = sid or "另一行"
    return problems


# ── 元素生命周期：从已经写下的句子自己推出「点了怎么办」 ──────────────
# 这条检查不是"要求更仔细"，是**句子本身欠了一笔账**：
#   「When 部分授权时，展示末尾的修改 cell」
# 这句话引入了一个新元素、给了它出现条件，却没有给它任何后续动作。脚本可以机械地
# 发现这个欠账——不需要猜意图，也不需要 AI 自觉。用户的原话：「你没有想到加一个
# 当显示 cell 时，点击如何处理呢？」缺口就在写法里，只是没人去数。
#
# 范围限定在 AC / 交互这两个字段：它们是行为描述，提到元素就是行为的一部分；
# 别处（非目标、约束登记）提到按钮不算。
# 控件（用户会去操作它，必须有动作去向）与容器（只承载内容，有出现/消失就够）。
# 容器不该要求"点击处理"：弹窗本身不被点，点的是里面的按钮——把弹窗算成控件，
# 「点取消，关闭弹窗」这种正确写法反而会被判成漏写。
# ── User Story 的价值从句：为什么这件事值得做 ────────────────────────────
# 「作为会员，我想要看到续费按钮，以便能点续费按钮」——这句在语法上是 User Story，
# 在信息量上等于零：它没有回答这件事成立之后用户多了什么。价值写成能力的复述，
# 就是"只把字面需求做了一遍"的另一种形状。
STORY_VALUE_MARKERS = ("以便", "从而", "这样", "使得", "好让",
                       "so that", "in order to", "so i can", "so we can",
                       "so i am able to", "to be able to", "enabling")
STORY_RE = re.compile(r"作为(.+?)[，,]?\s*我想要(.+?)[，,]?\s*(?:以便|从而|这样|使得|好让)(.+)$")
STORY_RE_EN = re.compile(
    r"as an? (.+?)[,\s]+i want (.+?)[,\s]+"
    r"(?:so that|in order to|so i can|so we can|to be able to|enabling)(.+)$", re.I)


# ── Flow Views：四个原始概念各管一件事 ────────────────────
#   UJM  User Journey Map：一个角色的一段完整体验（阶段 / 用户行为 / 触点 / 想法与感受 /
#        痛点 / 机会）；回答「为什么改、在整段体验的哪一环改」。不是系统操作路径。
#   TF   Task Flow（见「Task Flow」节）：一趟任务正常走完的一条线性路径（3–7 步）；
#        没有决策点，异常分支归枝干清单 BR。
#   UF   User Flow：产品内完成目标的**多条合法路径**——入口、决策/条件、走到哪、
#        回退/落点；异常错误仍归 BR，控件级行为归交互闭环。
#   SF   Screen Flow：屏 / 浮层 / 状态的清单与各自出口（动作 → 去哪）；不是视觉稿。
# 四者按改动选用，不用必须写清核对过什么；用则结构必须落地（不是画给人看的）。
FLOW_VIEW_TITLE = "Flow Views"
UJM_TITLE = "User Journey Map"
UF_TITLE = "User Flow"
SF_TITLE = "Screen Flow"
VIEW_KEYS = ("UJM", "TF", "UF", "SF")
VIEW_LABELS = {"UJM": "User Journey Map（UJM）", "TF": "Task Flow（TF）",
               "UF": "User Flow（UF）", "SF": "Screen Flow（SF）"}
VIEW_ALIASES = {
    "UJM": ("user journey map", "ujm", "journey", "用户旅程图"),
    "TF": ("task flow", "tf", "任务流程"),
    "UF": ("user flow", "uf", "用户流"),
    "SF": ("screen flow", "sf", "屏幕流"),
}
# 小节标题的旧中文名读取兼容：2.2 早期产物写的是「用户旅程图（UJM）」等，新产物写英文名。
TITLE_ALIASES = {
    "Task Flow": ("Task Flow", "任务流程"),
    "Flow Views": ("Flow Views", "流程视图"),
    "User Journey Map": ("User Journey Map", "用户旅程图"),
    "User Flow": ("User Flow", "用户流"),
    "Screen Flow": ("Screen Flow", "屏幕流"),
}


def _title_pattern(title: str) -> str:
    names = TITLE_ALIASES.get(title, (title,))
    return "|".join(re.escape(n) for n in names)
UJM_MIN_STAGES = 2
UF_MIN_PATHS = 2
DECL_REASON_MIN = 8
DECL_EMPTY = {"不需要", "不用", "无需", "不适用", "无", "没有", "none", "n/a", "na", "no",
              "-", "—", "略"}


def flow_view_section(text: str) -> str:
    m = re.search(rf"^##\s*(?:{_title_pattern(FLOW_VIEW_TITLE)})[^\n]*\n(.*?)(?=^##\s|\Z)",
                  text, flags=re.M | re.S)
    return m.group(1) if m else ""


def _flow_subsection(flow_chunk: str, title: str) -> str:
    m = re.search(rf"^###\s*[^\n]*(?:{_title_pattern(title)})[^\n]*\n(.*?)(?=^###\s|^##\s|\Z)",
                  flow_chunk, flags=re.M | re.S)
    return m.group(1) if m else ""


def _flow_blocks(flow_chunk: str, title: str, prefix: str) -> list[tuple[str, str]]:
    chunk = _flow_subsection(flow_chunk, title)
    if not chunk.strip():
        return []
    parts = re.split(rf"^####\s*({prefix}-\d+)[^\n]*\n", chunk, flags=re.M)
    return [(parts[i], parts[i + 1]) for i in range(1, len(parts) - 1, 2)]


def ujm_blocks(text: str) -> list[tuple[str, str]]:
    return _flow_blocks(flow_view_section(text), UJM_TITLE, "UJM")


def uf_blocks(text: str) -> list[tuple[str, str]]:
    return _flow_blocks(flow_view_section(text), UF_TITLE, "UF")


def screen_flow_table(flow_chunk: str) -> tuple[list[str], list[dict[str, str]]]:
    """取 Screen Flow 小节里的节点表（表头含 ID 与「屏」）。"""
    for header, rows in tables_in(_flow_subsection(flow_chunk, SF_TITLE)):
        if any(h.strip().strip("`").upper() == "ID" for h in header) \
                and any(("屏" in h or "状态" in h) for h in header):
            return header, rows
    return [], []


def _view_kind(label: str) -> str:
    low = (label or "").strip().lower()
    for key in ("UJM", "TF", "UF", "SF"):
        if any(a in low for a in VIEW_ALIASES[key]):
            return key
    return ""


def _decl_used(cell: str) -> tuple[bool | None, str]:
    c = (cell or "").strip().strip("`").strip()
    low = c.lower()
    if not c:
        return None, "空白"
    if any(w in c for w in ("不用", "不使用", "无需", "不需要", "不启用", "否")) \
            or low in ("no", "skip", "n/a", "na", "false", "off", "none"):
        return False, ""
    if any(w in c for w in ("用", "使用", "采用", "启用", "是")) \
            or low in ("yes", "use", "used", "true", "on"):
        return True, ""
    return None, "只写「用」或「不用」"


def flow_view_model(text: str) -> dict:
    """解析 Flow Views：返回 used（四个视角的声明）、ujm/uf/sf 的 ID → 标题/名称。"""
    out: dict = {"used": {}, "ujm": {}, "uf": {}, "sf": {}}
    section = flow_view_section(text)
    if not section:
        return out
    decl_chunk = re.split(r"^###\s", section, maxsplit=1, flags=re.M)[0]
    for _header, rows in tables_in(decl_chunk)[:1]:
        for r in rows:
            kind = _view_kind(cell_by(r, "视角"))
            if not kind:
                continue
            is_used, _ = _decl_used(cell_by(r, "用不用", "用"))
            if is_used is not None:
                out["used"][kind] = is_used
    for kind, title, prefix in (("ujm", UJM_TITLE, "UJM"), ("uf", UF_TITLE, "UF")):
        sub = _flow_subsection(section, title)
        for m in re.finditer(rf"^####\s*({prefix}-\d+)([^\n]*)", sub, flags=re.M):
            out[kind][m.group(1)] = m.group(2).strip(" —-—:：")
    for r in screen_flow_table(section)[1]:
        sid = cell_by(r, "ID").strip().strip("`")
        if sid:
            out["sf"][sid] = (cell_by(r, "屏", "状态") or "").strip()
    return out


def check_flow_views(text: str) -> list[str]:
    """Flow Views：四视角声明必须齐；用则结构落地并可追（收敛/承接/出口/挂回），不用写清核对过什么。"""
    problems: list[str] = []
    section = flow_view_section(text)
    if not section:
        return ["缺少「## Flow Views」小节 — 改动碰不碰界面/分支/User Journey 都要先选视图："
                "四行声明表写清 UJM（体验在哪一环改）/ TF（这趟正常怎么走）/ UF（还有哪些合法路径"
                "与条件）/ SF（落成哪些屏、状态与出口）；用就写落点，不用写核对过什么"]
    decl_chunk = re.split(r"^###\s", section, maxsplit=1, flags=re.M)[0]
    decl_tables = tables_in(decl_chunk)
    used: dict[str, bool] = {}
    decl_ok = False
    if not decl_tables:
        problems.append(
            "「Flow Views」缺少四视角声明表 — 用 `| 视角 | 用不用 | 落点 / 不用原因 |` 写全四行："
            "User Journey Map（UJM）/ Task Flow（TF）/ User Flow（UF）/ Screen Flow（SF）；"
            "不用必须写清核对过什么，不能只写「不需要」")
    else:
        header, rows = decl_tables[0]
        col_problems: list[str] = []
        if not any("视角" in h for h in header):
            col_problems.append("视角")
        if not any("用不用" in h or h.strip() == "用" for h in header):
            col_problems.append("用不用")
        if not any(("落点" in h or "原因" in h) for h in header):
            col_problems.append("落点 / 不用原因")
        if col_problems:
            problems.append("Flow Views 声明表缺列：" + "、".join(col_problems) +
                            " — 应为 | 视角 | 用不用 | 落点 / 不用原因 |")
        else:
            decl_ok = True
            seen: dict[str, str] = {}
            for r in rows:
                raw_label = cell_by(r, "视角")
                kind = _view_kind(raw_label)
                if not kind:
                    problems.append(f"Flow Views 声明表的行「{raw_label or '（空）'}」认不出来 — 视角只能是"
                                    "User Journey Map（UJM）/ Task Flow（TF）/ User Flow（UF）/ Screen Flow（SF）")
                    continue
                if kind in seen:
                    problems.append(f"Flow Views 声明表重复声明了 {VIEW_LABELS[kind]}（第一行「{seen[kind]}」）")
                    continue
                seen[kind] = raw_label
                cell = cell_by(r, "用不用", "用")
                is_used, err = _decl_used(cell)
                if is_used is None:
                    problems.append(f"{VIEW_LABELS[kind]} 的「用不用」写成「{cell[:12]}」— {err}")
                    continue
                used[kind] = is_used
                loc = cell_by(r, "落点", "不用原因", "原因").strip()
                if is_used:
                    if not _substantive(loc, 2):
                        problems.append(f"{VIEW_LABELS[kind]} 声明「用」，但没写落点 — 写清见哪一节 / 哪个块")
                else:
                    reason = re.sub(r"\s", "", loc)
                    if not _substantive(loc, 2) or not reason or reason in DECL_EMPTY \
                            or len(reason) < DECL_REASON_MIN:
                        problems.append(f"{VIEW_LABELS[kind]} 声明「不用」，但理由「{loc[:16]}」没写清 — "
                                        "写一条核对过的具体原因（为什么不涉及该视角），不能只写「不需要」")
            for kind in VIEW_KEYS:
                if kind not in used:
                    problems.append(f"Flow Views 声明表缺 {VIEW_LABELS[kind]} 这一行 — 四行都要有，不用的写清原因")
            if used.get("TF") is False:
                problems.append("Flow Views 声明表把 Task Flow（TF）写成「不用」— TF 必用："
                                "没有它就没有验收的 Happy Path")

    blocks_ujm = ujm_blocks(text)
    blocks_uf = uf_blocks(text)
    sf_header, sf_rows = screen_flow_table(section)
    ujm_sub = _flow_subsection(section, UJM_TITLE)
    uf_sub = _flow_subsection(section, UF_TITLE)
    sf_sub = _flow_subsection(section, SF_TITLE)

    if decl_ok:
        if used.get("UJM") is True and not blocks_ujm:
            problems.append("User Journey Map（UJM）声明「用」，但「Flow Views」里没有 `#### UJM-01 — {角色}：{目标}` 阶段表 — "
                            "要么补全 UJM 小节，要么改成「不用」并写原因")
        if used.get("UJM") is False and (ujm_sub.strip() or blocks_ujm):
            problems.append("User Journey Map（UJM）声明「不用」，却还写着 User Journey Map 小节 — 用了就改成「用」并写全，不用就删掉该节")
        if used.get("UF") is True and not blocks_uf:
            problems.append("User Flow（UF）声明「用」，但「Flow Views」里没有 `#### UF-01 — {场景}` 路径表 — "
                            "要么补全 UF 小节，要么改成「不用」并写原因")
        if used.get("UF") is False and (uf_sub.strip() or blocks_uf):
            problems.append("User Flow（UF）声明「不用」，却还写着 User Flow 小节 — 用了就改成「用」并写全，不用就删掉该节")
        if used.get("SF") is True and not sf_rows:
            problems.append("Screen Flow（SF）声明「用」，但「Flow Views」里没有 Screen Flow 节点表 — "
                            "要么补全 SF 表，要么改成「不用」并写原因")
        if used.get("SF") is False and (sf_sub.strip() or sf_rows):
            problems.append("Screen Flow（SF）声明「不用」，却还写着 Screen Flow 小节 — 用了就改成「用」并写全，不用就删掉该节")
        if used.get("UF") is False and used.get("SF") is False \
                and re.search(r"D-(?:INTERACTION|VISUAL|UI)\b", text):
            warn("规格带交互/视觉维度（D-INTERACTION / D-VISUAL），但 User Flow 与 Screen Flow 都声明「不用」— "
                 "确认理由覆盖了全部屏/状态与条件变化；若确实不改屏结构可忽略")

    tf_defined = {uid for uid, _ in tf_blocks(text)}
    rs_defined = set(re.findall(r"^###\s*((?<![A-Za-z])RS-\d+)", text, re.M))
    br_defined = set(re.findall(r"^\|\s*(BR-\d+)\s*\|", text, re.M))
    uf_defined = {uid for uid, _ in blocks_uf}
    sf_defined = {cell_by(r, "ID").strip().strip("`") for r in sf_rows
                  if re.match(r"^SF-\d+$", (cell_by(r, "ID").strip().strip("`")) or "")}

    if blocks_ujm:
        ujm_tfs: set[str] = set()
        seen_ujm: set[str] = set()
        for uid, block in blocks_ujm:
            if uid in seen_ujm:
                problems.append(f"User Journey Map {uid} 重复 — 一个角色的一段旅程只用这一个编号")
            seen_ujm.add(uid)
            if not _substantive(explicit_field(block, "角色")):
                problems.append(f"{uid} 没写「角色」— User Journey Map 按角色与目标组织，先写清是谁")
            scene = (explicit_field(block, "场景 / 目标") or explicit_field(block, "场景")
                     or explicit_field(block, "目标"))
            if not _substantive(scene, 2):
                problems.append(f"{uid} 没写「场景 / 目标」— 谁在什么场景下要达成什么")
            tbls = tables_in(block)
            if not tbls:
                problems.append(f"{uid} 没有阶段表 — User Journey Map 按阶段逐行写："
                                "| 阶段 | 用户行为 | 触点 | 想法 / 感受 | 痛点 | 机会 | 本轮变化 | 收敛 |")
                continue
            header, rows = tbls[0]
            need = (("阶段", "阶段"), ("用户行为", "用户行为"), ("触点", "触点"),
                    ("想法 / 感受", "想法"), ("痛点", "痛点"), ("机会", "机会"),
                    ("本轮变化", "本轮变化"), ("收敛", "收敛"))
            miss = [label for label, needle in need if not any(needle in h for h in header)]
            if miss:
                problems.append(f"{uid} 的阶段表缺列：{'、'.join(miss)} — UJM 的组成是阶段、用户行为、"
                                "触点、想法/感受、痛点、机会；本轮变化与收敛说明改哪段、落到哪")
                continue
            if len(rows) < UJM_MIN_STAGES:
                problems.append(f"{uid} 的阶段表只有 {len(rows)} 行 — 一段旅程至少 {UJM_MIN_STAGES} 个阶段；"
                                "只写一格说明还没铺开体验")
            for i, r in enumerate(rows, 1):
                for label, needle in need[:-1]:
                    val = cell_by(r, needle).strip()
                    if not val or val in CELL_EMPTY or not _substantive(val, 1):
                        problems.append(f"{uid} 第 {i} 阶段缺「{label}」— 体验图每一格都要交代；"
                                        "确实没有就写「无：{为什么}」")
                conv = cell_by(r, "收敛").strip()
                if not conv:
                    problems.append(f"{uid} 第 {i} 阶段没写「收敛」— 阶段要么落到 TF/RS/BR，"
                                    "要么写「不改：{为什么}」/「不做：{代价}」")
                    continue
                refs = re.findall(r"(?:TF|RS|BR)-\d+", conv)
                for ref in refs:
                    defined = tf_defined if ref.startswith("TF-") else (
                        rs_defined if ref.startswith("RS-") else br_defined)
                    if ref not in defined:
                        problems.append(f"{uid} 第 {i} 阶段收敛到不存在的 {ref} — 悬空收敛")
                if not refs and not re.match(r"^(?:不修改|不改|不做)[:：].{4,}$", conv):
                    problems.append(f"{uid} 第 {i} 阶段的收敛「{conv[:18]}」没落到实处 — "
                                    "只能指向 TF-xx / RS-xx / BR-xx，或写「不改：{为什么}」/「不做：{代价}」")
                ujm_tfs |= {ref for ref in refs if ref.startswith("TF-")}
        for uid in sorted(tf_defined - ujm_tfs):
            problems.append(f"Task Flow {uid} 没有落在任何 User Journey Map 阶段里 — 画了 UJM 就要给每条 TF "
                            "一个体验位置，否则 User Journey Map 只是装饰")

    if blocks_uf:
        seen_uf: set[str] = set()
        for uid, block in blocks_uf:
            if uid in seen_uf:
                problems.append(f"User Flow {uid} 重复 — 每条 User Flow 一个编号")
            seen_uf.add(uid)
            back = explicit_field(block, "挂回")
            tf_refs = re.findall(r"TF-\d+", back)
            if not tf_refs:
                problems.append(f"{uid} 没写「- 挂回：TF-xx」— User Flow 是 Task Flow 的合法变体，必须挂回一条 TF")
            for ref in tf_refs:
                if ref not in tf_defined:
                    problems.append(f"{uid} 挂回的 {ref} 在「Task Flow」里不存在 — 悬空挂回")
            if not _substantive(explicit_field(block, "入口"), 2):
                problems.append(f"{uid} 没写「入口」— User Flow 从哪个界面/入口进入")
            if not _substantive(explicit_field(block, "角色与条件"), 2):
                problems.append(f"{uid} 没写「角色与条件」— 谁、在什么权限/状态下走这条流（可引用 S-xx）")
            tbls = tables_in(block)
            if not tbls:
                problems.append(f"{uid} 没有路径表 — User Flow 按路径逐行写："
                                "| # | 决策 / 条件 | 用户动作 | 走到哪（屏 / 状态） | 回退 / 落点 | 承接 |")
                continue
            header, rows = tbls[0]
            need = (("决策 / 条件", "决策"), ("用户动作", "动作"), ("走到哪", "走到哪"),
                    ("回退 / 落点", "回退"), ("承接", "承接"))
            miss = [label for label, needle in need if not any(needle in h for h in header)]
            if miss:
                problems.append(f"{uid} 的路径表缺列：{'、'.join(miss)} — User Flow 要写清每个决策/条件、"
                                "用户动作、走到哪、回退/落点与承接（RS/BR）")
                continue
            if len(rows) < UF_MIN_PATHS:
                problems.append(f"{uid} 只有 {len(rows)} 条路径 — User Flow 至少要分岔出 {UF_MIN_PATHS} 条；"
                                "只有一条就是 Task Flow，别声明「用」")
            for i, r in enumerate(rows, 1):
                for label, needle in need[:-1]:
                    val = cell_by(r, needle).strip()
                    if not val or val in CELL_EMPTY or not _substantive(val, 1):
                        problems.append(f"{uid} 第 {i} 条路径缺「{label}」— 决策/动作/去向/回退落点都要写；"
                                        "确实没有就写「无：{为什么}」")
                to = cell_by(r, "走到哪").strip()
                for ref in re.findall(r"SF-\d+", to):
                    if ref not in sf_defined:
                        problems.append(f"{uid} 第 {i} 条路径走向不存在的 {ref} — 悬空走向")
                hold = cell_by(r, "承接").strip()
                refs = re.findall(r"(?:RS|BR)-\d+", hold)
                if not refs:
                    problems.append(f"{uid} 第 {i} 条路径没写「承接」指向 RS/BR — 这条路径由哪条需求或枝干承接？")
                for ref in refs:
                    defined = rs_defined if ref.startswith("RS-") else br_defined
                    if ref not in defined:
                        problems.append(f"{uid} 第 {i} 条路径承接了不存在的 {ref} — 悬空承接")

    if sf_sub.strip() or sf_rows:
        need = (("ID", "ID"), ("屏 / 浮层 / 状态", "屏"), ("出现条件", "出现条件"),
                ("可见什么", "可见什么"), ("出口", "出口"), ("挂回", "挂回"))
        miss = [label for label, needle in need
                if not any(needle.lower() in h.lower() for h in sf_header)]
        if miss:
            problems.append("Screen Flow 表缺列：" + "、".join(miss) +
                            " — 应为 | ID | 屏 / 浮层 / 状态 | 出现条件 | 可见什么 | "
                            "出口（动作 → 去哪） | 挂回 |")
        elif not sf_rows:
            problems.append("Screen Flow 小节里没有表行 — 每个屏/浮层/状态一行：ID、出现条件、可见什么、出口、挂回")
        else:
            seen_sf: set[str] = set()
            for r in sf_rows:
                sid = cell_by(r, "ID").strip().strip("`")
                if not re.match(r"^SF-\d+$", sid):
                    problems.append(f"Screen Flow 节点 ID「{sid}」非法 — 用 SF-01、SF-02 形式")
                elif sid in seen_sf:
                    problems.append(f"Screen Flow 节点 {sid} 重复 — 每个屏/状态一个编号")
                seen_sf.add(sid)
            for r in sf_rows:
                sid = cell_by(r, "ID").strip().strip("`") or "（无 ID）"
                for label, needle in (("屏 / 浮层 / 状态", "屏"), ("出现条件", "出现条件"),
                                      ("可见什么", "可见什么"), ("出口", "出口"), ("挂回", "挂回")):
                    val = cell_by(r, needle).strip()
                    if not val or val in CELL_EMPTY or not _substantive(val, 1):
                        problems.append(f"Screen Flow {sid} 缺「{label}」— 每个节点都要有出现条件、"
                                        "可见内容、出口与挂回")
                exit_val = cell_by(r, "出口").strip()
                if exit_val and not re.search(r"→|->|=>", exit_val):
                    problems.append(f"Screen Flow {sid} 的出口写成「{exit_val[:18]}」— 按「动作 → 去哪」写，"
                                    "出口要么指向 SF-xx，要么写清关闭 / 返回 / 外部")
                for ref in re.findall(r"SF-\d+", exit_val):
                    if ref not in seen_sf:
                        problems.append(f"Screen Flow {sid} 的出口指向了不存在的 {ref} — 悬空出口")
                back = cell_by(r, "挂回").strip()
                refs = re.findall(r"(?:TF|UF)-\d+", back)
                if not refs:
                    problems.append(f"Screen Flow {sid} 的「挂回」没指向 TF/UF — 这个屏/状态为哪趟流程存在？")
                for ref in refs:
                    defined = tf_defined if ref.startswith("TF-") else uf_defined
                    if ref not in defined:
                        problems.append(f"Screen Flow {sid} 挂回的 {ref} 不存在 — 悬空挂回")
    return problems



def bigrams(text: str) -> set[str]:
    return {text[i:i + 2] for i in range(len(text) - 1)} if len(text) > 1 else {text}


def check_story_value(rid: str, segment: str) -> list[str]:
    m = re.search(r"^[-*]\s*故事[：:]\s*(.+)$", segment, re.M)
    if not m:
        return []          # 故事缺失由别处管，这里只管价值写没写、是不是复述
    line = m.group(1).strip()
    if not lexicon.any_term(line, STORY_VALUE_MARKERS):
        return [f"{rid} 的 User Story 没有价值从句（以便…）— 「我想要 X」只说了要什么，"
                "没说这件事成立之后多了什么。价值写不出来，通常说明这条需求是"
                "从原文里抄来的，不是想明白的"]
    mm = STORY_RE.search(line) or STORY_RE_EN.search(line)
    if not mm:
        return []
    ability, value = squash(mm.group(2)), squash(mm.group(3))
    if not value:
        return [f"{rid} 的价值从句是空的 — 写了「以便」就要说清是什么"]
    shared = bigrams(ability) & bigrams(value)
    ratio = len(shared) / max(1, len(bigrams(value)))
    if value in ability or ability in value or ratio > 0.6:
        return [f"{rid} 的「以便{mm.group(3).strip()}」在复述能力 — 这不是价值，"
                "是同义反复。写清成立之后用户多了什么：能做什么、少做什么、"
                "省了多少时间/多少误操作"]
    return []


CONTROL_ELEMENTS = ("cell", "banner", "按钮", "入口", "列表项", "开关",
                    "输入框", "选项", "标签页", "菜单项", "头像",
                    "button", "entry", "list item", "switch", "toggle",
                    "text field", "input field", "option", "tab", "menu item",
                    "avatar", "checkbox", "dropdown")
CONTAINER_ELEMENTS = ("弹窗", "浮层", "toast", "提示条", "蒙层",
                      "modal", "dialog", "sheet", "overlay", "popup", "drawer")
# 交代去向的词：要么有动作（点/长按/滑/选/输入），要么明确说它不可交互。
ELEMENT_USE_WORDS = ("点", "长按", "轻点", "滑", "拖", "选", "输入", "按",
                     "不可交互", "只展示", "纯展示", "无点击", "不响应",
                     "click", "tap", "long press", "swipe", "drag", "select",
                     "type", "press", "not interactive", "display only",
                     "no click", "no response", "read-only")
CLAUSE_SPLIT = re.compile(r"[，,、；;。\n]")
# 动作对象：动作词后面这一段里出现了某个控件，就算那个控件「有动作」。
# 「点修改 cell 进有限库管理」→ cell 有动作；「点取消」→ 取消不是控件，不算。
ACTION_OBJECT_RE = re.compile(r"(?:点|长按|轻点|滑|拖|选|输入|按)击?\s*([\u4e00-\u9fa5A-Za-z ]{1,10})")
ACTION_OBJECT_EN_RE = re.compile(
    r"\b(?:click|tap|press|long[- ]press|swipe|drag|select|type|enter)\s+"
    r"([A-Za-z][A-Za-z _-]{0,24})", re.I)


NEGATION_SECTIONS = ("非目标",)


def lifecycle_lines(text: str) -> str:
    """整份规格里「在描述行为」的文字——不只是 AC 字段。

    元素被引入的地方不限于 AC：Task Flow 里写「末尾展示修改 cell」、枝干里写
    「banner 跳转失败」、验收摘要里写「部分授权时展示修改 cell」，欠的都是同一笔账。
    只扫 AC 会漏掉一半——上一版真正的漏点就写在流程那一节里。

    剔除两类：`## 非目标`（那里提到按钮是在排除它，不是要用它），以及
    `strip_code` 本来就会去掉的门禁清单/歧义记录（它们在「谈论」缺陷，不是「犯」缺陷）。
    """
    # 不能直接复用 strip_code：它会连行内代码一起删掉，而 `` `banner` `` 正是
    # 常见的写法——剥掉就等于漏检。这里只剥围栏代码块、引用块与排除性章节。
    body = re.sub(r"^```[^\n]*\n.*?^```", "", text, flags=re.M | re.S)
    body = re.sub(r"^>.*$", "", body, flags=re.M)
    for title in NEGATION_SECTIONS + ("门禁", "歧义狩猎"):
        body = re.sub(rf"^##\s*{title}[^\n]*\n.*?(?=^##\s|\Z)", "", body,
                      flags=re.M | re.S)
    return body


def lifecycle_context(text: str) -> tuple[str, set[str]]:
    """全局上下文：所有行为字段 + 所有已登记的动作对象。

    必须看全篇而不是单条 RS：元素在一条 RS 里出现、动作写在另一条里，是常见且
    合理的事（limited 入口出现在展示需求里，点击行为写在「入口动作真实生效」里）。
    按单条判会把这种正确写法全判成漏写。
    """
    intro = lifecycle_lines(text)
    handled: set[str] = set()
    for rx in (ACTION_OBJECT_RE, ACTION_OBJECT_EN_RE):
        for m in rx.finditer(intro):
            tail = m.group(1).lower()
            for el in CONTROL_ELEMENTS:
                if lexicon.term_in(tail, el):
                    handled.add(el)
    return intro, handled


def check_element_lifecycle(rid: str, segment: str,
                            handled: set[str], registered: str) -> list[str]:
    intro = lifecycle_lines(segment)
    if not intro:
        return []
    problems: list[str] = []
    for el in CONTROL_ELEMENTS:
        if not lexicon.term_in(intro, el):
            continue
        if el in registered or el in handled:
            continue
        # 同一子句里写了「不可交互」之类的表态，也算交代过
        if any(lexicon.term_in(c, el) and lexicon.any_term(c, ELEMENT_USE_WORDS)
               for c in CLAUSE_SPLIT.split(intro)):
            continue
        problems.append(
            f"{rid} 的 AC 里出现了「{el}」，全篇没说它被点了/选了之后怎么办 — "
            f"「展示 X」只给了它出现的条件，没给它任何去向。补一行交互闭环"
            f"（元素写「{el}」，触发写点击/选中等）；确实不可交互就写"
            f"「不可交互：原因」。这类缺口正是「加了按钮没人接」的来源")
    return problems


def squash(text: str) -> str:
    return re.sub(r"[\s，。；：、,.;:!?？！（）()「」『』`\"']", "", text or "")


def check_br_rows(rows: list[dict[str, str]]) -> list[str]:
    problems: list[str] = []
    if len(rows) > BR_MAX_ROWS:
        warn(f"枝干清单 {len(rows)} 条 > {BR_MAX_ROWS} — 枝干过密通常说明"
             "这条需求该拆 feature，而不是继续加分支")
    seen: set[str] = set()
    for i, r in enumerate(rows, 1):
        bid = (r.get("ID") or "").strip().strip("`* ")
        if not re.fullmatch(r"BR-\d{2,}", bid):
            problems.append(f"枝干清单第 {i} 行 ID「{bid}」不合法 — 必须是 BR-01 形式，"
                            "没有稳定 ID 就无法被 backcheck 引用、也无法标记收敛")
            continue
        if bid in seen:
            problems.append(f"{bid} 重复出现 — 枝干 ID 不复用不重号")
        seen.add(bid)
        for col in ("适用 RS", "对象", "触发", "期望行为"):
            if not (r.get(col) or "").strip():
                problems.append(f"{bid} 的『{col}』为空 — 枝干必须说清作用在谁身上、什么条件下、"
                                "产生什么可观测结果")

        src = (r.get("来源") or "").strip().strip("`")
        rev = (r.get("可逆性") or "").strip().strip("`")
        state = (r.get("状态") or "").strip().strip("`")
        anchor = r.get("锚点") or ""
        if src not in BR_SOURCES:
            problems.append(f"{bid} 来源「{src}」非法 — 只能是 derived/observed/assumed/escalated")
        if rev not in BR_REVERSIBILITY:
            problems.append(f"{bid} 可逆性「{rev}」非法 — 只能是 reversible/one-way")
        if state not in BR_STATES:
            problems.append(f"{bid} 状态「{state}」非法 — 只能是 confirmed/assumed/rejected/pending")

        if src == "derived":
            frag = re.search(r"原文[:：]\s*(.+)", anchor)
            if not frag or len(re.sub(r"\s", "", frag.group(1))) < 6:
                problems.append(f"{bid} 标 derived 但没写原文片段 — 补『原文：<逐字片段>』；"
                                "指不出原句的推导，就不是推导")
            elif squash(frag.group(1)) == squash(r.get("期望行为", "")):
                problems.append(f"{bid} 的原文片段与期望行为一模一样 — 这是复述，不是枝干，"
                                "它没有为需求增加任何条件或可观测行为")
        elif src == "observed":
            # 只允许引用 C-xx，不许把文件路径/类名写进 L1：那是 L2 的东西，
            # check_granularity.py 会判层位错配。C-xx 在 reality-audit.md 里指向真实位置，
            # 于是「现状继承」既锚得住，又不把方案泄漏到需求层。
            if "现状" not in anchor or not re.search(r"C-\d{2,}", anchor):
                problems.append(f"{bid} 标 observed 但没指到现状 — 补『现状：C-01』"
                                "（C-xx 来自 reality-audit.md 的变更项，指向具体代码/数据）；"
                                "指不到具体变更项，就说明它是记忆不是现状")
        elif src == "assumed":
            if "默认值" not in anchor or "反向代价" not in anchor:
                problems.append(f"{bid} 标 assumed 但没写『默认值：… ｜ 反向代价：…』— "
                                "不写反向代价的默认值，等于没意识到自己在猜")
        elif src == "escalated":
            if "问题" not in anchor:
                problems.append(f"{bid} 标 escalated 但没写『问题：<问人的原话>』— "
                                "升级必须留下到底问了什么，否则事后无法核对人答的是不是这个")

        if rev == "one-way" and (src == "assumed" or state == "assumed"):
            problems.append(
                f"{bid} 是不可逆枝干（one-way）却由 AI 自定默认值 — 迁移、对外契约、删除、"
                "计费、法务口径必须由人决定：改 escalated 并升级，不得自行决定")
    return problems


def main() -> int:
    if len(sys.argv) != 2:
        print("用法: python3 check_spec.py <spec.md>")
        return 2

    WARNINGS.clear()                  # 被 import 反复调用时不要把上一轮的超限带进来

    path = Path(sys.argv[1])
    if not path.exists():
        print(f"[ERROR] 文件不存在: {path}")
        return 2

    text = path.read_text(encoding="utf-8")
    prose = strip_code(text)          # 词汇类检查只看散文，跳过代码块与行内代码
    lines = text.splitlines()
    problems: list[str] = []

    # 0. 意图与流程先查：它是最上游的一格。缺了它，后面所有「这条需求怎么写」
    #    的报错都会淹没在噪音里，而真正的问题（这件事没被想过）反而不显眼。
    import paths as _paths  # noqa: PLC0415
    root = _paths.root_of(path)
    raw_norm = _raw_source_norm(root)
    problems.extend(check_flow_views(text))
    problems.extend(check_tf(text, raw_norm=raw_norm))
    # 0.5 Happy Path：TF 的四段是定性（这一趟存在吗、从哪到哪），流程是定量（几步、
    #     每步看到什么、哪一步算完成）。四段齐全但流程是空的，等于只有意图没有路径。
    problems.extend(check_flow(text))
    # 0.6 起始状态：Happy Path 只写一条（基准起点），而同一趟流程从别的合法状态出发
    #     期望会变。这一段是 QA 写 testcase 时的「前置条件」，两块都不接：
    #     flow 不写分支，BR 只接异常。缺了它，实现按一条做完，验收一测就异。
    problems.extend(check_start_states(text))
    # 0.7 需求链路：SL 链片 / CT（Contract Edge）/ E2E 端到端验收。分析永远面向整条链，
    #     本轮改哪几片只是「本轮状态」——单端、指定几端、多端共用同一套形状与判据。
    problems.extend(check_chain(text, root, path))

    # 1. 散文规则：语义判断归模型——模糊词检测只作提示（[WARN]，不拦放行），
    #    硬性的声明要求是「歧义狩猎记录」这一节必须存在且已写：模型自己指出模糊词
    #    与缺口并给处置。词表认不出别的语言/措辞时不误杀，只由模型与独立审查把关。
    hunt = re.search(r"^##\s*歧义狩猎记录[^\n]*\n(.*?)(?=^##\s|\Z)",
                     text, flags=re.M | re.S)
    if not hunt or not hunt.group(1).strip():
        problems.append("缺少『## 歧义狩猎记录』小节 — 把发现过的模糊词/缺口与处置"
                        "写进去；确实没有就写一行『- 无：已按 … 逐条核过』")
    vale_hits, vale_note = run_vale(path)
    if vale_note:
        print(f"[WARN] {vale_note}", file=sys.stderr)
    if vale_hits:
        warn(f"散文规则提示 {len(vale_hits)} 处（Vale，已跳过代码块）: "
             + "；".join(vale_hits))
    else:
        found = [t for t in VAGUE_TERMS if lexicon.term_in(prose, t)]
        if found:
            warn(f"疑似模糊词: {', '.join(sorted(set(found)))} — "
                 "请量化或记入歧义狩猎记录（提示，不拦）")

    # 2. 枝干清单（BR）：来源 × 可逆性决定处置，触发类覆盖决定"想全没有"
    br_chunk = branch_section(text)
    br_rows: list[dict[str, str]] = []
    if not br_chunk.strip():
        problems.append(
            "缺少『枝干清单（BR）』章节 — 原文没写的条件分支必须逐条登记来源，"
            "否则无法区分「推导出来的需求」和「AI 编的假设」；两者在文本上完全同形")
    else:
        header, br_rows = parse_md_table(br_chunk)
        missing_cols = [c for c in BR_COLS if c not in header]
        if missing_cols:
            problems.append("枝干清单缺列：" + "、".join(missing_cols) +
                            " — 按 spec.template.md 的列名补齐")
        else:
            problems.extend(check_br_rows(br_rows))

    # 3. 需求 ID 检查（正式前缀 RS-，兼容旧 R-）
    ids = re.findall(r"(?<![A-Za-z])(?:RS|R)-\d{2,}", text)
    req_ids = set(ids)
    if not req_ids:
        problems.append("未发现任何 RS-<数字> 需求 ID")
    else:
        # 验收映射表中引用的 ID 必须在正文定义
        defined = set(re.findall(r"^### ((?:RS|R)-\d+)", text, re.M))
        if not defined:
            problems.append("未发现 '### RS-<数字>' 格式的需求条目标题")
        else:
            # 元素生命周期要的全篇上下文：动作写在别的 RS 里也算交代过。
            _, lc_handled = lifecycle_context(text)
            lc_registered = " ".join(
                (r.get("元素") or "")
                for header, rows in tables_in(text) if "元素" in header for r in rows
            ).lower()
            # 正文每个需求应有 AC（GWT 或 EARS）、维度标签、证据
            for rid in sorted(defined):
                segment = unit_segment(text, rid)
                # 关键词判据看正文，不看行内代码里的命令/标识符（如 --filter / test_..._entry）
                plain = strip_code(segment)
                has_acceptance = any(m in plain for m in ACCEPTANCE_MARKERS)
                if not has_acceptance:
                    problems.append(f"{rid} 缺少 Acceptance Criteria（Given/When/Then 或 EARS）")
                if EVIDENCE_MARKER not in plain:
                    problems.append(f"{rid} 未写明验收证据")

                # 维度标签检查（正式名 + 旧名兼容）
                dims = re.findall(r"D-(?:VISUAL|DATA|DOMAIN|INTERACTION|INTERFACE|DESIGN|LOGIC|UI)", segment)
                if not dims:
                    problems.append(f"{rid} 缺少变更维度标签"
                                    "（D-VISUAL/D-DATA/D-DOMAIN/D-INTERACTION/D-INTERFACE）")
                else:
                    # 维度内容由模型识别并写进显式字段；脚本只核字段在不在：
                    # D-DATA 必须写 `- 迁移：…` 与 `- 查询范围：…`（后者是 1.2.0 真实事故
                    # 的落点：只写字段通了、不表态查询范围，过滤逻辑漏改没人发现）。
                    for d in set(dims):
                        if d == "D-DATA":
                            mig = explicit_field(segment, "迁移")
                            if not mig or len(mig.strip()) < 4:
                                problems.append(
                                    f"{rid} 标了 D-DATA 但缺 `- 迁移：…` — "
                                    "写清存量/迁移怎么处理（幂等/回滚/回填），"
                                    "只测新数据不测存量是数据改动最大风险")
                            scope = explicit_field(segment, "查询范围")
                            if not scope or len(scope.strip()) < 4:
                                problems.append(
                                    f"{rid} 标了 D-DATA 但没说查询范围 — 缺 `- 查询范围：…`："
                                    "写明过滤/查询条件怎么变；确认不受影响就写"
                                    "「不影响查询范围」。不确定就写 "
                                    "[NEEDS CONFIRMATION: 查询范围] 并升级给人")
                        else:
                            req = DIMENSION_REQUIRED.get(d, [])
                            if req and not lexicon.any_term(plain, req):
                                warn(f"{rid} 标了 {d} 但没识别到该维度要求的可观测内容 — "
                                     "若已写明可忽略（近似提示，不拦）")

                    # 交互维度：控件清单 + 每个控件的五条命，缺一格就问一次。
                    if INTERACTION_DIMS & set(dims):
                        problems.extend(check_interaction(rid, segment, raw_norm))

                    # 元素生命周期：与维度无关。一句「展示末尾的修改 cell」里
                    # 已经欠了「点了怎么办」，没有交互表也照样欠着。
                    problems.extend(check_element_lifecycle(
                        rid, segment, lc_handled, lc_registered))
                    problems.extend(check_story_value(rid, segment))

                # 枝干覆盖：Happy Path 之外的异常面是需求的一半。只写 Happy Path 的需求，
                # UT 能全绿，交付照样不达标——因为分母里根本没有那些格子。
                mine = [r for r in br_rows if rid in (r.get("适用 RS") or "")]
                if not mine:
                    problems.append(
                        f"{rid} 没有任何枝干（BR）— 只有 Happy Path 的需求不算需求，"
                        "至少补空值/失败/边界中的两类，并标清来源")
                else:
                    covered: set[str] = set()
                    for r in mine:
                        blob = (r.get("触发") or "")
                        for cls in TRIGGER_CLASSES:
                            if trigger_hit(cls, blob):
                                covered.add(cls)
                    need: set[str] = set()
                    for d in set(dims):
                        need |= MUST_TRIGGERS.get(d, set())
                    if "X-NFR" in segment:
                        need |= {"边界"}
                    # 类别靠「触发」列的词表近似识别，判不准语义：写「令牌过期后被拒」
                    # 不会被认成「失败」，写「同一请求再发一遍」不会被认成「重复」。
                    # 硬拦只会逼人往这一列堆类别词。有枝干（上面已拦）是结构要求，
                    # 覆盖得够不够交给模型与评审——这里只提醒。
                    if len(covered) < 2:
                        warn(f"{rid} 的枝干只识别出 {len(covered)} 类触发"
                             "（空/边界/重复/并发/超时/越权/失败）— 与「只有 Happy Path」没有区别；"
                             "异常面已写清只是措辞不同可忽略")
                    missing = need - covered
                    if missing:
                        warn(f"{rid} 的枝干没识别到 " + "、".join(sorted(missing)) +
                             " 类异常（{dims} 通常要有）— 目前只识别出：".format(
                                 dims="/".join(sorted(set(dims)))) +
                             ("、".join(sorted(covered)) or "无") +
                             "；已覆盖只是措辞不同可忽略")

                # 空断言：只有「成功/正常」而没有可观测结果，等于没写验收。
                for line in segment.splitlines():
                    if not re.search(r"(AC|边界|When|If)\s*[:：]", line):
                        continue
                    weak = weak_assert_in(line)
                    if weak and not lexicon.any_term(line, OBSERVABLE_ASSERT):
                        warn(f"{rid} 有一条 Acceptance Criteria 疑似只写到「{weak}」而无任何可观测结果 — "
                             "补上状态码/字段值/条数/日志/异常；若已写清可忽略")


                if "X-NFR" in segment and not QUANTIFIED.search(plain):
                    problems.append(f"{rid} 标了 X-NFR 但无可量化阈值（数字+单位）— "
                                    "「快/稳定/省电」不可验收")
                # 横切标签 X-INTERFACE：契约变更必须交代兼容与回归
                compat_terms = ("兼容", "compatible", "compatibility", "backward compatible",
                                "backwards compatible", "version")
                if "X-INTERFACE" in segment and not (
                        lexicon.any_term(plain, compat_terms) or "REG-" in plain):
                    problems.append(f"{rid} 标了 X-INTERFACE 但无兼容性 AC / REG 回归契约 — "
                                    "跨端契约变更必须证明旧调用方不破")
                # 未打标签但正文出现了质量属性/接口词：**提示，不拦**。
                # 这里判的是"文字里有没有这几个字"，不是"这条需求是不是质量属性"：
                # 「事件先在内存事件对象里合并」、`加密文件夹`、`支持并发下载` 全是
                # 功能需求，命中「内存/加密/并发」却与性能、安全、无障碍无关。
                # 判据一硬拦，写对的人也过不去——而误报的代价不是多写三个字，是教会
                # 用户绕过门禁。真要说清楚的是**标了 X-NFR 就必须量化**：那是自己认领
                # 的义务，量化是它唯一的验收形状，所以那一条（上面）仍然硬拦。
                if "X-INTERFACE" not in plain and lexicon.any_term(plain, INTERFACE_WORDS):
                    if not lexicon.any_term(plain, compat_terms) and "REG-" not in plain:
                        warn(f"{rid} 提到接口/协议变更但未标 X-INTERFACE 且无兼容性 AC — "
                             "确实是契约变更就补标签与回归契约")
                if "X-NFR" not in plain and lexicon.any_term(plain, NFR_WORDS):
                    if not QUANTIFIED.search(plain):
                        hit = lexicon.any_term(plain, NFR_WORDS)
                        warn(f"{rid} 正文出现「{hit}」但未标 X-NFR — 若这条需求确实在讲"
                             "质量属性，补数字+单位并标 X-NFR；若只是功能措辞可忽略")

    # 3. 非目标检查
    if "非目标" not in text:
        problems.append("缺少『非目标』章节 — 明确不做什么是最有效的降歧义手段")

    # 4. 验收映射表检查
    if "验收映射表" not in text:
        problems.append("缺少『验收映射表』")

    # 5. 边界场景检查
    boundary_words = ["边界", "异常", "并发", "超时", "重复", "权限",
                      "boundary", "error", "exception", "concurrent", "timeout",
                      "duplicate", "permission", "failure"]
    if not lexicon.any_term(text, boundary_words):
        warn("未识别到边界/异常场景描述 — 若已有枝干清单覆盖可忽略（近似提示）")

    # 7. 未消解的澄清标记
    open_marks = re.findall(r"\[NEEDS CLARIFICATION[^\]]*\]", prose)
    if open_marks:
        problems.append(f"存在 {len(open_marks)} 个未消解的 [NEEDS CLARIFICATION] — "
                        "澄清回合未完成，G1 不放行")
    confirm_marks = CONFIRMATION_RE.findall(prose)
    if confirm_marks:
        problems.append(f"存在 {len(confirm_marks)} 个未消解的 [NEEDS CONFIRMATION] — "
                        "影响面或查询路径需要人来决定，禁止自行填空")

    # 8. 维度合法性（正文出现非法维度写法）
    bad_dims = re.findall(
        r"D-(?!VISUAL\b|DATA\b|DOMAIN\b|INTERACTION\b|INTERFACE\b|DESIGN\b|LOGIC\b|UI\b)[A-Z]{3,}", prose)
    if bad_dims:
        problems.append(f"存在非法维度标签: {', '.join(sorted(set(bad_dims)))} — "
                        "必须是 D-VISUAL/D-DATA/D-DOMAIN/D-INTERACTION/D-INTERFACE 之一")

    # 9. 设计约束登记（CON-xx）：定义与引用双向一致
    #    旧文档无 CON 时不检查，保证兼容。
    con_defined = set(re.findall(r"\bCON-\d{2,}\b", text))
    if con_defined:
        con_rows = re.findall(r"^\|\s*(CON-\d{2,})\s*\|(.+)$", text, re.M)
        if not con_rows:
            problems.append(
                "正文引用了 CON-xx 但未找到约束登记表 — "
                "约束必须登记为『| CON-01 | 约束内容 | 来源 | 可判定方式 | 被哪些 RS 引用 |』")
        else:
            defined_ids = {cid for cid, _ in con_rows}
            # 引用了但没定义
            for missing in sorted(con_defined - defined_ids):
                problems.append(f"引用了未登记的约束 {missing} — 先补进约束登记表")
            # 定义了但没人引用（或引用列写了不存在的 RS）
            rs_defined = set(re.findall(r"^###\s*((?<![A-Za-z])(?:RS|R)-\d{2,})", text, re.M))
            for cid, row in con_rows:
                cells = [c.strip() for c in row.strip().strip("|").split("|")]
                refs = cells[-1] if cells else ""
                ref_ids = set(re.findall(r"\b(?<![A-Za-z])(?:RS|R)-\d{2,}\b", refs))
                if not ref_ids:
                    problems.append(
                        f"{cid} 未被任何 RS 引用 — 约束是需求的一部分，"
                        "没人引用说明它多余或漏了对应需求")
                else:
                    for rid in sorted(ref_ids - rs_defined):
                        problems.append(
                            f"{cid} 引用了不存在的需求 {rid} — 约束指向了未定义条目")

    # 10. 用户当次加的约束必须有去向（constraints.md 的 C-xx → spec 的 CON）
    #     只有 CON 表内部一致是不够的：CON 可以一条都不写，门禁照样全绿。
    #     这条判的是「人说的那句有没有进规格」，不是「CON 写得对不对」。
    #     旧格式（没有编号）的台账不在此列——没有 ID 就没有可追的东西。
    cons_ids: list[str] = []
    try:
        import paths as _paths                      # noqa: PLC0415
        _cp = _paths.resolve("constraints.md")
        if _cp.exists():
            cons_ids = re.findall(r"^\|\s*(C-\d{2,})\s*\|",
                                  _cp.read_text(encoding="utf-8"), re.M)
    except Exception:                              # 路径解析失败不改变本检查的结论
        cons_ids = []
    if cons_ids:
        con_rows_text = "\n".join(re.findall(r"^\|.*\bCON-\d{2,}\b.*$", text, re.M))
        for cid in dict.fromkeys(cons_ids):
            if cid not in con_rows_text:
                problems.append(
                    f"约束 {cid} 没有对应的 CON 登记 — 用户当次加的约束必须转成 "
                    "『| CON-xx | 约束内容 | 来源写 C-xx | 可判定方式 | 被哪些 RS 引用 |』"
                    "并挂到 RS；不转写，SPEC 之后就没有任何东西替它把关")

    # 11. CHARTER 的验收口径必须有去向（charter.md 的 ACC-xx → spec 的「验收口径承接」）
    #     跟 C-xx → CON 同性质：只验出现与引用，不判口径写得好不好。
    #     `--accept` 给的「怎么算成功」若只停在 charter 里，到 VERIFY 就退化成
    #     「功能正常」这种自我评价。旧 charter 没有「验收口径」小节时跳过（向后兼容）。
    acc_of: dict[str, str] = {}
    try:
        import paths as _paths                      # noqa: PLC0415
        _cp = _paths.resolve("charter.md")
        if _cp.exists():
            _ch = _cp.read_text(encoding="utf-8")
            m = re.search(r"^##\s*验收口径[^\n]*\n(.*?)(?=^##\s|\Z)", _ch, re.M | re.S)
            if m:
                _sec = m.group(1)
                for ln in _sec.splitlines():
                    mm = re.match(r"^\s*[-*+]\s*(ACC-\d{2,})\s*[：:]\s*(.+?)\s*$", ln)
                    if mm:
                        acc_of[mm.group(1)] = mm.group(2)
                if not acc_of and "（未填）" not in _sec and _sec.strip():
                    problems.append(
                        "charter.md 的「验收口径」没有 ACC-xx 编号 — 按 "
                        "`- ACC-01：<口径>` 逐条编号，SPEC 才有可回链的锚点")
    except Exception:                              # 路径解析失败不改变本检查的结论
        acc_of = {}
    if acc_of:
        rs_ids = set(re.findall(r"^###\s*((?<![A-Za-z])(?:RS|R)-\d{2,})", text, re.M))
        mentioned = set(re.findall(r"\bACC-\d{2,}\b", text))
        sm = re.search(r"^##\s*验收口径承接[^\n]*\n(.*?)(?=^##\s|\Z)", text, re.M | re.S)
        if not sm:
            problems.append(
                f"charter 的验收口径（{'、'.join(sorted(acc_of))}）在 SPEC 没有去向 — "
                "加一节「## 验收口径承接」，逐行指向承接它的 RS；"
                "否则到 VERIFY 只剩「功能正常」这种自我评价")
        else:
            acc_rows: dict[str, str] = {}
            for ln in sm.group(1).splitlines():
                mm = re.match(r"^\|\s*(ACC-\d{2,})\s*\|(.*)$", ln)
                if mm:
                    acc_rows[mm.group(1)] = mm.group(2)
            for aid in sorted(acc_of):
                if aid not in acc_rows:
                    problems.append(
                        f"验收口径 {aid} 没有承接行 — 在「验收口径承接」表里写 "
                        "`| ACC-01 | RS-xx | 怎么证明 |`，一条都不许漏")
                    continue
                refs = set(re.findall(r"\b(?<![A-Za-z])(?:RS|R)-\d{2,}\b",
                                      acc_rows[aid]))
                if not refs:
                    problems.append(
                        f"{aid} 的承接行没有指向任何 RS — 验收口径必须落到具体需求上；"
                        "写「已考虑」而不指 RS 不算承接")
                else:
                    for rid in sorted(refs - rs_ids):
                        problems.append(
                            f"{aid} 引用了不存在的需求 {rid} — 承接指向了未定义条目")
            for extra in sorted(mentioned - set(acc_of)):
                problems.append(
                    f"引用了 charter 里没有的验收口径 {extra} — ACC 编号以 charter.md 的「验收口径」为准")

    # 12. 规模纪律（见 SPEC_MAX_CHARS 的注释）
    #     枝干清单是结构化条目，不是散文：它越长越说明需求被想清楚了，不该被字数惩罚。
    #     膨胀风险由 BR_MAX_ROWS 单独兜住。
    #     意图与流程同理：四段流程 + 候选需求账本是"想过"的痕迹，按字数惩罚只会
    #     逼人把它写短，而它正是这一版要补的那一层。
    size_prose = re.sub(r"^##\s*枝干清单[^\n]*\n.*?(?=^##\s|\Z)", "", prose,
                        flags=re.M | re.S)
    size_prose = re.sub(rf"^##\s*(?:{_title_pattern(TF_TITLE)})[^\n]*\n.*?(?=^##\s|\Z)",
                        "", size_prose, flags=re.M | re.S)
    # Flow Views（UJM/UF/SF）同为结构化视图：表格已按行剔除，声明与字段行同 TF 一样是
    # 「按模板写全」的痕迹，不该反过来触发字数上限。
    size_prose = re.sub(rf"^##\s*(?:{_title_pattern(FLOW_VIEW_TITLE)})[^\n]*\n.*?(?=^##\s|\Z)",
                        "", size_prose, flags=re.M | re.S)
    # 表格行不算散文：交互闭环表、约束表、歧义表都是一行一个判断，与枝干清单同性质。
    # 它们膨胀由各自的上限兜住（一个 RS 一张表、BR_MAX_ROWS），不该再被字数惩罚。
    # 不剔掉的话，一条交互维度需求的五列表约 180 字，六七条就吃掉上限的一半——
    # 于是"按门禁要求补齐"和"规格 ≤ 2000 字"直接互斥，模型只能二选一。
    size_prose = re.sub(r"(?m)^\s*\|.*\|\s*$", "", size_prose)
    size = len(re.sub(r"\s", "", size_prose))
    if size > SPEC_MAX_CHARS:
        warn(
            f"规格 {size} 字 > {SPEC_MAX_CHARS} — 规格越长，模型注意力越散、越容易自相矛盾。"
            "把实现细节下沉到 workorders.md（L2 才是它的位置），或按 SL 切片拆成多轮："
            "跨轮片在 SL 表标 `另一轮`，本轮只交付 `本轮改动` 片；"
            "下一轮用同一份 raw.md 重跑（把该片改成本轮改动，从 CHARTER 重新走）")

    if WARNINGS:
        print(f"[WARN] {path} — {len(WARNINGS)} 项提示（不拦放行）:")
        for w in WARNINGS:
            print(f"  - {w}")

    if not problems:
        return 0

    print(f"[SPEC CHECK FAILED] {path} — {len(problems)} 项需要修复:")
    for i, p in enumerate(problems, 1):
        print(f"  {i}. {p}")
    return 1


if __name__ == "__main__":
    from cli import guard_help  # --help 不当作输入文件去裁决，见 cli.py
    guard_help(__doc__)
    sys.exit(main())

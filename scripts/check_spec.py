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
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
VALE_INI = SKILL_ROOT / "assets" / "vale" / ".vale.ini"
VALE_CANDIDATES = [
    os.environ.get("VALE_BIN", ""),
    shutil.which("vale") or "",
    str(SKILL_ROOT / ".tools" / "vale"),
]


# 中文 + 英文模糊词：这些词出现即要求人工确认是否可量化
VAGUE_TERMS = [
    "尽快", "友好", "大概", "尽量", "适当", "合理", "若干", "常见",
    "较好", "良好", "高效", "流畅", "少量", "大量", "尽快", "及时",
    "as soon as possible", "reasonable", "appropriate", "several",
    "user-friendly", "fast", "good enough", "etc.", "and so on",
]

ACCEPTANCE_MARKERS = ["Given ", "When ", "While ", "The ", "- [RS-", "- [R-"]
CONFIRMATION_RE = re.compile(r"\[NEEDS CONFIRMATION[^\]]*\]", re.I)
# 规模纪律：SKILL.md 与 references/stages/SPEC/spec.md 都写着"单份规格 ≤ 2000 字"。
# 1.9.0 及之前这句话没有任何裁决者——文档声明、脚本不管，正是本 skill 自己定义的
# F12（声明存在，机制缺失）。口径：剥掉代码块/行内代码/引用块后按非空白字符计，
# 否则表格分割线与代码符号会被算成"字"，逼人为了过闸门去删格式。
SPEC_MAX_CHARS = 2000
EVIDENCE_MARKER = "证据"
# D-DATA 的读侧必须表态到「查询范围」这一级：只写"能读到/接口返回"不够，
# 那正是 groupIds 那次漏掉过滤逻辑时的措辞。
READ_SCOPE_WORDS = ["过滤", "查询条件", "查询范围", "检索条件", "访问路径", "读取点",
                    "命中范围", "排序依据", "分页口径", "不影响查询"]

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
    "空": ["为空", "空值", "null", "空列表", "不存在", "无值", "缺省", "没有值", "未填"],
    "边界": ["边界", "极值", "上限", "下限", "最大", "最小", "超出", "超过", "刚好", "临界", "满"],
    "重复": ["重复", "幂等", "再次", "二次", "重放", "多次"],
    "并发": ["并发", "同时", "竞态", "并行"],
    "超时": ["超时", "中断", "断网", "重试", "网络失败"],
    "越权": ["越权", "权限", "无权", "跨组", "跨租户", "未授权", "其他用户", "他人", "别的账号"],
    "失败": ["失败", "异常", "报错", "回滚", "降级", "错误码", "拒绝", "抛"],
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
                "一切正常", "可用", "没有问题"]
OBSERVABLE_ASSERT = ["状态码", "退出码", "403", "400", "401", "409", "422", "500", "为空",
                     "不为空", "重试", "幂等", "降级", "回滚", "抛", "记录", "提示", "跳转",
                     "重定向", "等于", "大于", "小于", "不超过", "不写入", "不返回", "只延长",
                     "条数", "计数", "耗时", "p95", "毫秒", "秒内", "字段值", "日志", "拒绝"]

# 正式名 + 旧名兼容（旧名见 references/naming-system.md 迁移表）
# 各维度的强制关键词：AC 正文必须出现其一
DIMENSION_REQUIRED = {
    "D-DATA": ["迁移", "存量", "兼容", "回滚", "回填"],
    "D-VISUAL": ["标注", "色值", "间距", "字号", "设计稿", "走查"],
    "D-DESIGN": ["标注", "色值", "间距", "字号", "设计稿", "走查"],
    "D-INTERACTION": ["加载", "空", "失败", "成功", "四态", "导航", "键盘"],
    "D-UI": ["加载", "空", "失败", "成功", "四态", "导航", "键盘"],
    # 程序化接口（CLI / HTTP / 库 API）：交互态同样是"加载/空/失败/成功"，
    # 但它的形态是退出码、stderr、状态码，不是页面。两者证据强度也不同：
    # 界面要人看，接口可由机器断言。混在一个维度里，CLI 项目只能伪造走查。
    "D-INTERFACE": ["退出码", "stderr", "状态码", "响应", "返回码", "参数"],
    "D-DOMAIN": [],   # 领域规则无强制关键词，失败路径由边界检查覆盖
    "D-LOGIC": [],
}
# 横切标签：X-NFR 必须量化，X-INTERFACE 必须有兼容性交代
NFR_WORDS = ["性能", "耗时", "延迟", "响应时间", "冷启动", "内存", "包体积",
             "功耗", "吞吐", "加密", "无障碍", "VoiceOver"]
QUANTIFIED = re.compile(r"\d+(?:\.\d+)?\s*(?:ms|毫秒|s\b|秒|MB|KB|GB|%|次|个|fps)")
INTERFACE_WORDS = ["协议变更", "接口变更", "破坏性变更", "breaking", "字段兼容",
                   "序列化格式", "跨端契约"]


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

    只按 '### ' 切会让最后一条需求吞掉其后的所有 ## 章节（门禁清单里的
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
INTERACTION_COLS = ("元素", "触发", "成功反馈", "取消/离场", "失败")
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


def check_interaction(rid: str, segment: str) -> list[str]:
    """交互维度的需求必须有一张「元素 × 五条命」的表，且不许留空格。"""
    found = None
    for header, rows in tables_in(segment):
        if "元素" in header and any(("取消" in h or "离场" in h) for h in header):
            found = (header, rows)
            break
    if not found:
        return [f"{rid} 标了交互维度却没有「交互闭环」表 — 至少要有 "
                "| 元素 | 触发 | 成功反馈 | 取消/离场 | 失败 | 五列，一行一个控件。"
                "没有这张表，控件漏了响应、弹窗没有出口这类缺口在文档里是不可见的"]
    header, rows = found
    missing = [c for c in INTERACTION_COLS if c not in header]
    if missing:
        return [f"{rid} 的交互闭环缺列：" + "、".join(missing) +
                " — 按 | 元素 | 触发 | 成功反馈 | 取消/离场 | 失败 | 补齐"]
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
    return problems


def squash(text: str) -> str:
    return re.sub(r"[\s，。；：、,.;:!?？！（）()「」『』`\"']", "", text or "")


def check_br_rows(rows: list[dict[str, str]]) -> list[str]:
    problems: list[str] = []
    if len(rows) > BR_MAX_ROWS:
        problems.append(f"枝干清单 {len(rows)} 条 > {BR_MAX_ROWS} — 枝干过密通常说明"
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
                "计费、法务口径必须有人拍板：改 escalated 并升级，不许自己拿主意")
    return problems


def main() -> int:
    if len(sys.argv) != 2:
        print("用法: python3 check_spec.py <spec.md>")
        return 2

    path = Path(sys.argv[1])
    if not path.exists():
        print(f"[ERROR] 文件不存在: {path}")
        return 2

    text = path.read_text(encoding="utf-8")
    prose = strip_code(text)          # 词汇类检查只看散文，跳过代码块与行内代码
    lines = text.splitlines()
    problems: list[str] = []

    # 1. 散文规则：Vale 优先（跳过代码块、带行列号），未安装时退回内置词表
    vale_hits, vale_note = run_vale(path)
    if vale_note:
        print(f"[WARN] {vale_note}", file=sys.stderr)
    if vale_hits:
        problems.append(
            f"散文规则命中 {len(vale_hits)} 处（Vale，已跳过代码块）: "
            + "；".join(vale_hits))
    else:
        lower = prose.lower()
        found = [t for t in VAGUE_TERMS if t.lower() in lower]
        if found:
            problems.append(f"发现模糊词: {', '.join(sorted(set(found)))} — "
                            "请量化或加入歧义狩猎记录")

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
            # 正文每个需求应有 AC（GWT 或 EARS）、维度标签、证据
            for rid in sorted(defined):
                segment = unit_segment(text, rid)
                has_acceptance = any(m in segment for m in ACCEPTANCE_MARKERS)
                if not has_acceptance:
                    problems.append(f"{rid} 缺少验收标准（Given/When/Then 或 EARS）")
                if EVIDENCE_MARKER not in segment:
                    problems.append(f"{rid} 未写明验收证据")

                # 维度标签检查（正式名 + 旧名兼容）
                dims = re.findall(r"D-(?:VISUAL|DATA|DOMAIN|INTERACTION|INTERFACE|DESIGN|LOGIC|UI)", segment)
                if not dims:
                    problems.append(f"{rid} 缺少变更维度标签"
                                    "（D-VISUAL/D-DATA/D-DOMAIN/D-INTERACTION/D-INTERFACE）")
                else:
                    for d in set(dims):
                        req = DIMENSION_REQUIRED[d]
                        if req and not any(k in segment for k in req):
                            problems.append(
                                f"{rid} 标了 {d} 但缺少该维度的强制 AC 内容"
                                f"（需出现 {'/'.join(req)} 之一）")
                    # 数据类改动最容易漏「查询/读取路径」：加了字段却没改过滤逻辑。
                    # 1.8.0 的真实事故：加 groupIds 只做了迁移与接口模型，查询过滤
                    # 没跟着改，也没人发现——因为它"看起来做完了"（字段通了、库通了）。
                    # 早先的口径是"出现 读/查询/读取 之一即放行"，而「查询接口返回
                    # groupIds」恰好命中这三个字，于是原样漏掉。现在要求**表态查询
                    # 范围是否受影响**：不受影响也要写出来，沉默不算回答。
                    if "D-DATA" in dims and not any(k in segment for k in READ_SCOPE_WORDS):
                        problems.append(
                            f"{rid} 标了 D-DATA 但没说查询范围 — 新增字段会改变"
                            "「谁能查到什么」。写明过滤/查询条件怎么变；确认不受影响就写"
                            "「不影响查询范围」。不确定就写 "
                            "[NEEDS CONFIRMATION: 查询范围] 并升级给人")

                    # 交互维度：控件清单 + 每个控件的五条命，缺一格就问一次。
                    if INTERACTION_DIMS & set(dims):
                        problems.extend(check_interaction(rid, segment))

                # 枝干覆盖：主路径之外的异常面是需求的一半。只写主路径的需求，
                # UT 能全绿，交付照样不达标——因为分母里根本没有那些格子。
                mine = [r for r in br_rows if rid in (r.get("适用 RS") or "")]
                if not mine:
                    problems.append(
                        f"{rid} 没有任何枝干（BR）— 只有主路径的需求不算需求，"
                        "至少补空值/失败/边界中的两类，并标清来源")
                else:
                    covered: set[str] = set()
                    for r in mine:
                        blob = (r.get("触发") or "")
                        for cls, words in TRIGGER_CLASSES.items():
                            if any(w in blob for w in words):
                                covered.add(cls)
                    need: set[str] = set()
                    for d in set(dims):
                        need |= MUST_TRIGGERS.get(d, set())
                    if "X-NFR" in segment:
                        need |= {"边界"}
                    if len(covered) < 2:
                        problems.append(
                            f"{rid} 的枝干只覆盖 {len(covered)} 类触发 — 至少 2 类不同异常面"
                            "（空/边界/重复/并发/超时/越权/失败），否则与「只有主路径」没有区别")
                    missing = need - covered
                    if missing:
                        problems.append(
                            f"{rid} 的枝干没覆盖 " + "、".join(sorted(missing)) +
                            " 类异常（该维度必答）— 目前只有：" +
                            ("、".join(sorted(covered)) or "无") +
                            "。这类漏枝正是「UT 全绿也不代表交付达标」的入口")

                # 空断言：只有「成功/正常」而没有可观测结果，等于没写验收。
                for line in segment.splitlines():
                    if not re.search(r"(AC|边界|When|If)\s*[:：]", line):
                        continue
                    weak = next((w for w in EMPTY_ASSERT if w in line), "")
                    if weak and not any(w in line for w in OBSERVABLE_ASSERT):
                        problems.append(
                            f"{rid} 有一条验收标准只写到「{weak}」而无任何可观测结果 — "
                            "状态码/字段值/条数/日志/异常都没有，这种断言无法区分对错")


                if "X-NFR" in segment and not QUANTIFIED.search(segment):
                    problems.append(f"{rid} 标了 X-NFR 但无可量化阈值（数字+单位）— "
                                    "「快/稳定/省电」不可验收")
                # 横切标签 X-INTERFACE：契约变更必须交代兼容与回归
                if "X-INTERFACE" in segment and not (
                        "兼容" in segment or "REG-" in segment or "版本" in segment):
                    problems.append(f"{rid} 标了 X-INTERFACE 但无兼容性 AC / REG 回归契约 — "
                                    "跨端契约变更必须证明旧调用方不破")
                # 未打标签但正文出现接口/性能信号：提示补标签（不算失败，避免误伤）
                if "X-INTERFACE" not in segment and any(w in segment for w in INTERFACE_WORDS):
                    if "兼容" not in segment and "REG-" not in segment:
                        problems.append(f"{rid} 提到接口/协议变更但未标 X-INTERFACE 且无兼容性 AC")
                if "X-NFR" not in segment and any(w in segment for w in NFR_WORDS):
                    if not QUANTIFIED.search(segment):
                        problems.append(f"{rid} 提到质量属性（性能/安全/无障碍等）但无量化阈值 — "
                                        "请补数字+单位并标 X-NFR")

    # 3. 非目标检查
    if "非目标" not in text:
        problems.append("缺少『非目标』章节 — 明确不做什么是最有效的降歧义手段")

    # 4. 验收映射表检查
    if "验收映射表" not in text:
        problems.append("缺少『验收映射表』")

    # 5. 边界场景检查
    boundary_words = ["边界", "异常", "并发", "超时", "重复", "权限"]
    if not any(w in text for w in boundary_words):
        problems.append("未发现边界/异常场景描述")

    # 6. 空白门禁检查
    if "- [ ]" in text:
        problems.append("存在未勾选的门禁项 — G1 放行前必须全部完成")

    # 7. 未消解的澄清标记
    open_marks = re.findall(r"\[NEEDS CLARIFICATION[^\]]*\]", prose)
    if open_marks:
        problems.append(f"存在 {len(open_marks)} 个未消解的 [NEEDS CLARIFICATION] — "
                        "澄清回合未完成，G1 不放行")
    confirm_marks = CONFIRMATION_RE.findall(prose)
    if confirm_marks:
        problems.append(f"存在 {len(confirm_marks)} 个未消解的 [NEEDS CONFIRMATION] — "
                        "影响面或查询路径需要人来拍板，禁止自行填空")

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

    # 11. 规模纪律（见 SPEC_MAX_CHARS 的注释）
    #     枝干清单是结构化条目，不是散文：它越长越说明需求被想清楚了，不该被字数惩罚。
    #     膨胀风险由 BR_MAX_ROWS 单独兜住。
    size_prose = re.sub(r"^##\s*枝干清单[^\n]*\n.*?(?=^##\s|\Z)", "", prose,
                        flags=re.M | re.S)
    size = len(re.sub(r"\s", "", size_prose))
    if size > SPEC_MAX_CHARS:
        problems.append(
            f"规格 {size} 字 > {SPEC_MAX_CHARS} — 规格越长，模型注意力越散、越容易自相矛盾。"
            "先拆 feature，或把实现细节下沉到 workorders.md（L2 才是它的位置）")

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

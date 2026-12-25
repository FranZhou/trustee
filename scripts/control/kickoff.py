#!/usr/bin/env python3
"""一句话启动：把「一句话 + 需求文档」变成可执行的 loop 起点。

用法:
  python3 kickoff.py intake.md [--feature 名称] [--root .] [--force] [--dry-run]
  python3 kickoff.py --from docs/req.md [--goal ...] [--not-do ...] [--accept ...]
                     [--scope ...] [--constraint ...] [--redline ...]
                     [--mode multi|single] [--acceptance yes|no]

它做四件事，顺序不可交换:
  1. 解析 intake 条件表（由 AI 填，不是由人填）
  2. 判定必答项是否齐备；缺项时只输出「要问什么」，不生成任何文件
  3. 齐备时生成 .trustee/crosscut/CHARTER/charter.md + .trustee/state.json + .trustee/README.md
  4. 打印下一步命令，让 agent 直接从 loopctl.py next 开始

--from 是给人用的最短入口：只给需求原文路径，条件表由脚本生成。
没有它，AI 要先手抄 62 行模板，抄错一个标题就变成「你还缺 4 个必答项」——
把格式错误伪装成内容缺失，是这个入口最贵的失败模式。

为什么缺项要 exit 1 而不是猜:
  "全自动"和"不许发明"是冲突的。唯一的解法是把必答项**前置**——在启动时一次性收齐，
  而不是中途打断。所以本脚本不是绕过门禁，是把门禁提前到第 0 分钟。
  必答项恰好等于"代码里读不出来的东西"：意图、边界、判据。其余全部可由现状勘察得到。
"""

from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_SCRIPTS / d) if d else str(_SCRIPTS)
                for d in ("", "L0", "L1", "L2", "L3", "L4", "AS-IS",
                          "crosscut", "control", "dev", "meta")]
import loopctl  # noqa: E402
import paths  # noqa: E402

# 必答项：代码库读不出来，只能由人给。缺一个就停。
REQUIRED = {
    "需求原文": (
        "没有原文就只能靠转述，转述即改写——L0 一旦被改写，后面五层全建在错的锚点上。",
        "`路径：docs/requirements/xxx.md` 或把原文贴进来（≥ 80 字）",
    ),
    "目标": (
        "目标决定「不做什么」。写不出目标，范围必然蔓延。",
        "一句话，含明确主语：做完之后，<谁> 能 <做什么以前做不到的事>",
    ),
    "不做清单": (
        "不写不做清单等于范围无限。这是防蔓延最有效的单一措施。",
        "至少一条明确排除项，写成 `- 不动 <某模块>`",
    ),
    "验收口径": (
        "这是 L3 验收契约的种子。启动时写不出「怎么算成功」，说明需求还没想清。",
        "可执行命令 + 可量阈值，例：`<test 槽位>` 全绿，且到期日 = 原到期日 + 30 天",
    ),
}

# 可选项：有默认值，默认即接受。默认一律取"不扩大范围"的保守侧。
OPTIONAL_DEFAULTS = {
    "范围边界": "SURVEY 勘察后提案，交付 H2 方案决策卡待批（不预先承诺改动范围）",
    "约束": "无显式约束；兼容性以现有测试基线为准",
    "已知现状": "SURVEY 全量勘察",
    "授权红线": "删/迁移数据、改数据库 schema、加第三方依赖、改 CI、发版、改公开 API",
    "命令约束": "无特定命令限制；以 CHARTER 的实测命令契约为准",
}

# 段标题别名：不同人生成的条件表措辞不同，但语义只有这八项。
# 认不出一个别名就报"缺必答项"，等于把格式问题误诊成内容问题。
FIELD_ALIASES = {
    "需求原文": ("需求原文", "原文", "需求文档", "需求来源", "requirement", "source"),
    "目标": ("目标", "goal", "objective"),
    "不做清单": ("不做清单", "非目标", "不做什么", "non-goals", "out-of-scope"),
    "验收口径": ("验收口径", "Acceptance Criteria", "验收标准", "验收", "acceptance", "done-when"),
    "范围边界": ("范围边界", "范围", "scope"),
    "约束": ("约束", "constraints"),
    "已知现状": ("已知现状", "现状", "current-state"),
    "授权红线": ("授权红线", "红线", "redlines"),
    "命令约束": ("命令约束", "命令限制", "工具约束", "command-policy", "commands"),
}

def raw_text_of(fields: dict[str, str], intake_path: Path, root: Path) -> str:
    """条件表里「需求原文」指向的正文。读不到就退回字段本身，绝不因此中断启动。"""
    val = fields.get("需求原文") or ""
    if PATH_HINT_RE.search(val):
        try:
            _, body = resolve_source(val, intake_path.parent, root)
            return body
        except SystemExit:
            return val
    return val

PLACEHOLDER_RE = re.compile(r"^(\{.*\}|[.…]+|TBD|TODO|待定|待补)\s*$", re.I | re.S)
PATH_HINT_RE = re.compile(r"^(?:路径|文件)[：:]\s*(\S+)\s*$", re.M)
DOC_EXTS = {".md", ".markdown", ".txt", ".rst"}


_SECTION_HEAD_RE = re.compile(r"^##(?!#)\s*(.+?)\s*[:：]?\s*$")


def _alias_of_field(title: str) -> str:
    """标题是不是某个已知字段（走别名表），返回字段名；不是就返回空串。"""
    t = title.strip().lower()
    for field, aliases in FIELD_ALIASES.items():
        if t in {a.lower() for a in aliases}:
            return field
    return ""


def read_field(text: str, name: str) -> str:
    """取 `## name` 段落的正文，到下一个**已知字段**标题为止（标题措辞走别名表）。

    不能见到任意 `##` 就截断：需求原文内联贴进来时自带 `##` 小节标题，按任意 `##` 截
    会把原文截掉甚至截成半句话；代码围栏里的 `##` 也不是段落边界。原文里的二级标题
    只要不是字段别名（如 `## 一、金额`）就不会误判；用围栏包住则连与字段同名的标题也安全。
    """
    lines = text.splitlines()
    aliases = {a.lower() for a in FIELD_ALIASES.get(name, (name,))}
    start = None
    in_fence = False
    for i, ln in enumerate(lines):
        if ln.strip().startswith(("```", "~~~")):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = _SECTION_HEAD_RE.match(ln)
        if m and m.group(1).strip().lower() in aliases:
            start = i + 1
            break
    if start is None:
        return ""
    fence = False
    body: list[str] = []
    for ln in lines[start:]:
        s = ln.strip()
        if s.startswith(("```", "~~~")):
            fence = not fence
            body.append(ln)
            continue
        if not fence:
            m = _SECTION_HEAD_RE.match(ln)
            if m and _alias_of_field(m.group(1)):
                break
        body.append(ln)
    raw = "\n".join(body)
    # 其它字段里的是模板注释，一律去掉；需求原文只去掉段首的模板注释，正文原样保留。
    if name == "需求原文":
        raw = re.sub(r"^\s*(?:<!--.*?-->\s*)+", "", raw, flags=re.S)
    else:
        raw = re.sub(r"<!--.*?-->", "", raw, flags=re.S)
    return raw.strip()


def is_filled(value: str) -> bool:
    if not value.strip():
        return False
    # 模板占位符与"待定"都算没填：留着占位符比留空更危险，它看起来像填过了
    return not PLACEHOLDER_RE.match(value.strip())


def bullets(value: str) -> list[str]:
    """只取真实条目。

    模板里写着 `- {约束}` 时，它是个占位符，不是一条约束——按行数算会把它当已填，
    于是生成 CON-01「{约束}」这种看起来像人话、实际什么都没说的约束。
    """
    out = []
    for ln in value.splitlines():
        s = ln.strip()
        if not s.startswith(("-", "*")):
            continue
        item = s.lstrip("-* ").strip()
        if item and not PLACEHOLDER_RE.match(item):
            out.append(item)
    return out


def bullet_count(value: str) -> int:
    return len(bullets(value))


BINARY_EXTS = {
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".heic",
    ".zip", ".gz", ".tar", ".7z", ".rar",
}


def _read_text_source(cand: Path, rel: str) -> str:
    """按原文原样读入（保留换行与结构）。二进制文件直接拒，不能读成乱码塞进 raw.md。"""
    data = cand.read_bytes()
    if cand.suffix.lower() in BINARY_EXTS or b"\x00" in data:
        raise SystemExit(
            f"[ERROR] 需求原文不是纯文本: {rel}\n"
            "        raw.md 要保留原文结构，不能把二进制直接当文本读。\n"
            "        先把原文转成保留标题/列表/表格结构的文本（Markdown 或 TXT；派生副本注明原件、\n"
            "        工具/时间与复核范围），再用 --from 指向它。")
    return data.decode("utf-8", errors="ignore")


def resolve_source(raw: str, base: Path, root: Path) -> tuple[str, str]:
    """返回 (来源说明, 原文内容)。路径必须真实存在——静默当内联文本会掩盖笔误。"""
    m = PATH_HINT_RE.search(raw)
    if m:
        rel = m.group(1).strip().strip("`'\"")
        for cand in (base / rel, root / rel):
            if cand.exists():
                return str(cand.resolve()), _read_text_source(cand, rel)
        raise SystemExit(f"[ERROR] 需求原文指向的文件不存在: {rel}\n"
                         f"        已尝试 {base / rel} 与 {root / rel}")

    lines = [ln for ln in raw.splitlines() if ln.strip()]
    if len(lines) == 1 and Path(lines[0].strip().strip("`")).suffix.lower() in DOC_EXTS:
        cand = base / lines[0].strip().strip("`")
        if cand.exists():
            return str(cand.resolve()), _read_text_source(cand, lines[0].strip())
        raise SystemExit(f"[ERROR] 疑似文件路径但不存在: {lines[0].strip()}")

    if len(raw.strip()) < 80:
        raise SystemExit("[ERROR] 需求原文作为内联文本太短（< 80 字）。\n"
                         "        要么给文件路径，要么把原文贴完整——半句话的原文等于没有原文。")
    return "（内联，见 intake.md）", raw


def acceptance_items(value: str) -> list[str]:
    """把「验收口径」按条拆开：一行一条，去掉列表符号，空行忽略。

    不按分号再拆——「`swift test --filter RenewalTests` 全绿，且到期日 = 原到期日 + 30 天」
    本来是一条口径，拆成两条反而每条都缺主语。多条口径写多行即可。
    """
    out: list[str] = []
    for ln in (value or "").splitlines():
        s = re.sub(r"^\s*(?:[-*+]\s+|\d+[.、)]\s*)", "", ln).strip()
        if s:
            out.append(s)
    return out


def build_charter(feature: str, fields: dict, source: str, source_text: str,
                  origin: str = "") -> str:
    constraints = bullets(fields.get("约束", ""))
    no_do = bullets(fields.get("不做清单", ""))
    redlines = fields.get("授权红线") or OPTIONAL_DEFAULTS["授权红线"]
    accept = acceptance_items(fields.get("验收口径", ""))
    accept_lines = "\n".join(f"- ACC-{i:02d}：{s}" for i, s in enumerate(accept, start=1)) \
        or "- （未填）"

    # 约束原文可能带 `|`，会破坏表格列数——必须转义，否则这一行被解析器整行丢弃
    safe = [c.replace("|", "\\|") for c in (constraints or ["（未声明显式约束）"])]
    con_rows = "\n".join(
        f"| CON-{i:02d} | {c} | 待分类 | 待定验证方式 | 待挂 RS |"
        for i, c in enumerate(safe, start=1))

    survey_todo = []
    if not fields.get("范围边界"):
        survey_todo.append("改动边界：本次允许触及哪些模块？（intake 未指定，须勘察后提案）")
    if not fields.get("已知现状"):
        survey_todo.append("现状盘点：相关实现落在哪些文件、哪些测试覆盖了它？")
    survey_todo.append("Blast Radius：每个调整项会波及哪些调用方？")
    survey_todo.append("Regression Invariant：哪些既有行为是本次不许破坏的？")
    todo_lines = "\n".join(f"- [ ] {t}" for t in survey_todo)

    plain = re.sub(r"^#{1,6}\s*", "", source_text, flags=re.M)
    summary = re.sub(r"\s+", " ", plain).strip()
    if len(summary) > 240:
        summary = summary[:240] + "…"

    return f"""# CHARTER — {feature}

> 由 `scripts/control/kickoff.py` 从 `intake.md` 生成。可人工编辑；门禁只校验字段是否存在，不校验措辞。

## 需求来源（L0，只读）

- 原文：`{source}`
{f"- 原始出处：{origin}" + chr(10) if origin else ""}- 摘要：{summary}

L0 一经确认即只读。后续任何一层发现需求本身要改，都必须先回到这里并把变更记入下方「变更记录」。

## 来源清单

> 输入不止一份时登记来源、版本与权威序（以人明确指定的为准；保守默认：确认的最新版原文 > 正式评审稿 > 会议记录/聊天 > 口头转述 > OCR 派生副本）。
> OCR / 转录只作派生副本：注明原件路径、工具/时间与逐字复核过的句子；`CL-xx` 的原文片段仍须逐字出自 `raw.md`。
> 见 `references/L0/agents-contract.md`「输入可能不止一份」。

| ID | 来源 | 版本/日期 | 性质 | 权威序 | 落点 |
|---|---|---|---|---|---|
| IN-01 | `{source}` | {datetime.now().strftime('%Y-%m-%d')} | 权威原文 | 1 | `.trustee/L0/CHARTER/raw.md` |

## 冲突裁决

> 多份来源冲突逐条写：按权威序能判的直接裁并留依据；影响方向 / 不可逆取舍升级为选择题。

| ID | 冲突点 | 来源 A | 来源 B | 裁决 | 依据/决定人 |
|---|---|---|---|---|---|
| — | 暂无冲突 | — | — | — | — |

## 目标

{fields.get('目标', '').strip()}

## 不做清单（防蔓延）

{chr(10).join('- ' + x for x in no_do) if no_do else '- （空）'}

## 验收口径

{accept_lines}

> 每条 ACC-xx 必须在 SPEC 的「验收口径承接」里有去向（`check_spec.py` 核对）：
> 用户给的「怎么算成功」停在 charter 里，到 VERIFY 就只剩「功能正常」这种自我评价。

## 授权红线

{redlines}

越过上述任一红线前，必须先升级为人工作选择题；不得以"为了通过门禁"为理由绕过。

## 命令与工具约束

{fields.get('命令约束', '').strip() or OPTIONAL_DEFAULTS['命令约束']}

> 项目若要求用特定 MCP / 工具而不是命令行（例如「不要用 xcodebuild CLI，用 Xcodebuild MCP」），
> 必须写在这里。后续追加约束用 `loopctl.py rule "..."`，不允许只停留在对话里。

## 约束登记

| ID | 约束 | 类别 | 验证方式 | 关联需求 |
|---|---|---|---|---|
{con_rows}

> 这些 CON-xx 会在 SPEC 阶段被 `check_spec.py` 双向校验：已登记必须被引用，被引用必须已登记。

## 术语表

> 长期沉淀区：澄清过的词一条一行，写清定义与来源（哪次升级/工单/日期）。
> 见 `references/L0/agents-contract.md`「CHARTER 的长期沉淀区」；没有就保留「暂无」。

暂无。

## 架构决策（ADR）

> 长期沉淀区：`ADR-xx` 记背景/约束 → 选项 → 决定 → 后果/代价 → 何时复看。
> 只记有来源的决策；追加不改写历史。没有就保留「暂无」。

暂无。

## 通用边界清单

> 长期沉淀区：从升级答复、验证或复盘中长出的边界/失效模式，写触发条件与来源。
> 没有就保留「暂无」。

暂无。

## SURVEY 阶段必须回答的问题

{todo_lines}

## 变更记录

| 日期 | 变更 | 来源 |
|---|---|---|
| {datetime.now().strftime('%Y-%m-%d')} | kickoff 生成初版 | intake.md |
"""


def charter_summary(fields: dict, source: str, source_text: str) -> dict:
    """把「我读到了什么」压成几行，交给 loopctl 渲染成人轨那一页。

    1.3.0 之前这里有一份独立的 build_report()，自己抄了一张阶段表。于是
    `.trustee/README.md`——文档承诺「用户只需要看」的唯一文件——里面写着
    早已改掉的失败预算规则，而且只在 kickoff 那一刻写一次。现在只有一个
    渲染器（loopctl.render_view），它的每个数字都从 state 现算。
    """
    def one(v: str) -> str:
        return (v or "").strip().replace("\n", "<br>")

    return {
        "source": source,
        "chars": len(source_text.strip()),
        "goal": one(fields.get("目标")),
        "not_do": len(bullets(fields.get("不做清单") or "")),
        "accept": one(fields.get("验收口径")),
        "scope": one(fields.get("范围边界") or OPTIONAL_DEFAULTS["范围边界"]),
        "constraints": len(bullets(fields.get("约束") or "")),
        "known": one(fields.get("已知现状") or OPTIONAL_DEFAULTS["已知现状"]),
        "redline": one(fields.get("授权红线") or OPTIONAL_DEFAULTS["授权红线"]),
        "cmd": one(fields.get("命令约束") or OPTIONAL_DEFAULTS["命令约束"]),
    }


def _rel_to(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def _is_unfilled_skeleton(path: Path) -> bool:
    """这份 intake.md 是否仍是 kickoff 自己写的空骨架：四个必答段落全空。

    只认带生成标记的文件；人手写的 intake 一律视为"有内容"。
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return False
    if "由 `scripts/control/kickoff.py --from` 生成" not in text:
        return False
    # 「需求原文」由 --from 自动填入路径，不算人填的内容；
    # 其余三项只要有一项非空，就说明有人动过，不能再覆盖。
    return all(not is_filled(read_field(text, name))
               for name in REQUIRED if name != "需求原文")


def render_intake(feature: str, doc_ref: str, values: dict) -> str:
    """生成标准条件表。缺的项留空——空着能被门禁发现，写占位符反而会被当已填。"""
    def one(title: str, body: str) -> str:
        body = (body or "").strip()
        return f"## {title}\n\n{body}\n" if body else f"## {title}\n\n"

    def many(title: str, items: list) -> str:
        items = [x.strip() for x in (items or []) if x and x.strip()]
        body = "\n".join(f"- {x}" for x in items)
        return f"## {title}\n\n{body}\n" if body else f"## {title}\n\n"

    parts = [
        f"# INTAKE — {feature}",
        "> 由 `scripts/control/kickoff.py --from` 生成。空着的段落就是脚本接下来要问你的那几项。",
        one("需求原文", f"路径：{doc_ref}"),
        one("目标", values.get("目标", "")),
        many("不做清单", values.get("不做清单", [])),
        one("验收口径", values.get("验收口径", "")),
        one("范围边界", values.get("范围边界", "")),
        many("约束", values.get("约束", [])),
        one("已知现状", values.get("已知现状", "")),
        one("授权红线", values.get("授权红线", "")),
        one("命令约束", values.get("命令约束", "")),
    ]
    return "\n".join(parts)


def render_sources() -> str:
    """sources.md 骨架：三小节先铺好，按当前会话清点结果在原位填。

    为什么由 kickoff 铺而不是让 AI 照模板手抄：calcure 实跑里手写 sources.md
    连漏三次小节标题（「可用外部能力」「取用记录」「冲突与裁决」），门禁连拒 5 次
    升级。说明文字看过就忘，小节标题得钉在文件里——清点结果留空由门禁问，
    骨架本身就替它把结构保住。
    """
    return "\n".join([
        "# SOURCES — 外部能力接入",
        "",
        "> 由 `scripts/control/kickoff.py` 生成骨架。按当前会话清点 skill / MCP / 工具后",
        "> 在原位填下面三节（保留 `##` 标题，删掉「待填」行）。没有可用能力时写一行",
        "> `- 无可用外部能力（已核对当前会话的 skill / MCP 列表）`，并删掉清单表。",
        "",
        "## 可用外部能力",
        "",
        "> 待填：清单表（| ID | 类型 | 名称 / 工具 | 能提供什么 | 可用性 | 取用边界 |）",
        "> 或一行「- 无可用外部能力（已核对当前会话的 skill / MCP 列表）」。",
        "",
        "## 取用记录",
        "",
        "> 待填：逐条登记 U-xx（| ID | 来源 | 取到的信息 | 落点 | 采用/拒绝 | 理由 |），",
        "> 或一行「- 未取用：{为什么这些可用能力这次用不上}」。",
        "",
        "## 冲突与裁决",
        "",
        "> 待填：「- 无冲突：{为什么外部信息与本轮原文、约束、仓库现状一致}」或逐条裁决。",
        "",
    ])


def main() -> int:
    ap = argparse.ArgumentParser(description="一句话启动：intake → charter + state + 报告")
    ap.add_argument("intake", nargs="?", help="填好的 intake.md 路径")
    ap.add_argument("--from", dest="from_doc", default="",
                    help="从需求原文直接生成 intake.md（最短入口，人不必手抄模板）")
    ap.add_argument("--goal", default="", help="--from 用：目标，一句话含主语")
    ap.add_argument("--not-do", action="append", default=[], help="--from 用：不做清单，可重复")
    ap.add_argument("--accept", default="", help="--from 用：验收口径，命令 + 阈值")
    ap.add_argument("--scope", default="", help="--from 用：范围边界（可留空，由 SURVEY 提案）")
    ap.add_argument("--constraint", action="append", default=[], help="--from 用：约束，可重复")
    ap.add_argument("--current", default="", help="--from 用：已知现状（可留空）")
    ap.add_argument("--redline", default="", help="--from 用：授权红线（留空取默认）")
    ap.add_argument("--command-policy", default="", help="--from 用：命令/工具约束，如「用 Xcodebuild MCP，不用 xcodebuild CLI」")
    ap.add_argument("--mode", choices=list(loopctl.MODES), default=loopctl.DEFAULT_MODE,
                    help="执行模式：single 单 agent（未显式选择时的保守默认）/ multi 多身份 subagent"
                         "（各角色独立上下文、互相比对与上报）。启动时必须先问用户再传，不要替用户选")
    ap.add_argument("--acceptance", choices=list(loopctl.ACCEPTANCE_PLANS),
                    default=loopctl.DEFAULT_ACCEPTANCE_PLAN,
                    help="DONE 后是否让未参与实现的独立 subagent 再做一次验收：yes / no（默认不做）。"
                         "启动时与 --mode 一起问用户")
    ap.add_argument("--intake-out", default="", help="--from 生成的条件表路径，默认 .trustee/L0/CHARTER/intake.md")
    ap.add_argument("--origin", default="",
                    help="--from 用：原文出处（Confluence 链接 / Jira 工单号）。"
                         "只记元数据，不做实时同步——快照仍是本地那份文件")
    ap.add_argument("--feature", default="", help="功能名；默认取 intake 的 H1 或文件名")
    ap.add_argument("--root", default=".", help="项目根（生成 .trustee/ 的位置）")
    ap.add_argument("--force", action="store_true", help="覆盖已有 state.json / intake.md")
    ap.add_argument("--dry-run", action="store_true", help="只判定与预览，不落盘")
    args = ap.parse_args()

    root = Path(args.root).expanduser().resolve()

    if args.from_doc:
        if args.intake:
            print("[ERROR] --from 与 intake 路径只能二选一：\n"
                  "        --from 从原文生成条件表；给 intake 路径则直接判定那份表。", file=sys.stderr)
            return 2
        # 不抓网页：启动时联网会让这次运行不可复现（权限、改版、离线都变数），
        # 而 L0 的全部价值恰恰是"每一轮读到的都是同一份字节"。所以只认本地快照，
        # Jira/Confluence 的出处用 --origin 记在 charter 里，供人回溯到原文。
        if re.match(r"^https?://", args.from_doc.strip()):
            print("[ERROR] --from 只接受本地文件，不抓网址：\n"
                  "        先把需求导出成文件（如 docs/req.md），再\n"
                  f"        kickoff.py --from docs/req.md --origin '{args.from_doc.strip()}'\n"
                  "        快照进 raw.md，出处记进 charter——同一轮才能重放出同样的字节。",
                  file=sys.stderr)
            return 2
        doc = Path(args.from_doc).expanduser()
        if not doc.is_absolute() and not doc.exists():
            doc = root / args.from_doc
        if not doc.exists():
            print(f"[ERROR] 需求原文不存在: {args.from_doc}", file=sys.stderr)
            return 2
        rel_doc = _rel_to(doc.resolve(), root)
        doc_text = doc.read_text(encoding="utf-8", errors="ignore")
        h1 = re.search(r"^#\s+(.+?)\s*$", doc_text, re.M)
        feature = args.feature or (h1.group(1).strip() if h1 else Path(args.from_doc).stem)
        text = render_intake(feature, rel_doc, {
            "目标": args.goal, "不做清单": args.not_do, "验收口径": args.accept,
            "范围边界": args.scope, "约束": args.constraint,
            "已知现状": args.current, "授权红线": args.redline,
            "命令约束": args.command_policy,
        })
        intake_path = Path(args.intake_out).expanduser() if args.intake_out else paths.target("intake.md", root)
        if intake_path.exists() and not args.force:
            # 上一次 --from 只写了空骨架（因为缺必答项），这次补齐参数重跑：
            # 覆盖自己刚生成的骨架是正常的两步操作，不该被自己的产物挡住。
            # 但已经有人往里填过内容就必须拦——那才叫"两份条件表对不上"。
            if _is_unfilled_skeleton(intake_path):
                print(f"[INFO] 覆盖上次生成的空条件表: {intake_path}")
            else:
                print(f"[ERROR] {intake_path} 已存在且已有内容。加 --force 覆盖，或直接编辑它后按 intake 路径运行——\n"
                      f"        别让两次启动各写一份条件表，两份一定对不上。", file=sys.stderr)
                return 2
        if not args.dry_run:
            intake_path.parent.mkdir(parents=True, exist_ok=True)
            intake_path.write_text(text, encoding="utf-8")
            print(f"[OK] 条件表已生成: {intake_path}")
    else:
        if not args.intake:
            print("[ERROR] 需要 intake 路径，或用 --from <需求原文> 直接生成。\n"
                  "        例：kickoff.py --from docs/requirements/renewal.md --goal ... --accept ...",
                  file=sys.stderr)
            return 2
        intake_path = Path(args.intake).expanduser()
        if not intake_path.exists() and intake_path.name in paths.ARTIFACT_NAMES:
            # 兼容旧写法：SKILL.md / README 与存量项目都还在写 `kickoff.py intake.md`，
            # 新布局里它在 .trustee/L0/CHARTER/。裸文件名一律交给 paths 解析，
            # 位置变了但命令不用改——否则升级一次布局就教坏一次用户。
            intake_path = paths.resolve(intake_path.name, root)
        if not intake_path.exists():
            print(f"[ERROR] intake 不存在: {intake_path}\n"
                  f"        新布局下它的位置是 {paths.display('intake.md', root)}",
                  file=sys.stderr)
            return 2
        text = intake_path.read_text(encoding="utf-8")
        h1 = re.search(r"^#\s*INTAKE\s*[—\-]+\s*(.+?)\s*$", text, re.M)
        feature = args.feature or (h1.group(1).strip() if h1 else intake_path.stem)

    fields = {k: read_field(text, k) for k in list(REQUIRED) + list(OPTIONAL_DEFAULTS)}

    # 一个段都没认出来 → 是格式问题，不是内容问题。误诊成"你缺四项"会让人重填一遍表。
    if not any(fields.values()):
        print("[ERROR] 没有识别到任何条件表段落——这是格式问题，不是你少填了内容。\n")
        print("  条件表需要 `## 二级标题`，标题名用下列任一（别名均可）：")
        for k in list(REQUIRED) + list(OPTIONAL_DEFAULTS):
            print(f"    ## {k}      别名：{', '.join(FIELD_ALIASES[k])}")
        print("\n  用 --from <需求原文> 可自动生成一份合规的条件表。")
        return 2

    missing = [k for k in REQUIRED if not is_filled(fields[k])]
    # 不做清单必须是真条目：写"无"等于没写，写一句话也不构成排除项
    # 约束同样是"写了占位符等于没写"：占位符留下的 CON 会让 SPEC 阶段双向校验失效
    if "约束" not in missing and fields["约束"] and not bullets(fields["约束"]):
        fields["约束"] = ""
    if "不做清单" not in missing and bullet_count(fields["不做清单"]) == 0:
        missing.append("不做清单")
        fields["不做清单"] = ""

    if missing:
        produced = "只生成了 intake.md" if args.from_doc else "未生成任何文件"
        print(f"[BLOCKED] {feature}：还缺 {len(missing)} 个必答项；{produced}。\n")
        print("这些项代码库里读不出来，只能你定：\n")
        for i, name in enumerate(missing, 1):
            why, how = REQUIRED[name]
            print(f"  {i}. {name}")
            print(f"     为什么必答：{why}")
            print(f"     怎么写：{how}")
        # 已经进了必答项的不能再列进「有默认值」：同一项两处相反说法，人只会照后一处办。
        defaults = [k for k in OPTIONAL_DEFAULTS
                    if not is_filled(fields[k]) and k not in missing]
        if defaults:
            print(f"\n其余 {len(defaults)} 项已有默认值，说一句「默认」即可接受：")
            for k in defaults:
                print(f"  - {k}：{OPTIONAL_DEFAULTS[k]}")
        if args.from_doc:
            flags = {"目标": "--goal", "不做清单": "--not-do", "验收口径": "--accept"}
            hints = []
            for k in missing:
                if k in flags:
                    hints.append(f'{flags[k]} "..."')
            if hints:
                print(f"\n补齐只需加参数重跑：{' '.join(hints)}")
        else:
            print(f"\n补完 `{intake_path}` 后重跑同一条命令。")
        return 1

    source, source_text = resolve_source(fields["需求原文"], intake_path.parent, root)
    paths.ensure_layout(root)
    # L0 只读锚是一份项目内副本 + 机器指纹。原文可能在项目外，或后来被改写；
    # 没有副本就无法回答"判断是基于哪一版原文"。
    raw_path = paths.target("raw.md", root)
    # 按字节写回：保留原文的换行（\r\n）与首尾空白，raw.md 才是原文的快照而不是重排件。
    raw_path.write_bytes(source_text.encode("utf-8"))
    l0_anchor = {
        "path": str(raw_path.resolve()),
        "origin": source,
        "sha256": hashlib.sha256(raw_path.read_bytes()).hexdigest(),
        "bytes": len(raw_path.read_bytes()),
    }

    charter = build_charter(feature, fields, source, source_text,
                            (args.origin or "").strip())

    if args.dry_run:
        print(f"[DRY-RUN] {feature}：必答项齐备，将生成 4 个文件")
        print(f"  {paths.target('charter.md', root)}")
        print(f"  {paths.target('sources.md', root)}（外部能力清点骨架）")
        print(f"  {paths.state_file(root)}")
        print(f"  {paths.trustee_file('README.md')}（人轨入口，由 state 渲染）")
        return 0

    loopctl.set_root(root)
    if loopctl.STATE_FILE.exists() and not args.force:
        print(f"[SKIP] {loopctl.STATE_FILE} 已存在；确需重建加 --force（会丢掉已有的失败计数与历史）")
        return 1

    paths.target("charter.md", root).write_text(charter, encoding="utf-8")
    # 已存在的 sources.md 可能已经是清点结果或用户补充登记，不覆盖。
    sources_path = paths.target("sources.md", root)
    if not sources_path.exists():
        sources_path.write_text(render_sources(), encoding="utf-8")

    # 不碰用户的 .gitignore。
    # 一次运行的产物都在 .trustee/ 里，但「它该不该进版本库」是项目的决定：有人把
    # spec / traceability 当团队资产提交，有人只想留本地。我们只告知存在这个选择，
    # 不替它改契约文件——悄悄往别人的 .gitignore 写一行，本身就是未被声明的副作用。
    print(f"  [提示] 本次产物都在 {paths.TRUSTEE_DIR}/。是否进版本库由你决定："
          f"要留在本地就自行在 .gitignore 加一行 \"{paths.TRUSTEE_DIR}/\"（本工具不会替你改）")

    state = {
        "version": 1,
        "feature": feature,
        "state": "CHARTER",
        "attempts": {},
        "deny": {},
        "gates": {},
        "escalation": None,
        "rules": [],
        "history": [],
        "intake": str(intake_path.resolve()),
        "l0": l0_anchor,
        # 执行模式（single / multi）与 DONE 后的独立验收选择（yes / no）都由启动时
        # 用户选定；未显式选择取保守侧（single / no）。
        "mode": args.mode,
        "acceptance_plan": args.acceptance,
        "acceptance": None,
        # 「我读到了什么」只在这里留摘要；页面由 loopctl.render_view 渲染，
        # 否则同一张表会有两个作者，改一处漏一处。
        "charter": charter_summary(fields, source, source_text),
    }
    loopctl.log(state, "init", feature=feature, source="kickoff", mode=args.mode,
                acceptance_plan=args.acceptance)
    loopctl.save(state)

    print(f"[OK] {feature} → CHARTER（mode={args.mode}：{loopctl.MODE_LABEL[args.mode]}；"
          f"独立验收={args.acceptance}：{loopctl.ACCEPTANCE_PLAN_LABEL[args.acceptance]}）")
    print(f"  charter.md          {paths.target('charter.md', root)}")
    print(f"  sources.md          {paths.target('sources.md', root)}（已铺骨架：按当前会话清点填三节）")
    print(f"  人轨入口            {paths.trustee_file('README.md')}")
    print(f"  state.json          {loopctl.STATE_FILE}")
    scripts_dir = Path(__file__).resolve().parent
    print(f"\n下一步：python3 {scripts_dir / 'loopctl.py'} next")
    print(f"启动门禁：{loopctl.gate_hint('CHARTER')}（gate 会自己跑工具链探针）")
    print("可选补充：一开始想不起来也没关系——途中想起其他 skill / MCP / codegraph 等上下文工具，"
          "随时说一句「可以用 X 查 Y」，AI 当场用 loopctl.py source 记进 sources.md，next 每阶段点名。")
    return 0


if __name__ == "__main__":
    sys.exit(main())

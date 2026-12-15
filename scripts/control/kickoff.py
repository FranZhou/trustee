#!/usr/bin/env python3
"""一句话启动：把「一句话 + 需求文档」变成可执行的 loop 起点。

用法:
  python3 kickoff.py intake.md [--feature 名称] [--root .] [--force] [--dry-run]
  python3 kickoff.py --from docs/req.md [--goal ...] [--not-do ...] [--accept ...]
                     [--scope ...] [--constraint ...] [--redline ...]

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
    "交付端": "单端（原文没有提到第二个端）",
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
    "交付端": ("交付端", "端", "本轮交付端", "surface", "surfaces"),
    "验收口径": ("验收口径", "验收标准", "验收", "acceptance", "done-when"),
    "范围边界": ("范围边界", "范围", "scope"),
    "约束": ("约束", "constraints"),
    "已知现状": ("已知现状", "现状", "current-state"),
    "授权红线": ("授权红线", "红线", "redlines"),
    "命令约束": ("命令约束", "命令限制", "工具约束", "command-policy", "commands"),
}

# 交付端的信号词。**一段原文里出现两个以上端的信号，就必须有人回答本仓库是哪一端**——
# 这不是 AI 该猜的事：猜错的代价是整篇 AC 按别端的视角写，而 AC 单看都成立，
# 错在「实现的是别人的活」，到 VERIFY 才发现时返工面已经铺开。
# 只在原文出现两个以上端时才问；单端项目一句都不多问，否则启动成本会被这一项吃掉。
SURFACE_SIGNALS = {
    "客户端": ("客户端", "移动端", "桌面端", "iOS", "Android", "安卓", "小程序", "App",
             "设备", "本地", "Native", "宿主", "WebView", "JSBridge", "jsbridge"),
    "服务端": ("服务端", "后端", "后端服务", "server", "接口服务"),
    "Web 端": ("web", "H5", "前端", "网页", "浏览器", "页面"),
    "管理端": ("管理后台", "管理端", "运营后台", "后台管理", "CMS"),
    "开放接口": ("开放平台", "开放接口", "OpenAPI", "第三方对接"),
}


def _signal_hit(raw: str, word: str) -> bool:
    """英文短词按词边界比，中文按子串比。

    词边界不是洁癖：`app` 直接子串命中 "happen"/"applied"，一个与端无关的英文词
    就能把单端项目拖进「跨端」问询里；反过来 `web` 又常以 `web 端`/`WebView` 出现，
    所以查的是边界内出现，而不是整段等于。
    """
    if word.isascii():
        return re.search(rf"\b{re.escape(word)}\b", raw, re.I) is not None
    return word in raw


def surfaces_in(raw: str) -> list[str]:
    """原文提到的交付端。只认信号词，不做语义判断——它的用途是决定「要不要问人」。"""
    return [name for name, words in SURFACE_SIGNALS.items()
            if any(_signal_hit(raw, w) for w in words)]


def surface_question(ends: list[str]) -> tuple[str, str]:
    """跨端需求的问法：把检测到的端逐个报出来，人只需要指一下。"""
    hit = "、".join(ends)
    return (
        f"需求原文同时提到 {hit} 这 {len(ends)} 个端 —— 本仓库是哪一端，代码库里读不出来，"
        "只能你定。猜错的代价是整篇 AC 按别端的视角写，而每条 AC 单看都成立，"
        "错在「实现的是别人的活」",
        f"`## 交付端` 下写一个端名（如「{ends[0]}」），或用 `--surface {ends[0]}`；"
        "其余端的条款在条款账本里记 `他端: <端名>`，"
        "并在 spec 的「交付边界」里写清依赖谁的什么契约、本端负责哪几步，"
        "`check_spec.py` 会按「链路步骤」表核对",
    )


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


def read_field(text: str, name: str) -> str:
    """取 `## name` 段落的正文，到下一个 `##` 为止。标题措辞走别名表。"""
    for alias in FIELD_ALIASES.get(name, (name,)):
        m = re.search(rf"^##\s*{re.escape(alias)}\s*[:：]?\s*$\n(.*?)(?=^##\s|\Z)",
                      text, flags=re.M | re.S | re.I)
        if m:
            body = re.sub(r"<!--.*?-->", "", m.group(1), flags=re.S)
            return body.strip()
    return ""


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


def resolve_source(raw: str, base: Path, root: Path) -> tuple[str, str]:
    """返回 (来源说明, 原文内容)。路径必须真实存在——静默当内联文本会掩盖笔误。"""
    m = PATH_HINT_RE.search(raw)
    if m:
        rel = m.group(1).strip().strip("`'\"")
        for cand in (base / rel, root / rel):
            if cand.exists():
                text = cand.read_text(encoding="utf-8", errors="ignore")
                return str(cand.resolve()), text
        raise SystemExit(f"[ERROR] 需求原文指向的文件不存在: {rel}\n"
                         f"        已尝试 {base / rel} 与 {root / rel}")

    lines = [ln for ln in raw.splitlines() if ln.strip()]
    if len(lines) == 1 and Path(lines[0].strip().strip("`")).suffix.lower() in DOC_EXTS:
        cand = base / lines[0].strip().strip("`")
        if cand.exists():
            return str(cand.resolve()), cand.read_text(encoding="utf-8", errors="ignore")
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
    survey_todo.append("影响半径：每个调整项会波及哪些调用方？")
    survey_todo.append("回归不变式：哪些既有行为是本次不许破坏的？")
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
        one("交付端", values.get("交付端", "")),
        one("验收口径", values.get("验收口径", "")),
        one("范围边界", values.get("范围边界", "")),
        many("约束", values.get("约束", [])),
        one("已知现状", values.get("已知现状", "")),
        one("授权红线", values.get("授权红线", "")),
        one("命令约束", values.get("命令约束", "")),
    ]
    return "\n".join(parts)


def main() -> int:
    ap = argparse.ArgumentParser(description="一句话启动：intake → charter + state + 报告")
    ap.add_argument("intake", nargs="?", help="填好的 intake.md 路径")
    ap.add_argument("--from", dest="from_doc", default="",
                    help="从需求原文直接生成 intake.md（最短入口，人不必手抄模板）")
    ap.add_argument("--goal", default="", help="--from 用：目标，一句话含主语")
    ap.add_argument("--not-do", action="append", default=[], help="--from 用：不做清单，可重复")
    ap.add_argument("--accept", default="", help="--from 用：验收口径，命令 + 阈值")
    ap.add_argument("--surface", default="",
                    help="--from 用：本仓库是哪一端（客户端 / 服务端 / 管理端 / 开放接口）；"
                         "原文横跨多个端时必填，否则启动会停下来问")
    ap.add_argument("--scope", default="", help="--from 用：范围边界（可留空，由 SURVEY 提案）")
    ap.add_argument("--constraint", action="append", default=[], help="--from 用：约束，可重复")
    ap.add_argument("--current", default="", help="--from 用：已知现状（可留空）")
    ap.add_argument("--redline", default="", help="--from 用：授权红线（留空取默认）")
    ap.add_argument("--command-policy", default="", help="--from 用：命令/工具约束，如「用 Xcodebuild MCP，不用 xcodebuild CLI」")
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
            "交付端": args.surface, "范围边界": args.scope, "约束": args.constraint,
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

    # 原文横跨多个端时必须人答「本仓库是哪一端」。这一项默认值只在单端需求上成立，
    # 而猜错的代价在 SPEC 阶段完全不可见：AC 一条条看都成立，做的是别人的活。
    ends = surfaces_in(raw_text_of(fields, intake_path, root))
    if len(ends) >= 2 and not is_filled(fields.get("交付端", "")) and "交付端" not in missing:
        missing.append("交付端")

    if missing:
        produced = "只生成了 intake.md" if args.from_doc else "未生成任何文件"
        print(f"[BLOCKED] {feature}：还缺 {len(missing)} 个必答项；{produced}。\n")
        print("这些项代码库里读不出来，只能你定：\n")
        for i, name in enumerate(missing, 1):
            why, how = REQUIRED[name] if name in REQUIRED else surface_question(ends)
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
                if k == "交付端" and ends:
                    hints.append(f'--surface "{ends[0]}"')   # 端名可能带空格，给个能直接抄的值
                elif k in flags:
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
    raw_path.write_text(source_text, encoding="utf-8")
    l0_anchor = {
        "path": str(raw_path.resolve()),
        "origin": source,
        "sha256": hashlib.sha256(raw_path.read_bytes()).hexdigest(),
        "bytes": len(raw_path.read_bytes()),
    }

    charter = build_charter(feature, fields, source, source_text,
                            (args.origin or "").strip())

    if args.dry_run:
        print(f"[DRY-RUN] {feature}：必答项齐备，将生成 3 个文件")
        print(f"  {paths.target('charter.md', root)}")
        print(f"  {paths.state_file(root)}")
        print(f"  {paths.trustee_file('README.md')}（人轨入口，由 state 渲染）")
        return 0

    loopctl.set_root(root)
    if loopctl.STATE_FILE.exists() and not args.force:
        print(f"[SKIP] {loopctl.STATE_FILE} 已存在；确需重建加 --force（会丢掉已有的失败计数与历史）")
        return 1

    paths.target("charter.md", root).write_text(charter, encoding="utf-8")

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
        # 「我读到了什么」只在这里留摘要；页面由 loopctl.render_view 渲染，
        # 否则同一张表会有两个作者，改一处漏一处。
        "charter": charter_summary(fields, source, source_text),
    }
    loopctl.log(state, "init", feature=feature, source="kickoff")
    loopctl.save(state)

    print(f"[OK] {feature} → CHARTER")
    print(f"  charter.md          {paths.target('charter.md', root)}")
    print(f"  人轨入口            {paths.trustee_file('README.md')}")
    print(f"  state.json          {loopctl.STATE_FILE}")
    scripts_dir = Path(__file__).resolve().parent
    print(f"\n下一步：python3 {scripts_dir / 'loopctl.py'} next")
    print(f"启动门禁：{loopctl.gate_hint('CHARTER')}（gate 会自己跑工具链探针）")
    return 0


if __name__ == "__main__":
    sys.exit(main())

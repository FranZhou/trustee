#!/usr/bin/env python3
"""交付前回看：拿需求原文逐条核对交付物，而不是核对 spec。

用法: python3 check_backcheck.py <backcheck.md> <traceability.md> [--source <原文>]

为什么需要这一道 —— 它是全流程唯一的外部锚点:
  SPEC 之后的每一道门禁都是文档对文档：check_spec 看格式、check_units 看指针、
  rollup 看覆盖、review B 看 GWT 是否偏离 L0。它们共同的前提是「spec 已经把原文
  说全了」，而漏需求恰恰发生在这一步。原文一旦被自己的解释替代，后面再严也只是在
  自洽的圈里打转。回看强制回到 raw.md：不看 spec，只看原文和能跑的交付物。

四条规则都只判「有没有真的回去看」，不判「看得准不准」:
  1. 每条 RQ 都要有结论，RQ 集合与追溯矩阵一致 —— 少一条就是漏看了。
  2. 「原文锚点」必须逐字出现在 raw.md + change-log.md。这是「读过原文」唯一的
     机器证据；凭印象转述的句子会在这一步露出来。变更记录也算原文，因为 amend
     追加的需求同样是「人给的」，只是给得更晚。
  3. 「成立」与「有缺口」互相矛盾；「部分/不成立」必须写回写去向 —— 否则
     发现的问题只停在文档里，进度条照样绿。
  4. 「验证方式」必须有具体指针（真实存在的路径或命令），「已实现/符合需求」
     不算 —— 那只是把结论换个说法再说一遍。
  5. 「回看结论」必须回答「目标复核」：charter 的一句话 goal 现在成立吗——
     「成立 / 部分成立 / 不成立 — <证据锚点>」；非「成立」必须写处理去向
     （`处理：回写 <位置>` 或 `处理：升级 <问题>`）—— 逐条 RQ 成立只证明需求
     做到了，回答不了「最初要的那个结果发生了吗」。

不判断结论对不对：判断诚实与否是人的事，脚本只保证它没法空手过关。
失败才输出，成功静默。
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
import paths  # noqa: E402
import lexicon  # noqa: E402

FIELDS = ("原文锚点", "现在成立吗", "验证方式", "缺口", "回写")
VERDICTS = {"成立", "部分", "不成立"}
# 正文结论的中英写法 → 内部规范值；语义判断由模型做，脚本只认它落到哪一档。
VERDICT_ALIASES = {
    "成立": ("成立", "true", "holds", "holds true", "met", "passed", "yes"),
    "部分": ("部分", "partial", "partially", "partly", "partially holds"),
    "不成立": ("不成立", "false", "fails", "failed", "does not hold",
               "doesn't hold", "not met", "no"),
}
NONE_WORDS = {"", "-", "—", "–", "无", "none", "n/a", "na", "无缺口",
              "待补", "tbd", "…", "...", "no gap", "not applicable"}
PLACEHOLDERS = {"", "-", "—", "待补", "tbd", "todo", "…", "...", "无",
                "none", "n/a", "na"}

# 回写必须落到 SPEC 的某个具体位置：条目升版、需求条目、或变更记录。
# 只写「已回写」不行 —— 那和「已实现」是同一句空话。
WRITEBACK_RE = re.compile(r"(?:RS|RQ)-\d+(?:@\d+)?")

PATH_EXT_RE = re.compile(
    r"\.(?:py|ts|tsx|js|jsx|mjs|go|rs|java|kt|kts|swift|m|mm|sql|sh|json|ya?ml|toml|md|txt|xml)$")


def norm(text: str) -> str:
    """比对用归一：去掉空白、反引号、强调符号。原文与锚点都走同一把尺子。"""
    return re.sub(r"[\s`*_>「」【】]+", "", text or "")


def is_none(value: str | None) -> bool:
    v = (value or "").strip().strip("`").lower()
    return v in NONE_WORDS


def parse_blocks(text: str) -> list[tuple[str, list[str]]]:
    """按 `## ` 切分。回看的每一条 RQ 与结论都是一个小节。"""
    blocks: list[tuple[str, list[str]]] = []
    title, buf = None, []
    for line in text.splitlines():
        if line.startswith("## "):
            if title is not None:
                blocks.append((title, buf))
            title, buf = line[3:].strip(), []
        elif title is not None:
            buf.append(line)
    if title is not None:
        blocks.append((title, buf))
    return blocks


def field_of(body: list[str], name: str) -> str | None:
    pat = re.compile(rf"^\s*[-*]?\s*{name}\s*[：:]\s*(.*)$")
    for line in body:
        m = pat.match(line)
        if m:
            return m.group(1).strip()
    return None


def rq_ids_of(traceability: str) -> list[str]:
    """从追溯矩阵的 L0 小节取 RQ 列表。分母在这里，漏看一条就少一条。

    只认**以 L0 开头且不是跨层链接**的标题：`## 链接 L0→L1`、`## L0→L1 解释契约`
    里也含「L0」，旧写法 `"L0" in line` 会把它们的 RQ 行再收一遍，于是
    同一条 RQ 出现在分母里四次——报错也重复四遍，读的人根本看不出有几处真问题。
    """
    out: list[str] = []
    in_l0 = False
    for line in traceability.splitlines():
        if line.startswith("## "):
            title = line[3:].strip()
            in_l0 = title.startswith("L0") and "→" not in title and "->" not in title
            continue
        if in_l0:
            m = re.match(r"\|\s*(RQ-\d+)\b", line.strip())
            if m:
                out.append(m.group(1))
    # 去重但保留顺序：同一个 RQ 写两行是笔误，不该变成两条分母。
    return list(dict.fromkeys(out))


def raw_anchor_problems(uid: str, anchor: str, raw_norm: str) -> list[str]:
    shown = (anchor or "").strip().strip("`")
    a = norm(shown)
    if len(a) < 6:
        return [f"{uid} 的原文锚点太短（{shown or '空'}）— 至少引一个能定位的句子片段"]
    if a not in raw_norm:
        return [f"{uid} 的原文锚点没有逐字出现在 raw.md — "
                f"『{shown}』找不到；凭印象转述的句子到这里会露出来"]
    return []


def pointer_problems(uid: str, line: str) -> list[str]:
    """验证方式必须给出可查的指针，不能只是把结论换个说法。"""
    ticks = [t.strip() for t in re.findall(r"`([^`]+)`", line or "")]
    ticks = [t for t in ticks if t.lower() not in PLACEHOLDERS]
    if not ticks:
        return [f"{uid} 的『验证方式』没有具体指针 — 写『已实现 / 符合需求』"
                "等于把结论再说一遍，回看就退回成自证"]
    problems = []
    for t in ticks:
        if "/" in t or PATH_EXT_RE.search(t):
            if not (Path(t).exists() or paths.resolve(t).exists()):
                problems.append(f"{uid} 的验证指针指向不存在的文件: {t}")
    return problems


ASSUME_VERDICTS = {"确认", "推翻"}
ASSUME_ALIASES = {"确认": ("确认", "confirmed", "confirm", "verified"),
                  "推翻": ("推翻", "overturned", "refuted", "rejected", "disproved")}


def _alias_prefix(value: str, alias: str) -> bool:
    """英文别名按词头匹配：`no` 匹配 `no` / `no (reason)`，不匹配 `not sure` / `none`。"""
    if not value.startswith(alias):
        return False
    if len(value) == len(alias):
        return True
    nxt = value[len(alias)]
    return not (nxt.isalnum() or nxt in "_'")


def norm_verdict(value: str) -> str:
    v = (value or "").strip().strip("`").lower()
    for canon, aliases in VERDICT_ALIASES.items():
        if any(v == a or _alias_prefix(v, a) for a in aliases):
            return canon
    return (value or "").strip().strip("`")


def assumption_problems(spec_path: Path | None, text: str) -> list[str]:
    """spec 里 status=assumed 的枝干必须在交付前被真实世界碰一次。

    默认值是 AI 自己拿的主意：它可回滚，所以允许它先往下走——但**不许它就这样交付**。
    不核对就 DONE，等于把猜测当需求；而这类猜测在文本上与真实发现完全同形，
    事后无法分辨，只能在出口强制收敛。
    """
    if spec_path is None:
        return ["必须传入 spec.md 路径 — assumed 枝干的收敛以它为分母；"
                "不传就无法证明默认值是否被核过"]
    if not spec_path.exists():
        return [f"找不到 {spec_path} — 假设收敛的分母来自 spec 的枝干清单"]

    from check_spec import branch_section, parse_md_table

    chunk = branch_section(spec_path.read_text(encoding="utf-8"))
    _header, rows = parse_md_table(chunk)
    assumed = [(r.get("ID") or "").strip("` ") for r in rows
               if (r.get("状态") or "").strip("` ") == "assumed"]
    assumed = [b for b in assumed if b]
    if not assumed:
        return []

    section = re.search(r"^##\s*假设核对[^\n]*\n(.*?)(?=^##\s|\Z)", text,
                        flags=re.M | re.S)
    if not section:
        return ["缺少「假设核对」小节 — spec 里有 "
                f"{len(assumed)} 条 assumed 枝干（{'、'.join(assumed)}），"
                "它们是 AI 自己定的默认值，交付前必须逐条确认或推翻"]
    header, check_rows = parse_md_table(section.group(1))
    if "枝干" not in header or "核对结论" not in header:
        return ["「假设核对」表缺列 — 需要 | 枝干 | 原假设 | 核对结论 | 依据 |"]

    got = {(r.get("枝干") or "").strip("` ") for r in check_rows}
    problems: list[str] = []
    for bid in assumed:
        if bid not in got:
            problems.append(f"{bid} 是 assumed 枝干但没有核对结论 — 默认值就这么交付了")
    for bid in sorted(got - set(assumed)):
        problems.append(f"假设核对里的 {bid} 不是 assumed 枝干 — 只核对假设，"
                        "confirmed 的枝干不需要再碰")
    for r in check_rows:
        bid = (r.get("枝干") or "").strip("` ")
        verdict = (r.get("核对结论") or "").strip("` ")
        basis = (r.get("依据") or "").strip()
        canon_verdict = next(
            (k for k, aliases in ASSUME_ALIASES.items()
             if any(_alias_prefix(verdict.strip().lower(), a) for a in aliases)), None)
        if bid in assumed and canon_verdict is None:
            problems.append(f"{bid} 的核对结论是『{verdict}』— 只接受 确认/推翻"
                            "（confirmed / overturned），不接受「大概」「应该」")
        if bid in assumed and (is_none(basis) or len(basis) < 6):
            problems.append(f"{bid} 的核对依据太短 — 写清用了什么数据/调用/谁的答复，"
                            "否则「确认」只是换个字再猜一次")
    return problems


def check_impact(problems: list[str]) -> None:
    """需求追加后的影响清单：每一份已有工件都要有处置。

    `amend` 生成清单，处置只能人/AI 写——脚本判不了「这份文档还成不成立」，
    但判得了「有没有人看过」。它与回看是同一件事的两半：回看查原文有没有被交付物
    覆盖，这一项查旧文档有没有被新需求推翻。现场正是后者：需求改了六次，
    原文和追溯链都更新了，仓库里的 spec / workorders 还是旧的，最后靠人说。
    """
    p = paths.resolve("impact.md")
    if not p.exists():
        return
    bad: list[str] = []
    for line in p.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 3 or not cells[0].startswith("`"):
            continue
        doc, todo = cells[0].strip("`"), cells[2]
        low_todo = (todo or "").strip().lower()
        if todo in ("", "待确认", "-", "—", "无") or low_todo in (
                "tbd", "pending", "none", "todo", "n/a"):
            bad.append(doc)
        elif "无需同步" in todo or re.search(r"\bno (?:update|sync|change)s? needed\b",
                                              todo, re.I):
            # 理由按非空白字符数算：「无需同步：这次只动 L1」里有空格，
            # 用 \S{6,} 会把一条合格的理由判成没写。
            reason = re.split(r"无需同步|\bno (?:update|sync|change)s? needed\b",
                              todo, maxsplit=1, flags=re.I)[-1]
            reason = re.sub(r"\s", "", reason.lstrip("：: "))
            if len(reason) < 6:
                bad.append(doc)
    if bad:
        problems.append(
            f"{len(bad)} 份工件在需求追加后没有处置（{'、'.join(bad[:5])}）— "
            "amend 只保证原文与追溯链更新，仓库里的文档要靠这一栏说明它跟没跟上："
            "写「已更新：<改了哪里>」或「无需同步：<理由>」")


GOAL_VERDICTS = ("成立", "部分成立", "不成立")
GOAL_ALIASES = {
    "成立": ("成立", "met", "holds", "holds true", "true", "passed", "yes"),
    "部分成立": ("部分成立", "部分", "partial", "partially", "partly",
                 "partially holds", "partly holds"),
    "不成立": ("不成立", "not met", "failed", "fails", "fail", "false",
               "does not hold", "doesn't hold"),
}


def norm_goal_verdict(value: str) -> str:
    """把目标复核的结论归一成 成立 / 部分成立 / 不成立（中英都认）。"""
    v = (value or "").strip().strip("`").lower()
    if not v:
        return ""
    if v.startswith("部分") or any(_alias_prefix(v, a) for a in GOAL_ALIASES["部分成立"]):
        return "部分成立"
    if v.startswith("不") or any(_alias_prefix(v, a) for a in GOAL_ALIASES["不成立"]):
        return "不成立"
    if any(_alias_prefix(v, a) for a in GOAL_ALIASES["成立"]):
        return "成立"
    return (value or "").strip().strip("`")


def split_goal(value: str) -> tuple[str, str]:
    """拆「成立 / 部分成立 / 不成立 — <证据>」为 (结论, 证据)。"""
    v = (value or "").strip().strip("`").strip()
    m = re.match(r"^(.+?)\s*(?:[—–]|\s-\s|[:：])\s*(.+)$", v)
    if not m:
        return v, ""
    return m.group(1).strip(), m.group(2).strip()


def goal_problems(conclusion: list[str]) -> list[str]:
    """「回看结论」的目标复核：goal 不是需求条目，逐条 RQ 复核不到它。

    逐条 RQ 成立只说明原文说了的做到了；最初要的那个结果（charter 的 goal）
    现在是否成立是另一问。脚本只核格式、证据锚点与处置去向，不判结论真假。
    """
    raw = field_of(conclusion, "目标复核")
    if raw is None:
        return ["「回看结论」缺『目标复核：』一栏 — 对照 charter 的 goal 回答现在"
                "成不成立：`- 目标复核：成立 | 部分成立 | 不成立 — <证据锚点>`；"
                "逐条 RQ 成立回答不了「最初要的那个结果发生了吗」"]
    verdict_raw, evidence = split_goal(raw)
    verdict = norm_goal_verdict(verdict_raw)
    problems: list[str] = []
    if verdict not in GOAL_VERDICTS:
        return [f"『目标复核』的结论是『{verdict_raw}』— 只接受 "
                f"{' / '.join(GOAL_VERDICTS)}（英文可用 met / partial / not met），"
                "不接受模糊判断"]
    if (is_none(evidence) or len(re.sub(r"\s", "", evidence)) < 6
            or not lexicon.has_anchor(evidence)):
        problems.append(
            "『目标复核』没给可核对的证据锚点 — 写成 "
            "`目标复核：成立 — <证据锚点>`（指向 evidence.md 的 AC、可核对事实或"
            "测试/命令输出），只有结论没有锚点等于换一句表态")
    if verdict != "成立":
        handle = field_of(conclusion, "处理")
        if is_none(handle):
            problems.append(
                f"『目标复核』是「{verdict}」却没写『处理：』— 目标不成立只停在"
                "文档里等于没发现；写 `处理：回写 <RS-xx@N / change-log 第 N 条>` "
                "或 `处理：升级 <问题>`")
        else:
            low = (handle or "").lower()
            is_writeback = any(w in low for w in ("回写", "writeback", "write back"))
            is_escalate = any(w in low for w in ("升级", "escalat", "ask"))
            if is_writeback:
                if not (WRITEBACK_RE.search(handle)
                        or "change-log" in low or "变更记录" in handle):
                    problems.append(
                        f"『目标复核』的处理「{handle}」写的是回写但没有指向具体位置 — "
                        "要写 RS-xx@N、RQ-xx 或 change-log 第 N 条")
            elif is_escalate:
                if len(re.sub(r"[\s，。；,.;]", "", handle)) < 6:
                    problems.append(
                        "『目标复核』的处理写的是升级，但没写清要问什么 — "
                        "写成 `处理：升级 <问题>`")
            else:
                problems.append(
                    f"『目标复核』的『处理』是『{handle}』— 只能写 "
                    "`回写 <位置>`（回到 spec / change-log）或 `升级 <问题>`"
                    "（需要人拍板）；目标不成立不能就这么交付")
    return problems


def check(backcheck: Path, traceability: Path, source: Path | None,
          spec: Path | None = None) -> list[str]:
    problems: list[str] = []
    text = backcheck.read_text(encoding="utf-8")
    level, detail = lexicon.parse_independence(text)
    if level in ("missing", "invalid"):
        problems.append(detail)
    # 需求追加过就必须交代已有工件：漏了它，回看会把"原文覆盖了"当成"文档同步了"。
    check_impact(problems)

    raw_path = source or paths.resolve("raw.md")
    if not raw_path.exists():
        return [f"找不到需求原文 {paths.display('raw.md')} — 回看必须对着原文，"
                "转述即改写；旧项目用 --source <原文路径> 指定"]
    # L0 原文 = raw.md + append-only 变更记录。amend 写入的新需求也属于原文，
    # 否则追加需求在回看阶段永远找不到锚点，只能靠伪造 raw.md 引用来过关。
    l0_text = raw_path.read_text(encoding="utf-8")
    change_log = raw_path.with_name("change-log.md")
    if change_log.exists():
        l0_text += "\n" + change_log.read_text(encoding="utf-8")
    raw_norm = norm(l0_text)

    expected = rq_ids_of(traceability.read_text(encoding="utf-8"))
    if not expected:
        return ["追溯矩阵里没有 L0 小节或没有 RQ 条目 — 没有分母，回看无从判定覆盖"]

    blocks = parse_blocks(text)
    seen: dict[str, list[str]] = {}
    for title, body in blocks:
        m = re.match(r"^(RQ-\d+)\b", title)
        if m:
            if m.group(1) in seen:
                problems.append(f"{m.group(1)} 出现了两次 — 同一需求两个结论，"
                                "其中必有一条是补写的")
            seen[m.group(1)] = body

    for uid in expected:
        if uid not in seen:
            problems.append(f"{uid} 没有回看结论 — 没覆盖到的需求等于没看，"
                            "而它恰恰是最可能被漏掉的那条")
    for uid in sorted(set(seen) - set(expected)):
        problems.append(f"{uid} 不在追溯矩阵里 — 回看不能凭空多出一条需求")

    for uid in [u for u in expected if u in seen]:
        body = seen[uid]
        missing = [f for f in FIELDS if field_of(body, f) is None]
        if missing:
            problems.append(f"{uid} 缺字段: {'、'.join(missing)}")
            continue

        verdict = norm_verdict(field_of(body, "现在成立吗") or "")
        gap = field_of(body, "缺口")
        writeback = field_of(body, "回写")

        if verdict not in VERDICTS:
            problems.append(f"{uid} 的『现在成立吗』是『{verdict}』— "
                            f"只接受 {'/'.join(sorted(VERDICTS))}"
                            "（英文可用 holds / partial / fails），不接受模糊判断")
            continue

        problems += raw_anchor_problems(uid, field_of(body, "原文锚点") or "", raw_norm)
        problems += pointer_problems(uid, field_of(body, "验证方式") or "")

        if verdict == "成立" and not is_none(gap):
            problems.append(f"{uid} 结论是『成立』却记了缺口 — 应为『部分』；"
                            "两栏互相矛盾时，读的人只能信更悲观的那个")
        if verdict in ("部分", "不成立") and is_none(gap):
            problems.append(f"{uid} 结论是『{verdict}』却没写缺口 — "
                            "说它不成立，就要说清哪一点不成立")
        if verdict in ("部分", "不成立"):
            if is_none(writeback):
                problems.append(f"{uid} 有缺口但没写回写去向 — "
                                "回看发现的问题必须回到 SPEC（升版或变更记录），"
                                "停在文档里等于没发现")
            elif not (WRITEBACK_RE.search(writeback) or "change-log" in writeback
                      or "变更记录" in writeback):
                problems.append(f"{uid} 的回写『{writeback}』没有指向具体位置 — "
                                "要写 RS-xx@N、RQ-xx 或 change-log 第 N 条")

    conclusion = next((b for t, b in blocks if "回看结论" in t), None)
    if conclusion is None:
        problems.append("缺少「回看结论」小节 — 逐条看完之后要交代：有没有原文说了"
                        "但没人承接的句子")
    else:
        for key in ("新增需求", "未承接"):
            if field_of(conclusion, key) is None:
                problems.append(f"「回看结论」缺『{key}：』一栏 — "
                                "允许写无，但不能不回答")
        problems += goal_problems(conclusion)

    problems += task_flow_problems(blocks, conclusion)
    problems += assumption_problems(spec, text)
    return problems


def task_flow_problems(blocks: list[tuple[str, list[str]]],
                       conclusion: list[str] | None) -> list[str]:
    """流程回放：逐条 RQ 回答「这条需求做到了吗」，回答不了「用户这一趟走得通吗」。

    两者不等价，而且不等价的方向很固定：每条 RQ 都成立，流程仍可能断在中间——
    点了没反应（那一步没有终点）、回来了发现要重选（那一步的起点没保住）。
    上一版的「点一下就回调」正是这样：每条 RQ 拿出来看都做到了，用户那一趟是断的。

    这一节要求从 raw 自己写一遍路（不看 spec：看 spec 会照抄它的流程，那就成了
    自己核自己），再逐步给交付物里的落点。旧产物标题 `## 旅程回放` 继续认。
    """
    found = next(((t, b) for t, b in blocks if "流程回放" in t or "旅程回放" in t), None)
    if found is None:
        return ["缺少「流程回放」小节 — 逐条 RQ 回答的是「这条需求做到了吗」，"
                "回答不了「用户这一趟走得通吗」。每条 RQ 都成立，流程仍可能断在中间"
                "（点了没反应、回来发现要重选）。从 raw 自己写一遍这一趟："
                "起点 → 怎么走 → 在哪结束，逐步给交付物里的落点"]
    _, body = found
    lines = [l for l in body if l.strip().startswith("|")]

    def is_sep(row: str) -> bool:
        cells = [c.strip() for c in row.strip().strip("|").split("|") if c.strip()]
        return bool(cells) and all(re.fullmatch(r":?-{2,}:?", c) for c in cells)

    # 表头 + 分隔行都要跳过：分隔行 `|---|---|` 剥掉 | 之后仍是 `---`，
    # 早先的 strip("-: ") 只看首尾，会把它当成一行数据，报出「--- 的流程结论」。
    data = [l for l in lines[1:] if not is_sep(l)]
    if not data:
        return ["「流程回放」是空表 — 至少走一趟（三步也行），空表等于没走"]

    problems: list[str] = []
    broken: list[str] = []
    for row in data:
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        if len(cells) < 3:
            problems.append(f"「流程回放」有一行缺列（{row.strip()[:36]}）— "
                            "要写 流程 / 走通了吗 / 依据")
            continue
        uid, verdict, basis = cells[0], cells[1], " ".join(cells[2:])
        if len(basis) < 4:
            problems.append(f"{uid} 的流程结论没有依据 — 写清看了哪个文件:行、"
                            "跑了什么命令、或哪张截图；没有落点的「走通了」不算回过看")
        if any(w in verdict for w in ("断", "不通", "失败", "没走通", "缺")) \
                or lexicon.any_term(verdict, ("broken", "does not work", "doesn't work",
                                              "failed", "fails", "fail", "failure",
                                              "missing", "not working")):
            broken.append(uid)

    if broken and conclusion is not None:
        new = field_of(conclusion, "新增需求") or ""
        if is_none(new):
            problems.append(
                f"流程在 {'、'.join(broken)} 断了，但『回看结论』的新增需求写的是无 — "
                "断点就是「原文没说但必须有」的东西，至少回写一条并说明去向")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description="交付前回看裁决")
    ap.add_argument("backcheck")
    ap.add_argument("traceability")
    ap.add_argument("spec", nargs="?", default=None,
                    help="spec.md，用于收敛 assumed 枝干（门禁会自动传入）")
    ap.add_argument("--source", default=None, help="需求原文路径（默认 .trustee/L0/CHARTER/raw.md）")
    args = ap.parse_args()

    bc, tr = Path(args.backcheck), Path(args.traceability)
    if not bc.exists():
        print(f"[ERROR] 回看文件不存在: {bc}")
        return 2
    if not tr.exists():
        print(f"[ERROR] 追溯矩阵不存在: {tr} — 回看的分母来自它")
        return 2

    problems = check(bc, tr, Path(args.source) if args.source else None,
                     Path(args.spec) if args.spec else None)
    level, detail = lexicon.parse_independence(bc.read_text(encoding="utf-8"))
    if level == "degraded":
        print(f"[BACKCHECK] {bc} — 提醒（不阻塞）：{lexicon.independence_warning(detail)}")
    if not problems:
        return 0
    print(f"[BACKCHECK FAILED] {bc} — {len(problems)} 项需要修复:")
    for i, p in enumerate(problems, 1):
        print(f"  {i}. {p}")
    return 1


if __name__ == "__main__":
    from cli import guard_help  # --help 不当作输入文件去裁决，见 cli.py
    guard_help(__doc__)
    sys.exit(main())
